import os
import secrets
from urllib.parse import urlsplit

from dotenv import load_dotenv
from sqlalchemy.engine import make_url

MODEL = "openai/gpt-oss-20b"


class Settings:
    def __init__(self):
        load_dotenv()
        mode = os.getenv("APP_ENV", "development")
        if mode not in {"development", "production", "test"}:
            raise ValueError("APP_ENV must be development, test or production.")
        self.hosted = mode == "production" or bool(os.getenv("RENDER"))
        secret = os.getenv("SESSION_SECRET")
        if self.hosted and len(secret or "") < 32:
            raise ValueError("Configure a stable SESSION_SECRET for hosting (32+ characters).")
        if secret and len(secret) < 32:
            raise ValueError("SESSION_SECRET must be at least 32 characters.")
        self.secret = secret or secrets.token_urlsafe(32)
        database = os.getenv("DATABASE_URL") or (
            "" if self.hosted else "sqlite:///./data/deskmate.db"
        )
        if database.startswith("postgres://"):
            database = database.replace("postgres://", "postgresql://", 1)
        if database.startswith("postgresql://"):
            database = database.replace("postgresql://", "postgresql+psycopg://", 1)
        try:
            self.database = make_url(database)
        except Exception:
            raise ValueError("Configure a valid DATABASE_URL.") from None
        if self.database.drivername not in {"sqlite", "postgresql+psycopg"}:
            raise ValueError("DATABASE_URL must use SQLite or PostgreSQL with Psycopg.")
        if self.hosted and (
            self.database.get_backend_name() != "postgresql"
            or not all((self.database.host, self.database.database,
                        self.database.username, self.database.password))
        ):
            raise ValueError("Configure PostgreSQL credentials in DATABASE_URL for hosting.")
        self.origin = (os.getenv("APP_ORIGIN") or os.getenv("RENDER_EXTERNAL_URL") or "").rstrip("/")
        if self.hosted:
            url = urlsplit(self.origin)
            if url.scheme != "https" or not url.hostname or url.path or url.query or url.fragment or url.username:
                raise ValueError("Configure the HTTPS APP_ORIGIN for hosting.")
        self.api_key = os.getenv("GROQ_API_KEY", "").strip()
        self.model = os.getenv("GROQ_MODEL", MODEL)
        self.effort = os.getenv("GROQ_REASONING_EFFORT", "low")
        if self.model != MODEL or self.effort != "low":
            raise ValueError("DeskMate requires openai/gpt-oss-20b with low reasoning effort.")
        self.context_turns = int(os.getenv("CONTEXT_TURNS", "6"))
        if not 1 <= self.context_turns <= 12:
            raise ValueError("CONTEXT_TURNS must be between 1 and 12.")
