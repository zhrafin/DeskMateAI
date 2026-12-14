import json
import re
from pathlib import Path
from typing import TypedDict
from uuid import uuid4

from langchain_core.exceptions import OutputParserException
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.agent.schemas import MEMORY_KEYS, ChatReply, ModelReply, Reply
from app.errors import AppError
from app.memory.service import apply_proposals, relevant

SYSTEM = Path(__file__).with_name("prompts").joinpath("system_v0.2.txt").read_text(encoding="utf-8")
MEMORY_CLAIM = re.compile(
    r"\b(?:i|i've|i’ve|we|we've|we’ve) (?:have |just )?(?:saved|deleted|stored|"
    r"forgot|forgotten|updated|remembered)\b|"
    r"\b(?:i will|i'll|i’ll) remember\b|"
    r"মনে রাখলাম|মনে রাখব|সংরক্ষণ করেছি|মুছে দিয়েছি|মুছে দিয়েছি|ভুলে গেছি",
    re.I,
)


class Turn(TypedDict, total=False):
    user_id: str
    message: str
    history: list[list[str]]
    context: dict
    proposal: dict | None
    reply: dict
    forget_context: bool
    skipped: bool


class ConversationGraph:
    def __init__(self, provider, repository, context_turns):
        self.repository = repository
        self.provider = provider
        self.context_turns = context_turns
        self.saver = InMemorySaver()
        graph = StateGraph(Turn)
        graph.add_node("retrieve", self.retrieve)
        graph.add_node("generate", self.generate)
        graph.add_node("commit_turn", self.commit_turn)
        graph.add_edge(START, "retrieve")
        graph.add_edge("retrieve", "generate")
        graph.add_edge("generate", "commit_turn")
        graph.add_edge("commit_turn", END)
        self.graph = graph.compile(checkpointer=self.saver)

    def retrieve(self, state):
        with self.repository.transaction(state["user_id"]) as store:
            enabled = store.enabled()
            memories = relevant(store.records(), state["message"]) if enabled else []
        return {"context": {
            "memory_enabled": enabled, "approved_memory": memories,
            "memory_keys": {category.value: key for category, key in MEMORY_KEYS.items()},
            "current_message": state["message"],
        }}

    def generate(self, state):
        messages = [SystemMessage(content=SYSTEM)]
        for user, assistant in state["history"]:
            messages.extend((HumanMessage(content=user), AIMessage(content=assistant)))
        messages.append(HumanMessage(content=json.dumps(state["context"], ensure_ascii=False)))
        try:
            response = ModelReply.model_validate(self.provider.invoke(messages))
        except (ValidationError, OutputParserException, json.JSONDecodeError):
            return {
                "proposal": None,
                "skipped": True,
                "reply": ChatReply(
                    intent="other", estimated_context="unknown",
                    response_text="DeskMate couldn’t read the AI response. Please try again.",
                    expression="NEUTRAL", expression_duration_ms=0,
                    notice="The turn was skipped.",
                ).model_dump(mode="json"),
            }
        return {"proposal": response.model_dump(mode="json")}

    def commit_turn(self, state):
        if state["proposal"] is None:
            return {}
        model = ModelReply.model_validate(state["proposal"])
        reply = ChatReply(**Reply.model_validate(model.model_dump(exclude={"memory_updates"})).model_dump())
        if model.memory_updates and MEMORY_CLAIM.search(reply.response_text):
            reply.response_text = "I’ve reviewed your request. See the memory status below."
        if model.memory_updates and state["context"]["memory_enabled"]:
            with self.repository.transaction(state["user_id"]) as store:
                reply.memory_results, forget = apply_proposals(store, model.memory_updates, state["message"])
            if any(result.status == "approval_required" for result in reply.memory_results):
                reply.notice = "Open the memory panel to confirm the requested change."
        else:
            forget = False
            if model.memory_updates:
                reply.notice = "Long-term memory is off. You can manage saved facts in the memory panel."
        history = [] if forget else [
            *state["history"], [state["message"], reply.response_text]
        ][-self.context_turns:]
        return {
            "reply": reply.model_dump(mode="json"), "history": history,
            "forget_context": forget, "proposal": None, "context": {},
        }

    def run(self, user_id, message, previous):
        # Rotate the internal checkpoint per turn to bound checkpoint versions.
        # The session owns the logical conversation and its latest checkpoint.
        thread = uuid4().hex
        config = self.config(thread)
        history = self.graph.get_state(self.config(previous)).values.get("history", []) if previous else []
        try:
            with tracing_context(enabled=False):
                state = self.graph.invoke(
                    {"user_id": user_id, "message": message, "history": history}, config,
                )
        except SQLAlchemyError:
            self.discard(thread)
            raise
        except AppError:
            self.discard(thread)
            raise
        except Exception:
            self.discard(thread)
            raise AppError(502, "chat_failed", "DeskMate could not complete this turn.") from None
        reply = ChatReply.model_validate(state["reply"])
        if state.get("forget_context"):
            self.discard(thread)
            self.discard(previous)
            return reply, None, True
        if state.get("skipped"):
            self.discard(thread)
            return reply, previous, False
        self.discard(previous)
        return reply, thread, False

    @staticmethod
    def config(thread):
        return {"configurable": {"thread_id": thread}}

    def discard(self, thread):
        if thread:
            self.saver.delete_thread(thread)
