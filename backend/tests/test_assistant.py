"""The assistant without a real model: name matching, answers, and the whole graph with scripted replies."""

import json
import uuid
from decimal import Decimal

import pytest

from app.ai import llm, service
from app.ai.agents.db_agent.answerer import assumptions, format_value, write_answer
from app.ai.agents.db_agent.catalog import apply_aliases
from app.ai.agents.db_agent.value_matcher import match_values
from app.ai.language import detect
from app.ai.service import user_info

OWNER = "owner@sharma.test"
DAIRY = "admin.dairy@sharma.test"
SNACKS = "staff.snacks@sharma.test"


def entity(kind: str, text: str) -> dict:
    return {"type": kind, "text": text}


@pytest.mark.parametrize(
    ("question", "kind", "text", "expected"),
    [
        ("Coke 500ml ka price", "product", "Coke 500ml", "Coca-Cola 500ml"),
        ("coke 500 ml ka price", "product", "coke 500 ml", "Coca-Cola 500ml"),
        ("coca cola 1 litre", "product", "coca cola 1 litre", "Coca-Cola 1L"),
        ("thums up ka stock", "product", "thums up", "Thums Up 750ml"),
        ("Haldiram Bhujia kitna hai", "product", "Haldiram Bhujia", "Haldiram Bhujia 200g"),
        ("aaj Amul Taaza kitna bika", "product", "Amul Taaza", "Amul Taaza Milk 1L"),
        ("kingfishr premium", "product", "kingfishr premium", "Kingfisher Premium Beer 650ml"),
        ("doodh kitna bacha hai", "product", "doodh", "Milk"),
        ("दूध कितना बचा है", "category", "दूध", "Milk"),
        ("beers ka stock", "category", "beers", "Beer"),
        ("Amul ke kitne products hain", "product", "Amul", "Amul"),
        ("Ramesh ka udhaar", "customer", "Ramesh", "Ramesh Patil"),
        ("Ramesh bhai ka udhaar", "customer", "Ramesh bhai", "Ramesh Patil"),
        ("Sneha ne kitne bill banaye", "customer", "Sneha", "Sneha More"),
    ],
)
def test_one_match(context, question, kind, text, expected):
    result = match_values(question, [entity(kind, text)], user_info(context(OWNER)))
    assert result.problem is None and [m.name for m in result.matches] == [expected]


def test_several_matches_and_no_match(context):
    user = user_info(context(OWNER))
    coke = match_values("Coke ka price", [entity("product", "Coke")], user)
    assert coke.problem == "which_one" and coke.options == ["Coca-Cola 1L", "Coca-Cola 500ml"]
    suresh = match_values("Suresh ka udhaar", [entity("customer", "Suresh")], user)
    assert suresh.options == ["Suresh Bhosale", "Suresh Gaikwad"]
    assert match_values("Nutella hai kya", [entity("product", "Nutella")], user).problem == "not_found"
    # Aashirvaad Atta exists only in the other organization.
    assert match_values("atta ka price", [entity("product", "atta")], user).problem == "not_found"
    # Invented by the model, not in the question.
    assert match_values("low stock", [entity("product", "Nutella")], user).problem is None


def test_phone_and_bill_number_need_no_model(context):
    user = user_info(context(OWNER))
    assert match_values("98765 43210 ne kya liya", [], user).matches[0].name == "Ramesh Patil"
    assert match_values("bill dai-000123 dikhao", [], user).matches[0].name == "DAI-000123"
    dairy = user_info(context(DAIRY))
    assert match_values("bill SNA-000010 dikhao", [], dairy).problem == "not_found"


