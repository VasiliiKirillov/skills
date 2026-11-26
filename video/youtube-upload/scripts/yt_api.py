#!/usr/bin/env python3
"""YouTube Data API v3 helper, Python 3.8+ standard library only.

Commands:
  whoami                                  which channel does the token belong to
  list [--limit N]                        your videos (cheap: uploads playlist, 1 unit per 50)
  info VIDEO_ID [VIDEO_ID ...]            status / schedule / views, up to 50 ids in one call
  upload FILE --title T [options]         upload one video (resumable)
  set VIDEO_ID [options]                  change title / description / tags / schedule / privacy / thumbnail
  thumb VIDEO_ID IMAGE                    set a thumbnail
  delete VIDEO_ID --yes                   delete a video (cannot be undone)
  plan FILE.tsv [options]                 upload many videos from a table (see SKILL.md)

Options for upload / set / plan:
  --desc TEXT | --desc-file PATH          description
  --tags "a b c"                          tags (spaces or # separate them)
  --privacy private|unlisted|public      default private
  --publish-at 2026-12-01T19:00:00+03:00  schedule (ISO 8601 WITH timezone); forces private until then
  --thumb PATH                            thumbnail (channel must be phone-verified)
  --lang CODE                             defaultLanguage/defaultAudioLanguage, env YT_LANG, default en
                                          (needed for automatic subtitles to appear)
  --category ID                           default 22 (People & Blogs)
  --dry-run                               print what would be sent, call nothing

Files: env YT_CONFIG_DIR (default ~/.config/youtube-upload/) with token.json
(made by yt_auth.py). Or set YT_TOKEN to a token file path.
Quota: see SKILL.md. videos.insert has its own 100 calls/day bucket.
"""
import argparse, csv, datetime, json, mimetypes, os, sys, time
import urllib.error, urllib.parse, urllib.request

CONFIG_DIR = os.path.expanduser(os.environ.get('YT_CONFIG_DIR', '~/.config/youtube-upload'))
TOKEN_PATH = os.path.expanduser(os.environ.get('YT_TOKEN', os.path.join(CONFIG_DIR, 'token.json')))
API = 'https://www.googleapis.com/youtube/v3'
UP = 'https://www.googleapis.com/upload/youtube/v3'
CHUNK = 16 * 1024 * 1024  # multiple of 256 KiB, as the API requires


def die(msg):
    sys.exit('ERROR: ' + msg)


_tok = {}


def access_token():
    if 'v' in _tok:
        return _tok['v']
    if not os.path.exists(TOKEN_PATH):
        die(f'No token at {TOKEN_PATH}. Run: python3 yt_auth.py')
    d = json.load(open(TOKEN_PATH))
    data = urllib.parse.urlencode({
        'client_id': d['client_id'], 'client_secret': d.get('client_secret', ''),
        'refresh_token': d['refresh_token'], 'grant_type': 'refresh_token'}).encode()
    try:
        r = urllib.request.urlopen('https://oauth2.googleapis.com/token', data=data, timeout=30)
    except urllib.error.HTTPError as e:
        body = e.read().decode()[:400]
        if 'invalid_grant' in body:
            die('invalid_grant: the refresh token is dead (app in Testing mode lives 7 days, or access was '
                'revoked). Publish the app (In production) and run yt_auth.py again. ' + body)
        die('token refresh failed: ' + body)
    _tok['v'] = json.load(r)['access_token']
    return _tok['v']


def api(method, path, body=None, params=None):
    url = API + path + ('?' + urllib.parse.urlencode(params) if params else '')
    headers = {'Authorization': 'Bearer ' + access_token()}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers['Content-Type'] = 'application/json'
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode() or '{}')
    except urllib.error.HTTPError as e:
        explain(e.code, e.read().decode()[:800])


def explain(code, body):
    hint = ''
    if 'quotaExceeded' in body:
        hint = ' (daily quota is used up; resets at midnight Pacific Time)'
    elif 'uploadLimitExceeded' in body:
        hint = ' (daily upload limit of the channel; try later or verify the channel by phone)'
    elif 'forbidden' in body and 'thumbnail' in body.lower():
        hint = ' (custom thumbnails need a phone-verified channel)'
    elif 'youtubeSignupRequired' in body:
        hint = ' (this Google account has no YouTube channel)'
    die(f'HTTP {code}{hint}: {body}')


def check_publish_at(s):
    try:
        dt = datetime.datetime.fromisoformat(s.replace('Z', '+00:00'))
    except ValueError:
        die(f'--publish-at "{s}" is not ISO 8601. Example: 2026-12-01T19:00:00+03:00')
    if dt.tzinfo is None:
        die(f'--publish-at "{s}" has no timezone. Add +03:00 / -05:00 / Z at the end.')
    return s


def parse_tags(s):
    return [t for t in (s or '').replace('#', ' ').split() if t]


