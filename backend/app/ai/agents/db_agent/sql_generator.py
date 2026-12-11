"""Large LLM step: writes the SELECT from schema, rules, matched ids and similar examples."""

import json
import re
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

from app.ai.agents.db_agent.catalog import describe_schema, relationships, rules, staff_hidden_columns
from app.ai.agents.db_agent.value_matcher import Match
from app.ai.embeddings import VectorIndex
from app.ai.language import LANGUAGE_NAME, detect
from app.ai.llm import ask, load_prompt
from app.ai.state import UserInfo
from app.config import today

examples_index = VectorIndex(Path(__file__).with_name("vectors") / "sql_examples.npz")
_FILTER = {
    "product": "products.id",
    "brand": "products.id",
    "category": "products.category_id",
    "customer": "accounts.id",
    "user": "users.id",
    "bill": "sales_orders.id",
}


@lru_cache
def load_examples() -> dict[str, str]:
    """Question -> SQL. Dates and ids are placeholders such as {today}, see placeholders()."""
    items = json.loads(Path(__file__).with_name("sql_examples.json").read_text(encoding="utf-8"))
    return {item["question"]: item["sql"] for item in items}


def date_ranges(day: date) -> dict[str, str]:
    """Ready-made dates, so the model never calculates one."""
    monday = day - timedelta(days=day.weekday())
    month = day.replace(day=1)
    last_month_end = month - timedelta(days=1)
    values = {
        "today": day,
        "yesterday": day - timedelta(days=1),
        "days_ago_2": day - timedelta(days=2),
        "days_ago_3": day - timedelta(days=3),
        "last_7_days_start": day - timedelta(days=6),
        "last_30_days_start": day - timedelta(days=29),
        "last_90_days_start": day - timedelta(days=89),
        "this_week_start": monday,
        "last_week_start": monday - timedelta(days=7),
        "last_week_end": monday - timedelta(days=1),
        "this_month_start": month,
        "last_month_start": last_month_end.replace(day=1),
        "last_month_end": last_month_end,
    }
    return {name: value.isoformat() for name, value in values.items()}


def placeholders(user: UserInfo, store_ids: list[int]) -> dict[str, str]:
    books = [user["default_pricebook_by_store"][s] for s in store_ids if s in user["default_pricebook_by_store"]]
    return {
        **date_ranges(today()),
        "user_id": str(user["id"]),
        "default_pricebook_ids": ", ".join(map(str, books)) or "0",
    }


def fill(sql: str, values: dict[str, str]) -> str:
    for name, value in values.items():
        sql = sql.replace(f"{{{name}}}", value)
    return sql


def retrieve_examples(question: str, role: str, count: int = 3) -> list[str]:
    """The most similar verified questions. Staff never get an example that uses a hidden column."""
    found = []
    for hit in examples_index.search(question):
        sql = load_examples().get(hit.text)
        if sql is None:  # removed from the JSON but the vectors were not rebuilt
            continue
        if role == "staff" and any(re.search(rf"\b{column}\b", sql) for column in staff_hidden_columns()):
            continue
        found.append(hit.text)
        if len(found) == count:
            break
    return found


def generate_sql(
    question: str,
    tables: list[str],
    matches: list[Match],
    examples: list[str],
    user: UserInfo,
    store_ids: list[int],
    previous_sql: str = "",
    error: str = "",
    earlier: dict | None = None,
) -> str:
    """The model's reply: a "-- what the rows show" line, then SQL; or a REFUSE / CLARIFY line.

    earlier is the last database question of the conversation ({"question", "sql"}) when this one follows it up.
    """
    role = user["role"]
    values = placeholders(user, store_ids)
    ranges = date_ranges(today())
    names = [s["name"] for s in user["stores"] if s["id"] in store_ids]
    parts = [
        "Schema:\n" + describe_schema(tables, role),
        "Joins:\n" + "\n".join(relationships(tables)),
        "Business rules:\n" + "\n".join(f"- {rule}" for rule in rules(tables, role)),
        "Dates:\n" + "\n".join(f"{name} = {value}" for name, value in ranges.items()),
        f"Context:\nstores in scope: {len(names)} ({', '.join(names)})\nuser role: {role}\n"
        f"current user id: {user['id']}\ndefault pricebook ids: {values['default_pricebook_ids']}",
        "Matched values:\n"
        + (
            "\n".join(
                f'- "{m.text}" is the {m.type} {m.name}: {_FILTER[m.type]} IN ({", ".join(map(str, m.ids))})'
                for m in matches
            )
            or "(none)"
        ),
        "Examples:\n" + "\n\n".join(f"Question: {q}\n{fill(load_examples()[q], values)}" for q in examples),
    ]
    if earlier:
        parts.append(
            f"Previous query (the question below continues it):\nQuestion: {earlier['question']}\n{earlier['sql']}"
        )
    parts.append(f"Language of the question, for your first line: {LANGUAGE_NAME[detect(question)]}")
    parts.append(f"Question: {question}")
    if error:
        parts.append(f"Your last query failed.\nQuery:\n{previous_sql}\nError: {error}\nWrite a corrected query.")
    reply = ask("large", load_prompt("sql_generator"), "\n\n".join(parts))
    fenced = re.search(r"```(?:sql)?\s*(.*?)```", reply, re.DOTALL)
    return (fenced.group(1) if fenced else reply).strip()


def split_summary(reply: str) -> tuple[str, str]:
    """("what the rows show", the rest). The summary is the leading "-- ..." line, empty when there is none."""
    found = re.match(r"\s*--\s*(.+?)\s*(?:\n|$)", reply)
    if not found:
        return "", reply.strip()
    return found.group(1).strip(), reply[found.end() :].strip()
