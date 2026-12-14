import groq
from langchain_groq import ChatGroq

from app.agent.schemas import ModelReply
from app.errors import AppError


def provider_schema():
    # Keep the provider schema to types and enums. Pydantic applies bounds locally.
    allowed = {"type", "properties", "required", "additionalProperties", "$defs",
               "$ref", "items", "anyOf", "enum"}

    def clean(schema):
        result = {key: value for key, value in schema.items() if key in allowed}
        for key in ("properties", "$defs"):
            if key in result:
                result[key] = {name: clean(child) for name, child in result[key].items()}
        if "items" in result:
            result["items"] = clean(result["items"])
        if "anyOf" in result:
            result["anyOf"] = [clean(child) for child in result["anyOf"]]
        return result

    return {
        **clean(ModelReply.model_json_schema()),
        "title": "deskmate_reply",
        "description": "DeskMate conversation reply and optional memory proposals",
    }


class GroqProvider:
    def __init__(self, settings):
        self.model = None
        if settings.api_key:
            chat = ChatGroq(
                model=settings.model, api_key=settings.api_key,
                reasoning_effort=settings.effort, reasoning_format="hidden",
                max_tokens=1800, timeout=12, max_retries=0, temperature=0.4,
            )
            self.model = chat.with_structured_output(
                provider_schema(), method="json_schema", strict=True,
            )

    def invoke(self, messages):
        if self.model is None:
            raise AppError(503, "provider_unconfigured", "Chat needs a Groq API key on the server.")
        try:
            return self.model.invoke(messages)
        except groq.AuthenticationError:
            raise AppError(503, "provider_auth", "Groq rejected the server API key.") from None
        except groq.RateLimitError:
            raise AppError(429, "provider_limit", "Groq is rate limited. Try again shortly.") from None
        except groq.APITimeoutError:
            raise AppError(504, "provider_timeout", "Groq took too long to respond. Try again.") from None
        except groq.APIError:
            raise AppError(502, "provider_unavailable", "DeskMate could not reach the chat service.") from None
