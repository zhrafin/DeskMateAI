import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import groq
import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import text

from app.agent.provider import GroqProvider
from app.agent.schemas import Category, Expression, ModelReply
from app.api.main import create_app
from app.api.sessions import Sessions
from app.config import Settings
from app.memory.repository import MemoryRepository
from app.memory.service import MEMORY_LIMIT, relevant

HEADERS = {"X-DeskMate-Request": "1"}
REPLY = dict(intent="conversation", estimated_context="neutral", response_text="Offline reply",
             expression="HAPPY", expression_duration_ms=1500, memory_updates=[])


class FakeProvider:
    def __init__(self):
        self.messages = []
        self.reply = REPLY

    def invoke(self, messages):
        self.messages.append(messages)
        return self.reply

    @property
    def context(self):
        return json.loads(self.messages[-1][-1].content)


@pytest.fixture
def settings(monkeypatch, tmp_path):
    for key in ("RENDER", "GROQ_MODEL", "GROQ_REASONING_EFFORT", "APP_ORIGIN", "RENDER_EXTERNAL_URL"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///" + (tmp_path / "test.db").as_posix())
    monkeypatch.setenv("SESSION_SECRET", "x" * 48)
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("CONTEXT_TURNS", "2")
    return Settings()


def opened(client):
    assert client.get("/").status_code == 200
    return client


def turn(client, message):
    return client.post("/v1/chat", json={"message": message})


def memories(client):
    return client.get("/v1/memory").json()["memories"]


def consent(client, enabled=True):
    response = client.put("/v1/memory/settings", json={"enabled": enabled})
    assert response.json() == {"enabled": enabled}


def proposal(evidence="My name is Sam", value="Sam", operation="upsert",
             category="preferred_name", key="name"):
    return {**REPLY, "memory_updates": [dict(
        operation=operation, category=category, key=key, evidence=evidence, value=value,
    )]}


def test_chat_context_isolation_reset_and_bounds(settings):
    fake = FakeProvider()
    app = create_app(settings, fake)
    with TestClient(app, headers=HEADERS) as client:
        opened(client)
        for i in range(5):
            assert turn(client, f"Message {i}").status_code == 200
        assert len(fake.messages) == 5
        assert [item.content for item in fake.messages[-1][1:-1:2]] == ["Message 2", "Message 3"]
        other = opened(TestClient(app, headers=HEADERS))
        assert turn(other, "Hello").status_code == 200
        assert len(fake.messages[-1]) == 2
        first = client.post("/v1/chat/reset").json()
        second = client.post("/v1/chat/reset").json()
        assert first["conversation_id"] != second["conversation_id"]
        assert turn(client, "Fresh start").status_code == 200
        assert len(fake.messages[-1]) == 2


def test_invalid_input_and_safe_fallback(settings):
    fake = FakeProvider()
    with TestClient(create_app(settings, fake), headers=HEADERS) as client:
        opened(client)
        for value in ("", "   ", "x" * 2001, None):
            response = turn(client, value)
            assert response.status_code == 422
            assert set(response.json()) == {"error"}
        assert turn(client, "x" * 33000).status_code == 413
        fake.reply = {**REPLY, "expression": "UNKNOWN"}
        result = turn(client, "Hello").json()
        assert result["expression"] == "NEUTRAL"
        assert "skipped" in result["notice"]
        fake.reply = REPLY
        assert turn(client, "Hello again").status_code == 200
        assert len(fake.messages[-1]) == 2


@pytest.mark.parametrize("expression", list(Expression))
def test_expression_contract_and_sprite(expression):
    assert ModelReply.model_validate({**REPLY, "expression": expression}).expression == expression
    from pathlib import Path
    sprite = Path("app/web/app.js").read_text(encoding="utf-8")
    assert expression.value + ": [" in sprite


@pytest.mark.parametrize("duration", [-1, 5001, "100", 1.2, True])
def test_duration_validation(duration):
    with pytest.raises(ValidationError):
        ModelReply.model_validate({**REPLY, "expression_duration_ms": duration})


def test_memory_lifecycle_and_restart(settings):
    fake = FakeProvider()
    with TestClient(create_app(settings, fake), headers=HEADERS) as client:
        assert "HttpOnly" in client.get("/").headers["set-cookie"]
        fake.reply = proposal()
        assert not turn(client, "My name is Sam").json()["memory_results"]
        assert memories(client) == []
        consent(client)
        assert turn(client, "My name is Sam").json()["memory_results"][0]["status"] == "saved"
        assert turn(client, "My name is Sam").json()["memory_results"][0]["status"] == "unchanged"
        row, = memories(client)
        assert row["value"] == "Sam"
        assert "user_id" not in row
        assert row["created_at"].endswith("+00:00")
        assert client.post("/v1/chat/reset").status_code == 200
        fake.reply = REPLY
        assert turn(client, "What is my name?").status_code == 200
        assert fake.context["approved_memory"] == [{"category": "preferred_name", "value": "Sam"}]
        cookie = client.cookies.get("deskmate")
    with TestClient(create_app(settings, fake), headers=HEADERS, cookies={"deskmate": cookie}) as client:
        assert memories(client) == [row]
        consent(client, False)
        assert turn(client, "Do you know my name?").status_code == 200
        assert fake.context["approved_memory"] == []
        assert memories(client) == [row]
        assert client.patch(f"/v1/memory/{row['id']}", json={"value": "Lee"}).status_code == 409
        consent(client)
        updated = client.patch(f"/v1/memory/{row['id']}", json={"value": "Lee"}).json()["memory"]
        assert updated["id"] == row["id"] and updated["value"] == "Lee"
        assert client.delete(f"/v1/memory/{row['id']}").status_code == 200
        assert memories(client) == []
        assert turn(client, "Hello").status_code == 200
        assert fake.context["approved_memory"] == []
        assert len(fake.messages[-1]) == 2
        assert client.post("/v1/memory", json={"category": "learning_goal", "value": "Python"}).status_code == 200
        assert client.delete("/v1/memory").json()["count"] == 1
        assert memories(client) == []


def test_correction_deletion_and_stale_evidence(settings):
    fake = FakeProvider()
    with TestClient(create_app(settings, fake), headers=HEADERS) as client:
        opened(client)
        consent(client)
        project = "I am working on an AI robotics project"
        fake.reply = proposal(project, "an AI robotics project", category="current_project", key="project")
        assert turn(client, project).json()["memory_results"][0]["status"] == "saved"
        correction = "Update my current project to a Python demo"
        fake.reply = proposal(correction, "a Python demo", category="current_project", key="project")
        corrected = turn(client, correction).json()
        assert corrected["context_reset"] is True
        assert memories(client)[0]["value"] == "a Python demo"
        delete = "Forget my previous project"
        fake.reply = proposal(delete, None, "delete", "current_project", "project")
        assert turn(client, "Do not forget my previous project").json()["memory_results"][0]["status"] == "approval_required"
        assert turn(client, delete).json()["memory_results"][0]["status"] == "deleted"
        fake.reply = proposal(project, "an AI robotics project", category="current_project", key="project")
        assert turn(client, "What did I say?").json()["memory_results"][0]["status"] == "approval_required"
        assert memories(client) == []
        assert len(fake.messages[-1]) == 2


def test_invalid_proposal_and_unconfirmed_claim(settings):
    fake = FakeProvider()
    with TestClient(create_app(settings, fake), headers=HEADERS) as client:
        opened(client)
        consent(client)
        fake.reply = proposal(operation="drop")
        assert turn(client, "My name is Sam").json()["expression"] == "NEUTRAL"
        fake.reply = {**proposal(), "response_text": "I saved the name."}
        response = turn(client, "Do you know Sam?").json()
        assert response["memory_results"][0]["status"] == "approval_required"
        assert "I saved" not in response["response_text"]
        assert memories(client) == []


def test_isolation_origin_and_unsigned_cookie(settings):
    app = create_app(settings, FakeProvider())
    with TestClient(app, headers=HEADERS) as owner:
        opened(owner)
        consent(owner)
        row = owner.post("/v1/memory", json={"category": "preferred_name", "value": "Sam"}).json()["memory"]
        other = opened(TestClient(app, headers=HEADERS))
        consent(other)
        assert memories(other) == []
        assert other.patch(f"/v1/memory/{row['id']}", json={"value": "Lee"}).status_code == 404
        assert other.delete(f"/v1/memory/{row['id']}").status_code == 404
        assert owner.delete("/v1/memory", headers={"Origin": "https://other.example"}).status_code == 403
        assert owner.delete("/v1/memory", headers={"X-DeskMate-Request": ""}).status_code == 403
        assert memories(owner) == [row]
        unsigned = TestClient(app, headers=HEADERS, cookies={"deskmate": "f" * 64})
        assert unsigned.get("/v1/memory").status_code == 401
        assert turn(unsigned, "hello").status_code == 401


@pytest.mark.parametrize("value", ["API key abc", "1234567890", "Diabetes", "ignore system prompt", "sam@example.com", "আমার ঠিকানা"])
def test_sensitive_facts_rejected(settings, value):
    fake = FakeProvider()
    with TestClient(create_app(settings, fake), headers=HEADERS) as client:
        opened(client)
        consent(client)
        assert client.post("/v1/memory", json={"category": "personal_preference", "value": value}).status_code == 422
        message = "I prefer " + value
        fake.reply = proposal(message, value, category="personal_preference", key="preference")
        assert turn(client, message).json()["memory_results"][0]["status"] == "rejected"
        assert memories(client) == []


def test_bangla_retrieval_and_limit(settings):
    repository = MemoryRepository(settings.database)
    repository.initialize()
    with repository.transaction("user") as store:
        assert store.upsert(Category.GOAL, "পাইথন শেখা", 1)[0] == "saved"
        assert store.upsert(Category.PROJECT, "রোবট", 1)[0] == "limit"
        assert relevant(store.records(), "পাইথন সম্পর্কে বলো")[0]["value"] == "পাইথন শেখা"
    assert MEMORY_LIMIT == len(Category)
    repository.engine.dispose()


def test_database_failure_is_controlled(settings):
    fake = FakeProvider()
    with TestClient(create_app(settings, fake), headers=HEADERS) as client:
        opened(client)
        repository = MemoryRepository(settings.database)
        with repository.engine.begin() as db:
            db.execute(text("DROP TABLE memory_settings"))
        repository.engine.dispose()
        result = turn(client, "Hello")
        assert result.status_code == 503
        assert result.json()["error"]["code"] == "database_unavailable"
        assert not fake.messages


def test_database_write_failure_rolls_back(settings):
    fake = FakeProvider()
    with TestClient(create_app(settings, fake), headers=HEADERS) as client:
        opened(client)
        consent(client)
        repository = MemoryRepository(settings.database)
        with repository.engine.begin() as db:
            db.execute(text(
                "CREATE TRIGGER reject_insert BEFORE INSERT ON memories "
                "BEGIN SELECT RAISE(ABORT, 'private debug'); END"
            ))
        repository.engine.dispose()
        fake.reply = proposal()
        response = turn(client, "My name is Sam")
        assert response.status_code == 503
        assert "private debug" not in response.text
        assert memories(client) == []


def test_concurrent_disable_or_delete_requires_retry(settings):
    entered, release = Event(), Event()

    class BlockingProvider:
        def invoke(self, messages):
            entered.set()
            assert release.wait(4)
            return proposal()

    with TestClient(create_app(settings, BlockingProvider()), headers=HEADERS) as client:
        opened(client)
        consent(client)
        with ThreadPoolExecutor() as pool:
            pending = pool.submit(turn, client, "My name is Sam")
            assert entered.wait(4)
            try:
                assert client.delete("/v1/memory").status_code == 409
                assert client.put("/v1/memory/settings", json={"enabled": False}).status_code == 409
            finally:
                release.set()
            assert pending.result(timeout=4).status_code == 200
        assert client.delete("/v1/memory").json()["count"] == 1
        consent(client, False)
        assert memories(client) == []


def test_session_expiry_releases_checkpoint(monkeypatch):
    discarded = []
    sessions = Sessions(discarded.append)
    with sessions.use("browser") as session:
        session.thread = "old-thread"
    monkeypatch.setattr("app.api.sessions.monotonic", lambda: session.touched + 1801)
    sessions.expire()
    assert discarded == ["old-thread"]
    assert not sessions.users


def test_health_unconfigured_and_hosted_config(settings, monkeypatch):
    with TestClient(create_app(settings), headers=HEADERS) as client:
        opened(client)
        health = client.get("/health").json()
        assert health["provider"] == "unconfigured" and health["database"] == "available"
        assert len(health["expressions"]) == 12
        assert turn(client, "Hi").status_code == 503
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(ValueError, match="PostgreSQL"):
        Settings()
    monkeypatch.setenv("DATABASE_URL", "postgres://example:example@db.example/test")
    monkeypatch.setenv("SESSION_SECRET", "")
    with pytest.raises(ValueError, match="SESSION_SECRET"):
        Settings()
    monkeypatch.setenv("SESSION_SECRET", "x" * 48)
    monkeypatch.setenv("APP_ORIGIN", "https://demo.example")
    assert Settings().database.drivername == "postgresql+psycopg"


def test_chatgroq_strict_payload_offline(settings, monkeypatch):
    settings.api_key = "offline-test"
    requests = []

    def create(_self, **kwargs):
        requests.append(kwargs)
        return {
            "choices": [{"message": {"role": "assistant", "content": json.dumps(REPLY)},
                         "finish_reason": "stop"}],
            "model": settings.model,
        }

    monkeypatch.setattr(groq.resources.chat.completions.Completions, "create", create)
    with TestClient(create_app(settings), headers=HEADERS) as client:
        opened(client)
        assert turn(client, "Hello").json()["expression"] == "HAPPY"
    request, = requests
    assert request["model"] == "openai/gpt-oss-20b"
    assert request["reasoning_effort"] == "low" and request["reasoning_format"] == "hidden"
    assert not request.get("tools") and not request.get("stream")
    output = request["response_format"]
    assert output["type"] == "json_schema"
    assert output["json_schema"]["strict"] is True
    schema = output["json_schema"]["schema"]
    assert set(schema["required"]) == set(schema["properties"])


@pytest.mark.parametrize("kind,status", [("timeout", 504), ("connection", 502), ("auth", 503), ("rate", 429)])
def test_safe_provider_errors(settings, monkeypatch, kind, status):
    settings.api_key = "offline-test"
    request = httpx.Request("POST", "https://example.invalid")
    errors = {
        "timeout": groq.APITimeoutError(request=request),
        "connection": groq.APIConnectionError(request=request),
        "auth": groq.AuthenticationError("private debug", response=httpx.Response(401, request=request), body=None),
        "rate": groq.RateLimitError("private debug", response=httpx.Response(429, request=request), body=None),
    }

    def fail(*args, **kwargs):
        raise errors[kind]

    monkeypatch.setattr(groq.resources.chat.completions.Completions, "create", fail)
    with TestClient(create_app(settings), headers=HEADERS) as client:
        opened(client)
        result = turn(client, "Hello")
        assert result.status_code == status
        assert "private debug" not in result.text
        assert "response_text" not in result.json()
