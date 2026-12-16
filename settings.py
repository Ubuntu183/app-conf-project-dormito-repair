from pathlib import Path
from typing import Literal

from psycopg import ProgrammingError
from psycopg.conninfo import conninfo_to_dict
from pydantic import Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_env: Literal["dev", "prod"] = "dev"
    database_url: SecretStr
    db_connect_timeout: int = Field(default=3, ge=1)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    app_log_file: Path | None = None

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: SecretStr) -> SecretStr:
        try:
            if conninfo_to_dict(value.get_secret_value()):
                return value
        except ProgrammingError:
            pass
        raise ValueError("ожидается строка подключения PostgreSQL")


try:
    settings = Settings()
except ValidationError as error:
    problems = error.errors(
        include_input=False, include_context=False, include_url=False
    )
    details = "\n".join(
        f"{str(item['loc'][0]).upper()}: {item['msg']}" for item in problems
    )
    raise SystemExit(f"Ошибка конфигурации DormitoRepair:\n{details}") from None
