import re
from enum import StrEnum
from functools import lru_cache
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, HttpUrl, PostgresDsn, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_JWT_SECRET_KEY = "unsafe-dev-only-secret-change-me-in-prod"


DNS_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"


def validate_origin(value: str) -> str:
    host = rf"(?:\*\.)?{DNS_LABEL}(?:\.{DNS_LABEL})*|\[[a-f0-9:.-]+\]"
    if not re.fullmatch(rf"https?://(?:{host})(?::[0-9]+)?", value.lower()):
        raise ValueError("Expected an HTTP(S) origin with an optional leading *. subdomain")
    # Validate IP addresses and ports, and normalize default ports like a browser.
    return str(HttpUrl(value)).removesuffix("/")


class Env(StrEnum):
    TEST = "test"
    DEV = "dev"
    PROD = "prod"


class Settings(BaseSettings):
    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9092"
    KAFKA_USER_TOPIC: str = "user-events"
    KAFKA_GROUP_ID: str = "welcome-notifier"
    REDIS_URL: str = "redis://localhost:6379/0"
    CORS_ALLOW_ORIGINS: list[Annotated[str, AfterValidator(validate_origin)]] = []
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
    LOGIN_MAX_FAILURES: int = 5
    LOGIN_FAILURE_WINDOW_MINUTES: int = 15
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
