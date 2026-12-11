# SuperMart AI

Store management for owners with one or more shops: products, pricebooks, inventory, customers, counter billing, sales dashboard, and an AI assistant that answers questions about the store's data in English, Hindi and Hinglish.

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): how it works
- [docs/DECISIONS.md](docs/DECISIONS.md): choices and limits
- [docs/DEMO_CHECKLIST.md](docs/DEMO_CHECKLIST.md) and [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md): showing it to a client

## Setup

You need Docker, Python 3.11+ and Node 20+. From the project folder:

```powershell
copy .env.example .env                                        # then edit it, see below
python -m venv backend/.venv
backend/.venv/Scripts/python -m pip install -r backend/requirements.txt
npm --prefix frontend install
.\make demo                                                   # database, vectors, demo data
.\make backend                                                # terminal 1, port 8010
.\make frontend                                               # terminal 2, http://127.0.0.1:5183
```

On Linux and macOS use `cp`, `backend/.venv/bin/python` and `make` instead of `.\make`. The first `make demo` downloads the embedding model (about 470 MB).

In `.env`:

- Change `APP_DB_PASS`, `AI_DB_PASS` and `JWT_SECRET`.
- Set `GROQ_API_KEY`. A free key from https://console.groq.com/keys is enough. Restart the backend afterwards. Without a key everything except the chat works, and the chat says "AI not configured".
- To use another provider, set `LLM_PROVIDER` to `openrouter`, `anthropic` or `openai`, its key, and both `LLM_*_MODEL` names.
- `LLM_FALLBACK_PROVIDER` (with its key and `LLM_FALLBACK_*_MODEL` names) gets the same call when the main provider fails, for example on a rate limit. Leave it empty for no fallback.

## Logins

| Email | Password | Role | Stores |
| --- | --- | --- | --- |
| `owner@sharma.test` | `Owner@123` | owner | all three Sharma stores |
| `admin.dairy@sharma.test` | `Admin@123` | admin | Sharma Dairy |
| `admin.multi@sharma.test` | `Admin@123` | admin | Snacks Corner, Liquor Point |
| `staff.snacks@sharma.test` | `Staff@123` | staff | Snacks Corner |
| `staff.liquor@sharma.test` | `Staff@123` | staff | Liquor Point |
| `owner@gupta.test` | `Owner@123` | owner | another business, to prove isolation |

With `VITE_DEMO_MODE=true` the login page shows three of them as buttons. Turn it off for real use.

## Commands

| Command | What it does |
| --- | --- |
| `make db-up` | start PostgreSQL |
| `make db-reset` | recreate the schema and seed it, with `SEED_TODAY` as today |
| `make demo-reset` | the same, with the real date as today. Run it before every demo |
| `make demo` | `db-up`, `build-vectors`, `demo-reset` |
| `make build-vectors` | encode the routing and SQL examples |
| `make backend`, `make frontend` | run the app |
| `make test` | lint, backend tests, frontend build |
| `make eval` | golden questions against the real LLM |
| `make all` | `db-reset`, `build-vectors`, `test`, `eval` |

`db-reset`, `demo-reset`, `demo` and `all` **delete everything in the `supermart` database**. Tests and evals use their own databases (`supermart_test`, `supermart_eval`).

After `make db-reset` the sales end on `SEED_TODAY`. Set `APP_TODAY` to the same date, or use `make demo-reset`, so that "today" is not empty.

To add billing to an existing database without losing data, run `python ../db/seed.py --migrate` in `backend/` with the virtual environment's Python.

## Teaching the assistant

Run `make test` after each of these. The tests check that examples run and that the catalog matches the database.

**A question goes to the wrong agent.** Add a similar question to the right intent in `backend/app/ai/router/semantic_routes.json`, then `make build-vectors`.

**The SQL is wrong for a kind of question.** Add a verified pair to `backend/app/ai/agents/db_agent/sql_examples.json`, then `make build-vectors`. Use placeholders such as `{today}` and `{default_pricebook_ids}` instead of fixed dates and ids; `date_ranges()` and `placeholders()` in `sql_generator.py` list them. Do not copy a golden question: a test fails if you do.

**A word is not understood** ("chaas"). Add it to `value_aliases` in `backend/app/ai/agents/db_agent/schema_catalog.yaml`. The counter search uses the same list.

**A new table.**

1. Create it in `db/01_schema.sql` with `org_id`, and `store_id` if it belongs to a store.
2. In `db/02_security.sql` add its RLS policy, its views in `ai_admin` and `ai_staff`, and the grants.
3. Describe it in `schema_catalog.yaml`: description, grain, use_for, 5 to 8 sample questions, columns, relationships, rules. Start a column's text with `[sensitive]` to hide it from staff.
4. If it is useless without another table, add that to `expand_tables()` in `catalog.py`.
5. Add SQL examples and golden cases, then `make db-reset build-vectors test`. With `.\make` run the three one by one.

## Evals

`make eval` needs an LLM key. It checks 65 routing questions and 81 database questions from `backend/evals/golden/`, comparing the result rows with a reference query run as the same user. It then makes a bill through the API and asks about it. It fails below 90% per suite or on any critical case, and writes `backend/evals/report.md`.

Run parts of it in `backend/` with the virtual environment's Python:

```
python -m evals.run_eval --only intent
python -m evals.run_eval --id DB-017 DB-042     # with SQL and answer
python -m evals.run_eval --fresh                # ignore saved replies
```

LLM replies are saved in `evals/.llm_cache`. When the free tier's daily limit stops a run, start it again later and it continues from there.
