"""Read-only verification of the configured Instagram professional account."""

from platforms.instagram.graph_api import InstagramGraphClient


def main() -> None:
    with InstagramGraphClient() as instagram:
        account = instagram.verify_account()
    print(
        "Verified Instagram account: "
        f"@{account['username']} | {account['account_type']} | {account['user_id']}"
    )
    print("Read-only verification complete. No media container was created or published.")


if __name__ == "__main__":
    main()
