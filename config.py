import os
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent
load_dotenv(ROOT_DIR / ".env")


class Config:
    IS_PRODUCTION = (
        os.getenv("FLASK_ENV", "").lower() == "production"
        or os.getenv("RENDER", "").lower() == "true"
    )
    SECRET_KEY = os.getenv("SECRET_KEY")
    if not SECRET_KEY:
        if IS_PRODUCTION:
            raise RuntimeError("Set SECRET_KEY in the production environment.")
        SECRET_KEY = os.urandom(32)
    DATABASE_URL = os.getenv("DATABASE_URL")
    if IS_PRODUCTION and not DATABASE_URL:
        raise RuntimeError("Set DATABASE_URL to a persistent database before deployment.")
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL", f"sqlite:///{ROOT_DIR / 'instance' / 'agro_ai.db'}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", str(ROOT_DIR / "uploads"))
    WEATHER_API_KEY = os.getenv("WEATHER_API_KEY", "")
    AI_API_KEY = os.getenv("AI_API_KEY", "")
    AI_API_URL = os.getenv("AI_API_URL", "https://api.openai.com/v1/chat/completions")
    AI_MODEL = os.getenv("AI_MODEL", "gpt-4o-mini")
    DISEASE_MODEL_PATH = os.getenv("DISEASE_MODEL_PATH", "")
    DISEASE_LABELS_PATH = os.getenv("DISEASE_LABELS_PATH", "")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv(
        "SESSION_COOKIE_SECURE", "true" if IS_PRODUCTION else "false"
    ).lower() == "true"
