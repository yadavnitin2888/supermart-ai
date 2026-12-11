"""The catalog, SQL examples and golden data must fit the real database and each other."""

import json
from pathlib import Path

import pytest

from app.ai.agents.db_agent.catalog import load_catalog, relationships, visible_columns
from app.ai.agents.db_agent.executor import execute
from app.ai.agents.db_agent.sql_generator import fill, load_examples, placeholders, retrieve_examples
from app.ai.agents.db_agent.sql_guard import guard_sql
from app.ai.service import user_info

BACKEND = Path(__file__).resolve().parents[1]


def golden(name: str) -> list[dict]:
    lines = (BACKEND / "evals" / "golden" / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


@pytest.mark.parametrize(("schema", "role"), [("ai_admin", "owner"), ("ai_staff", "staff")])
def test_catalog_matches_the_ai_views_exactly(superuser, schema, role):
    found = superuser.execute(
        "SELECT table_name, array_agg(column_name::text) FROM information_schema.columns WHERE table_schema = %s "
        "GROUP BY table_name",
        (schema,),
    )
    views = {table: set(columns) for table, columns in found}
    described = {table: set(visible_columns(table, role)) for table in load_catalog()["tables"]}
    assert described == views


def test_every_table_is_fully_described():
    for name, table in load_catalog()["tables"].items():
        assert table["description"] and table["grain"] and table["use_for"], name
        assert 5 <= len(table["sample_questions"]) <= 8, name
    everything = list(load_catalog()["tables"])
    assert len(relationships(everything)) == len(load_catalog()["relationships"])
    for relation in load_catalog()["relationships"]:
        for side in relation.split("="):
            table, column = side.strip().split(".")
            assert column in load_catalog()["tables"][table]["columns"], relation


def test_every_sql_example_runs(context):
    user = user_info(context("owner@sharma.test"))
    stores = [s["id"] for s in user["stores"]]
    for question, sql in load_examples().items():
        query = fill(sql, placeholders(user, stores))
        assert "{" not in query, question
        columns, _ = execute(guard_sql(query, "owner"), user, stores)
        assert columns, question


def test_staff_examples_are_allowed_for_staff(context):
    user = user_info(context("staff.snacks@sharma.test"))
    stores = [s["id"] for s in user["stores"]]
    for question in retrieve_examples("sales", "staff", count=100):
        execute(guard_sql(fill(load_examples()[question], placeholders(user, stores)), "staff"), user, stores)


def test_no_golden_question_leaks_into_the_examples():
    tested = {c["input"].strip().lower() for name in ("intent", "db") for c in golden(name)}
    examples = {q.strip().lower() for q in load_examples()}
    assert not tested & examples
    routes = json.loads((BACKEND / "app/ai/router/semantic_routes.json").read_text(encoding="utf-8"))
    assert not {c["input"].strip().lower() for c in golden("intent")} & {
        text.strip().lower() for texts in routes.values() for text in texts
    }
    assert all(len(texts) >= 25 for texts in routes.values())


def test_golden_sets_are_large_enough_and_their_sql_runs(context, store_ids):
    assert len(golden("intent")) >= 60 and len(golden("db")) >= 52 and len(load_examples()) >= 38
    for case in golden("db"):
        if "reference_sql" in case:
            user = user_info(context(case["metadata"]["user_email"]))
            execute(guard_sql(case["reference_sql"], user["role"]), user, [s["id"] for s in user["stores"]])