def upload(file, title, desc, publish_at, thumb, privacy, tags, lang, category, dry):
    file = os.path.expanduser(file)
    if not os.path.isfile(file):
        die('no such file: ' + file)
    if publish_at:
        check_publish_at(publish_at)
    if len(title) > 100:
        die('title is longer than 100 characters')
    meta = {'snippet': {'title': title, 'description': desc or '', 'tags': tags or [],
                        'categoryId': category, 'defaultLanguage': lang, 'defaultAudioLanguage': lang},
            'status': {'privacyStatus': 'private' if publish_at else privacy,
                       'selfDeclaredMadeForKids': False}}
    if publish_at:
        meta['status']['publishAt'] = publish_at
    size = os.path.getsize(file)
    ctype = mimetypes.guess_type(file)[0] or 'video/mp4'
    if dry:
        print('DRY-RUN upload', file, f'{size} bytes')
        print(json.dumps(meta, ensure_ascii=False, indent=2))
        return None
    # 1. open a resumable session
    req = urllib.request.Request(
        UP + '/videos?uploadType=resumable&part=snippet,status', data=json.dumps(meta).encode(),
        method='POST', headers={'Authorization': 'Bearer ' + access_token(),
                                'Content-Type': 'application/json; charset=UTF-8',
                                'X-Upload-Content-Length': str(size), 'X-Upload-Content-Type': ctype})
    try:
        session = urllib.request.urlopen(req, timeout=120).headers['Location']
    except urllib.error.HTTPError as e:
        explain(e.code, e.read().decode()[:800])
    # 2. send in chunks; after a network error ask the server how much it has and continue
    res, off, fails = None, 0, 0
    with open(file, 'rb') as f:
        while res is None:
            f.seek(off)
            chunk = f.read(CHUNK)
            end = off + len(chunk) - 1
            h = {'Content-Length': str(len(chunk)), 'Content-Type': ctype,
                 'Content-Range': f'bytes {off}-{end}/{size}' if chunk else f'bytes */{size}'}
            try:
                with urllib.request.urlopen(urllib.request.Request(session, data=chunk, method='PUT', headers=h),
                                            timeout=600) as r:
                    res = json.loads(r.read().decode())
            except urllib.error.HTTPError as e:
                if e.code == 308:  # chunk accepted, more to come
                    rng = e.headers.get('Range')
                    off = int(rng.split('-')[1]) + 1 if rng else 0
                    fails = 0
                elif e.code >= 500 and fails < 5:
                    fails += 1; time.sleep(2 * fails); off = resume_offset(session, size)
                else:
                    explain(e.code, e.read().decode()[:800])
            except (urllib.error.URLError, OSError):
                fails += 1
                if fails > 5:
                    die('network keeps failing, upload stopped (run again, it starts over)')
                time.sleep(2 * fails); off = resume_offset(session, size)
            if res is None:
                print(f'  sent {min(off, size) * 100 // size}%', flush=True)
    vid = res['id']
    st = res.get('status', {})
    print('UPLOADED', vid, st.get('privacyStatus'), st.get('publishAt', ''))
    if thumb:
        set_thumb(vid, thumb, dry)
    return vid


def resume_offset(session, size):
    req = urllib.request.Request(session, data=b'', method='PUT',
                                 headers={'Content-Length': '0', 'Content-Range': f'bytes */{size}'})
    try:
        urllib.request.urlopen(req, timeout=60)
    except urllib.error.HTTPError as e:
        if e.code == 308:
            rng = e.headers.get('Range')
            return int(rng.split('-')[1]) + 1 if rng else 0
    except (urllib.error.URLError, OSError):
        pass
    return 0


def set_thumb(vid, path, dry=False):
    path = os.path.expanduser(path)
    if not os.path.isfile(path):
        print('thumbnail file not found, skipped:', path); return
    if dry:
        print('DRY-RUN thumbnail', vid, path); return
    req = urllib.request.Request(
        UP + '/thumbnails/set?videoId=' + vid, data=open(path, 'rb').read(), method='POST',
        headers={'Authorization': 'Bearer ' + access_token(),
                 'Content-Type': mimetypes.guess_type(path)[0] or 'image/png'})
    try:
        urllib.request.urlopen(req, timeout=300)
        print('THUMB OK', vid)
    except urllib.error.HTTPError as e:
        explain(e.code, e.read().decode()[:800])


def show(ids):
    for i in range(0, len(ids), 50):  # up to 50 ids per call, still 1 unit
        r = api('GET', '/videos', params={'part': 'snippet,status,statistics', 'id': ','.join(ids[i:i + 50])})
        found = set()
        for it in r.get('items', []):
            found.add(it['id'])
            print(json.dumps({'id': it['id'], 'title': it['snippet']['title'][:70],
                              'privacy': it['status'].get('privacyStatus'),
                              'publishAt': it['status'].get('publishAt'),
                              'views': it.get('statistics', {}).get('viewCount')}, ensure_ascii=False))
        for v in ids[i:i + 50]:
            if v not in found:
                print('NOT FOUND', v)


def common(p):
    p.add_argument('--desc'); p.add_argument('--desc-file'); p.add_argument('--tags')
    p.add_argument('--privacy', choices=['private', 'unlisted', 'public'])
    p.add_argument('--publish-at'); p.add_argument('--thumb')
    p.add_argument('--lang', default=os.environ.get('YT_LANG', 'en'))
    p.add_argument('--category', default='22'); p.add_argument('--dry-run', action='store_true')


