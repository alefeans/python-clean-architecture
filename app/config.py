from enum import StrEnum
from functools import lru_cache
from typing import Literal, Self

from pydantic import PostgresDsn, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_JWT_SECRET_KEY = "unsafe-dev-only-secret-change-me-in-prod"


class Env(StrEnum):
    TEST = "test"
    DEV = "dev"
    PROD = "prod"


class Settings(BaseSettings):
    ENV: Env = Env.DEV
    LOG_LEVEL: Literal["CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"] = "INFO"
    DB_URL: PostgresDsn
    APP_DEBUG: bool = True
    APP_DESCRIPTION: str = "Clean Architecture Python Backend Template"
    APP_TITLE: str = "Python Template"
    APP_VERSION: str = "0.0.1"
    JWT_SECRET_KEY: SecretStr = SecretStr(DEFAULT_JWT_SECRET_KEY)
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    OTEL_EXPORTER_OTLP_ENDPOINT: str | None = None
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    @model_validator(mode="after")
    def check_prod_secrets(self) -> Self:
        if (
            self.ENV == Env.PROD
            and self.JWT_SECRET_KEY.get_secret_value() == DEFAULT_JWT_SECRET_KEY
        ):
            raise ValueError("JWT_SECRET_KEY must be set in prod")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
