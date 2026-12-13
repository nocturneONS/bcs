#!/usr/bin/env python3
"""One-time local OAuth authorization for the BetterCourtSide YouTube channel."""

import argparse
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from platforms.youtube.oauth import YOUTUBE_SCOPES


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--client-secrets",
        default="client_secret.json",
        help="OAuth Desktop App JSON downloaded from Google Cloud Console.",
    )
    parser.add_argument(
        "--token-output",
        default=".secrets/youtube-token.json",
        help="Local token path; this file is git-ignored.",
    )
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    client_secrets = Path(args.client_secrets)
    if not client_secrets.is_file():
        raise SystemExit(
            f"Missing {client_secrets}. Create an OAuth Desktop client in Google Cloud "
            "and download its JSON first."
        )

    flow = InstalledAppFlow.from_client_secrets_file(
        str(client_secrets),
        scopes=YOUTUBE_SCOPES,
    )
    credentials = flow.run_local_server(
        host="127.0.0.1",
        port=args.port,
        access_type="offline",
        prompt="consent",
    )

    token_path = Path(args.token_output)
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(credentials.to_json(), encoding="utf-8")
    token_path.chmod(0o600)

    youtube = build("youtube", "v3", credentials=credentials, cache_discovery=False)
    response = youtube.channels().list(
        part="id,snippet,statistics",
        mine=True,
        maxResults=50,
    ).execute()

    channels = response.get("items", [])
    print("\nChannels visible to this OAuth identity:")
    for channel in channels:
        snippet = channel.get("snippet", {})
        statistics = channel.get("statistics", {})
        print(
            f"- {snippet.get('title')} | {snippet.get('customUrl', '')} | "
            f"{channel.get('id')} | subscribers={statistics.get('subscriberCount', 'hidden')}"
        )

    if not channels:
        print("WARNING: Google returned no channels. Do not enable publishing.")
    elif len(channels) > 1:
        print(
            "WARNING: Multiple channels were returned. Confirm the Brand Account/channel "
            "identity before enabling uploads."
        )

    print(f"\nToken saved locally to {token_path}. Do not share or commit this file.")


if __name__ == "__main__":
    main()
