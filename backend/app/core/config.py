"""Настройки приложения (переменные окружения)."""
import os


def _int(name, default):
    return int(os.environ.get(name, default))


class Settings:
    DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./synver.db")
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-me")
    TOKEN_TTL_MIN = _int("TOKEN_TTL_MIN", 60 * 12)
    MAX_STATES = _int("MAX_STATES", 1_000_000)
    TASK_TIMEOUT_S = _int("TASK_TIMEOUT_S", 60)
    TASK_MEMORY_MB = _int("TASK_MEMORY_MB", 512)
    WORKERS = _int("WORKERS", os.cpu_count() or 2)
    CORS_ORIGINS = [o for o in os.environ.get("CORS_ORIGINS", "http://localhost:8080,http://localhost:5173").split(",") if o]
    MAX_SOURCE_BYTES = 64 * 1024


settings = Settings()
