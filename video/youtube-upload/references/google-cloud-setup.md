# Google Cloud setup, click by click (once, about 10 minutes)

Google renames menu items from time to time. If a name below does not match, look for the closest one; the idea stays the same. The consent screen section is now called "Google Auth Platform" (older UI: "OAuth consent screen").

Goal: get one file, `client_secret.json`, and put it in `~/.config/youtube-upload/`. It is free. No bank card is needed for this API.

Use the same Google account that owns the YouTube channel (or a manager of it).

## 1. Project

1. Open https://console.cloud.google.com/ and sign in. Accept the terms if asked.
2. Top bar, project picker (next to the Google Cloud logo) -> "New project".
3. Project name: `youtube-upload` -> "Create". Wait, then make sure this project is selected in the picker.

## 2. Turn on the YouTube API

1. Menu (three lines) -> "APIs & Services" -> "Library".
2. Search "YouTube Data API v3" -> open it -> "Enable".

## 3. Consent screen (Google Auth Platform)

1. Menu -> "APIs & Services" -> "OAuth consent screen" (opens "Google Auth Platform"). Click "Get started".
2. App information: App name `youtube-upload`, User support email = your gmail. "Next".
3. Audience: choose "External". "Next".
4. Contact information: your email. "Next". Tick the agreement box, "Continue", "Create".
5. Left menu "Audience" -> "Test users" -> "Add users" -> your own gmail (the account that owns the channel) -> "Save".
6. Left menu "Data Access" -> "Add or remove scopes". Find and tick:
   - `.../auth/youtube.upload` (Manage your YouTube videos)
   - `.../auth/youtube` (Manage your YouTube account)
   If they are not in the list, paste them into "Manually add scopes", then "Add to table", "Update", "Save".

## 4. The key file

1. Left menu "Clients" (older UI: APIs & Services -> Credentials -> "Create credentials" -> "OAuth client ID") -> "Create client".
2. Application type: "Desktop app". Name: `desktop`. "Create".
3. In the window that appears click "Download JSON" (or the download icon in the clients list).
4. Save it as `~/.config/youtube-upload/client_secret.json` (create the folder if needed). Do not send this file to anyone.

## 5. Stop the 7-day expiry (do this now)

Left menu "Audience" -> "Publishing status" shows "Testing". Click "Publish app" -> "Confirm". Status becomes "In production". For your own use no review is needed. In Testing mode the token dies every 7 days.

## 6. Sign in

Run `python3 scripts/yt_auth.py`. In the browser:
- choose the Google account, then the channel if you have several;
- "Google hasn't verified this app" -> "Advanced" -> "Go to youtube-upload (unsafe)". Normal, it is your own app;
- tick all permission boxes -> "Continue".
The terminal prints `CHANNEL: ...`. Confirm it is the right channel. Done: from now on only `yt_api.py` is needed.

## Troubleshooting

- `Error 403: access_denied` at sign-in: your gmail is not in "Test users" (step 3.5), or you are signed in with another account.
- `Error 400: redirect_uri_mismatch`: the client type is not "Desktop app". Create a new client of that type.
- `invalid_grant` later: see "Token dies after 7 days" in SKILL.md.
- `accessNotConfigured` / "API has not been used": step 2 was done in another project. Enable the API in the project that owns the client.
- `youtubeSignupRequired`: the Google account has no YouTube channel yet. Open youtube.com and create one.
