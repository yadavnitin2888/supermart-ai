"""Provider fallback without a real model: which failures move the call to the fallback provider."""

import httpx
import openai
import pytest
from langchain_core.messages import AIMessage

from app.ai import llm


def status_error(status: int, retry_after: str | None = None) -> openai.APIStatusError:
    request = httpx.Request("POST", "https://example.test/v1/chat/completions")
    headers = {"retry-after": retry_after} if retry_after else {}
    return openai.APIStatusError("failed", response=httpx.Response(status, request=request, headers=headers), body=None)


@pytest.mark.parametrize(
    ("error", "elsewhere"),
    [
        (status_error(429), True),  # rate limit
        (status_error(402), True),  # out of credits
        (status_error(413), True),  # too large for the free tier's tokens per minute
        (status_error(503), True),  # outage
        (status_error(400), False),  # a bad request fails everywhere
        (status_error(404), False),
        (openai.APITimeoutError(httpx.Request("POST", "https://example.test")), True),
        (ValueError("bad output"), False),
    ],
)
def test_provider_problem(error, elsewhere):
    assert llm.provider_problem(error) is elsewhere


class FakeModel:
    def __init__(self, outcome):
        self.outcome = outcome

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        outcome = self.outcome.pop(0) if isinstance(self.outcome, list) else self.outcome
        if isinstance(outcome, Exception):
            raise outcome
        return AIMessage(outcome, usage_metadata={"input_tokens": 10, "output_tokens": 2, "total_tokens": 12})


@pytest.fixture
def providers(monkeypatch):
    """Main provider "groq", fallback "openrouter"; each answers with what the test puts in outcomes."""
    outcomes: dict[str, object] = {}
    found = [("groq", "g-small", "g-large"), ("openrouter", "o-small", "o-large")]
    monkeypatch.setattr(llm, "_providers", lambda: found)
    models: dict[str, FakeModel] = {}
    monkeypatch.setattr(
        llm, "get_llm", lambda size, provider=None: models.setdefault(provider, FakeModel(outcomes[provider]))
    )
    monkeypatch.setattr(llm, "cache_dir", None)
    return outcomes


def run(size="small") -> tuple[str, list[str]]:
    calls: list[str] = []
    token = llm.llm_calls.set(calls)
    try:
        return llm.ask(size, "system", "user"), calls
    finally:
        llm.llm_calls.reset(token)


def test_rate_limit_moves_the_call_to_the_fallback(providers):
    providers.update(groq=status_error(429), openrouter="from openrouter")
    text, calls = run("large")
    assert text == "from openrouter"
    assert len(calls) == 1 and calls[0].startswith("large: openrouter/o-large, 10+2 tokens")


def test_main_provider_answers_without_the_fallback(providers):
    providers.update(groq="from groq", openrouter=AssertionError("must not be asked"))
    text, calls = run()
    assert text == "from groq" and calls[0].startswith("small: groq/g-small, 10+2 tokens")


def test_bad_request_is_not_sent_to_the_fallback(providers):
    providers.update(groq=status_error(400), openrouter="must not be used")
    with pytest.raises(openai.APIStatusError):
        run()


def test_both_providers_down_raises_and_is_recorded(providers):
    providers.update(groq=status_error(429), openrouter=status_error(429))
    calls: list[str] = []
    token = llm.llm_calls.set(calls)
    try:
        with pytest.raises(openai.APIStatusError):
            llm.ask("small", "system", "user")
    finally:
        llm.llm_calls.reset(token)
    assert calls == ["small: openrouter/o-small failed (APIStatusError 429)"]


def test_short_rate_limit_waits_and_stays_on_the_main_provider(providers, monkeypatch):
    waited: list[float] = []
    monkeypatch.setattr(llm.time, "sleep", waited.append)
    providers.update(groq=[status_error(429, retry_after="3"), "from groq"], openrouter="must not be used")
    text, calls = run()
    assert text == "from groq" and waited == [3.0] and calls[0].startswith("small: groq/")


def test_long_rate_limit_goes_to_the_fallback_without_waiting(providers, monkeypatch):
    waited: list[float] = []
    monkeypatch.setattr(llm.time, "sleep", waited.append)
    providers.update(groq=status_error(429, retry_after="45"), openrouter="from openrouter")
    text, _ = run()
    assert text == "from openrouter" and waited == []
