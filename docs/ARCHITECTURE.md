# Architecture

```mermaid
flowchart LR
    UI[React app] -->|JWT + X-Store-Id| API[FastAPI]
    API -->|app_rw, RLS| DB[(PostgreSQL)]
    API --> G[LangGraph assistant]
    G -->|ai_readonly, read-only, role views, RLS| DB
    G --> E[Embedding model, local]
    G --> L[LLM: Groq, Anthropic or OpenAI]
```

## Data isolation

An organization is a tenant and has one or more stores. Isolation is enforced by PostgreSQL, not by prompts or by `WHERE` clauses in the code.

1. The JWT gives user, organization and role. The allowed stores come from the database (cached for 60 seconds).
2. `X-Store-Id` is one store or `all`. A store that is not allowed gives 403. The header can only narrow the scope.
3. Every transaction sets `app.org_id`, `app.store_ids`, `app.user_id`, `app.role` and `app.today`. Row Level Security policies on every business table read them. Without them no row is visible.
4. Foreign keys include `org_id` or `store_id`, so a row cannot point to another tenant's row.

SQL written by the AI has four more limits. It must pass `sql_guard`. It runs as `ai_readonly` in a read-only transaction with a 5-second timeout. It sees only the views in `ai_admin` or `ai_staff`. For staff the sensitive columns are missing from the views and not granted on the tables.

## Main graph

```mermaid
flowchart TD
    S([question]) --> C[classify_intent]
    C --> W[weather_agent, demo]
    C --> I[internet_agent, demo]
    C --> F[flight_agent, demo]
    C --> D[database_agent]
    C --> H[help: explains words and the app, no data]
    C --> T[smalltalk]
    C --> Q[clarify]
    W & I & F & D & H & T & Q --> M[combine]
    M --> E([answer])
```

`classify_intent` compares the question with the examples in `semantic_routes.json`. It uses the best intent without an LLM when the score is at least `ROUTE_THRESHOLD` and 0.05 ahead of the next intent. Otherwise, or when a question has several parts ("sales batao aur gold ka rate"), the small model decides. Several intents run in parallel and `combine` merges them.

If the previous reply asked something ("which Coke?", "which city?"), the next message completes that question and skips routing.

## Database agent

```mermaid
flowchart TD
    A[select_tables, small LLM] -->|write request, or money asked by staff| X([refuse])
    A --> B[match_values, Python]
    B -->|several matches| Y([buttons to choose])
    B -->|not found or no access| Z([say so])
    B --> C[retrieve_examples, vectors]
    C --> D[generate_sql, large LLM]
    D --> E[guard_sql, sqlglot]
    E -->|invalid, first time| D
    E -->|forbidden| X
    E --> F[execute, ai_readonly]
    F -->|SQL error, first time| D
    F --> G[write_answer]
```

- `select_tables` picks tables, extracts the names in the question and turns a follow-up into a full question. `expand_tables` adds the tables needed for joins.
- `match_values` turns names into ids from the user's own data, and store names into the scope. A store of the same business that the user may not see gives "no access".
- `generate_sql` gets only the chosen tables, the rules for them, the matched ids, ready-made dates and the 3 most similar examples.
- `write_answer` lets the small model say the answer in a sentence and puts the table below it. A sentence with a number that is not in the data is dropped and a template is used.

## One question, step by step

"aaj snacks store mein kitne bill bane?" asked by the owner with "All my stores" selected:

1. `POST /api/chat` with the JWT, `X-Store-Id: all` and a thread id. `auth/context.py` builds the verified context.
2. `ai/service.py` collects the user's stores and default pricebooks and starts the graph. The conversation key contains the user id.
3. `router/intent.py` routes the question to `database`.
4. `table_selector.py` returns `sales_orders` and the entity "snacks store".
5. `value_matcher.py` narrows the scope to Sharma Snacks Corner.
6. `sql_generator.py` adds similar examples and today's date and gets a SELECT from the large model.
7. `sql_guard.py` checks it and adds `LIMIT 200`.
8. `executor.py` runs it with `app.store_ids` set to that one store, so RLS counts only its bills even without a store filter.
9. `answerer.py` writes the answer from the rows.
10. `service.py` saves a row in `ai_chat_logs` and returns the answer. Owners and admins also get the SQL and timings.

## Which file is used when

| When | Files |
| --- | --- |
| Setup | `db/01_schema.sql`, `04_billing.sql`, `02_security.sql` (in this order), `db/seed.py`, `db/seed_data.py` |
| Build (`make build-vectors`) | `semantic_routes.json` and `build_vectors.py` make `router/vectors/routes.npz`; `sql_examples.json` and `build_example_vectors.py` make `db_agent/vectors/sql_examples.npz`. Only new texts are encoded |
| Startup | `main.py`, `config.py` (`.env`). With an LLM key the embedding model and route vectors load in the background |
| First use, then kept | prompts, `schema_catalog.yaml`, `sql_examples.json`. The `.npz` files reload when they change. Restart the backend after editing prompts or the catalog |
| Every request | `auth/context.py`, `db.py`, one file in `api/`. Bills are made in `billing.py` |
| Every chat question | `ai/service.py`, `graph.py`, `router/intent.py`, then the chosen agent |
| Tests and evals only | `backend/tests/`, `backend/evals/` |

## Billing

`billing.py` makes a bill in one transaction: next number from `bill_counters` (row lock, so there are no gaps or duplicates), prices from the pricebook, stock check at the sale location, order, items, stock movements, and the balance for udhaar. If any step fails nothing is written. The same `Idempotency-Key` returns the bill that already exists.
