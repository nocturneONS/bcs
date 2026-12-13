# YouTube Shorts integration

## Current format rules

For standard channels, YouTube categorizes videos uploaded on or after October 15, 2024 as Shorts when the video is square or vertical and no longer than 3 minutes. BetterCourtSide renders a vertical 9:16 master by default and validates duration <= 180 seconds before upload.

## APIs
- YouTube Data API v3: videos.insert for upload and videos.update for existing video privacy.
- YouTube Analytics API v2: reports.query for channel analytics.

## OAuth scopes
- https://www.googleapis.com/auth/youtube.upload — upload.
- https://www.googleapis.com/auth/youtube.readonly — identify/read channel and upload inventory.
- https://www.googleapis.com/auth/yt-analytics.readonly — read Analytics reports.
- https://www.googleapis.com/auth/youtube.force-ssl — update existing video privacy and metadata.

The youtube.force-ssl scope is required by videos.update. Existing OAuth tokens do not gain it when refreshed. Run the local authorization script again and replace the old token in local secret storage and GitHub Actions secret storage.

Request only scopes needed by the enabled features. BetterCourtSide does not use Google service-account authentication for a creator channel; use user OAuth.

## One-time setup
1. Create a Google Cloud project.
2. Enable YouTube Data API v3 and YouTube Analytics API.
3. Configure the OAuth consent screen.
4. Create an OAuth Client ID of type Desktop App.
5. Download its JSON as client_secret.json into the repository root (the file is git-ignored).
6. Install dependencies with pip install -e ".[dev]".
7. Run python scripts/authorize_youtube.py.
8. Sign in with the Google identity that owns/manages the intended YouTube channel. Confirm the list includes SprayLore and the expected channel ID.
9. Store the resulting token only in the local .secrets/ directory or a secret manager in production.

## GitHub Actions authentication check
1. In the repository, open Settings → Secrets and variables → Actions.
2. Create or replace the repository secret named YOUTUBE_TOKEN_JSON.
3. Paste the complete contents of the newly generated local .secrets/youtube-token.json file into the secret value. Never paste it into an issue, commit, or chat.
4. In Actions, run YouTube OAuth channel check.
5. The workflow must report the expected channel @SprayLore and channel ID UCYdYDV5pqAkL2-ttgQwMLBQ.

The workflow is a read-only identity check: it does not upload, publish, or change channel settings. Treat this token like a password and rotate/re-authorize it if exposed.

## Approved legacy-upload privacy workflow
Inventory the channel's full uploads playlist (Shorts are included) without making changes:

    python scripts/audit_and_archive_youtube_uploads.py

The default dry run writes .cache/youtube-upload-audit.json with titles, IDs, published dates and visibility. It selects only uploads published before 2026-12-14 00:00 Europe/Rome, which fixes the approval-time boundary for existing SprayLore content.

After reviewing it, apply the approved archival action with:

    python scripts/audit_and_archive_youtube_uploads.py --apply --confirm-channel-handle @SprayLore

The command checks both the exact configured channel handle and channel ID. It changes only non-private uploads published before the cutoff, preserves other writable video status settings, and skips videos without a valid published date. It never deletes videos or playlists. Missing/deleted video IDs are reported but not changed.

## Upload safety
- Publishing is disabled by default.
- Uploads require explicit human approval and the asset-rights gate.
- Upload metadata defaults to private.
- Do not upload if OAuth returns an unexpected or ambiguous channel identity.

## Analytics
The initial analytics adapter requests playback metrics grouped by creatorContentType and extracts the SHORTS row. Use YouTube Studio to compare audience, retention and channel-level outcomes during the dormant-channel relaunch.
