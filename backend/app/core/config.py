
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    APP_NAME: str = "Refer-or-Retain"
    APP_ENV: str = "development"
    DEBUG: bool = True

    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_NAME: str = "refer_or_retain"
    DB_USER: str = "postgres"
    DB_PASSWORD: str

    SECRET_KEY: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # Specialist escalation
    ESCALATION_MINUTES: float = 10
    ESCALATION_MAX_LEVEL: int = 2
    ESCALATION_CHECK_SECONDS: int = 30
    ESCALATION_ENABLED: bool = True
    BROADCAST_SIZE: int = 3
    MAX_TRAVEL_MINUTES: float = 180

    # Safety net for retained patients
    WATCH_INTERVAL_MINUTES: int = 30
    WATCH_GRACE_MINUTES: int = 5
    WATCH_MISSED_BEFORE_COORDINATOR: int = 2

    # Real phone alerts through a Telegram bot (optional)
    TELEGRAM_BOT_TOKEN: str = ""
    APP_PUBLIC_URL: str = "http://localhost:5173"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @property
    def database_url(self) -> URL:
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.DB_USER,
            password=self.DB_PASSWORD,
            host=self.DB_HOST,
            port=self.DB_PORT,
            database=self.DB_NAME,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