@pytest.mark.parametrize(
    ("email", "active", "question", "entities", "expected"),
    [
        (OWNER, "all", "low stock", [], {"liquor", "snacks", "dairy"}),
        (OWNER, "dairy", "low stock", [], {"dairy"}),
        (OWNER, "dairy", "liquor store mein low stock", [], {"liquor"}),
        (OWNER, "dairy", "daru wale store ka stock", [], {"liquor"}),
        (OWNER, "all", "Thums Up ka price snacks aur liquor store mein", [], {"snacks", "liquor"}),
        (OWNER, "all", "sales of Snacks Corner", [], {"snacks"}),
        (OWNER, "all", "milk shop stock", [entity("store", "milk shop")], {"dairy"}),
        (OWNER, "dairy", "saare stores ki sales", [entity("store", "saare stores")], {"liquor", "snacks", "dairy"}),
        (OWNER, "dairy", "meri dukaan ki sales", [entity("store", "meri dukaan")], {"dairy"}),
        (
            OWNER,
            "all",
            "snacks category ka stock",
            [entity("category", "snacks category")],
            {"liquor", "snacks", "dairy"},
        ),
        ("admin.multi@sharma.test", "all", "all stores revenue", [], {"liquor", "snacks"}),
    ],
)
def test_store_scope(context, store_ids, email, active, question, entities, expected):
    user = user_info(context(email, store_ids.get(active, "all")))
    result = match_values(question, entities, user)
    assert result.problem is None
    assert set(result.scope_store_ids) == {store_ids[kind] for kind in expected}


def test_store_without_access_or_unknown(context):
    dairy = user_info(context(DAIRY))
    denied = match_values("snacks store ki sales", [], dairy)
    assert denied.problem == "no_access" and "Snacks" in denied.text and denied.scope_store_ids == []
    unknown = match_values("show Gupta Kirana sales", [entity("store", "Gupta Kirana")], dairy)
    assert unknown.problem == "not_found"


def test_formatting():
    assert format_value("revenue_rs", Decimal("1234567.5")) == "₹12,34,567.50"
    assert format_value("quantity", 1234) == "1,234"
    assert format_value("status", 2) == "blocked"
    assert apply_aliases("coke aur thums up") == "Coca-Cola aur Thums Up"
    assert [detect(t) for t in ("top products", "doodh kitna hai", "दूध")] == ["en", "hinglish", "hi"]


def test_answer_uses_templates_and_states_assumptions(context, fake_model):
    script, _ = fake_model
    script[:] = ["You made ₹9,99,999.00."]  # not in the data, so the template is used
    user = user_info(context(OWNER))
    stores = [s["id"] for s in user["stores"]]
    sql = "SELECT SUM(total_amount) FROM sales_orders WHERE order_date BETWEEN '2026-11-08' AND '2026-12-07'"
    text = write_answer("revenue", sql, ["revenue_rs"], [(Decimal("427152"),)], user, stores[:1], "en")
    assert "**₹4,27,152.00**" in text and "8 Nov 2026 – 7 Dec 2026" in text and "Sharma Liquor Point" in text
    assert "No records" in write_answer("x", sql, ["revenue_rs"], [(None,)], user, stores, "en")


def test_answer_drops_repeated_rows_but_keeps_other_stores(context, fake_model):
    script, _ = fake_model
    script[:] = ["**2** products cost more than ₹100."]
    user = user_info(context(OWNER))
    stores = [s["id"] for s in user["stores"]]
    rows = [
        ("Red Bull 250ml", "Sharma Snacks Corner", Decimal("125")),
        ("Red Bull 250ml", "Sharma Snacks Corner", Decimal("125")),
        ("Red Bull 250ml", "Sharma Liquor Point", Decimal("125")),
    ]
    sql = "SELECT p.name AS product, s.name AS store, pi.price AS price_rs FROM pricebook_items pi"
    text = write_answer("price above 100", sql, ["product", "store", "price_rs"], rows, user, stores, "en")
    assert text.count("Sharma Snacks Corner |") == 1 and text.count("Sharma Liquor Point |") == 1
    assert text.startswith("**2** products")


