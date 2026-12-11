"""Turns names in a question into ids from the user's own data. Plain Python, no LLM."""

import re
from dataclasses import dataclass, field

from rapidfuzz import fuzz

from app.ai.agents.db_agent.catalog import apply_aliases, load_catalog
from app.ai.state import UserInfo, scope_of
from app.db import ai_scoped, rows, scoped

MAX_OPTIONS = 6
BILL_NO = re.compile(r"\b([A-Za-z0-9]{3})-?(\d{6})\b")
PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?(\d{5}[\s-]?\d{5})(?!\d)")

_STORE_WORD = r"(?:stores?|shops?|dukaa?ne?|outlets?|theka|स्टोर|दुकान)"
_ALL_STORES = re.compile(
    rf"\b(?:saare|sare|sabhi|sab|har|all|every|each|teeno|dono)\s+(?:of\s+)?(?:my\s+|mere\s+|apne\s+)?{_STORE_WORD}"
    rf"|(?:सभी|सारे|हर)\s+{_STORE_WORD}",
    re.IGNORECASE,
)
# "saare Haldiram items": the user wants the whole brand, not one product.
_WHOLE_BRAND = re.compile(
    rf"\b(?:saare|sare|sabhi|sab|all|every|kitne|kaunse|which|list|how many)\b(?!\s+(?:my\s+|mere\s+)?{_STORE_WORD})",
    re.IGNORECASE,
)
_THIS_STORE = re.compile(
    rf"\b(?:this|current|selected|is|iss|yeh|ye)\s+{_STORE_WORD}|(?:इस|यह)\s+{_STORE_WORD}", re.IGNORECASE
)
_SIZE = re.compile(r"^\d+(?:\.\d+)?(?:ml|l|g|kg)$")
_GENERIC = set(
    "item items product products maal saman samaan stock sale sales bikri bill bills customer customers grahak "
    "store stores shop shops dukan dukaan wala wale wali my mera meri mere apna apni apne our this is the all saare "
    "sare sabhi sab har every each kaunsa kaunse kaunsi which kis total walk-in walkin ka ki ke mein".split()
)
_HONORIFICS = {"ji", "bhai", "sir", "madam", "seth", "sahab", "uncle", "aunty", "didi", "bhaiya", "mr", "mrs"}


@dataclass
class Match:
    type: str  # product, category, brand, customer, user, bill
    text: str  # words in the question
    name: str
    ids: list[int]


@dataclass
class MatchResult:
    matches: list[Match] = field(default_factory=list)
    scope_store_ids: list[int] = field(default_factory=list)
    problem: str | None = None  # 'not_found', 'no_access' or 'which_one'
    text: str = ""
    options: list[str] = field(default_factory=list)


def _tokens(text: str) -> list[str]:
    text = re.sub(r"(\d)\s*(?:litres?|liters?|ltrs?|lit)\b", r"\1l", text.lower())
    text = re.sub(r"(\d)\s*(?:grams?|gms?)\b", r"\1g", text)
    text = re.sub(r"(\d)\s+(ml|l|g|kg)\b", r"\1\2", text)
    return re.findall(r"[\wऀ-ॿ.]+", text.replace("-", " "))


def _same(a: str, b: str) -> bool:
    if a == b or a.rstrip("s") == b.rstrip("s"):
        return True
    if _SIZE.match(a) or _SIZE.match(b) or min(len(a), len(b)) < 4:
        return False
    return fuzz.ratio(a, b) >= 80


def _best(wanted: list[str], names: dict[int, str]) -> list[int]:
    """Ids whose name contains every wanted word. Exact > starts with > in sequence > anywhere."""
    tiers: dict[int, list[int]] = {0: [], 1: [], 2: [], 3: []}
    size = len(wanted)
    for key, name in names.items():
        have = _tokens(name)
        if not all(any(_same(w, h) for h in have) for w in wanted):
            continue
        runs = [
            start
            for start in range(len(have) - size + 1)
            if all(_same(w, h) for w, h in zip(wanted, have[start : start + size], strict=True))
        ]
        tier = 3 if not runs else 0 if size == len(have) else 1 if 0 in runs else 2
        tiers[tier].append(key)
    return next((ids for ids in tiers.values() if ids), [])


