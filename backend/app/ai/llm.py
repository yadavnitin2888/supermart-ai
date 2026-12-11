"""The only place that talks to a language model."""

import hashlib
import json
import logging
import re
import time
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path
from typing import Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.tools import BaseTool

from app.config import Provider, get_settings

log = logging.getLogger(__name__)
Size = Literal["small", "large"]
GROQ_URL = "https://api.groq.com/openai/v1"
OPENROUTER_URL = "https://openrouter.ai/api/v1"
PROMPTS = Path(__file__).with_name("prompts")

# Calls made for the current question. A list, so worker threads of the graph add to the same object.
llm_calls: ContextVar[list[str] | None] = ContextVar("llm_calls", default=None)
# Evals set these: a folder with saved replies, and patience with the free-tier rate limit.
cache_dir: Path | None = None
max_retries = 2


def is_configured() -> bool:
    return bool(get_settings().llm_api_key)


@lru_cache
def load_prompt(name: str) -> str:
    return (PROMPTS / f"{name}.md").read_text(encoding="utf-8")


def _providers() -> list[tuple[Provider, str, str]]:
    """(provider, small model, large model) in the order to try: the main one, then the fallback if it has a key."""
    settings = get_settings()
    found: list[tuple[Provider, str, str]] = [
        (settings.llm_provider, settings.llm_small_model, settings.llm_large_model)
    ]
    fallback = settings.llm_fallback_provider
    if fallback and fallback != settings.llm_provider and settings.api_key(fallback):
        found.append((fallback, settings.llm_fallback_small_model, settings.llm_fallback_large_model))
    return found


@lru_cache
def get_llm(size: Size, provider: Provider | None = None) -> BaseChatModel:
    """The model for one size, from the main provider or from the given one."""
    settings = get_settings()
    chosen = next((p for p in _providers() if p[0] == provider), _providers()[0])
    provider, model = chosen[0], chosen[1] if size == "small" else chosen[2]
    api_key = settings.api_key(provider)
    # With a fallback, give up on the main provider quickly instead of waiting out its rate limit.
    retries = 0 if len(_providers()) > 1 and provider == settings.llm_provider else max_retries
    max_tokens = 1000 if size == "small" else 2500
    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(model=model, api_key=api_key, max_tokens=max_tokens, max_retries=retries, timeout=40)

    from langchain_openai import ChatOpenAI

    options: dict = {"temperature": 0}
    if provider == "groq":
        # Groq speaks the OpenAI chat API. Its gpt-oss models think first; "low" saves free-tier tokens.
        options["base_url"] = GROQ_URL
        options["use_responses_api"] = False
        if "gpt-oss" in model:
            options["reasoning_effort"] = "low"
    elif provider == "openrouter":
        # OpenRouter also speaks the OpenAI chat API; model names look like "openai/gpt-4o".
        options["base_url"] = OPENROUTER_URL
        options["use_responses_api"] = False
        if "gpt-oss" in model:
            options["extra_body"] = {"reasoning": {"effort": "low"}}
    return ChatOpenAI(
        model=model,
        api_key=api_key,
        max_tokens=max_tokens,
        max_retries=retries,
        timeout=40,
        **options,
    )


# Worth asking another provider: limits, quota, outages. A bad request (400) would fail there too.
_RETRY_ELSEWHERE = {401, 402, 403, 408, 409, 413, 429}
# Errors without a status code, known by class name (also the rate limit errors of other SDKs).
_BY_NAME = {"APIConnectionError", "APITimeoutError", "ConnectError", "ReadTimeout", "TimeoutException"}
_BY_NAME |= {"RateLimitError", "InternalServerError", "ServiceUnavailableError", "OverloadedError"}


def provider_problem(exc: Exception) -> bool:
    """True when the provider, not the request, failed: then the fallback provider gets the same call."""
    status = getattr(exc, "status_code", None)
    if isinstance(status, int):
        return status in _RETRY_ELSEWHERE or status >= 500
    return isinstance(exc, TimeoutError | ConnectionError) or any(c.__name__ in _BY_NAME for c in type(exc).__mro__)


# A per-minute limit that frees up within this many seconds is waited for, instead of spending the
# fallback's small daily quota. Groq's free tier allows 8,000 tokens a minute per model.
MAX_WAIT_SECONDS = 10.0


