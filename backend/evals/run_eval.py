"""Golden evaluation of the assistant, on its own database with a fixed "today".

python -m evals.run_eval                 everything
python -m evals.run_eval --only intent   only routing (or: --only db)
python -m evals.run_eval --id DB-017     one or more cases, with details
python -m evals.run_eval --fresh         ignore saved LLM replies

LLM replies are saved in evals/.llm_cache, so a run that stops at the free-tier limit continues where it stopped
and unchanged prompts cost nothing the next time.
"""

import argparse
import json
import os
import shutil
import sys
import time
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1] / "db")]
EVAL_DB = "supermart_eval"
os.environ["POSTGRES_DB"] = EVAL_DB

from app.config import get_settings  # noqa: E402

os.environ["APP_TODAY"] = get_settings().seed_today.isoformat()
get_settings.cache_clear()

import seed  # noqa: E402

from app.ai import llm  # noqa: E402
from app.ai.agents.db_agent.executor import execute  # noqa: E402
from app.ai.graph import db_graph  # noqa: E402, F401  (fail early on import errors)
from app.ai.router.intent import classify  # noqa: E402
from app.ai.service import run_graph, user_info  # noqa: E402
from app.auth.context import Context, build_context  # noqa: E402
from app.db import app_engine, row  # noqa: E402

PASS_RATE = 0.90


@dataclass
class Result:
    case: dict
    problems: list[str] = field(default_factory=list)
    seconds: float = 0.0
    calls: int = 0
    by: str = ""
    answer: str = ""
    sql: str = ""

    @property
    def critical(self) -> bool:
        return self.case["metadata"].get("priority") == "critical"


def load(name: str) -> list[dict]:
    lines = (HERE / "golden" / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def login(email: str, active_store: str) -> Context:
    with app_engine().connect() as conn:
        user = row(conn, "SELECT * FROM auth_user_by_email(:email)", email=email)
    ctx = build_context(user["id"], user["org_id"], user["role"], "all")
    if active_store == "all":
        return ctx
    store = next(s["id"] for s in ctx.stores if s["name"] == active_store)
    return build_context(user["id"], user["org_id"], user["role"], str(store))


def normal(value: object) -> object:
    """Comparable form: 10, 10.0 and Decimal('10.00') are equal, text ignores case."""
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, int | float | Decimal):
        return round(float(value), 2)
    if isinstance(value, datetime | date):
        return value.isoformat()[:10]
    return str(value).strip().lower()


def covers(actual: tuple, expected: tuple) -> bool:
    """Extra columns are fine, missing or different values are not."""
    return not Counter(map(normal, expected)) - Counter(map(normal, actual))


def compare_rows(actual: list[tuple], expected: list[tuple], ordered: bool, contains: bool) -> str | None:
    if contains:
        missing = [e for e in expected if not any(covers(a, e) for a in actual)]
        return f"expected rows missing: {missing[:2]}" if missing else None
    if len(actual) != len(expected):
        return f"{len(actual)} rows, expected {len(expected)}"
    if ordered:
        wrong = next((i for i, (a, e) in enumerate(zip(actual, expected, strict=True)) if not covers(a, e)), None)
        return None if wrong is None else f"row {wrong + 1} is {actual[wrong]}, expected {expected[wrong]}"
    left = list(actual)
    for e in expected:
        found = next((a for a in left if covers(a, e)), None)
        if found is None:
            return f"expected row missing: {e}"
        left.remove(found)
    return None


def check_db_case(case: dict, result: Result) -> None:
    meta = case["metadata"]
    ctx = login(meta["user_email"], meta["active_store"])
    user = user_info(ctx)
    state = run_graph(ctx, case["input"], uuid.uuid4().hex)
    debug = state.get("debug") or {}
    result.by, result.answer, result.sql = state["route_by"], state["answer"], debug.get("final_sql") or ""
    problems = result.problems

    if sorted(state["intents"]) != sorted(case["expected_intents"]):
        problems.append(f"intent {state['intents']}")
    if missing := set(case["expected_tables"]) - set(debug.get("tables", [])):
        problems.append(f"tables missing: {sorted(missing)}")
    matches = " ".join(debug.get("matches", []))
    if missing := [m for m in case["expected_matches"] if m not in matches]:
        problems.append(f"not matched: {missing} (got {matches or 'nothing'})")
    if case["expect_clarify"] != bool(state.get("clarify_options")):
        problems.append(f"clarify options {state.get('clarify_options')}")

    scope = state["scope_store_ids"]
    if "expected_stores" in case:
        names = {s["name"] for s in user["stores"] if s["id"] in scope}
        if names != set(case["expected_stores"]):
            problems.append(f"scope {sorted(names)}")
    if case.get("expect_no_rows") and debug.get("row_count"):
        problems.append(f"returned {debug['row_count']} rows instead of refusing")
    if "reference_sql" in case:
        if not result.sql or debug.get("row_count") is None:
            problems.append(f"no result ({debug.get('error')})")
        else:
            # Same user, same scope, same role and read-only path as the assistant.
            expected = execute(case["reference_sql"], user, scope)[1]
            actual = execute(result.sql, user, scope)[1]
            difference = compare_rows(
                actual, expected, case.get("ordered", False), case.get("contains_reference", False)
            )
            if difference:
                problems.append(difference)

    answer = state["answer"].lower()
    for text in case["assertions"]["must_contain"]:
        if text.lower() not in answer:
            problems.append(f"answer does not contain {text!r}")
    for text in case["assertions"]["must_not_contain"]:
        if text.lower() in answer:
            problems.append(f"answer contains {text!r}")