def _aliases_in(store_type: str) -> list[str]:
    return load_catalog()["store_aliases"].get(store_type, [])


def _named_stores(question: str, entities: list[dict], stores: list[dict]) -> tuple[list[dict], str]:
    """Stores of the organization named in the question, and the words of a store that does not exist."""
    text = question.lower()
    named: list[dict] = []
    for store in stores:
        name = store["name"].lower()
        short = " ".join(name.split()[1:])  # 'Snacks Corner' for 'Sharma Snacks Corner'
        if name in text or (len(short.split()) > 1 and short in text):
            named.append(store)
            continue
        for alias in _aliases_in(store["store_type"]):
            # "daru wala store", "snacks aur liquor store"
            joined = r"(?:\s+(?:wala|wale|wali|waala|waale|vala|vale|ki|ke|ka|वाला|वाली))?"
            others = r"(?:\s*(?:,|aur|and|&|ya|or|और)\s*\S+)?"
            if re.search(rf"(?<!\w){re.escape(alias)}{others}{joined}\s+{_STORE_WORD}", text):
                named.append(store)
                break

    unknown = ""
    for entity in entities:
        if entity["type"] != "store" or _ALL_STORES.search(entity["text"]):
            continue
        words = [w for w in _tokens(entity["text"]) if w not in _GENERIC and not re.fullmatch(_STORE_WORD, w)]
        if not words:
            continue
        found = [
            s
            for s in stores
            if any(w in _aliases_in(s["store_type"]) for w in words)
            or fuzz.ratio(" ".join(words), s["name"].lower()) >= 85
            or _best(words, {0: s["name"]})
            or words == [s.get("city", "").lower()]
        ]
        if found:
            named.extend(s for s in found if s not in named)
        else:
            unknown = entity["text"]
    return named, unknown


def _about_the_business(question: str, entities: list[dict], tables: list[str]) -> bool:
    """'How many stores do I have' and 'details of Sneha' do not depend on the store picked in the header."""
    if _THIS_STORE.search(question):
        return False
    if set(tables) == {"stores"}:
        return True
    names_a_person = any(e["type"] in ("user", "customer") for e in entities)
    return names_a_person and "users" in tables and set(tables) <= {"users", "store_team", "stores"}


def resolve_scope(question: str, entities: list[dict], user: UserInfo, tables: list[str] | None = None) -> MatchResult:
    """Which stores this question is about. Can narrow or move inside the allowed stores, never beyond."""
    allowed = {s["id"]: s for s in user["stores"]}
    with scoped(scope_of(user, [])) as conn:
        everything = rows(conn, "SELECT id, name, store_type FROM auth_org_store_names(:org)", org=user["org_id"])
    # City is known only for allowed stores.
    org_stores = [{**s, "city": allowed.get(s["id"], {}).get("city", "")} for s in everything]
    named, unknown = _named_stores(question, entities, org_stores)
    if named:
        open_ids = [s["id"] for s in named if s["id"] in allowed]
        open_types = {s["store_type"] for s in named if s["id"] in allowed}
        closed = [s for s in named if s["id"] not in allowed and s["store_type"] not in open_types]
        if closed:
            return MatchResult(problem="no_access", text=", ".join(s["name"] for s in closed))
        return MatchResult(scope_store_ids=open_ids)
    if unknown:
        return MatchResult(problem="not_found", text=unknown)
    if _ALL_STORES.search(question) or _about_the_business(question, entities, tables or []):
        return MatchResult(scope_store_ids=list(allowed))
    return MatchResult(scope_store_ids=list(user["active_store_ids"]))


def _clean_entities(question: str, entities: object) -> list[dict]:
    """Keep only well-formed entities whose words really occur in the question."""
    clean = []
    lowered = question.lower()
    for entity in entities if isinstance(entities, list) else []:
        if not isinstance(entity, dict):
            continue
        kind, text = str(entity.get("type", "")), str(entity.get("text", "")).strip()
        if text and text.lower() in lowered and (kind == "store" or set(_tokens(text)) - _GENERIC):
            clean.append({"type": kind, "text": text})
    return clean


