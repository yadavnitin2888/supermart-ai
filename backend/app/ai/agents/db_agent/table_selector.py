"""Small LLM step: standalone question, tables and the names the user mentioned."""

from functools import lru_cache
from typing import TypedDict

from app.ai.agents.db_agent.catalog import describe_tables, expand_tables
from app.ai.llm import ask_json, load_prompt


class Selection(TypedDict):
    question: str
    tables: list[str]
    entities: list[dict]
    follow_up: bool  # continues the last question: the SQL writer starts from its query


@lru_cache
def _system() -> str:
    return load_prompt("table_selector").replace("{tables}", describe_tables())


def select_tables(question: str, history: str) -> Selection:
    reply = ask_json("small", _system(), f"Conversation so far:\n{history}\n\nQuestion: {question}")
    tables = reply.get("tables")
    chosen = expand_tables([str(t) for t in tables] if isinstance(tables, list) else [])
    standalone = question
    # Without a conversation there is nothing to resolve, so do not let the model reword the question.
    if history != "(none)" and isinstance(reply.get("question"), str) and reply["question"].strip():
        standalone = reply["question"].strip()
    return {
        "question": standalone,
        "tables": chosen or expand_tables(["order_items", "store_stock", "pricebook_items"]),
        "entities": reply.get("entities") or [],
        "follow_up": history != "(none)" and reply.get("follow_up") is True,
    }