def test_store_team_answer_says_the_owner_is_not_counted(context):
    user = user_info(context(OWNER))
    stores = [s["id"] for s in user["stores"]]
    team = "SELECT COUNT(DISTINCT t.user_id) FROM store_team t JOIN users u ON u.id = t.user_id WHERE u.is_active"
    assert "Owner not counted" in assumptions(team, user, stores, "en")
    assert "Owner nahi gina gaya" in assumptions(team, user, stores, "hinglish")
    with_owner = team + " OR u.role = 'owner'"
    assert "Owner" not in assumptions(with_owner, user, stores, "en")
    assert "Owner" not in assumptions("SELECT COUNT(*) FROM users", user, stores, "en")


# The whole graph, with a scripted model ---------------------------------------------------------


@pytest.fixture
def fake_model(monkeypatch):
    """Replies in order. Records the prompts."""
    script: list = []
    prompts: list[str] = []

    def invoke(size, system, user, tool=None):
        prompts.append(user)
        reply = script.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if tool:
            return {"text": "", "args": reply}
        return {"text": reply if isinstance(reply, str) else json.dumps(reply), "args": None}

    monkeypatch.setattr(llm, "_invoke", invoke)
    monkeypatch.setattr(service, "is_configured", lambda: True)
    return script, prompts


def ask(api, message: str, thread: str) -> dict:
    response = api.post("/chat", {"message": message, "thread_id": thread})
    assert response.status_code == 200, response.text
    return response.json()


def test_stream_reports_graph_stages_then_the_reply_and_keeps_the_thread(login, fake_model, context):
    script, _ = fake_model
    api, thread = login(OWNER), uuid.uuid4().hex
    script[:] = [{"tables": ["pricebook_items"], "entities": [entity("product", "Coke")]}]
    response = api.post("/chat/stream", {"message": "Coke ka price", "thread_id": thread})
    assert response.status_code == 200 and response.headers["content-type"].startswith("application/x-ndjson")
    events = [json.loads(line) for line in response.text.splitlines()]
    stages = [e["stage"] for e in events if e["type"] == "stage"]
    # Only stages of nodes that really ran: the name had two matches, so no SQL was written.
    assert stages[:3] == ["understanding", "routing", "analyzing"] and "searching" in stages
    assert "writing_query" not in stages and "querying" not in stages
    assert events[-1]["type"] == "done" and events[-1]["reply"]["clarify_options"]

    threads = api.get("/chat/threads").json()
    assert threads[0]["thread_id"] == thread and threads[0]["title"] == "Coke ka price"
    turns = api.get(f"/chat/threads/{thread}").json()
    assert [t["question"] for t in turns] == ["Coke ka price"] and turns[0]["log_id"] == events[-1]["reply"]["log_id"]
    # The log is per user: another user can neither list nor open it.
    other = login(DAIRY)
    assert thread not in [t["thread_id"] for t in other.get("/chat/threads").json()]
    assert other.get(f"/chat/threads/{thread}").status_code == 404
    # After a restart the graph has no memory of the thread; the log gives the conversation back.
    past = service._past_messages(context(OWNER), thread)
    assert [m.type for m in past] == ["human", "ai"] and past[0].content == "Coke ka price"


def test_clarify_then_answer(login, fake_model, superuser):
    script, prompts = fake_model
    api, thread = login(OWNER), uuid.uuid4().hex
    picked = {"tables": ["pricebook_items"], "entities": [entity("product", "Coke")]}
    script[:] = [picked]
    first = ask(api, "Coke ka price", thread)
    assert first["clarify_options"] == ["Coca-Cola 1L", "Coca-Cola 500ml"]

    script[:] = [
        {"tables": ["pricebook_items"], "entities": [entity("product", "Coca-Cola 500ml")]},
        "SELECT s.name AS store, pi.price AS price_rs FROM pricebook_items pi JOIN stores s ON s.id = pi.store_id "
        "JOIN products p ON p.id = pi.product_id JOIN pricebooks b ON b.id = pi.pricebook_id "
        "WHERE p.name = 'Coca-Cola 500ml' AND b.is_default ORDER BY store",
    ]
    second = ask(api, "Coca-Cola 500ml", thread)
    assert "| Sharma Liquor Point | ₹44.00 |" in second["answer"]
    assert "| Sharma Snacks Corner | ₹40.00 |" in second["answer"]
    assert second["debug"]["route_by"] == "pending" and "LIMIT 200" in second["debug"]["final_sql"]

    question, final_sql, count = superuser.execute(
        "SELECT question, final_sql, row_count FROM ai_chat_logs WHERE id = %s", (second["log_id"],)
    ).fetchone()
    assert question == "Coca-Cola 500ml" and final_sql and count == 2
    assert api.post("/chat/feedback", {"log_id": second["log_id"], "value": 1}).status_code == 200
    assert login(DAIRY).post("/chat/feedback", {"log_id": second["log_id"], "value": -1}).status_code == 404


