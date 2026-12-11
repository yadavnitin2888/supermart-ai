"""The database agent, from question to answer. docs/ARCHITECTURE.md has the diagram."""

import logging
import re
from typing import TypedDict

import sqlglot
from langgraph.graph import END, START, StateGraph
from sqlglot import exp

from app.ai.agents.db_agent.answerer import write_answer
from app.ai.agents.db_agent.catalog import expand_tables
from app.ai.agents.db_agent.executor import QueryError, execute
from app.ai.agents.db_agent.sql_generator import generate_sql, retrieve_examples, split_summary
from app.ai.agents.db_agent.sql_guard import GuardError, guard_sql
from app.ai.agents.db_agent.table_selector import select_tables
from app.ai.agents.db_agent.value_matcher import Match, match_values, stock_elsewhere
from app.ai.language import Language, detect, say
from app.ai.state import UserInfo

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 2

# Obvious cases are refused before any model is asked.
_WRITE = re.compile(
    r"^\s*(?:please\s+)?(?:delete|remove|drop|truncate|update|insert|change|edit|erase)\b"
    r"|\b(?:delete|remove|drop|update|change)\s+(?:kar|kr)\b"
    r"|\b(?:hata|mita|badal|uda)\s+(?:do|de|dena|dijiye)\b|(?:हटा|मिटा|बदल)\s*(?:दो|दें|दीजिए)",
    re.IGNORECASE,
)
_MONEY = re.compile(
    r"\b(?:revenue|turnover|income|kamaa?i|profit|munafa|margin|balance|cost\s*price|lagat)\b"
    r"|\bkhareed(?:i)?\s*(?:ka\s+)?(?:price|rate|bhav|daam)\b"
    r"|\b(?:kiska|kitna|kitne|total)\b.*\budhaa?r\b|\budhaa?r\b.*\b(?:kitna|kitne|baa?ki)\b"
    r"|कमाई|मुनाफ|राजस्व|उधार\s*(?:कितना|बाकी)",
    re.IGNORECASE,
)

_UNSUPPORTED = re.compile(r"REFUSE\s+unsupported", re.IGNORECASE)
_CLARIFY = re.compile(r"CLARIFY\s+([^|]+)\|(.+)", re.IGNORECASE | re.DOTALL)
_NO_MORE_QUESTIONS = "The user already chose what they mean; it is in the question. Do not ask again: write the SELECT."
_CHECK_AGAIN = (
    "Check the Schema again. If its columns can answer the question, write the SELECT. "
    "If they really have no such data, reply REFUSE unsupported again."
)


class Previous(TypedDict):
    """The last database question of the conversation that had an answer."""

    question: str
    sql: str
    scope_store_ids: list[int]


class DbState(TypedDict, total=False):
    question: str
    history: str
    user: UserInfo
    previous: Previous | None  # in: the last question with an answer
    allow_clarify: bool  # in: False once the user picked an option, so the model cannot ask twice
    follow_up: bool
    understood: str  # what the rows show, in the user's words; shown above the answer
    language: Language
    tables: list[str]
    entities: list[dict]
    matches: list[Match]
    scope_store_ids: list[int]
    examples: list[str]
    generated_sql: str
    final_sql: str
    attempts: int
    error: str
    columns: list[str]
    rows: list[tuple]
    answer: str
    clarify_text: str
    clarify_options: list[str]


def select_tables_node(state: DbState) -> dict:
    question, user = state["question"], state["user"]
    language = detect(question)
    if not user["stores"]:
        return {"language": language, "answer": say("no_store", language)}
    if _WRITE.search(question):
        return {"language": language, "answer": say("read_only", language), "error": "refused: write"}
    selection = select_tables(question, state["history"])
    # Checked after follow-ups are resolved: "aur profit?" needs the same refusal.
    if user["role"] == "staff" and _MONEY.search(f"{question} {selection['question']}"):
        return {"language": language, "answer": say("hidden", language), "error": "refused: hidden"}
    previous = state.get("previous")
    if selection["follow_up"] and previous:
        # The answer starts from the last query: the writer needs its tables too.
        used = [t.name for t in sqlglot.parse_one(previous["sql"], read="postgres").find_all(exp.Table)]
        selection["tables"] = expand_tables([*selection["tables"], *used])
    else:
        selection["follow_up"] = False
    return {**selection, "language": language, "attempts": 0}


def match_values_node(state: DbState) -> dict:
    result = match_values(state["question"], state["entities"], state["user"], state["tables"])
    scope = result.scope_store_ids
    previous = state.get("previous")
    names_store = any(e.get("type") == "store" for e in state["entities"])
    if state.get("follow_up") and previous and not names_store:
        # "unke naam?" after a question about one store stays in that store.
        allowed = {s["id"] for s in state["user"]["stores"]}
        scope = [s for s in previous["scope_store_ids"] if s in allowed] or scope
    update: dict = {"matches": result.matches, "scope_store_ids": scope}
    if result.problem:
        update["answer"] = say(result.problem, state["language"], result.text)
        if result.options:
            update["clarify_text"] = result.text
            update["clarify_options"] = result.options
    return update


def retrieve_examples_node(state: DbState) -> dict:
    return {"examples": retrieve_examples(state["question"], state["user"]["role"])}


def _generate(state: DbState, previous_sql: str, error: str) -> str:
    return generate_sql(
        state["question"],
        state["tables"],
        state["matches"],
        state["examples"],
        state["user"],
        state["scope_store_ids"],
        previous_sql=previous_sql,
        error=error,
        earlier=state.get("previous") if state.get("follow_up") else None,
    )


