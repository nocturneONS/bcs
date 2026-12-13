from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    app_name: str = "BetterCourtSide"
    database_url: str = "postgresql+asyncpg://user:password@localhost:5432/bettercourtside"
    editorial_api_base_url: str = "http://127.0.0.1:8000"
    publishing_enabled: bool = False
    instagram_publishing_enabled: bool = False
    youtube_publishing_enabled: bool = False
    instagram_access_token: str = ""
    instagram_user_id: str = ""
    instagram_graph_api_version: str = "v27.0"
    instagram_request_timeout_seconds: float = 30.0
    instagram_processing_timeout_seconds: int = 300
    instagram_poll_interval_seconds: float = 2.0
    youtube_client_secrets_file: str = "client_secret.json"
    youtube_token_path: str = ".secrets/youtube-token.json"
    youtube_token_json: str = ""
    youtube_expected_channel_handle: str = "@SprayLore"
    youtube_expected_channel_id: str = "UCYdYDV5pqAkL2-ttgQwMLBQ"
    predyktor_archive_repo: str = "nocturneONS/predyktor"
    predyktor_archive_ref: str = "main"
    predyktor_archive_cache_dir: str = ".cache/predyktor-archives"

    # AI is opt-in. The provider accepts only free-tier Gemini Flash model IDs.
    ai_enabled: bool = False
    gemini_api_key: str = ""
    ai_research_admin_token: str = ""
    gemini_model: str = "gemini-3.8-flash"
    gemini_request_timeout_seconds: float = 45.0


settings = Settings()
