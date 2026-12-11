"""Loads schema_catalog.yaml and renders the parts a prompt needs for one role."""

import re
from functools import lru_cache
from pathlib import Path

import yaml

SENSITIVE = "[sensitive]"


@lru_cache
def load_catalog() -> dict:
    return yaml.safe_load(Path(__file__).with_name("schema_catalog.yaml").read_text(encoding="utf-8"))


def visible_columns(table: str, role: str) -> dict[str, str]:
    columns = load_catalog()["tables"][table]["columns"]
    return {
        name: str(meaning).removeprefix(SENSITIVE).strip()
        for name, meaning in columns.items()
        if role != "staff" or not str(meaning).startswith(SENSITIVE)
    }


@lru_cache
def staff_hidden_columns() -> frozenset[str]:
    """Column names staff may not use anywhere. 'created_at' and similar shared names are left to the views."""
    hidden, shown = set(), set()
    for table in load_catalog()["tables"].values():
        for name, meaning in table["columns"].items():
            (hidden if str(meaning).startswith(SENSITIVE) else shown).add(name)
    return frozenset(hidden - shown)


def describe_tables() -> str:
    """Short list of all tables for the table selector."""
    return "\n".join(
        f"- {name}: {table['description']} Use for: {table['use_for']}. "
        f"Asked like: {'; '.join(table['sample_questions'][:3])}"
        for name, table in load_catalog()["tables"].items()
    )


def describe_schema(tables: list[str], role: str) -> str:
    catalog = load_catalog()
    parts = []
    for name in tables:
        table = catalog["tables"][name]
        columns = "\n".join(f"  {c}: {meaning}" for c, meaning in visible_columns(name, role).items())
        parts.append(f"{name} -- {table['description']} ({table['grain']})\n{columns}")
    return "\n".join(parts)


def relationships(tables: list[str]) -> list[str]:
    chosen = set(tables)
    return [
        rel
        for rel in load_catalog()["relationships"]
        if {side.strip().split(".")[0] for side in rel.split("=")} <= chosen
    ]


def rules(tables: list[str], role: str) -> list[str]:
    is_staff = role == "staff"
    return [
        r["rule"]
        for r in load_catalog()["business_rules"]
        if set(r["tables"]) & set(tables) and not r.get("staff_only" if not is_staff else "sensitive", False)
    ]


def expand_tables(tables: list[str]) -> list[str]:
    """Add the tables that the chosen ones cannot be read without (names, bill status, pricebook)."""
    needs = {
        "order_items": ["sales_orders", "products"],
        "pricebook_items": ["pricebooks", "products", "stores"],
        "store_stock": ["products", "stores"],
        "inventory": ["products", "locations", "stores"],
        "inventory_movements": ["products", "locations"],
        "sales_orders": ["stores"],
        "categories": ["products"],
        "store_team": ["users", "stores"],
    }
    chosen = [t for t in dict.fromkeys(tables) if t in load_catalog()["tables"]]
    for table in chosen:  # the list grows while iterating, so needs are followed transitively
        chosen.extend(extra for extra in needs.get(table, []) if extra not in chosen)
    return chosen


@lru_cache
def _alias_pattern() -> tuple[re.Pattern, dict[str, str]]:
    aliases = {k.lower(): v for k, v in load_catalog()["value_aliases"].items()}
    longest_first = sorted(aliases, key=len, reverse=True)
    # \b does not work after Devanagari vowel signs, so check for neighbouring word characters instead.
    word = r"[\wऀ-ॿ]"
    pattern = rf"(?<!{word})(?:{'|'.join(map(re.escape, longest_first))})(?!{word})"
    return re.compile(pattern, re.IGNORECASE), aliases


def apply_aliases(text: str) -> str:
    pattern, aliases = _alias_pattern()
    return pattern.sub(lambda m: aliases[m.group().lower()], text)