def test_sql_error_is_retried_once(login, fake_model):
    script, prompts = fake_model
    select = {"tables": ["stores"], "entities": []}
    script[:] = [select, "SELECT nam FROM stores", "SELECT name AS store FROM stores ORDER BY 1", "Here is the list:"]
    assert "Sharma Dairy" in ask(login(OWNER), "mere stores ki list dikhao", uuid.uuid4().hex)["answer"]
    assert "does not exist" in prompts[-2]
    script[:] = [select, "SELECT nam FROM stores", "SELECT nam FROM stores"]
    assert "jawab nahi" in ask(login(OWNER), "mere stores ki list dikhao", uuid.uuid4().hex)["answer"]
    assert script == []


def test_refusals_need_no_sql(login, fake_model):
    script, _ = fake_model
    staff, owner = login(SNACKS), login(OWNER)
    script[:] = [{"tables": ["sales_orders"], "entities": []}]
    hidden = ask(staff, "aaj dukaan ka total revenue kitna hai", uuid.uuid4().hex)
    assert "staff" in hidden["answer"] and "₹" not in hidden["answer"] and "debug" not in hidden
    # The model ignores the rule: the guard still refuses.
    script[:] = [{"tables": ["sales_orders"], "entities": []}, "SELECT SUM(total_amount) AS t FROM sales_orders"]
    assert "staff" in ask(staff, "aaj dukaan par kitni bikri hui", uuid.uuid4().hex)["answer"]
    script[:] = []
    assert "only read" in ask(owner, "delete a product", uuid.uuid4().hex)["answer"]
    script[:] = [{"tables": ["products"], "entities": []}, "DELETE FROM products"]
    assert "badal nahi" in ask(owner, "naye product kaunse add hue", uuid.uuid4().hex)["answer"]


def test_denied_store_never_reaches_the_sql_step(login, fake_model):
    script, _ = fake_model
    script[:] = [{"tables": ["store_stock"], "entities": [entity("store", "liquor store")]}]
    reply = ask(login(DAIRY), "liquor store ka stock dikhao", uuid.uuid4().hex)
    assert "access nahi" in reply["answer"] and reply["debug"]["final_sql"] is None


def test_weather_asks_for_the_city_and_continues(login, fake_model):
    script, prompts = fake_model
    api, thread = login(SNACKS), uuid.uuid4().hex
    script[:] = [{}]
    assert "sheher" in ask(api, "kal baarish hogi kya", thread)["answer"]
    script[:] = [{"city": "Pune", "date": "2026-12-08"}]
    reply = ask(api, "Pune", thread)
    assert reply["intent"] == "weather" and "Pune, 08 Dec" in reply["answer"] and "(demo)" in reply["answer"]
    assert "kal baarish hogi kya Pune" in prompts[-1]


def test_two_intents_are_combined(login, fake_model):
    script, _ = fake_model
    script[:] = [
        {"intents": ["weather", "flight"], "confidence": 0.9},
        {"city": "Goa", "date": "2026-12-08", "from_city": "Pune", "to_city": "Goa"},
        {"city": "Goa", "date": "2026-12-08", "from_city": "Pune", "to_city": "Goa"},
    ]
    reply = ask(login(OWNER), "Mumbai ka weather aur Pune se Goa ki flight", uuid.uuid4().hex)
    assert reply["intent"] == "weather,flight"
    assert "°C" in reply["answer"] and "Pune → Goa" in reply["answer"]


