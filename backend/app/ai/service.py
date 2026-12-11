"""Entry point for one chat message: runs the graph, logs it, shapes the reply."""

import logging
import re
import time
from collections.abc import Callable

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from app.ai.graph import get_graph
from app.ai.language import detect, say
from app.ai.llm import is_configured, llm_calls
from app.ai.state import AgentState, UserInfo
from app.auth.context import Context
from app.db import rows, scalar

log = logging.getLogger(__name__)
OnStage = Callable[[str], None]

# Graph node -> the stage the chat window names while that node runs. Nodes not listed keep the last stage.
STAGES = {
    "classify_intent": "routing",
    "select_tables": "analyzing",
    "match_values": "searching",
    "retrieve_examples": "searching",
    "generate_sql": "writing_query",
    "guard_sql": "querying",
    "execute": "querying",
    "write_answer": "processing",
    "weather_agent": "weather",
    "internet_agent": "web",
    "flight_agent": "flights",
    "help_agent": "preparing",
    "smalltalk": "preparing",
    "clarify": "preparing",
    "combine": "preparing",
}


def user_info(ctx: Context) -> UserInfo:
    with ctx.db_allowed() as conn:
        store_default = {
            r["store_id"]: r["id"] for r in rows(conn, "SELECT store_id, id FROM pricebooks WHERE is_default")
        }
    own_default = {s["id"]: s["default_pricebook_id"] for s in ctx.stores if s["default_pricebook_id"]}
    return UserInfo(
        id=ctx.user_id,
        org_id=ctx.org_id,
        role=ctx.role,
        stores=[{k: s[k] for k in ("id", "name", "store_type", "city")} for s in ctx.stores],
        active_store_ids=list(ctx.active_store_ids),
        default_pricebook_by_store={**store_default, **own_default},
    )


def _past_messages(ctx: Context, thread_id: str, turns: int = 4) -> list[BaseMessage]:
    """The end of a conversation from the log, for a thread the in-memory graph no longer knows."""
    with ctx.db() as conn:
        found = rows(
            conn,
            "SELECT question, answer FROM ai_chat_logs WHERE thread_id = :thread ORDER BY id DESC LIMIT :turns",
            thread=thread_id,
            turns=turns,
        )
    messages: list[BaseMessage] = []
    for turn in reversed(found):
        messages += [HumanMessage(turn["question"]), AIMessage(turn["answer"] or "")]
    return messages


def _last_query(ctx: Context, thread_id: str) -> dict | None:
    """The newest question of the conversation whose query ran, for follow-ups after a restart."""
    with ctx.db() as conn:
        found = rows(
            conn,
            "SELECT question, final_sql, active_store_ids FROM ai_chat_logs WHERE thread_id = :thread "
            "AND final_sql IS NOT NULL AND error IS NULL ORDER BY id DESC LIMIT 1",
            thread=thread_id,
        )
    if not found:
        return None
    last = found[0]
    return {"question": last["question"], "sql": last["final_sql"], "scope_store_ids": list(last["active_store_ids"])}


def run_graph(ctx: Context, message: str, thread_id: str, on_stage: OnStage | None = None) -> AgentState:
    # The user id is part of the key: nobody can continue another user's conversation by guessing its id.
    config = {"configurable": {"thread_id": f"{ctx.user_id}:{thread_id}"}}
    start: dict = {"question": message, "user": user_info(ctx), "results": None, "debug": None, "answer": ""}
    graph = get_graph()
    if not graph.get_state(config).values:  # an older conversation, opened again after a restart
        start["messages"] = _past_messages(ctx, thread_id)
        start["last_query"] = _last_query(ctx, thread_id)
    final: AgentState = {}
    # "tasks" says when a node starts, also inside the database agent's own graph, so the stage shown is real.
    for namespace, mode, data in graph.stream(start, config, stream_mode=["tasks", "values"], subgraphs=True):
        if mode == "tasks" and "result" not in data and on_stage and data["name"] in STAGES:
            on_stage(STAGES[data["name"]])
        elif mode == "values" and not namespace:
            final = data
    return final


