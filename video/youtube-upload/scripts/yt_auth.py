#!/usr/bin/env python3
"""One-time Google sign-in for the YouTube scripts (Python stdlib only).

  python3 yt_auth.py                      # uses ~/.config/youtube-upload/client_secret.json
  python3 yt_auth.py --client-secret PATH --token-out PATH
  python3 yt_auth.py --no-browser         # just print the link, open it yourself

What it does: prints a Google sign-in link, waits for the answer on a local address
(127.0.0.1, your own computer only), saves a token file, then asks YouTube which
channel the token belongs to so you can check it is the right one.

Folder: env YT_CONFIG_DIR, default ~/.config/youtube-upload/
"""
import argparse, base64, hashlib, http.server, json, os, secrets, sys, threading
import urllib.error, urllib.parse, urllib.request, webbrowser

CONFIG_DIR = os.path.expanduser(os.environ.get('YT_CONFIG_DIR', '~/.config/youtube-upload'))
SCOPES = ['https://www.googleapis.com/auth/youtube.upload',
          'https://www.googleapis.com/auth/youtube']


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--client-secret', default=os.path.join(CONFIG_DIR, 'client_secret.json'),
                    help='OAuth client file downloaded from Google Cloud (Desktop app)')
    ap.add_argument('--token-out', default=os.path.join(CONFIG_DIR, 'token.json'),
                    help='where to save the token')
    ap.add_argument('--port', type=int, default=0, help='local port (0 = pick a free one)')
    ap.add_argument('--no-browser', action='store_true', help='do not open the browser, only print the link')
    ap.add_argument('--timeout', type=int, default=300, help='seconds to wait for sign-in')
    a = ap.parse_args()

    if not os.path.exists(a.client_secret):
        sys.exit(f'No client file at {a.client_secret}. Download it from Google Cloud '
                 '(Clients -> your Desktop client -> Download JSON) and put it there.')
    cs = json.load(open(a.client_secret))
    inst = cs.get('installed') or cs.get('web')
    if not inst:
        sys.exit('This JSON is not an OAuth client file. Create a client of type "Desktop app".')

    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).decode().rstrip('=')
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    state = secrets.token_urlsafe(16)
    result = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            if u.path != '/callback':
                self.send_response(404); self.end_headers(); return
            q = urllib.parse.parse_qs(u.query)
            result['code'] = (q.get('code') or [None])[0]
            result['error'] = (q.get('error') or [None])[0]
            result['state'] = (q.get('state') or [None])[0]
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(b'<h2>Done. You can close this tab and go back to the terminal.</h2>')
            threading.Thread(target=self.server.shutdown, daemon=True).start()

        def log_message(self, *args):
            pass

    srv = http.server.HTTPServer(('127.0.0.1', a.port), H)
    port = srv.server_address[1]
    redirect = f'http://127.0.0.1:{port}/callback'
    url = 'https://accounts.google.com/o/oauth2/v2/auth?' + urllib.parse.urlencode({
        'client_id': inst['client_id'], 'redirect_uri': redirect, 'response_type': 'code',
        'scope': ' '.join(SCOPES), 'access_type': 'offline',
        # consent -> always get a refresh token; select_account -> lets you pick the Google account / channel
        'prompt': 'consent select_account', 'state': state,
        'code_challenge': challenge, 'code_challenge_method': 'S256',
    })
    print('Open this link and sign in with the account that owns the YouTube channel:\n')
    print(url + '\n')
    print('If Google shows "Google hasn\'t verified this app": Advanced -> Go to <app name> (unsafe). '
          'That is normal for your own app.')
    print('If you manage several channels, pick the one you want to upload to when asked.\n')
    if not a.no_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    srv.timeout = a.timeout
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    t.join(a.timeout)
    srv.server_close()
    if not result.get('code'):
        sys.exit('No answer from Google: ' + str(result.get('error') or 'timeout') + '. Run the script again.')
    if result.get('state') != state:
        sys.exit('State mismatch, aborting (possible forged request).')

    data = urllib.parse.urlencode({
        'client_id': inst['client_id'], 'client_secret': inst.get('client_secret', ''),
        'code': result['code'], 'code_verifier': verifier,
        'grant_type': 'authorization_code', 'redirect_uri': redirect,
    }).encode()
    try:
        tok = json.load(urllib.request.urlopen('https://oauth2.googleapis.com/token', data=data, timeout=30))
    except urllib.error.HTTPError as e:
        sys.exit('Token exchange failed: ' + e.read().decode()[:400])
    if not tok.get('refresh_token'):
        sys.exit('Google gave no refresh token. Remove the app at https://myaccount.google.com/permissions '
                 'and run this script again.')
    out = {'type': 'authorized_user', 'client_id': inst['client_id'],
           'client_secret': inst.get('client_secret', ''), 'refresh_token': tok['refresh_token']}
    os.makedirs(os.path.dirname(os.path.abspath(a.token_out)), exist_ok=True)
    fd = os.open(a.token_out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f:
        json.dump(out, f, indent=2)
    print('Token saved to', a.token_out)
    print('Scopes granted:', tok.get('scope'))

    req = urllib.request.Request(
        'https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true',
        headers={'Authorization': 'Bearer ' + tok['access_token']})
    try:
        items = json.load(urllib.request.urlopen(req, timeout=30)).get('items', [])
    except urllib.error.HTTPError as e:
        sys.exit('Token saved, but the channel check failed: ' + e.read().decode()[:400])
    if not items:
        print('WARNING: this Google account has no YouTube channel. Create one on youtube.com and repeat.')
    for it in items:
        print('CHANNEL:', it['id'], it['snippet']['title'])
    print('Check that this is the channel you want. If not, run this script again and choose another channel.')


if __name__ == '__main__':
    main()