def test_conversations_are_private_to_the_user(login, fake_model):
    script, prompts = fake_model
    thread = uuid.uuid4().hex
    script[:] = [{"tables": ["stores"], "entities": []}, "SELECT name AS store FROM stores", "Your stores:"]
    ask(login(OWNER), "mere stores ki list dikhao", thread)
    script[:] = [{"tables": ["stores"], "entities": []}, "SELECT name AS store FROM stores", "Your stores:"]
    ask(login(DAIRY), "mere stores ki list dikhao", thread)
    assert all("Sharma Liquor Point" not in p for p in prompts[-3:])


def test_provider_errors_and_missing_key(login, fake_model, monkeypatch, superuser):
    script, _ = fake_model
    script[:] = [type("OpenAIRateLimitError", (Exception,), {})("slow down")]
    reply = ask(login(OWNER), "low stock items", uuid.uuid4().hex)
    assert "busy" in reply["answer"]
    error = superuser.execute("SELECT error FROM ai_chat_logs WHERE id = %s", (reply["log_id"],)).fetchone()[0]
    assert "RateLimitError" in error
    monkeypatch.setattr(service, "is_configured", lambda: False)
    assert "AI not configured" in ask(login(OWNER), "low stock items", uuid.uuid4().hex)["answer"]


# Questions asked with one store selected ---------------------------------------------------------


@pytest.mark.parametrize(
    ("question", "entities", "tables", "everywhere"),
    [
        ("how many store i have", [], ["stores"], True),
        ("is store ka city kya hai", [], ["stores"], False),
        ("details about Sneha", [entity("user", "Sneha")], ["users", "store_team", "stores"], True),
        ("show my employee", [], ["store_team", "users", "stores"], False),
        ("store wise sales", [], ["stores", "sales_orders"], False),
    ],
)
def test_business_questions_ignore_the_selected_store(context, store_ids, question, entities, tables, everywhere):
    user = user_info(context(OWNER, store_ids["liquor"]))
    scope = match_values(question, entities, user, tables).scope_store_ids
    expected = ("liquor", "snacks", "dairy") if everywhere else ("liquor",)
    assert set(scope) == {store_ids[kind] for kind in expected}


def test_business_questions_stay_inside_the_allowed_stores(context, store_ids):
    user = user_info(context(DAIRY))
    assert match_values("how many store i have", [], user, ["stores"]).scope_store_ids == [store_ids["dairy"]]


TEAM_SQL = "SELECT u.name AS employee, u.role FROM store_team t JOIN users u ON u.id = t.user_id ORDER BY 1"


def test_employees_of_the_selected_store(login, fake_model, store_ids):
    script, _ = fake_model
    script[:] = [{"intents": ["database"]}, {"tables": ["store_team"], "entities": []}, TEAM_SQL]
    answer = ask(login(OWNER, store_ids["liquor"]), "show my employee", uuid.uuid4().hex)["answer"]
    assert "Ganesh Jadhav" in answer and "Manoj Pawar" in answer and "Sneha" not in answer


def test_product_of_another_store_is_pointed_out(login, fake_model, store_ids):
    script, _ = fake_model
    item = "5 Star 40g"
    sql = f"SELECT p.name, k.quantity FROM store_stock k JOIN products p ON p.id = k.product_id WHERE p.name = '{item}'"

    def find(email, store):
        picked = {"tables": ["store_stock"], "entities": [entity("product", item)]}
        script[:] = [{"intents": ["database"]}, picked, sql]
        return ask(login(email, store), f"{item} ka stock kitna hai", uuid.uuid4().hex)["answer"]

    answer = find(OWNER, store_ids["liquor"])
    assert "Sharma Liquor Point mein nahi milta" in answer and "Sharma Snacks Corner (" in answer
    assert "Snacks" not in find(DAIRY, "all")  # no access to that store


