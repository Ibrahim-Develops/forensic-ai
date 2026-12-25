"""Application settings, read from the .env file in the project root.

scripts/setup.py writes a .env with fresh random secrets the first time it runs.
See .env.example for what each value means.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# FR-REP-02: the exact wording required on every exported image and report.
AI_NOTICE = "AI-generated sketch for investigative support only; not proof of identity"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Database. Leave DATABASE_URL empty to use the bundled PostgreSQL server.
    database_url: str = ""
    pg_port: int = 5439
    pg_user: str = "forensic"
    pg_password: str = ""
    pg_database: str = "forensic_ai"

    # Login sessions
    jwt_secret: str = ""
    access_token_minutes: int = 480
    bcrypt_cost: int = 12  # NFR-SEC-01 asks for at least 10

    # First administrator, created when the database is empty
    admin_name: str = "System Administrator"
    admin_email: str = "admin@forensic-ai.local"
    admin_password: str = ""

    # Files. runtime_dir holds the large downloads: the Python environment and the AI models.
    data_dir: Path = PROJECT_ROOT / "data"
    runtime_dir: Path = PROJECT_ROOT / "runtime"
    backup_keep: int = 14

    # Web server
    host: str = "127.0.0.1"
    port: int = 8000
    ssl_certfile: str = ""
    ssl_keyfile: str = ""
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def sqlalchemy_url(self) -> str:
        if self.database_url:
            # Accept the plain postgresql:// form that hosting providers hand out
            return self.database_url.replace("postgresql://", "postgresql+psycopg://", 1)
        return (
            f"postgresql+psycopg://{self.pg_user}:{self.pg_password}"
            f"@127.0.0.1:{self.pg_port}/{self.pg_database}"
        )

    @property
    def uses_bundled_postgres(self) -> bool:
        return not self.database_url

    @property
    def models_dir(self) -> Path:
        return self.runtime_dir / "models"

    @property
    def storage_dir(self) -> Path:
        return self.data_dir / "storage"

    @property
    def backup_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if len(settings.jwt_secret) < 32:
        raise RuntimeError("JWT_SECRET is missing or too short. Run setup.bat to create a .env file.")
    if settings.bcrypt_cost < 10:
        raise RuntimeError("BCRYPT_COST must be at least 10 (NFR-SEC-01).")
    return settings
