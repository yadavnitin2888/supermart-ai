from fastapi import Depends

from app.api.router import JsonRouter
from app.auth.context import Context, create_token, get_context
from app.auth.passwords import verify_password
from app.db import app_engine, row
from app.errors import AppError
from app.schemas.requests import LoginIn

router = JsonRouter(prefix="/auth", tags=["auth"])


@router.post("/login")
def login(body: LoginIn) -> dict:
    with app_engine().connect() as conn:
        user = row(conn, "SELECT * FROM auth_user_by_email(:email)", email=body.email.strip())
    if user is None or not user["is_active"] or not verify_password(body.password, user["password_hash"]):
        raise AppError(401, "invalid_login", "Wrong email or password")
    return {"access_token": create_token(user), "token_type": "bearer"}


@router.get("/me")
def me(ctx: Context = Depends(get_context)) -> dict:
    return {
        "id": ctx.user_id,
        "name": ctx.name,
        "email": ctx.email,
        "role": ctx.role,
        "org_name": ctx.org_name,
        "stores": ctx.stores,
    }
