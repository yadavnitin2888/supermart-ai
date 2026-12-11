"""DEMO agent. Flights are always invented, the same for the same cities and date."""

import random
from datetime import date

from langchain_core.tools import tool

from app.ai.agents.db_agent.answerer import group_indian
from app.ai.language import Language, say
from app.ai.llm import ask_tool
from app.config import today

_AIRLINES = ["Demo Air", "Sample Airways", "Test Jet", "Mock Airlines"]


@tool
def search_flights(from_city: str | None = None, to_city: str | None = None, date: str | None = None) -> list[dict]:
    """Search flights. Cities in English, date as YYYY-MM-DD. Leave out anything the user did not say."""
    rng = random.Random(f"{str(from_city).lower()}|{str(to_city).lower()}|{date}")
    flights = []
    for hour in sorted(rng.sample(range(5, 22), rng.randint(3, 5))):
        start = hour * 60 + rng.choice([0, 15, 30, 45])
        end = start + rng.randint(70, 165)
        flights.append(
            {
                "airline": rng.choice(_AIRLINES),
                "departs": f"{start // 60:02d}:{start % 60:02d}",
                "arrives": f"{end // 60 % 24:02d}:{end % 60:02d}",
                "price": rng.randrange(3200, 9800, 50),
            }
        )
    return flights


def answer_flight(question: str, history: str, language: Language) -> tuple[str, bool]:
    system = (
        f"Today is {today():%A, %Y-%m-%d}. Call search_flights with the cities and date from the last message. "
        "Use the conversation only for a follow-up. 'kal' means tomorrow here. Never guess a city or date."
    )
    args = ask_tool(system, f"Conversation so far:\n{history}\n\nMessage: {question}", search_flights)
    names = {
        "en": {"from_city": "departure city", "to_city": "destination city", "date": "travel date"},
        "hi": {"from_city": "कहाँ से", "to_city": "कहाँ तक", "date": "किस तारीख को"},
        "hinglish": {"from_city": "kahan se", "to_city": "kahan tak", "date": "kis date ko"},
    }[language]
    missing = [name for key, name in names.items() if not args.get(key)]
    if missing:
        return say("ask_flight", language, ", ".join(missing)), True
    lines = [
        f"| {f['airline']} | {f['departs']} | {f['arrives']} | ₹{group_indian(f['price'])} |"
        for f in search_flights.invoke(args)
    ]
    try:
        day = f"{date.fromisoformat(args['date']):%d %b %Y}"
    except ValueError:
        day = args["date"]
    title = f"**{args['from_city']} → {args['to_city']}, {day}** (demo data)"
    return "\n".join([title, "| Airline | Departs | Arrives | Price |", "| --- | --- | --- | --- |", *lines]), False
