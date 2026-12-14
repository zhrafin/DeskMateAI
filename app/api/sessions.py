from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass, field
from threading import Lock
from time import monotonic
from uuid import uuid4

from app.errors import AppError

SESSION_TTL = 1800
MAX_ACTIVE_SESSIONS = 128


@dataclass
class Conversation:
    id: str = field(default_factory=lambda: uuid4().hex)
    thread: str | None = None
    touched: float = field(default_factory=monotonic)
    busy: bool = False
    requests: deque = field(default_factory=deque)


class Sessions:
    def __init__(self, discard):
        self.discard = discard
        self.users = {}
        self.lock = Lock()
        self.requests = deque()
        self.in_flight = 0

    def expire(self):
        with self.lock:
            self._expire(monotonic())

    def _expire(self, now):
        for identity, session in list(self.users.items()):
            if not session.busy and now - session.touched >= SESSION_TTL:
                self.discard(session.thread)
                del self.users[identity]

    @contextmanager
    def use(self, identity, *, chat=False):
        now = monotonic()
        with self.lock:
            self._expire(now)
            session = self.users.get(identity)
            if session is None:
                if len(self.users) >= MAX_ACTIVE_SESSIONS:
                    raise AppError(503, "sessions_full", "DeskMate is busy. Try again later.")
                session = self.users[identity] = Conversation()
            if session.busy:
                raise AppError(409, "session_busy", "A request is already running in this browser. Try again shortly.")
            if chat:
                for bucket in (session.requests, self.requests):
                    while bucket and bucket[0] <= now - 60:
                        bucket.popleft()
                if len(session.requests) >= 12 or len(self.requests) >= 45 or self.in_flight >= 4:
                    raise AppError(429, "chat_limit", "Chat is busy. Try again shortly.")
                session.requests.append(now)
                self.requests.append(now)
                self.in_flight += 1
            session.busy = True
        try:
            yield session
        finally:
            with self.lock:
                session.touched = monotonic()
                session.busy = False
                if chat:
                    self.in_flight -= 1

    def reset(self, session):
        self.discard(session.thread)
        session.thread = None
        session.id = uuid4().hex