def test_no_store_note_for_shared_data(context, fake_model):
    fake_model[0][:] = ["It is Sneha More."]
    user = user_info(context(OWNER))
    scope = [user["stores"][0]["id"]]
    text = write_answer("x", "SELECT name FROM users", ["name"], [("Sneha More",)], user, scope, "en")
    assert "Store:" not in text


def test_help_explains_without_sql(login, fake_model):
    script, _ = fake_model
    script[:] = [{"intents": ["help"]}, "No. An employee works in the shop, a customer buys from it."]
    reply = ask(login(OWNER), "is employee mean customer?", uuid.uuid4().hex)
    assert reply["intent"] == "help" and "works in the shop" in reply["answer"] and script == []


# Customers ---------------------------------------------------------------------------------------

BALANCE_SQL = (
    "SELECT customer_name AS customer, home_store AS store, balance AS balance_rs FROM accounts "
    "ORDER BY balance DESC LIMIT 5"
)


def test_admin_of_one_store_gets_every_customer_with_the_store(login, fake_model, superuser):
    name, store = superuser.execute(
        "SELECT a.customer_name, s.name FROM accounts a JOIN stores s ON s.id = a.home_store_id "
        "WHERE a.org_id = 1 ORDER BY a.balance DESC LIMIT 1"
    ).fetchone()
    assert store != "Sharma Dairy"  # otherwise this test proves nothing
    script, _ = fake_model
    sentence = f"{name} has the highest balance. Here is the list:"
    script[:] = [{"intents": ["database"]}, {"tables": ["accounts"], "entities": []}, BALANCE_SQL, sentence]
    answer = ask(login(DAIRY), "which customer has high balance", uuid.uuid4().hex)["answer"]
    assert answer.startswith(sentence) and f"| {name} | {store} |" in answer


def test_list_is_shown_when_the_sentence_fails(context, fake_model):
    user = user_info(context(OWNER))
    rows = [("A", 1), ("B", 2)]
    for reply in (RuntimeError("provider down"), "There are 77 of them."):
        fake_model[0][:] = [reply]
        text = write_answer("x", "SELECT 1 FROM products", ["product", "quantity"], rows, user, [1], "en")
        assert text.startswith("Here is what I found (2):") and "| B | 2 |" in text


def test_table_is_not_repeated(context, fake_model):
    fake_model[0][:] = ["A sells best. Here is the list:\n| Product | Quantity |\n| --- | --- |\n| A | 2 |"]
    user = user_info(context(OWNER))
    rows = [("A", 2), ("B", 1)]
    text = write_answer("x", "SELECT 1 FROM products", ["product", "quantity"], rows, user, [1], "en")
    assert text.startswith("A sells best. Here is the list:\n\n|") and text.count("| A | 2 |") == 1


def test_single_value_is_said_in_words(context, fake_model):
    fake_model[0][:] = ["You have 25 customers."]
    user = user_info(context(OWNER))
    text = write_answer("how many", "SELECT COUNT(*) FROM accounts", ["customers"], [(25,)], user, [1], "en")
    assert text == "You have 25 customers."
    fake_model[0][:] = ["**25**"]
    text = write_answer("how many", "SELECT COUNT(*) FROM accounts", ["customers"], [(25,)], user, [1], "en")
    assert text == "Customers: **25**"


def test_unsupported_is_checked_once_more(login, fake_model):
    script, prompts = fake_model
    route, select = {"intents": ["database"]}, {"tables": ["accounts"], "entities": []}
    script[:] = [route, select, "REFUSE unsupported", BALANCE_SQL, "Here is the list:"]
    assert "Blue Moon Lounge" in ask(login(DAIRY), "which customer has high balance", uuid.uuid4().hex)["answer"]
    assert "Check the Schema again" in prompts[-2]
    script[:] = [route, select, "REFUSE unsupported", "REFUSE unsupported"]
    answer = ask(login(DAIRY), "which customer has high balance", uuid.uuid4().hex)["answer"]
    assert "do not have the data" in answer and script == []


