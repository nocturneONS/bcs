# Direct social platform integrations

BetterCourtSide uses the first-party platform APIs directly. No third-party publishing broker is required.

## Safety defaults

- PUBLISHING_ENABLED is false by default.
- INSTAGRAM_PUBLISHING_ENABLED and YOUTUBE_PUBLISHING_ENABLED are false by default.
- Every publish call requires explicit human approval.
- The rights gate must approve every asset for the destination platform.
- Tokens belong in local secret files or repository/deployment secret storage. Never commit or paste them into issues, logs or chat.
- The YouTube archival command is a separate, deliberate operation. It changes only approved legacy uploads to private; it never deletes videos or playlists.

## YouTube

The YouTube Data API adapter supports channel identity verification, uploads-playlist inventory, privacy audit and changing non-private uploads to private. Shorts are part of the uploads playlist, so they are included in the same inventory.

The video update changes status.privacyStatus to private while explicitly preserving the other writable status fields returned by YouTube (where available). It does not update titles, descriptions, tags, playlists or channel settings. Records with an unknown privacy state are skipped rather than changed.

OAuth scopes:
- youtube.upload for the existing Shorts uploader.
- youtube.readonly for channel and upload inventory.
- yt-analytics.readonly for analytics.
- youtube.force-ssl for updating existing video privacy.

The new scope must be granted by running the local OAuth authorization script again. Existing tokens do not gain additional permissions automatically.

Run an audit first:

    python scripts/audit_and_archive_youtube_uploads.py

The dry run writes .cache/youtube-upload-audit.json with titles, IDs, published dates, visibility states and a count of the eligible legacy uploads. By default, eligibility is limited to videos published before 2026-12-14 00:00 Europe/Rome — the approval-time boundary for the existing SprayLore catalogue. Future BetterCourtSide posts are excluded. Entries without a valid publication date are not changed.

After reviewing it, apply the approved SprayLore archival action with:

    python scripts/audit_and_archive_youtube_uploads.py --apply --confirm-channel-handle @SprayLore

The command checks both the exact configured channel handle and channel ID. It changes only public/unlisted uploads published before the cutoff, confirmed by the explicit apply flag and exact channel-handle confirmation. It never deletes videos or playlists and skips private or unknown-status uploads. Missing/deleted video IDs are reported but not changed. After an apply, the report is refreshed to show final visibility.

A manual GitHub Actions workflow is also available: YouTube legacy upload privacy archive. Its default run is dry-run only and uploads the audit JSON as an artifact. To apply the already-approved archival action, choose Apply and type @SprayLore exactly. The workflow never enables publishing flags. The repository secret named YOUTUBE_TOKEN_JSON must contain a newly authorized token with youtube.force-ssl.

### Playlist visibility audit (read-only)

Playlists are audited separately from uploads because changing video privacy does not change playlist privacy. Run:

    python scripts/audit_youtube_playlists.py

The report .cache/youtube-playlist-audit.json lists every playlist owned by the authenticated channel, including its ID, title, description, publication date, item count and privacy status, with totals by visibility. The command verifies the configured channel identity and paginates through the full `mine=true` playlist inventory. It is read-only: it does not call any playlist update endpoint and does not change playlist visibility, titles, descriptions, order or contents.

The manual GitHub Actions workflow `YouTube playlist visibility audit` runs the same command and stores the JSON report as a 14-day artifact. It is dispatch-only and has no apply option.


### Approved legacy-playlist privacy archive

The owner approved making both legacy playlists from the 2026-12-13 audit private, while preserving their titles, descriptions, videos and order. The workflow is intentionally restricted to these exact IDs, titles and verified 2015 publication dates:

| Playlist | ID | Published | Items |
|---|---|---|---:|
| czilaucik | PLgzDN3yDjQRRUB6Zgc7L4RvsoywCRDxbT | 2015-07-22 | 1 |
| dziwne tenis | PLgzDN3yDjQRTwTcD3-Sf_5Fp1FKxPFHQF | 2015-02-05 | 3 |

Local dry run:

    python scripts/archive_legacy_youtube_playlists.py

The command verifies the exact configured channel ID and handle, both playlist IDs, exact titles and original publication timestamps. It only selects the two hard-coded legacy IDs. New playlists and any other channel objects are not candidates.

To apply locally after reviewing the report:

    python scripts/archive_legacy_youtube_playlists.py \\
      --apply \\
      --confirm-channel-handle @SprayLore \\
      --confirm-playlist-ids PLgzDN3yDjQRRUB6Zgc7L4RvsoywCRDxbT,PLgzDN3yDjQRTwTcD3-Sf_5Fp1FKxPFHQF

The manual workflow is named `YouTube legacy playlist privacy archive`. It defaults to dry-run. Apply requires the boolean Apply input plus exact channel-handle and playlist-ID confirmations. Each playlist update changes only `status.privacyStatus` to `private`; it does not edit playlist metadata or playlist items. The workflow refreshes inventory and fails if either approved playlist is not confirmed private. All publishing flags remain false.

## Instagram Reels

The adapter uses Instagram Login (Instagram-only API) and graph.instagram.com. A Facebook Page is not required for this login model, but the Instagram account must be a professional Business or Creator account.

Create a Meta developer app and add the Instagram product/login configuration for Instagram Login. Request:
- instagram_business_basic
- instagram_business_content_publish

Generate an access token for the Instagram professional account and obtain its Instagram user ID using the same token. Configure these values as secrets:

    INSTAGRAM_ACCESS_TOKEN=...
    INSTAGRAM_USER_ID=...

The Graph API version defaults to v27.0 and can be overridden with INSTAGRAM_GRAPH_API_VERSION. Keep it aligned with the version enabled for the Meta app. The account connection can be checked without posting:

    python scripts/verify_instagram_auth.py

This read-only check prints the Instagram username and user ID after confirming the ID matches INSTAGRAM_USER_ID. Instagram Login supports professional accounts (Business and Creator), so the connection flow is configured for those account types.

Instagram's publishing sequence creates a Reel container, polls until processing finishes, and then calls media_publish. The client checks that the token resolves to the configured user ID and rejects an unexpected account.

Instagram requires a publicly reachable HTTPS video URL that Meta can fetch. Localhost, private-network IPs, local file paths and credential-bearing URLs are rejected. Configure durable, public media hosting before attempting a production Reel.

Publishing is blocked unless both PUBLISHING_ENABLED and INSTAGRAM_PUBLISHING_ENABLED are true, human_approved=True is passed, and the media rights record permits instagram_reels. The Graph API adapter is implemented, but publishing remains disabled until the account, app permissions, token, hosting and end-to-end test are completed.

## Remaining connection checklist

- [ ] Create/configure the Meta app and grant Instagram Login permissions.
- [ ] Add Instagram user ID and long-lived access token to secret storage.
- [x] Re-authorize YouTube with the additional youtube.force-ssl scope.
- [x] Run the YouTube upload inventory and review the dry-run report.
- [x] Run the approved private-visibility archival command; final API inventory reports zero eligible non-private uploads.
- [x] Run the separate read-only YouTube playlist visibility audit; it identified two public 2015 playlists.
- [ ] Run the approved legacy-playlist privacy workflow and verify both targets are private.
- [ ] Run one Instagram account verification; publish only after separate approval of an actual post.
- [ ] Complete platform metrics ingestion and dashboard.