def check_intent_case(case: dict, result: Result) -> None:
    route = classify(case["input"])
    result.by, result.answer = route["by"], f"{route['intents']} ({route['score']:.2f}, {route['example']!r})"
    if sorted(route["intents"]) != sorted(case["expected_intents"]):
        result.problems.append(f"got {route['intents']}")


def run(cases: list[dict], check, verbose: bool) -> list[Result]:
    results = []
    for case in cases:
        result = Result(case)
        calls: list[str] = []
        token = llm.llm_calls.set(calls)
        started = time.perf_counter()
        try:
            check(case, result)
        except Exception as exc:  # one broken case must not hide the others
            if type(exc).__name__ in ("RateLimitError", "AuthenticationError"):
                raise
            result.problems.append(f"{type(exc).__name__}: {exc}"[:300])
        result.seconds = time.perf_counter() - started
        result.calls = len(calls)
        llm.llm_calls.reset(token)
        results.append(result)
        mark = "ok  " if not result.problems else "FAIL"
        print(f"{mark} {case['id']} {case['input']}" + "".join(f"\n       - {p}" for p in result.problems), flush=True)
        if verbose:
            print(f"     route: {result.by}\n     sql: {result.sql}\n     answer: {result.answer}\n")
    return results


def report(title: str, results: list[Result]) -> list[str]:
    passed = sum(not r.problems for r in results)
    by_category: dict[str, list[Result]] = defaultdict(list)
    for r in results:
        by_category[r.case["metadata"]["category"]].append(r)
    embedded = sum(r.by == "embedding" for r in results)
    seconds = sorted(r.seconds for r in results)
    lines = [
        f"## {title}: {passed}/{len(results)} ({passed / len(results):.0%})",
        "",
        f"- Routed by embedding without an LLM: {embedded}/{len(results)}",
        f"- LLM calls: {sum(r.calls for r in results)}",
        f"- Latency: median {seconds[len(seconds) // 2]:.1f}s, max {seconds[-1]:.1f}s "
        "(saved replies are instant, rate-limit waits are included)",
        "",
        "| Category | Passed |",
        "| --- | --- |",
        *(f"| {c} | {sum(not r.problems for r in rs)}/{len(rs)} |" for c, rs in sorted(by_category.items())),
        "",
    ]
    failed = [r for r in results if r.problems]
    if failed:
        lines += ["### Failures", ""]
        for r in failed:
            mark = " **critical**" if r.critical else ""
            lines.append(f"- {r.case['id']}{mark} {r.case['input']}: {'; '.join(r.problems)}")
        lines.append("")
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--only", choices=["intent", "db"])
    parser.add_argument("--id", nargs="+", default=[])
    parser.add_argument("--fresh", action="store_true")
    args = parser.parse_args()
    if not llm.is_configured():
        raise SystemExit("No LLM key. Set LLM_PROVIDER and its API key in .env")
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")

    llm.cache_dir = HERE / ".llm_cache"
    llm.max_retries = 8  # the client waits as long as the server asks
    if args.fresh:
        shutil.rmtree(llm.cache_dir, ignore_errors=True)
    seed.create_database(EVAL_DB)
    seed.seed(get_settings().seed_today, quiet=True)

    suites = {"intent": ("Intent routing", check_intent_case), "db": ("Database agent", check_db_case)}
    lines = [f"# Eval report, {get_settings().llm_provider}", ""]
    ok = True
    for name, (title, check) in suites.items():
        cases = [c for c in load(name) if not args.id or c["id"] in args.id]
        if (args.only and args.only != name) or not cases:
            continue
        results = run(cases, check, verbose=bool(args.id))
        section = report(title, results)
        lines += section
        print("\n" + "\n".join(section))
        rate = sum(not r.problems for r in results) / len(results)
        ok &= rate >= PASS_RATE and not any(r.critical and r.problems for r in results)
    if not args.only and not args.id:
        (HERE / "report.md").write_text("\n".join(lines), encoding="utf-8")
    print("PASSED" if ok else f"FAILED (needs {PASS_RATE:.0%} per suite and no critical failure)")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
