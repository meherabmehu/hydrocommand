from functools import lru_cache
from pathlib import Path
import os
from pydantic import BaseModel


BASE_DIR = Path(__file__).resolve().parents[3]  # repo root


class Settings(BaseModel):
    app_name: str = "HydroCommand"
    app_version: str = "1.0.0"
    database_url: str = os.getenv(
        "DATABASE_URL", f"sqlite:///{BASE_DIR / 'backend' / 'hydrocommand.db'}"
    )
    jwt_secret_key: str = os.getenv("JWT_SECRET_KEY", "hydrocommand-dev-session-key-change-in-prod")
    jwt_algorithm: str = os.getenv("JWT_ALGORITHM", "HS256")
    jwt_expire_minutes: int = int(os.getenv("JWT_EXPIRE_MINUTES", "480"))
    official_data_dir: Path = Path(
        os.getenv("OFFICIAL_DATA_DIR", str(BASE_DIR / "data" / "official" / "Data_Pack"))
    )
    artifacts_dir: Path = Path(
        os.getenv("ARTIFACTS_DIR", str(BASE_DIR / "backend" / "artifacts"))
    )
    upload_dir: Path = Path(
        os.getenv("UPLOAD_DIR", str(BASE_DIR / "backend" / "uploads"))
    )
    reports_dir: Path = Path(
        os.getenv("REPORTS_DIR", str(BASE_DIR / "reports"))
    )
    external_data_dir: Path = Path(
        os.getenv("EXTERNAL_DATA_DIR", str(BASE_DIR / "data" / "external"))
    )
    synthetic_data_dir: Path = Path(
        os.getenv("SYNTHETIC_DATA_DIR", str(BASE_DIR / "data" / "synthetic"))
    )
    cors_origins: list[str] = [
        o.strip()
        for o in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:3100,http://127.0.0.1:3100,http://localhost:3000,http://127.0.0.1:3000",
        ).split(",")
        if o.strip()
    ]
    environment: str = os.getenv("ENVIRONMENT", "development")
    enable_demo_accounts: bool = os.getenv("ENABLE_DEMO_ACCOUNTS", "true").lower() == "true"
    default_replay_clock: str = "2025-12-01T18:00:00Z"


@lru_cache()
def get_settings() -> Settings:
    s = Settings()
    s.upload_dir.mkdir(parents=True, exist_ok=True)
    s.artifacts_dir.mkdir(parents=True, exist_ok=True)
    return s
