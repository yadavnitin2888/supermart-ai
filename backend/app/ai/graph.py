"""Main graph: classify_intent -> one or more agents in parallel -> combine."""

import re
from collections.abc import Callable
from functools import lru_cache

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from app.ai.agents.db_agent.subgraph import build_db_graph
from app.ai.agents.flight_agent import answer_flight
from app.ai.agents.help_agent import answer_help
from app.ai.agents.internet_agent import answer_internet
from app.ai.agents.weather_agent import answer_weather
from app.ai.language import LANGUAGE_NAME, detect, say
from app.ai.llm import ask, load_prompt
from app.ai.router.intent import classify
from app.ai.state import AgentState, history

db_graph = build_db_graph()
_NUMBER = re.compile(r"\d[\d,.]*\d|\d")
_THANKS = re.compile(r"\b(?:thanks?|thank\s*you|thx|shukriya|dhanyavaa?d)\b|धन्यवाद|शुक्रिया", re.IGNORECASE)


def _complete_pending(state: AgentState) -> dict | None:
    """The user clicked an option, or gave the city we asked for: finish the earlier question."""
    pending, message = state.get("pending"), state["question"]
    if not pending:
        return None
    if pending["options"]:
        chosen = next((o for o in pending["options"] if o.lower() == message.strip().lower()), None)
        if chosen is None:
            return None
        if pending["text"]:  # a name with several matches: put the chosen one in its place
            question = re.sub(re.escape(pending["text"]), lambda _: chosen, pending["question"], count=1, flags=re.I)
        else:  # a question with two readings: say which one
            question = f"{pending['question']} ({chosen})"
    elif len(message.split()) <= 6 and "?" not in message:
        question = f"{pending['question']} {message}"
    else:
        return None
    return {"question": question, "intents": [pending["intent"]], "route_score": 1.0, "route_by": "pending"}


def classify_intent(state: AgentState) -> dict:
    reset = {"pending": None, "clarify": None, "clarify_options": [], "scope_store_ids": [], "understood": ""}
    completed = _complete_pending(state)
    if completed:
        return {**reset, **completed}
    route = classify(state["question"], history(state))
    return {
        **reset,
        "intents": route["intents"],
        "route_score": route["score"],
        "route_by": route["by"],
        "clarify": route["clarify"],
        "debug": {"matched_example": route["example"]},
    }


def choose_agents(state: AgentState) -> list[str]:
    nodes = [f"{intent}_agent" for intent in state["intents"] if intent not in ("unknown", "smalltalk")]
    return nodes or (["smalltalk"] if "smalltalk" in state["intents"] else ["clarify"])


def _demo_node(intent: str, answer: Callable[..., tuple[str, bool]]) -> Callable[[AgentState], dict]:
    def node(state: AgentState) -> dict:
        question = state["question"]
        text, asks_back = answer(question, history(state), detect(question))
        update: dict = {"results": {intent: text}}
        # With several agents running only one could own `pending`, so a missing detail is simply asked again.
        if asks_back and len(state["intents"]) == 1:
            update["pending"] = {"intent": intent, "question": question, "text": "", "options": []}
        return update

    return node


def database_agent(state: AgentState) -> dict:
    question = state["question"]
    result = db_graph.invoke(
        {
            "question": question,
            "history": history(state),
            "user": state["user"],
            "previous": state.get("last_query"),
            "allow_clarify": state.get("route_by") != "pending",
        }
    )
    update: dict = {
        "results": {"database": result["answer"]},
        "scope_store_ids": result.get("scope_store_ids", []),
        "understood": result.get("understood", "") if result.get("rows") is not None else "",
        "debug": {
            "standalone_question": result.get("question"),
            "tables": result.get("tables", []),
            "matches": [f"{m.type}: {m.name}" for m in result.get("matches", [])],
            "examples": result.get("examples", []),
            "generated_sql": result.get("generated_sql"),
            "final_sql": result.get("final_sql"),
            "row_count": len(result["rows"]) if "rows" in result else None,
            "attempts": result.get("attempts", 0),
            "follow_up": result.get("follow_up", False),
            "error": result.get("error") or None,
        },
    }
    if result.get("final_sql") and result.get("rows") is not None:
        update["last_query"] = {
            "question": result.get("question") or question,
            "sql": result["final_sql"],
            "scope_store_ids": result.get("scope_store_ids", []),
        }
    options = result.get("clarify_options", [])
    if options:
        update["clarify_options"] = options
        update["clarify"] = result["answer"]
        update["pending"] = {
            "intent": "database",
            "question": result["question"],
            "text": result["clarify_text"],
            "options": options,
        }
    return update


def smalltalk(state: AgentState) -> dict:
    question = state["question"]
    return {"results": {"smalltalk": say("thanks" if _THANKS.search(question) else "greeting", detect(question))}}


def clarify(state: AgentState) -> dict:
    text = state.get("clarify") or say("unclear", detect(state["question"]))
    return {"clarify": text, "results": {"clarify": text}}


def combine(state: AgentState) -> dict:
    answers = [state["results"][i] for i in state["intents"] if i in state["results"]] or list(
        state["results"].values()
    )
    joined = "\n\n".join(answers)
    text = joined
    # Tables are passed through untouched; only plain sentences are worth merging.
    if len(answers) > 1 and not any("|" in a for a in answers):
        prompt = f"Answer in: {LANGUAGE_NAME[detect(state['question'])]}\nMessage: {state['question']}\n\n"
        merged = ask("small", load_prompt("combine"), prompt + "Answers:\n" + joined)
        # Keep the original when the model lost or invented a number.
        if merged and set(_NUMBER.findall(merged)) == set(_NUMBER.findall(joined)):
            text = merged
    return {"answer": text, "messages": [HumanMessage(state["question"]), AIMessage(text)]}


@lru_cache
def get_graph():
    graph = StateGraph(AgentState)
    graph.add_node("classify_intent", classify_intent)
    graph.add_node("weather_agent", _demo_node("weather", answer_weather))
    graph.add_node("internet_agent", _demo_node("internet", answer_internet))
    graph.add_node("flight_agent", _demo_node("flight", answer_flight))
    graph.add_node("help_agent", _demo_node("help", answer_help))
    graph.add_node("database_agent", database_agent)
    graph.add_node("smalltalk", smalltalk)
    graph.add_node("clarify", clarify)
    graph.add_node("combine", combine)
    graph.add_edge(START, "classify_intent")
    agents = [f"{name}_agent" for name in ("weather", "internet", "flight", "help", "database")]
    agents += ["smalltalk", "clarify"]
    graph.add_conditional_edges("classify_intent", choose_agents, agents)
    for name in agents:
        graph.add_edge(name, "combine")
    graph.add_edge("combine", END)
    return graph.compile(checkpointer=MemorySaver())