def _save_log(ctx: Context, thread_id: str, message: str, state: AgentState, latency_ms: int) -> int:
    debug = state.get("debug") or {}
    with ctx.db() as conn:
        return scalar(
            conn,
            "INSERT INTO ai_chat_logs (org_id, user_id, active_store_ids, thread_id, question, intent, route_score, "
            "tables, generated_sql, final_sql, row_count, answer, latency_ms, error) VALUES (:org, :user, :stores, "
            ":thread, :question, :intent, :score, :tables, :generated, :final, :rows, :answer, :latency, :error) "
            "RETURNING id",
            org=ctx.org_id,
            user=ctx.user_id,
            stores=state.get("scope_store_ids") or list(ctx.active_store_ids),
            thread=thread_id,
            question=message,
            intent=",".join(state.get("intents", [])) or None,
            score=state.get("route_score"),
            tables=debug.get("tables"),
            generated=debug.get("generated_sql"),
            final=debug.get("final_sql"),
            rows=debug.get("row_count"),
            answer=state["answer"],
            latency=latency_ms,
            error=debug.get("error"),
        )


# Whole-message small talk ("hi", "ok", "thanks", "bye"): answered at once, without the graph or any model,
# so the chat shows no waiting message for it. Anything longer goes through the graph as usual.
_W = r"[\s!.,?🙏👍😊]*"
_QUICK = {
    "thanks": r"thanks?( you| a lot| so much)?|thank u|thx|ty|shukriya|dhanyavaa?d|धन्यवाद|शुक्रिया",
    "bye": r"bye|goodbye|good night|see you|alvida|chalo bye|अलविदा",
    "okay": r"ok+|okay|okk+|k|kk|fine|cool|got it|nice|great|hmm+|achh?a|accha|thik hai|theek hai|sahi hai|haan|ha|"
    "ji|ठीक है|अच्छा|हाँ",
    "greeting": r"hi+|hello+|hey+|hii+|namaste|namaskar|good (morning|afternoon|evening)|नमस्ते|हेलो|हाय",
}
_QUICK_RE = {
    key: re.compile(rf"^{_W}(?:{words})(?:{_W}(?:ji|bhai|sir|dost))?{_W}$", re.IGNORECASE)
    for key, words in _QUICK.items()
}


def quick_reply(message: str) -> str | None:
    """The text key of a whole-message greeting, thanks, okay or bye, or None."""
    return next((key for key, pattern in _QUICK_RE.items() if pattern.match(message.strip())), None)


def chat(ctx: Context, message: str, thread_id: str, on_stage: OnStage | None = None) -> dict:
    started = time.perf_counter()
    calls: list[str] = []
    token = llm_calls.set(calls)
    language = detect(message)
    state: AgentState
    try:
        quick = quick_reply(message)
        if quick:
            state = {"answer": say(quick, language), "intents": ["smalltalk"], "route_by": "quick"}
        elif is_configured():
            if on_stage:
                on_stage("understanding")
            state = run_graph(ctx, message, thread_id, on_stage)
        else:
            state = {"answer": say("not_configured", language), "debug": {"error": "no API key"}}
    except Exception as exc:  # provider or network errors must not break the chat window
        log.exception("chat failed")
        busy = type(exc).__name__.endswith("RateLimitError")
        state = {
            "answer": say("busy" if busy else "error", language),
            "debug": {"error": f"{type(exc).__name__}: {exc}"[:500]},
        }
    finally:
        llm_calls.reset(token)
    latency_ms = round((time.perf_counter() - started) * 1000)
    log_id = _save_log(ctx, thread_id, message, state, latency_ms)

    reply = {"answer": state["answer"], "intent": ",".join(state.get("intents", [])), "log_id": log_id}
    if state.get("clarify_options"):
        reply["clarify_options"] = state["clarify_options"]
    if state.get("understood"):
        reply["understood"] = state["understood"]
    if not ctx.is_staff:
        reply["debug"] = {
            "route_score": state.get("route_score"),
            "route_by": state.get("route_by"),
            "latency_ms": latency_ms,
            "llm_calls": calls,
            **(state.get("debug") or {}),
        }
    return reply
