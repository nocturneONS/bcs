from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    app_name: str = "BetterCourtSide"
    database_url: str = "postgresql+asyncpg://user:password@localhost:5432/bettercourtside"
    publishing_enabled: bool = False


settings = Settings()