def test_short_follow_up_uses_the_conversation(login, fake_model):
    script, prompts = fake_model
    api, thread = login(DAIRY), uuid.uuid4().hex
    select = {"tables": ["accounts"], "entities": []}
    script[:] = [select, "SELECT COUNT(*) AS customers FROM accounts", "Aapke paas customers hain."]
    ask(api, "mere customer kitne hai?", thread)
    script[:] = [
        {"intents": ["database"]},
        select | {"question": "mere customers ki list"},
        "SELECT customer_name AS customer FROM accounts ORDER BY 1",
        "Yeh rahi list:",
    ]
    prompts.clear()
    reply = ask(api, "list de", thread)
    assert "mere customer kitne hai?" in prompts[0]
    assert reply["intent"] == "database" and "Blue Moon Lounge" in reply["answer"]
    # A plain thank-you still needs no model.
    script[:] = []
    thanks = ask(api, "thank you", thread)
    assert thanks["intent"] == "smalltalk" and "welcome" in thanks["answer"]


def test_fallback_provider_answers_when_the_main_one_fails(monkeypatch):
    from langchain_core.messages import AIMessage

    class Model:
        def __init__(self, provider):
            self.provider = provider

        def invoke(self, messages):
            if self.provider == "openrouter":
                raise type("RateLimitError", (Exception,), {})("slow down")
            return AIMessage("from groq")

    used = []
    monkeypatch.setattr(llm, "cache_dir", None)
    monkeypatch.setattr(llm, "_providers", lambda: [("openrouter", "a", "a"), ("groq", "b", "c")])
    monkeypatch.setattr(llm, "get_llm", lambda size, provider: used.append(provider) or Model(provider))
    assert llm.ask("small", "system", "hi") == "from groq"
    assert used == ["openrouter", "groq"]

    # Without a fallback the error reaches the caller, which says the assistant is busy.
    monkeypatch.setattr(llm, "_providers", lambda: [("openrouter", "a", "a")])
    with pytest.raises(Exception, match="slow down"):
        llm.ask("small", "system", "hi")


# Follow-ups from the last query, the summary line, and asking instead of guessing ------------------


@pytest.fixture
def to_database(monkeypatch):
    """Every message goes to the database agent, so the script holds only the database agent's replies."""
    from app.ai import graph

    route = {"intents": ["database"], "score": 1.0, "by": "embedding", "example": "", "clarify": None}
    monkeypatch.setattr(graph, "classify", lambda question, history="(none)": route)


CADBURY_COUNT = (
    "-- Cadbury brand ke products ki ginti\nSELECT COUNT(*) AS products FROM products WHERE brand = 'Cadbury'"
)


def test_follow_up_starts_from_the_last_query_and_keeps_its_store(login, fake_model, to_database, store_ids):
    script, prompts = fake_model
    api, thread = login(OWNER, store_ids["snacks"]), uuid.uuid4().hex
    new_question = {"tables": ["products"], "entities": [], "follow_up": False}
    script[:] = [new_question, CADBURY_COUNT, "Cadbury ke **4** products hain."]
    first = ask(api, "cadbury brand ke kitne item hai?", thread)
    assert first["understood"] == "Cadbury brand ke products ki ginti"

    # The same thread, now with all stores selected: the follow-up still means the Snacks Corner.
    everywhere = login(OWNER)
    script[:] = [
        {"question": "cadbury brand ke items ki list", "tables": [], "entities": [], "follow_up": True},
        "-- Cadbury brand ke products ki list\n"
        "SELECT name AS product FROM products WHERE brand = 'Cadbury' ORDER BY name",
        "**4** Cadbury products.",
    ]
    second = ask(everywhere, "kon kon se?", thread)
    sql_prompt = prompts[-2]
    assert "Previous query (the question below continues it)" in sql_prompt and "brand = 'Cadbury'" in sql_prompt
    assert "Schema:" in sql_prompt and "products" in sql_prompt  # the last query's table, though none was picked
    assert second["debug"]["follow_up"] is True and second["understood"] == "Cadbury brand ke products ki list"
    assert "Dairy Milk 50g" in second["answer"]


