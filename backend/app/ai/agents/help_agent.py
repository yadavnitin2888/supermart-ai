"""Explains words and how the app works. Sees no shop data, so it cannot make up figures."""

from app.ai.language import LANGUAGE_NAME, Language, say
from app.ai.llm import ask, load_prompt


def answer_help(question: str, history: str, language: Language) -> tuple[str, bool]:
    """Answer text, and whether it is a question back to the user."""
    prompt = f"Answer in: {LANGUAGE_NAME[language]}\nConversation so far:\n{history}\n\nMessage: {question}"
    return ask("small", load_prompt("help"), prompt) or say("unclear", language), False
