from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]
ENV_FILE_ROOT = ROOT_DIR / ".env"


class Settings(BaseSettings):
    """Configuracion de la aplicacion cargada desde variables de entorno y .env."""

    model_config = SettingsConfigDict(
        env_file=(ENV_FILE_ROOT, ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://leeguia:leeguia_dev@localhost:5433/leeguia"
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = ""
    gemini_model_respaldo: str = ""
    gemini_timeout_s: float = Field(default=30.0, gt=0)
    api_host: str = "0.0.0.0"
    api_port: int = 8001
    upload_dir: str = "uploads"
    umbral_confianza: int = 80


@lru_cache
def get_settings() -> Settings:
    return Settings()
