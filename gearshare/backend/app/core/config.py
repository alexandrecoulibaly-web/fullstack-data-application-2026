# app/core/config.py
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    jwt_secret: str                 # séance 5
    jwt_expire_minutes: int = 60
    sql_echo: bool = False

    @field_validator("jwt_secret")
    @classmethod
    def validate_jwt_secret(cls, value: str) -> str:
        if value == "replace-with-a-random-secret-at-least-32-bytes-long":
            raise ValueError("JWT_SECRET doit être remplacé par un secret aléatoire")
        if len(value.encode("utf-8")) < 32:
            raise ValueError("JWT_SECRET doit contenir au moins 32 octets")
        return value


settings = Settings()