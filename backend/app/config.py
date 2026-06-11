"""Uygulama ayarları — tüm secret/ortam değerleri .env'den okunur (kod içine gömülmez)."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Repo kökü: backend/app/config.py -> backend -> repo kökü
REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    # Hedef REST API
    api_base_url: str = "https://89.252.189.91:8983"
    api_submit_path: str = "/api/v1/submit"
    production_api_key: str = ""
    api_verify_ssl: bool = False
    api_timeout_seconds: float = 15.0
    api_max_retries: int = 2
    api_backoff_base_seconds: float = 2.0
    api_max_body_kb: int = 10

    # Veritabanı
    database_url: str = "sqlite:///./uretim_takip.db"

    # CORS
    frontend_origin: str = "http://localhost:5173"

    # .env hem repo kökünde hem backend/ içinde aranır (kullanıcı nereye koyarsa)
    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def submit_url(self) -> str:
        return f"{self.api_base_url.rstrip('/')}{self.api_submit_path}"


settings = Settings()
