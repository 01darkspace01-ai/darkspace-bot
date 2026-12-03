from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Telegram
    bot_token: str = ""
    # Comma-separated Telegram IDs that are always main admins (emergency access, optional)
    admin_ids: str = ""
    # Main admin sign-in. The account is created on first start; the password is stored only as a hash
    # and can later be changed in the Mini App settings.
    admin_login: str = ""
    admin_password: str = ""
    # Public HTTPS URL of this service, e.g. https://darkspace.onrender.com
    public_url: str = ""
    # Secret for the Telegram webhook header (any random string)
    webhook_secret: str = "change-me"

    # Database: postgres://... from Render is accepted as is
    database_url: str = "sqlite+aiosqlite:///./darkspace.db"

    # Where receipts and documents are kept: "db" (PostgreSQL, default) or "disk" (UPLOAD_DIR)
    file_storage: str = "db"
    # Private folder for FILE_STORAGE=disk (mount a persistent disk here)
    upload_dir: Path = Path("./data/uploads")
    max_upload_mb: int = 20

    # Built Mini App (frontend/dist); served by FastAPI if present
    static_dir: Path = Path(__file__).resolve().parents[2] / "frontend" / "dist"

    timezone: str = "Asia/Tashkent"
    # Skip Telegram initData signature check (local development only!)
    dev_auth: bool = False
    init_data_max_age: int = 60 * 60 * 24

    @field_validator("database_url")
    @classmethod
    def _normalize_db_url(cls, v: str) -> str:
        if v.startswith("postgres://"):
            v = "postgresql+asyncpg://" + v[len("postgres://"):]
        elif v.startswith("postgresql://"):
            v = "postgresql+asyncpg://" + v[len("postgresql://"):]
        return v

    @property
    def admin_id_set(self) -> set[int]:
        return {int(x) for x in self.admin_ids.replace(" ", "").split(",") if x}

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def webapp_url(self) -> str:
        return self.public_url.rstrip("/") + "/"


@lru_cache
def get_settings() -> Settings:
    return Settings()
