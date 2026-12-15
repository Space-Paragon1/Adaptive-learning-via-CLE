import re
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Repo layout: <root>/backend/app/settings.py -> <root>/ml
_DEFAULT_ML_DIR = Path(__file__).resolve().parents[2] / "ml"


DEFAULT_SECRET_KEY = "dev-only-secret-change-me-before-deploying"  # noqa: S105 - rejected in production


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # "development", "test" or "production". Production enforces safe settings.
    ENV: str = "development"

    DATABASE_URL: str = "sqlite:///./adaptive_load.db"
    APP_NAME: str = "Adaptive Load Tutor API"
    SECRET_KEY: str = DEFAULT_SECRET_KEY
    ALLOWED_ORIGINS: str = "http://localhost:3000"
    # Also allow origins matching this regex (full match), e.g. per-PR preview deploys:
    # ^https://adaptive-tutor-[a-z0-9-]+-myteam\.vercel\.app$ . Empty: none.
    ALLOWED_ORIGIN_REGEX: str = ""
    # Proxies in front of the API that append to X-Forwarded-For (Vercel's rewrite and
    # Fly's edge: 2). 0 uses the TCP peer. The client IP is the entry this many places
    # from the right; it keys the rate limits.
    TRUSTED_PROXY_HOPS: int = 0

    # Auth cookie. Use COOKIE_SAMESITE=none (with COOKIE_SECURE=true) when the
    # frontend and API live on different sites, e.g. vercel.app + fly.dev.
    AUTH_COOKIE_NAME: str = "alt_token"
    COOKIE_SECURE: bool | None = None  # default: true in production
    COOKIE_SAMESITE: str = "lax"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7
    BCRYPT_ROUNDS: int = 12  # tests lower this for speed

    # ML pipeline locations. ML_DIR holds train.py; ML_ARTIFACTS_DIR holds the
    # trained model. Both are configurable so Docker can mount artifacts anywhere.
    ML_DIR: Path = _DEFAULT_ML_DIR
    ML_ARTIFACTS_DIR: Path | None = None

    # Code execution. "runner" sends code to the sandboxed runner service;
    # "local" runs node inside the API process's container (dev/tests only).
    GRADER_BACKEND: str = "local"
    RUNNER_URL: str = "http://runner:8080"
    RUNNER_TOKEN: str = ""
    ALLOW_LOCAL_GRADER: bool = False  # escape hatch for production; don't
    HARNESS_PATH: Path = _DEFAULT_ML_DIR.parent / "runner" / "harness.js"
    # Python items: the harness and the sandbox prelude (runner/sandbox.py) live next to harness.js.
    PY_HARNESS_PATH: Path | None = None  # default: HARNESS_PATH's folder / harness.py
    SANDBOX_PATH: Path | None = None  # default: HARNESS_PATH's folder / sandbox.py

    # Observability
    # LTI 1.3 (app/lti.py). LTI_TOOL_URL is this API's public base URL, as the LMS reaches
    # it (default: the request's own); LTI_FRONTEND_URL is where learners land after a launch
    # (default: the first ALLOWED_ORIGINS entry). LTI_PRIVATE_KEY_PATH is the tool's RSA key
    # (python -m app.cli lti-keygen), published at /lti/jwks.
    LTI_TOOL_URL: str = ""
    LTI_FRONTEND_URL: str = ""
    LTI_PRIVATE_KEY_PATH: Path | None = None
    LTI_STATE_COOKIE: bool = True  # bind each login to the browser that started it

    # LLM tutor (app/llm_tutor.py). Off unless enabled here AND a variant sets "tutor": "llm".
    # The Anthropic SDK reads ANTHROPIC_API_KEY; LLM_TUTOR_BACKEND=fake is an offline stand-in for tests.
    LLM_TUTOR_ENABLED: bool = False
    LLM_TUTOR_BACKEND: str = "anthropic"  # "anthropic" or "fake"
    LLM_TUTOR_MODEL: str = "claude-opus-5-5"
    LLM_TUTOR_EFFORT: str = "low"  # low | medium | high
    LLM_TUTOR_TIMEOUT_S: float = 30.0
    LLM_TUTOR_MAX_PER_SESSION: int = 40

    LOG_FORMAT: str = "json"  # "json" or "text"
    LOG_LEVEL: str = "INFO"
    METRICS_TOKEN: str = ""  # if set, /metrics requires "Authorization: Bearer <token>"
    SENTRY_DSN: str = ""
    SENTRY_TRACES_SAMPLE_RATE: float = 0.0

    # When true, create tables at startup instead of relying on Alembic.
    # Only meant for quick local experiments; tests build their own schema.
    AUTO_CREATE_TABLES: bool = False

    @field_validator("DATABASE_URL")
    @classmethod
    def _psycopg_driver(cls, v: str) -> str:
        """Hosting platforms hand out postgres:// URLs; this app's driver is psycopg 3."""
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @property
    def is_production(self) -> bool:
        return self.ENV.lower() in ("production", "prod")

    @property
    def cookie_secure(self) -> bool:
        return self.is_production if self.COOKIE_SECURE is None else self.COOKIE_SECURE

    def validate_for_startup(self) -> None:
        """Refuse to run production with unsafe settings."""
        if not self.is_production:
            return
        problems = []
        if self.SECRET_KEY == DEFAULT_SECRET_KEY or len(self.SECRET_KEY) < 32:
            problems.append("SECRET_KEY must be set to a random value of at least 32 characters")
        if self.COOKIE_SAMESITE.lower() == "none" and not self.cookie_secure:
            problems.append("COOKIE_SAMESITE=none requires COOKIE_SECURE=true")
        if self.GRADER_BACKEND.lower() == "local" and not self.ALLOW_LOCAL_GRADER:
            problems.append("GRADER_BACKEND=local runs learner code in the API container; use GRADER_BACKEND=runner")
        if not self.RUNNER_URL.startswith(("http://", "https://")):
            problems.append("RUNNER_URL must be an http(s) URL")
        if self.GRADER_BACKEND.lower() == "runner" and len(self.RUNNER_TOKEN) < 16:
            problems.append("RUNNER_TOKEN must be set (16+ characters) when GRADER_BACKEND=runner")
        if self.ALLOWED_ORIGIN_REGEX and not (
            self.ALLOWED_ORIGIN_REGEX.startswith("^https://") and self.ALLOWED_ORIGIN_REGEX.endswith("$")
        ):
            problems.append("ALLOWED_ORIGIN_REGEX must start with ^https:// and end with $")
        if any(not o.startswith("https://") for o in self.allowed_origins_list):
            problems.append("ALLOWED_ORIGINS must all be https:// origins")
        if self.LLM_TUTOR_BACKEND not in ("anthropic", "fake"):
            problems.append("LLM_TUTOR_BACKEND must be 'anthropic' or 'fake'")
        elif self.LLM_TUTOR_ENABLED and self.LLM_TUTOR_BACKEND == "fake":
            problems.append("LLM_TUTOR_BACKEND=fake is for tests; use 'anthropic' in production")
        if problems:
            raise RuntimeError("Unsafe production configuration: " + "; ".join(problems))

    @property
    def allowed_origins_list(self) -> list[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    def origin_allowed(self, origin: str) -> bool:
        if origin in self.allowed_origins_list:
            return True
        return bool(self.ALLOWED_ORIGIN_REGEX) and re.fullmatch(self.ALLOWED_ORIGIN_REGEX, origin) is not None

    @property
    def ml_artifacts_dir(self) -> Path:
        return self.ML_ARTIFACTS_DIR or (self.ML_DIR / "artifacts")


settings = Settings()
