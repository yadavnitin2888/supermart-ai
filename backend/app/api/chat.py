import contextvars
import json
import logging
from queue import Queue
from threading import Thread

from fastapi import Depends
from fastapi.responses import StreamingResponse

from app.ai.service import chat
from app.api.router import JsonRouter
from app.auth.context import Context, get_context
from app.db import rows, scalar
from app.errors import not_found
from app.schemas.requests import ChatIn, FeedbackIn

log = logging.getLogger(__name__)
router = JsonRouter(prefix="/chat", tags=["chat"])


@router.post("")
def send_message(body: ChatIn, ctx: Context = Depends(get_context)) -> dict:
    return chat(ctx, body.message, body.thread_id)


@router.post("/stream")
def stream_message(body: ChatIn, ctx: Context = Depends(get_context)) -> StreamingResponse:
    """The same reply as POST /chat, as JSON lines: {"type": "stage"} while graph nodes run, then "done"."""
    events: Queue[dict | None] = Queue()

    def stage(name: str) -> None:
        events.put({"type": "stage", "stage": name})

    def work() -> None:
        try:
            events.put({"type": "done", "reply": chat(ctx, body.message, body.thread_id, on_stage=stage)})
        except Exception:  # chat() already turns model errors into answers; this is the database or a bug
            log.exception("chat stream failed")
            events.put({"type": "error", "message": "Something went wrong. Please try again."})
        finally:
            events.put(None)

    # The copied context keeps request-scoped values; the thread lets stages leave while the graph runs.
    Thread(target=contextvars.copy_context().run, args=(work,), daemon=True).start()

    def lines():
        while (event := events.get()) is not None:
            yield json.dumps(event, ensure_ascii=False, default=str) + "\n"

    return StreamingResponse(
        lines(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/threads")
def list_threads(ctx: Context = Depends(get_context)) -> list[dict]:
    """The user's conversations, newest first. RLS limits the log to the user's own rows."""
    with ctx.db() as conn:
        return rows(
            conn,
            "SELECT thread_id, (array_agg(question ORDER BY id))[1] AS title, max(created_at) AS updated_at, "
            "count(*) AS messages FROM ai_chat_logs GROUP BY thread_id ORDER BY updated_at DESC LIMIT 50",
        )


@router.get("/threads/{thread_id}")
def get_thread(thread_id: str, ctx: Context = Depends(get_context)) -> list[dict]:
    with ctx.db() as conn:
        found = rows(
            conn,
            "SELECT id AS log_id, question, answer, intent, feedback, final_sql FROM ai_chat_logs "
            "WHERE thread_id = :thread ORDER BY id",
            thread=thread_id,
        )
    if not found:
        raise not_found("Conversation")
    for turn in found:
        if ctx.is_staff:  # staff never see SQL, as in the live reply
            turn.pop("final_sql")
    return found


@router.post("/feedback")
def send_feedback(body: FeedbackIn, ctx: Context = Depends(get_context)) -> dict:
    """RLS limits this to the user's own messages."""
    with ctx.db() as conn:
        updated = scalar(
            conn,
            "UPDATE ai_chat_logs SET feedback = :value WHERE id = :id RETURNING id",
            value=body.value,
            id=body.log_id,
        )
    if updated is None:
        raise not_found("Message")
    return {"log_id": updated, "value": body.value}