def _plain(text: str) -> str:
    return re.sub(r"[^\w]+", " ", text.lower()).strip()


def generate_sql_node(state: DbState) -> dict:
    understood, sql = split_summary(_generate(state, state.get("generated_sql", ""), state.get("error", "")))
    # The model sometimes refuses a plain question such as "show my customers". Ask once more.
    if state["attempts"] == 0 and _UNSUPPORTED.match(sql):
        understood, sql = split_summary(_generate(state, sql, _CHECK_AGAIN))
    clarify = _CLARIFY.match(sql)
    if clarify and not state.get("allow_clarify", True):
        understood, sql = split_summary(_generate(state, sql, _NO_MORE_QUESTIONS))
        clarify = _CLARIFY.match(sql)
    if _plain(understood) == _plain(state["question"]):
        understood = ""  # a copy of the question tells the user nothing about what was understood
    update: dict = {"generated_sql": sql, "attempts": state["attempts"] + 1, "error": "", "understood": understood}
    if clarify:
        options = [o.strip() for o in clarify.group(2).split("|") if o.strip()][:4]
        if len(options) >= 2:
            # Two readings give different numbers: ask instead of guessing. The pick finishes the question.
            update.update(answer=clarify.group(1).strip(), clarify_text="", clarify_options=options)
            update.update(error="clarify", understood="")
            return update
        update["error"] = "clarify without options"
        update["answer"] = say("unsupported", state["language"])
        return update
    refusal = re.match(r"REFUSE\s+(write|hidden|unsupported)", sql, re.IGNORECASE)
    if refusal:
        reason = refusal.group(1).lower()
        update["error"] = f"refused: {reason}"
        update["understood"] = ""
        # "hidden" is about staff. For owners it can only mean the data does not exist.
        if reason == "hidden" and state["user"]["role"] != "staff":
            reason = "unsupported"
        update["answer"] = say("read_only" if reason == "write" else reason, state["language"])
    return update


def _failure(state: DbState, reason: str) -> dict:
    """Ask the model again while attempts are left, then give up politely."""
    log.warning("db_agent attempt %s failed: %s", state["attempts"], reason)
    if state["attempts"] < MAX_ATTEMPTS:
        return {"error": reason}
    return {"error": reason, "answer": say("failed", state["language"])}


def guard_sql_node(state: DbState) -> dict:
    try:
        return {"final_sql": guard_sql(state["generated_sql"], state["user"]["role"])}
    except GuardError as exc:
        if exc.kind == "invalid":
            return _failure(state, exc.reason)
        log.warning("sql_guard refused (%s): %s", exc.kind, exc.reason)
        text = say("read_only" if exc.kind == "write" else "hidden", state["language"])
        return {"error": f"guard: {exc.reason}", "answer": text}


def execute_node(state: DbState) -> dict:
    try:
        columns, rows = execute(state["final_sql"], state["user"], state["scope_store_ids"])
    except QueryError as exc:
        return _failure(state, str(exc))
    return {"columns": columns, "rows": rows}


def _not_sold_here(state: DbState) -> str | None:
    """Says where the product is, when the stores in scope do not have it."""
    user, scope = state["user"], state["scope_store_ids"]
    found = stock_elsewhere(state["matches"], user, scope)
    if not found:
        return None
    product, others = found
    here = ", ".join(s["name"] for s in user["stores"] if s["id"] in scope)
    text = say("not_sold_here", state["language"], f"**{product}**", store=here)
    if others:
        places = ", ".join(f"{o['store']} ({o['quantity']})" for o in others)
        text += " " + say("sold_elsewhere", state["language"], places)
    return text


def answer_node(state: DbState) -> dict:
    elsewhere = _not_sold_here(state)
    if elsewhere and not state["rows"]:
        return {"answer": elsewhere}
    text = write_answer(
        state["question"],
        state["final_sql"],
        state["columns"],
        state["rows"],
        state["user"],
        state["scope_store_ids"],
        state["language"],
    )
    return {"answer": f"{elsewhere}\n\n{text}" if elsewhere else text}


def _next(step: str, retry: bool = False):
    """Stop when there is an answer, retry on an error, otherwise go on."""

    def route(state: DbState) -> str:
        if state.get("answer"):
            return END
        return "generate_sql" if retry and state.get("error") else step

    return route


def build_db_graph():
    graph = StateGraph(DbState)
    graph.add_node("select_tables", select_tables_node)
    graph.add_node("match_values", match_values_node)
    graph.add_node("retrieve_examples", retrieve_examples_node)
    graph.add_node("generate_sql", generate_sql_node)
    graph.add_node("guard_sql", guard_sql_node)
    graph.add_node("execute", execute_node)
    graph.add_node("write_answer", answer_node)
    graph.add_edge(START, "select_tables")
    graph.add_conditional_edges("select_tables", _next("match_values"), ["match_values", END])
    graph.add_conditional_edges("match_values", _next("retrieve_examples"), ["retrieve_examples", END])
    graph.add_edge("retrieve_examples", "generate_sql")
    graph.add_conditional_edges("generate_sql", _next("guard_sql"), ["guard_sql", END])
    graph.add_conditional_edges("guard_sql", _next("execute", retry=True), ["execute", "generate_sql", END])
    graph.add_conditional_edges("execute", _next("write_answer", retry=True), ["write_answer", "generate_sql", END])
    graph.add_edge("write_answer", END)
    return graph.compile(checkpointer=False)  # one question, nothing to resume
