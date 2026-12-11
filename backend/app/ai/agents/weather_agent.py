"""DEMO agent. Mock weather unless USE_REAL_WEATHER=true (Open-Meteo, free, no key)."""

import hashlib
from datetime import date

import httpx
from langchain_core.tools import tool

from app.ai.language import Language, say
from app.ai.llm import ask_tool
from app.config import get_settings, today

_CONDITIONS = ["clear sky", "partly cloudy", "cloudy", "light rain", "heavy rain"]


@tool
def get_weather(city: str | None = None, date: str | None = None) -> dict:
    """Weather forecast. city: English city name, leave out if the user named none. date: YYYY-MM-DD."""
    day = date or today().isoformat()
    if get_settings().use_real_weather:
        return _open_meteo(str(city), day)
    seed = hashlib.sha1(f"{str(city).lower()}|{day}".encode()).digest()
    low = 12 + seed[0] % 14
    return {
        "city": city,
        "date": day,
        "condition": _CONDITIONS[seed[1] % len(_CONDITIONS)],
        "min_c": low,
        "max_c": low + 6 + seed[2] % 8,
        "rain_chance": seed[3] % 101,
        "source": "demo",
    }


def _open_meteo(city: str, day: str) -> dict:
    with httpx.Client(timeout=10) as client:
        places = client.get("https://geocoding-api.open-meteo.com/v1/search", params={"name": city, "count": 1})
        place = places.raise_for_status().json()["results"][0]
        forecast = client.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": place["latitude"],
                "longitude": place["longitude"],
                "daily": "temperature_2m_min,temperature_2m_max,precipitation_probability_max",
                "timezone": "auto",
                "start_date": day,
                "end_date": day,
            },
        )
        daily = forecast.raise_for_status().json()["daily"]
    chance = daily["precipitation_probability_max"][0] or 0
    return {
        "city": place["name"],
        "date": day,
        "condition": "rain likely" if chance >= 50 else "mostly dry",
        "min_c": round(daily["temperature_2m_min"][0]),
        "max_c": round(daily["temperature_2m_max"][0]),
        "rain_chance": chance,
        "source": "Open-Meteo",
    }


def answer_weather(question: str, history: str, language: Language) -> tuple[str, bool]:
    """Answer text, and whether it is a question back to the user."""
    system = (
        f"Today is {today():%A, %Y-%m-%d}. Call get_weather with the city and date from the last message. "
        "Use the conversation only for a follow-up. 'kal' means tomorrow here. Without a day use today. "
        "Never guess a city."
    )
    args = ask_tool(system, f"Conversation so far:\n{history}\n\nMessage: {question}", get_weather)
    if not args.get("city"):
        return say("ask_city", language), True
    try:
        w = get_weather.invoke(args)
    except (httpx.HTTPError, KeyError, IndexError):
        return say("unsupported", language), False
    day = date.fromisoformat(w["date"])
    temperature = f"{w['min_c']}–{w['max_c']}°C"
    text = {
        "en": f"{w['city']}, {day:%d %b}: {w['condition']}, {temperature}, {w['rain_chance']}% chance of rain.",
        "hi": f"{w['city']}, {day:%d %b}: {w['condition']}, {temperature}, बारिश की संभावना {w['rain_chance']}%।",
        "hinglish": f"{w['city']}, {day:%d %b}: {w['condition']}, {temperature}, baarish ka chance "
        f"{w['rain_chance']}%.",
    }[language]
    return f"{text} ({w['source']})", False
