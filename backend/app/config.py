import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent

load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(BASE_DIR / ".env")


class Settings:
    APP_NAME: str = "CivicResolve AI"
    APP_VERSION: str = "1.0.0"
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL", f"sqlite:///{(BASE_DIR / 'civicresolve.db').as_posix()}"
    )
    JWT_SECRET: str = os.getenv(
        "JWT_SECRET", "dev-only-change-in-production-civicresolve-ai-key"
    )
    JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
    JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", "720"))
    CORS_ORIGINS: list[str] = [
        o.strip()
        for o in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173",
        ).split(",")
        if o.strip()
    ]
    CORS_ORIGIN_REGEX: str = os.getenv(
        "CORS_ORIGIN_REGEX", r"https://.*\.vercel\.app"
    )
    UPLOAD_DIR: Path = Path(os.getenv("UPLOAD_DIR", str(BASE_DIR / "uploads")))
    MAX_UPLOAD_MB: int = int(os.getenv("MAX_UPLOAD_MB", "10"))
    STORAGE_BACKEND: str = os.getenv("STORAGE_BACKEND", "local")
    AI_VISION_PROVIDER: str = os.getenv("AI_VISION_PROVIDER", "auto")
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    AI_VISION_MODEL: str = os.getenv("AI_VISION_MODEL", "gemini-2.5-flash")
    ENABLE_OVERPASS_ENRICHMENT: bool = (
        os.getenv("ENABLE_OVERPASS_ENRICHMENT", "false").lower() == "true"
    )
    OVERPASS_ENDPOINT: str = os.getenv(
        "OVERPASS_ENDPOINT", "https://overpass-api.de/api/interpreter"
    )


settings = Settings()
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