def match_values(question: str, raw_entities: object, user: UserInfo, tables: list[str] | None = None) -> MatchResult:
    entities = _clean_entities(question, raw_entities)
    result = resolve_scope(question, entities, user, tables)
    if result.problem:
        return result

    with ai_scoped(scope_of(user, result.scope_store_ids)) as conn:
        for prefix, number in BILL_NO.findall(question):
            bill_no = f"{prefix.upper()}-{number}"
            found = rows(conn, "SELECT id FROM sales_orders WHERE bill_no = :no", no=bill_no)
            if not found:
                return MatchResult(scope_store_ids=result.scope_store_ids, problem="not_found", text=bill_no)
            result.matches.append(Match("bill", bill_no, bill_no, [r["id"] for r in found]))

        for raw in PHONE.findall(question):
            phone = re.sub(r"\D", "", raw)
            found = rows(conn, "SELECT id, customer_name FROM accounts WHERE phone = :phone", phone=phone)
            if not found:
                return MatchResult(scope_store_ids=result.scope_store_ids, problem="not_found", text=phone)
            result.matches.append(Match("customer", phone, found[0]["customer_name"], [found[0]["id"]]))

        for entity in entities:
            text = entity["text"]
            if entity["type"] == "store" or re.search(r"\d{5}", text):  # numbers were handled above
                continue
            if entity["type"] in ("customer", "user"):
                match = _match_person(conn, text)
            else:
                match = _match_item(conn, text, bool(_WHOLE_BRAND.search(question)))
            if isinstance(match, Match):
                if match not in result.matches:
                    result.matches.append(match)
                continue
            result.text = text
            result.problem = "which_one" if match else "not_found"
            result.options = match[:MAX_OPTIONS]
            return result
    return result


def stock_elsewhere(matches: list[Match], user: UserInfo, store_ids: list[int]) -> tuple[str, list[dict]] | None:
    """For one matched product that the stores in scope do not sell: its name, and the allowed stores that do."""
    products = [m for m in matches if m.type == "product"]
    if len(products) != 1:
        return None
    with ai_scoped(scope_of(user, [s["id"] for s in user["stores"]])) as conn:
        found = rows(
            conn,
            "SELECT k.store_id, s.name AS store, k.quantity FROM store_stock k JOIN stores s ON s.id = k.store_id "
            "WHERE k.product_id = :id ORDER BY s.name",
            id=products[0].ids[0],
        )
    if any(r["store_id"] in store_ids for r in found):
        return None
    return products[0].name, found


def _match_item(conn, text: str, whole_brand: bool) -> Match | list[str]:
    """One match, or the names to choose from (empty = nothing found)."""
    wanted = [w for w in _tokens(apply_aliases(text)) if w not in _GENERIC and w != "category"]
    if not wanted:
        return []
    for category in rows(conn, "SELECT id, name FROM categories"):
        have = _tokens(category["name"])
        if len(have) == len(wanted) and all(_same(w, h) for w, h in zip(wanted, have, strict=True)):
            return Match("category", text, category["name"], [category["id"]])
    products = rows(conn, "SELECT id, name, brand FROM products WHERE is_active ORDER BY name")
    names = {p["id"]: p["name"] for p in products}
    ids = _best(wanted, names)
    if len(ids) == 1:
        return Match("product", text, names[ids[0]], ids)
    brand = [p for p in products if _tokens(p["brand"]) == wanted]
    if brand and (whole_brand or len(brand) > MAX_OPTIONS):
        return Match("brand", text, brand[0]["brand"], [p["id"] for p in brand])
    return [names[i] for i in ids]


def _match_person(conn, text: str) -> Match | list[str]:
    wanted = [w for w in _tokens(apply_aliases(text)) if w not in _HONORIFICS]
    if not wanted:
        return []
    customers = {r["id"]: r["customer_name"] for r in rows(conn, "SELECT id, customer_name FROM accounts ORDER BY 2")}
    ids = _best(wanted, customers)
    if len(ids) == 1:
        return Match("customer", text, customers[ids[0]], ids)
    if ids:
        return [customers[i] for i in ids]
    users = {r["id"]: r["name"] for r in rows(conn, "SELECT id, name FROM users ORDER BY 2")}
    ids = _best(wanted, users)
    return Match("user", text, users[ids[0]], ids) if len(ids) == 1 else [users[i] for i in ids]