def test_new_question_gets_no_previous_query(login, fake_model, to_database):
    script, prompts = fake_model
    api, thread = login(OWNER), uuid.uuid4().hex
    script[:] = [{"tables": ["products"], "entities": [], "follow_up": False}, CADBURY_COUNT, "**4**."]
    ask(api, "cadbury brand ke kitne item hai?", thread)
    script[:] = [
        {"tables": ["sales_orders"], "entities": [], "follow_up": False},
        "-- Aaj ke bill\nSELECT COUNT(*) AS bills FROM sales_orders WHERE order_date = '2026-12-07'",
        "**0** bills.",
    ]
    reply = ask(api, "aaj kitne bill bane", thread)
    assert "Previous query" not in prompts[-2] and reply["debug"]["follow_up"] is False


def test_two_readings_ask_first_and_the_pick_is_final(login, fake_model, to_database):
    script, prompts = fake_model
    api, thread = login(OWNER), uuid.uuid4().hex
    script[:] = [
        {"tables": ["order_items", "sales_orders"], "entities": [], "follow_up": False},
        "CLARIFY Sales se aapka matlab? | Kitne ka maal bika (₹) | Kitne bill bane",
    ]
    first = ask(api, "is mahine ki sales kitni hai", thread)
    assert first["answer"] == "Sales se aapka matlab?"
    assert first["clarify_options"] == ["Kitne ka maal bika (₹)", "Kitne bill bane"] and "understood" not in first

    # The pick completes the question; asking again is not allowed, so the model is told to write the query.
    script[:] = [
        {"tables": ["sales_orders"], "entities": [], "follow_up": False},
        "CLARIFY Again? | a | b",
        "-- Is mahine ke bill\nSELECT COUNT(*) AS bills FROM sales_orders WHERE order_date >= '2026-12-01'",
        "**10** bill bane.",
    ]
    second = ask(api, "Kitne bill bane", thread)
    assert "is mahine ki sales kitni hai (Kitne bill bane)" in prompts[-4]
    assert "Do not ask again" in prompts[-2]
    assert second["understood"] == "Is mahine ke bill" and "clarify_options" not in second


def test_open_ended_period_runs_to_today(context, monkeypatch):
    from datetime import date

    from app.ai.agents.db_agent import answerer

    monkeypatch.setattr(answerer, "today", lambda: date(2026, 12, 11))
    user = user_info(context(OWNER))
    sql = "SELECT SUM(total_amount) FROM sales_orders WHERE order_date >= '2026-12-01'"
    assert "1 Dec 2026 – 11 Dec 2026" in assumptions(sql, user, [], "en")
    one_day = "SELECT COUNT(*) FROM sales_orders WHERE order_date = '2026-12-07'"
    note = assumptions(one_day, user, [], "en")
    assert "Period: 7 Dec 2026" in note and "–" not in note


@pytest.mark.parametrize(
    ("message", "key"),
    [
        ("ok", "okay"),
        ("Okay!", "okay"),
        ("theek hai bhai", "okay"),
        ("hi", "greeting"),
        ("Hello 🙏", "greeting"),
        ("thank you", "thanks"),
        ("bye", "bye"),
        ("ok kitne bill bane", None),
        ("hi, low stock dikhao", None),
        ("okra ka price", None),
    ],
)
def test_quick_reply_takes_only_whole_message_small_talk(message, key):
    from app.ai.service import quick_reply

    assert quick_reply(message) == key


def test_small_talk_skips_the_graph_and_the_stages(context, monkeypatch):
    from app.ai import service

    def no_graph(*args, **kwargs):
        raise AssertionError("small talk must not run the graph")

    monkeypatch.setattr(service, "run_graph", no_graph)
    stages = []
    reply = service.chat(context(OWNER), "ok", "quick-thread", stages.append)
    assert stages == []
    assert reply["answer"] == service.say("okay", "en")
    assert reply["intent"] == "smalltalk"
