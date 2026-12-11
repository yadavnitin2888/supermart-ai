from typing import Annotated, TypedDict

from langgraph.graph.message import add_messages

from app.db import Scope


def merge_results(old: dict | None, new: dict | None) -> dict:
    """Agents run in parallel and each adds its answer. None starts a new question."""
    return {} if new is None else {**(old or {}), **new}


class UserInfo(TypedDict):
    """Verified facts about the user, from the JWT and the database. Never from the model."""

    id: int
    org_id: int
    role: str
    stores: list[dict]  # allowed stores: id, name, store_type, city
    active_store_ids: list[int]
    default_pricebook_by_store: dict[int, int]


class Pending(TypedDict):
    """An unanswered question back to the user. The next message may complete it."""

    intent: str
    question: str
    text: str  # the words in the question that need replacing; "" when something was missing
    options: list[str]


class AgentState(TypedDict, total=False):
    messages: Annotated[list, add_messages]
    question: str
    user: UserInfo
    scope_store_ids: list[int]
    intents: list[str]
    route_score: float
    route_by: str  # "embedding" | "llm" | "pending"
    results: Annotated[dict, merge_results]
    pending: Pending | None
    clarify: str | None
    clarify_options: list[str]
    debug: Annotated[dict, merge_results]
    answer: str
    understood: str  # what the database rows show, said back to the user above the answer
    # The last database question that had an answer: a follow-up ("kon kon se?") starts from its SQL.
    last_query: dict | None  # {"question", "sql", "scope_store_ids"}


def scope_of(user: UserInfo, store_ids: list[int]) -> Scope:
    """Database scope for some stores. Stores that are not allowed are dropped, whatever the caller asks."""
    allowed = {s["id"] for s in user["stores"]}
    return Scope(user["org_id"], user["id"], user["role"], tuple(s for s in store_ids if s in allowed))


def history(state: AgentState, turns: int = 2) -> str:
    """The last questions and answers, shortened, for prompts that resolve follow-ups."""
    lines = []
    for message in state.get("messages", [])[-2 * turns :]:
        who = "User" if message.type == "human" else "Assistant"
        lines.append(f"{who}: {str(message.content)[:300]}")
    return "\n".join(lines) or "(none)"
