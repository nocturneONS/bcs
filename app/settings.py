from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    app_name: str = "BetterCourtSide"
    database_url: str = "postgresql+asyncpg://user:password@localhost:5432/bettercourtside"
    publishing_enabled: bool = False
    instagram_publishing_enabled: bool = False
    youtube_publishing_enabled: bool = False
    youtube_client_secrets_file: str = "client_secret.json"
    youtube_token_path: str = ".secrets/youtube-token.json"
    youtube_token_json: str = ""
    youtube_expected_channel_handle: str = "@SprayLore"
    predyktor_archive_repo: str = "nocturneONS/predyktor"
    predyktor_archive_ref: str = "main"
    predyktor_archive_cache_dir: str = ".cache/predyktor-archives"


settings = Settings()
