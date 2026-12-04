from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "GETMAN V1"
    app_env: str = "development"
    database_url: str | None = None

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )

    external_auth_credential_file: str | None = None
    external_auth_enabled: bool = False
    jwt_private_key_file: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
