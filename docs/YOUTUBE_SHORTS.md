# YouTube Shorts integration

## Current format rules

For standard channels, YouTube categorizes videos uploaded on or after October 15, 2024 as Shorts when the video is square or vertical and no longer than 3 minutes. BetterCourtSide renders a vertical 9:16 master by default and validates duration <= 180 seconds before upload.

## APIs
- YouTube Data API v3: `videos.insert` for upload and metadata.
- YouTube Analytics API v2: `reports.query` for channel analytics.

## OAuth scopes
- `https://www.googleapis.com/auth/youtube.upload` — upload.
- `https://www.googleapis.com/auth/youtube.readonly` — identify/read channel and current Analytics Query requirement.
- `https://www.googleapis.com/auth/yt-analytics.readonly` — read Analytics reports.

Request only scopes needed by the enabled features. BetterCourtSide does not use Google service-account authentication for a creator channel; use user OAuth.

## One-time setup
1. Create a Google Cloud project.
2. Enable YouTube Data API v3 and YouTube Analytics API.
3. Configure the OAuth consent screen.
4. Create an OAuth Client ID of type Desktop App.
5. Download its JSON as `client_secret.json` into the repository root (the file is git-ignored).
6. Install dependencies with `pip install -e ".[dev]"`.
7. Run `python scripts/authorize_youtube.py`.
8. Sign in with the Google identity that owns/manages the intended YouTube channel. Confirm the channel list printed by the script includes the channel you intend to use.
9. Store the resulting token only in the local `.secrets/` directory or a secret manager in production.

## GitHub Actions authentication check
1. In the repository, open **Settings → Secrets and variables → Actions**.
2. Create a repository secret named `YOUTUBE_TOKEN_JSON`.
3. Paste the complete contents of the local `.secrets/youtube-token.json` file into the secret value. Never paste it into an issue, commit, or chat.
4. In **Actions**, run **YouTube OAuth channel check** manually.
5. The workflow must report the expected channel `@SprayLore` and channel ID `UCYdYDV5pqAkL2-ttgQwMLBQ`.

The workflow is a read-only identity check: it does not upload, publish, or change channel settings. The repository code accepts the token either from this Actions secret or from the local token file. Treat this token like a password and rotate/re-authorize it if exposed.

## Upload safety
- Publishing is disabled by default.
- Uploads require explicit human approval.
- All video assets must pass the platform-specific rights gate.
- The upload default is `private`; change privacy only deliberately after the account/channel has been confirmed.
- Do not upload if OAuth returns an unexpected or ambiguous channel identity.

## Analytics
The initial analytics adapter requests playback metrics grouped by `creatorContentType` and extracts the `SHORTS` row. Use YouTube Studio to compare audience, retention and channel-level outcomes during the dormant-channel relaunch.