def get_desc(a):
    if a.desc_file:
        return open(os.path.expanduser(a.desc_file), encoding='utf-8').read().rstrip('\n')
    return a.desc


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('whoami')
    p = sub.add_parser('list'); p.add_argument('--limit', type=int, default=25)
    p = sub.add_parser('info'); p.add_argument('ids', nargs='+')
    p = sub.add_parser('upload'); p.add_argument('file'); p.add_argument('--title', required=True); common(p)
    p = sub.add_parser('set'); p.add_argument('id'); p.add_argument('--title'); common(p)
    p = sub.add_parser('thumb'); p.add_argument('id'); p.add_argument('image')
    p = sub.add_parser('delete'); p.add_argument('id'); p.add_argument('--yes', action='store_true')
    p = sub.add_parser('plan'); p.add_argument('tsv'); common(p)
    return ap


def main():
    a = build_parser().parse_args()
    if a.cmd == 'whoami':
        for it in api('GET', '/channels', params={'part': 'snippet', 'mine': 'true'}).get('items', []):
            print(it['id'], it['snippet']['title'])
    elif a.cmd == 'list':
        ch = api('GET', '/channels', params={'part': 'contentDetails', 'mine': 'true'})
        if not ch.get('items'):
            die('no channel for this token')
        pl = ch['items'][0]['contentDetails']['relatedPlaylists']['uploads']
        ids, tok = [], None
        while len(ids) < a.limit:
            p = {'part': 'contentDetails', 'playlistId': pl, 'maxResults': str(min(50, a.limit - len(ids)))}
            if tok:
                p['pageToken'] = tok
            r = api('GET', '/playlistItems', params=p)
            ids += [i['contentDetails']['videoId'] for i in r.get('items', [])]
            tok = r.get('nextPageToken')
            if not tok:
                break
        show(ids)
    elif a.cmd == 'info':
        show(a.ids)
    elif a.cmd == 'upload':
        upload(a.file, a.title, get_desc(a), a.publish_at, a.thumb, a.privacy or 'private',
               parse_tags(a.tags), a.lang, a.category, a.dry_run)
    elif a.cmd == 'set':
        cur = api('GET', '/videos', params={'part': 'snippet,status', 'id': a.id})
        if not cur.get('items'):
            die('video not found: ' + a.id)
        sn, st = cur['items'][0]['snippet'], cur['items'][0]['status']
        if a.title: sn['title'] = a.title
        d = get_desc(a)
        if d is not None: sn['description'] = d
        if a.tags: sn['tags'] = parse_tags(a.tags)
        if a.privacy: st['privacyStatus'] = a.privacy
        if a.publish_at:
            st['publishAt'] = check_publish_at(a.publish_at); st['privacyStatus'] = 'private'
        body = {'id': a.id, 'snippet': sn, 'status': {k: st[k] for k in
                ('privacyStatus', 'publishAt', 'selfDeclaredMadeForKids', 'embeddable', 'license') if k in st}}
        if a.dry_run:
            print('DRY-RUN update', json.dumps(body, ensure_ascii=False, indent=2))
        else:
            api('PUT', '/videos', body=body, params={'part': 'snippet,status'})
            print('SET OK'); show([a.id])
        if a.thumb:
            set_thumb(a.id, a.thumb, a.dry_run)
    elif a.cmd == 'thumb':
        set_thumb(a.id, a.image)
    elif a.cmd == 'delete':
        if not a.yes:
            die('deleting cannot be undone, add --yes')
        api('DELETE', '/videos', params={'id': a.id}); print('DELETED', a.id)
    elif a.cmd == 'plan':
        # columns: file <TAB> title <TAB> tags <TAB> publish_at <TAB> thumb(optional) <TAB> description(optional)
        ok, bad = 0, []
        with open(os.path.expanduser(a.tsv), encoding='utf-8') as f:
            for row in csv.reader(f, delimiter='\t'):
                if not row or row[0].startswith('#'):
                    continue
                row += [''] * (6 - len(row))
                fp, ti, tg, pa, th, de = [c.strip() for c in row[:6]]
                if not ti or not os.path.isfile(os.path.expanduser(fp)):
                    bad.append((ti or fp, 'no file or no title')); continue
                print('==', ti[:60], '->', pa or a.privacy or 'private', flush=True)
                try:
                    upload(fp, ti, de.replace('\\n', '\n') or get_desc(a), pa or a.publish_at, th or a.thumb,
                           a.privacy or 'private', parse_tags(tg or a.tags), a.lang, a.category, a.dry_run)
                    ok += 1
                except SystemExit as e:
                    print(e); bad.append((ti, str(e)[:120]))
                    if 'quotaExceeded' in str(e):
                        break
                time.sleep(2)
        print(f'PLAN DONE ok={ok} failed={len(bad)}')
        for t, why in bad:
            print('  FAILED:', t[:50], why)


if __name__ == '__main__':
    main()
