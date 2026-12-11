# Decisions

Where the specification left a choice, the simplest option was taken.

## Business

- **No customer login.** Store users make the bill at the counter and pick the customer by phone, add a new one, or use walk-in.
- **Prices are set on the server** from the pricebook. Prices sent by the browser are ignored.
- **One sale location per store.** Billing takes stock only from there. Moving goods from the godown to the shelf takes two entries: `transfer_out` and `transfer_in`.
- **Balance = sum of credit bills.** Payments against udhaar cannot be recorded yet, so a balance only goes down when a bill is cancelled.
- **Reorder level is per organization**, not per store. Per-store levels are a possible later change.
- **Low stock is defined once**, in the view `store_stock`: total over all locations of a store below the reorder level. A product belongs to a store when it has a price or an inventory row there. The pages and the assistant use the same view.
- **Deleting a product hides it.** Old bills still need it.
- **A new store starts with** three pricebooks, two locations and a bill counter.
- **Only the owner manages users**, as in the role table. The API list in the specification said admin.

## What staff can see

- The Billing page shows a customer's udhaar, because staff must decide whether to give more. The assistant does not show balances to staff.
- In the assistant, owners and admins see every customer of the business with the name of the home store, also when an admin has only one store. Staff see only customers of their own stores. The Customers and Billing pages still find every customer, because a customer may buy in any store.
- The assistant tells staff quantities sold, but no money. For bills that staff cannot open on the Billing page it hides the bill number and customer.
- Staff may see prices and may see quantities, but `sql_guard` refuses a query that uses both tables, because the product of the two is revenue.

## Assistant

- **Groq was added as a provider** because it has a free tier: `openai/gpt-oss-20b` for small steps and `openai/gpt-oss-120b` for SQL. Embeddings run locally.
- **Conversations are kept in memory.** A backend restart forgets them. Questions and answers stay in `ai_chat_logs`. Run one backend process, or move to the Postgres checkpointer.
- **Dates are calculated in Python** and given to the model, which is less error-prone than letting it calculate.
- **Table selection always runs**, because the free tier limits tokens per minute and a short prompt helps.
- **The thresholds** (0.60 and 0.05) are the ones from the specification.
- **The three demo agents use mock data.** Weather can use Open-Meteo (`USE_REAL_WEATHER=true`) and search can use Tavily (`TAVILY_API_KEY`). Flights are always mock.

## Technical

- **Two kinds of "today".** `SEED_TODAY` is for seed, tests and evals. The running app uses the real date, or `APP_TODAY` when set.
- **Ports 5442, 8010 and 5183**, so the project runs beside others that use the defaults.
- **`127.0.0.1` instead of `localhost`**, because Windows tries IPv6 first and each connection waited.
- **Separate databases for tests and evals**, so they never touch demo data.
- **The login is kept in `sessionStorage`**, so an owner window and a staff window can be open side by side in one browser.
- **`02_security.sql` runs after `04_billing.sql`**, because the views need the billing columns. There is no `03_seed.sql`: `seed.py` generates the data.
- **`make.cmd`** repeats the Makefile for Windows, where `make` is usually missing. Change both together.
- **`bcrypt` stays at 4.0.1**, the version this project was tested with together with `passlib`.
