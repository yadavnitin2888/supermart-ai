"""Turns rows into text: a sentence from the small model, with the table below it when there is a list."""

import logging
import re
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import sqlglot
from sqlglot import exp

from app.ai.language import LANGUAGE_NAME, Language, say
from app.ai.llm import ask, load_prompt
from app.ai.state import UserInfo
from app.config import get_settings, today

log = logging.getLogger(__name__)
SHOWN_ROWS = 25
_MONEY = re.compile(r"_rs$|^(?:price|revenue|balance|total_amount|unit_price|cost_price|margin)$")
# Shared by the whole business: a store name under these rows would be wrong.
_SHARED_TABLES = {"users", "products", "categories", "accounts"}
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_LEAD_IN = re.compile(r"\s*[^.!?।:]*:\s*$")  # "Here is the list:" at the end


def group_indian(number: int | Decimal, decimals: int = 0) -> str:
    """1234567.5 -> '12,34,567.50'"""
    whole, _, fraction = f"{abs(number):.{decimals}f}".partition(".")
    head, tail = whole[:-3], whole[-3:]
    while head:
        tail = f"{head[-2:]},{tail}"
        head = head[:-2]
    return ("-" if number < 0 else "") + tail + (f".{fraction}" if fraction else "")


def format_value(column: str, value: object) -> str:
    if value is None:
        return "–"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, datetime):
        return value.astimezone(ZoneInfo(get_settings().app_timezone)).strftime("%d %b %Y, %I:%M %p").lstrip("0")
    if isinstance(value, date):
        return value.strftime("%d %b %Y").lstrip("0")
    if column == "status" and value in (1, 2):
        return "active" if value == 1 else "blocked"
    if isinstance(value, int | float | Decimal):
        number = Decimal(str(value))
        if _MONEY.search(column):
            return ("-" if number < 0 else "") + "₹" + group_indian(abs(number), 2)
        text = group_indian(number, 0 if number == number.to_integral_value() else 2)
        return f"{text}%" if column.endswith("_pct") else text
    if value == "credit":
        return "udhaar (credit)"
    return str(value).replace("|", "/").replace("\n", " ")


def label(column: str) -> str:
    text = re.sub(r"_(?:rs|pct)$", "", column).replace("_", " ").strip()
    return text[:1].upper() + text[1:]


def _table(columns: list[str], body: list[list[str]]) -> str:
    lines = [list(map(label, columns)), ["---"] * len(columns), *body]
    return "\n".join(f"| {' | '.join(line)} |" for line in lines)


def _depends_on_store(sql: str) -> bool:
    tree = sqlglot.parse_one(sql, read="postgres")
    ctes = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    return bool({t.name.lower() for t in tree.find_all(exp.Table)} - ctes - _SHARED_TABLES)


def _uses_table(sql: str, name: str) -> bool:
    return any(t.name.lower() == name for t in sqlglot.parse_one(sql, read="postgres").find_all(exp.Table))


def assumptions(sql: str, user: UserInfo, store_ids: list[int], language: Language) -> str:
    """What the numbers cover, read from the SQL that ran, not from the model's words."""
    words = {
        "en": ("Period", "by quantity", "Store", "Owner not counted, the owner has every store"),
        "hi": ("अवधि", "मात्रा के हिसाब से", "स्टोर", "मालिक नहीं गिने गए, मालिक के पास हर स्टोर है"),
        "hinglish": ("Period", "quantity ke hisaab se", "Store", "Owner nahi gina gaya, owner ke paas har store hai"),
    }[language]
    notes = []
    days = sorted(set(re.findall(r"'(\d{4}-\d{2}-\d{2})'", sql)))
    if len(days) == 1 and re.search(rf">=?\s*'{days[0]}'", sql):
        days.append(today().isoformat())  # "order_date >= X" runs from X to today, not one day
    if days and "order_date" in sql:
        shown = [format_value("", date.fromisoformat(d)) for d in (days[0], days[-1])]
        notes.append(f"{words[0]}: {shown[0] if days[0] == days[-1] else ' – '.join(shown)}")
    if re.search(r"ORDER BY[^;]*?\b(?:quantity|units|qty|total_quantity|quantity_sold)\w*\s+DESC", sql, re.DOTALL):
        if "order_items" in sql:
            notes.append(words[1])
    if len(user["stores"]) > 1 and _depends_on_store(sql):
        notes.append(f"{words[2]}: {', '.join(s['name'] for s in user['stores'] if s['id'] in store_ids)}")
    if _uses_table(sql, "store_team") and "'owner'" not in sql.lower():
        # store_team lists employees only. Say so, the Users page counts the owner in every store.
        notes.append(words[3])
    return f"({'. '.join(notes)})" if notes else ""


def _sentence(question: str, table: str, total: int, has_table: bool, note: str, language: Language) -> str:
    """The answer in words. Empty when the model fails or uses a number that is not in the data."""
    shown = "The table is shown below your text." if has_table else "Your text is the whole answer."
    prompt = (
        f"Answer in: {LANGUAGE_NAME[language]}\nQuestion: {question}\n{shown}\n"
        f"Covers: {note or '-'}\nRows ({total} in total):\n{table}\n\n"
        f"Write your answer in {LANGUAGE_NAME[language]}."  # last, so the English rows do not win
    )
    try:
        text = ask("small", load_prompt("answer"), prompt)
    except Exception:  # the data is already there: show it without the sentence
        log.warning("no answer sentence", exc_info=True)
        return ""
    # The table is added by write_answer. Some replies repeat it.
    text = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("|")).strip()
    known = {n.replace(",", "") for n in _NUMBER.findall(f"{table} {question} {note} {total}")}
    return text if all(n.replace(",", "") in known for n in _NUMBER.findall(text)) else ""


def write_answer(
    question: str,
    sql: str,
    columns: list[str],
    rows: list[tuple],
    user: UserInfo,
    store_ids: list[int],
    language: Language,
) -> str:
    note = assumptions(sql, user, store_ids, language)
    if not rows or all(value is None for row in rows for value in row):
        return "\n".join(filter(None, [say("empty", language), note]))

    # Ids mean nothing to the reader.
    keep = [i for i, c in enumerate(columns) if c != "id" and not c.endswith("_id")] or list(range(len(columns)))
    columns = [columns[i] for i in keep]
    body = [[format_value(columns[n], row[i]) for n, i in enumerate(keep)] for row in rows]
    # Joins can repeat a row (same product, same store, same values). Rows that differ, such as other stores, stay.
    body = [list(line) for line in dict.fromkeys(tuple(line) for line in body)]

    table = _table(columns, body[:SHOWN_ROWS])
    # One row with one or two values is said in words only.
    short = len(body) == 1 and (len(columns) == 1 or (len(columns) == 2 and isinstance(rows[0][keep[0]], str)))
    sentence = _sentence(question, table, len(body), not short, note, language)
    if short:
        value = body[0][-1]
        sentence = _LEAD_IN.sub("", sentence)  # no list follows
        if value in sentence and len(sentence.split()) > len(value.split()) + 1:  # not just the bare value
            text = sentence
        elif len(columns) == 1:
            text = f"{label(columns[0])}: **{value}**"
        else:
            text = f"{body[0][0]}, {label(columns[1]).lower()}: **{value}**"
    else:
        text = f"{sentence or say('list', language, str(len(body)))}\n\n{table}"
        if len(body) > SHOWN_ROWS:
            text += f"\n{SHOWN_ROWS} / {len(body)}"
    return "\n".join(filter(None, [text, note]))
