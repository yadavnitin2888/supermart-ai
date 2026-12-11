"""Which agent(s) should answer: nearest example first, small LLM only when that is not clear."""

import logging
import re
from pathlib import Path
from typing import TypedDict

from app.ai.embeddings import Hit, VectorIndex
from app.ai.llm import ask_json, load_prompt
from app.config import get_settings

log = logging.getLogger(__name__)

INTENTS = ("weather", "internet", "flight", "database", "help", "smalltalk")
MIN_GAP = 0.05  # the best intent must beat the second best by this much
FOLLOW_UP_WORDS = 4  # a message this short can depend on the one before it
SAME_TEXT = 0.95  # 'thanks' or 'hello' itself, not just something near it
routes = VectorIndex(Path(__file__).with_name("vectors") / "routes.npz")
_AND = re.compile(r"\s+(?:aur|and|plus|&)\s+|\s*[,;]\s*|\s+और\s+", re.IGNORECASE)


class Route(TypedDict):
    intents: list[str]
    score: float
    by: str
    example: str
    clarify: str | None


def _nearest(text: str) -> tuple[Hit, bool]:
    """Best example, and whether it is good enough to trust without an LLM."""
    hits = routes.search(text)
    best = hits[0]
    rival = next(h for h in hits if h.label != best.label)
    return best, best.score >= get_settings().route_threshold and best.score - rival.score >= MIN_GAP


def _has_parts(question: str) -> bool:
    """'Pune ka weather aur low stock items'. One vector cannot show two topics, so the LLM decides."""
    return sum(len(part.split()) >= 2 for part in _AND.split(question)) > 1


def _may_follow_up(question: str, history: str, score: float) -> bool:
    """'list de' after 'mere customer kitne hai'. Its own words say nothing, so the LLM reads the conversation."""
    return history != "(none)" and len(question.split()) <= FOLLOW_UP_WORDS and score < SAME_TEXT


def classify(question: str, history: str = "(none)") -> Route:
    best, sure = _nearest(question)
    route = Route(intents=[best.label], score=best.score, by="embedding", example=best.text, clarify=None)
    # "5 Star ka price kya hai" looks like "pricebook kya hota hai", so help is always confirmed by the LLM.
    if not sure or best.label == "help" or _has_parts(question) or _may_follow_up(question, history, best.score):
        user = f"Conversation so far:\n{history}\n\nMessage: {question}"
        reply = ask_json("small", load_prompt("intent_classifier"), user)
        intents = [i for i in dict.fromkeys(reply.get("intents") or []) if i in INTENTS]
        route["intents"] = intents or ["unknown"]
        route["by"] = "llm"
        route["clarify"] = reply.get("clarify") or None
    log.info("route %s by=%s score=%.2f example=%r", route["intents"], route["by"], best.score, best.text)
    return route
