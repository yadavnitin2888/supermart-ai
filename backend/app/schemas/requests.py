"""Request bodies. Unknown fields are ignored, so org_id, store_id or prices sent by a client do nothing."""

import re
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
OptionalText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Money = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
Quantity = Annotated[int, Field(gt=0, le=100_000)]


def normalize_phone(value: str) -> str:
    """Keep the last 10 digits, so '+91 98765 43210' and '9876543210' are the same customer."""
    digits = re.sub(r"\D", "", value)
    if len(digits) > 10 and digits.startswith(("91", "0")):
        digits = digits[-10:]
    if len(digits) != 10:
        raise ValueError("phone must have 10 digits")
    return digits


Phone = Annotated[str, AfterValidator(normalize_phone)]
PaymentMode = Literal["cash", "upi", "card", "credit"]


class LoginIn(BaseModel):
    email: str
    password: str


class StoreIn(BaseModel):
    name: Text
    store_type: Literal["general", "liquor", "snacks", "dairy", "other"]
    city: Text


class UserIn(BaseModel):
    name: Text
    email: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
    password: Annotated[str, StringConstraints(min_length=8, max_length=72)]
    role: Literal["admin", "staff"]
    store_ids: list[int] = []


class StoreAssignmentIn(BaseModel):
    store_ids: list[int]


class ProductIn(BaseModel):
    name: Text
    sku: Text
    category_id: int
    brand: OptionalText = ""
    unit_size: OptionalText = ""
    cost_price: Money
    reorder_level: int = Field(ge=0, le=1_000_000)
    is_age_restricted: bool = False


class PriceIn(BaseModel):
    price: Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]


class MovementIn(BaseModel):
    product_id: int
    location_id: int
    quantity: int = Field(ge=-100_000, le=100_000)  # negative only for 'adjustment'
    reason: Literal["purchase", "adjustment", "return", "damage", "transfer_in", "transfer_out"]
    note: OptionalText = ""


class AccountIn(BaseModel):
    customer_name: Text
    phone: Phone
    type: Literal["retail", "wholesale"] = "retail"
    status: Literal[1, 2] = 1
    home_store_id: int | None = None


class NewCustomerIn(BaseModel):
    name: Text
    phone: Phone


class BillItemIn(BaseModel):
    product_id: int
    quantity: Quantity


class BillIn(BaseModel):
    account_id: int | None = None
    new_customer: NewCustomerIn | None = None
    pricebook_id: int | None = None
    payment_mode: PaymentMode
    items: list[BillItemIn] = Field(min_length=1, max_length=200)


class CancelIn(BaseModel):
    reason: Text


class ChatIn(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    thread_id: Annotated[str, StringConstraints(min_length=1, max_length=100)]


class FeedbackIn(BaseModel):
    log_id: int
    value: Literal[1, -1]