def _retry_after(exc: Exception) -> float | None:
    """Seconds the provider asks to wait, from a 429 answer. None when it does not say."""
    if getattr(exc, "status_code", None) != 429:
        return None
    response = getattr(exc, "response", None)
    try:
        return float(response.headers.get("retry-after")) if response is not None else None
    except (TypeError, ValueError):
        return None


def _invoke_once(runnable, system: str, user: str, provider: Provider, size: Size, used: str) -> AIMessage:
    """One provider, with one more try after a short rate-limit wait."""
    messages = [_system_message(system, provider), HumanMessage(user)]
    try:
        return runnable.invoke(messages)
    except Exception as exc:
        wait = _retry_after(exc)
        if wait is None or wait > MAX_WAIT_SECONDS:
            raise
        log.info("llm %s %s/%s rate limited, waiting %.1fs", size, provider, used, wait)
        time.sleep(wait)
        return runnable.invoke(messages)


def _system_message(text: str, provider: Provider) -> SystemMessage:
    """Static instructions go first. Groq and OpenAI cache the prefix themselves, Anthropic needs a marker."""
    if provider == "anthropic":
        return SystemMessage([{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}])
    return SystemMessage(text)


def _invoke(size: Size, system: str, user: str, tool: BaseTool | None = None) -> dict:
    """Returns {"text", "args"}; args are the tool arguments when a tool was called."""
    calls = llm_calls.get()
    settings = get_settings()
    model = settings.llm_small_model if size == "small" else settings.llm_large_model
    schema = json.dumps(tool.args, sort_keys=True) if tool else ""
    key = hashlib.sha1("\0".join([model, system, user, schema]).encode()).hexdigest()
    saved = cache_dir / f"{key}.json" if cache_dir else None
    if saved and saved.exists():
        if calls is not None:
            calls.append(f"{size}: saved reply")
        return json.loads(saved.read_text(encoding="utf-8"))

    found = _providers()
    for provider, small_model, large_model in found:
        used = small_model if size == "small" else large_model
        llm = get_llm(size, provider)
        runnable = llm.bind_tools([tool]) if tool else llm
        started = time.perf_counter()
        try:
            message: AIMessage = _invoke_once(runnable, system, user, provider, size, used)
            break
        except Exception as exc:
            reason = f"{type(exc).__name__} {getattr(exc, 'status_code', '')}".strip()
            if provider == found[-1][0] or not provider_problem(exc):
                log.warning("llm %s %s/%s failed: %s", size, provider, used, reason)
                if calls is not None:
                    calls.append(f"{size}: {provider}/{used} failed ({reason})")
                raise
            log.warning("llm %s %s/%s failed (%s), trying the fallback", size, provider, used, reason)
    usage = message.usage_metadata or {}
    tokens = f"{usage.get('input_tokens', '?')}+{usage.get('output_tokens', '?')} tokens"
    ms = round((time.perf_counter() - started) * 1000)
    log.info("llm %s %s/%s %s %dms", size, provider, used, tokens, ms)
    if calls is not None:
        calls.append(f"{size}: {provider}/{used}, {tokens}, {ms} ms")
    reply = {"text": str(message.text).strip(), "args": message.tool_calls[0]["args"] if message.tool_calls else None}
    if saved and provider == found[0][0]:  # saved replies are for the main model only
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_text(json.dumps(reply, ensure_ascii=False), encoding="utf-8")
    return reply


def ask(size: Size, system: str, user: str) -> str:
    return _invoke(size, system, user)["text"]


def ask_json(size: Size, system: str, user: str) -> dict:
    """Empty dict when the model did not return a JSON object. Callers treat that as "not sure"."""
    text = ask(size, system, user)
    found = re.search(r"\{.*\}", text, re.DOTALL)
    try:
        value = json.loads(found.group()) if found else {}
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def ask_tool(system: str, user: str, tool: BaseTool) -> dict:
    """Arguments the small model would call the tool with. Empty when it did not call it."""
    args = _invoke("small", system, user, tool)["args"] or {}
    return {name: value for name, value in args.items() if value not in (None, "", "null")}
