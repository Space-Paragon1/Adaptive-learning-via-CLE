from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Repo layout: <root>/backend/app/settings.py -> <root>/ml
_DEFAULT_ML_DIR = Path(__file__).resolve().parents[2] / "ml"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DATABASE_URL: str = "sqlite:///./adaptive_load.db"
    APP_NAME: str = "Adaptive Load Tutor API"
    SECRET_KEY: str = "dev-secret-change-me"
    ALLOWED_ORIGINS: str = "http://localhost:3000"

    # ML pipeline locations. ML_DIR holds train.py; ML_ARTIFACTS_DIR holds the
    # trained model. Both are configurable so Docker can mount artifacts anywhere.
    ML_DIR: Path = _DEFAULT_ML_DIR
    ML_ARTIFACTS_DIR: Path | None = None

    # When true, create tables at startup instead of relying on Alembic.
    # Only meant for quick local experiments; tests build their own schema.
    AUTO_CREATE_TABLES: bool = False

    @property
    def allowed_origins_list(self) -> list[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",")]

    @property
    def ml_artifacts_dir(self) -> Path:
        return self.ML_ARTIFACTS_DIR or (self.ML_DIR / "artifacts")


settings = Settings()
