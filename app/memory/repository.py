from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import Boolean, CheckConstraint, DateTime, String, UniqueConstraint, create_engine, select, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from app.agent.schemas import MEMORY_KEYS, Category
from app.errors import AppError


def utc_now():
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Consent(Base):
    __tablename__ = "memory_settings"
    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)


class Memory(Base):
    __tablename__ = "memories"
    __table_args__ = (
        UniqueConstraint("user_id", "category", "memory_key"),
        CheckConstraint("length(memory_value) BETWEEN 1 AND 180"),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    category: Mapped[str] = mapped_column(String(40))
    memory_key: Mapped[str] = mapped_column(String(40))
    memory_value: Mapped[str] = mapped_column(String(180))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    def public(self):
        def iso(value):
            return value.replace(tzinfo=timezone.utc).isoformat() if value.tzinfo is None else value.isoformat()

        return {
            "id": self.id, "category": self.category, "key": self.memory_key,
            "value": self.memory_value, "created_at": iso(self.created_at),
            "updated_at": iso(self.updated_at),
        }


class MemoryRepository:
    def __init__(self, url):
        self.url = url
        options = (
            {"timeout": 3} if url.get_backend_name() == "sqlite" else
            {"connect_timeout": 5, "options": "-c statement_timeout=3000 -c lock_timeout=2000"}
        )
        self.engine = create_engine(url, connect_args=options, pool_pre_ping=True, pool_timeout=3)

    def initialize(self):
        if self.url.get_backend_name() == "sqlite" and self.url.database:
            Path(self.url.database).parent.mkdir(parents=True, exist_ok=True)
        Base.metadata.create_all(self.engine)

    def ping(self):
        with self.engine.connect() as connection:
            connection.execute(text("SELECT 1"))

    def transaction(self, user_id):
        return UserMemory(self.engine, user_id)


class UserMemory:
    def __init__(self, engine, user_id):
        self.db = Session(engine)
        self.user_id = user_id

    def __enter__(self):
        self.context = self.db.begin()
        self.context.__enter__()
        return self

    def __exit__(self, *exc):
        try:
            return self.context.__exit__(*exc)
        finally:
            self.db.close()

    def enabled(self):
        setting = self.db.get(Consent, self.user_id)
        return bool(setting and setting.enabled)

    def set_enabled(self, enabled):
        if not enabled and not self.enabled():
            return
        self.db.merge(Consent(user_id=self.user_id, enabled=enabled))

    def query(self):
        return select(Memory).where(Memory.user_id == self.user_id)

    def records(self):
        return list(self.db.scalars(self.query().order_by(Memory.updated_at.desc(), Memory.id.desc())))

    def find_category(self, category):
        return self.db.scalar(self.query().where(
            Memory.category == category, Memory.memory_key == MEMORY_KEYS[category],
        ))

    def get(self, memory_id):
        record = self.db.scalar(self.query().where(Memory.id == memory_id))
        if record is None:
            raise AppError(404, "memory_missing", "That saved memory could not be found.")
        return record

    def upsert(self, category: Category, value: str, limit: int):
        record = self.find_category(category)
        if record is None:
            if len(self.records()) >= limit:
                return "limit", None
            record = Memory(user_id=self.user_id, category=category.value,
                            memory_key=MEMORY_KEYS[category], memory_value=value)
            self.db.add(record)
            status = "saved"
        else:
            status = "unchanged" if record.memory_value.casefold() == value.casefold() else "saved"
            if status == "saved":
                record.memory_value = value
        self.db.flush()
        return status, record

    def delete(self, record):
        self.db.delete(record)
