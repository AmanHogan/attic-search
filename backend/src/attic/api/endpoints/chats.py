"""Chats: conversations of questions and follow-ups."""

import queue
import threading
from collections.abc import AsyncIterator

import anyio
from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from attic.core.dependencies import ArchivePaths, DbConn, open_conn
from attic.core.exceptions import AppException
from attic.core.logging import logger
from attic.schemas.chat import Chat, ChatCreate, ChatDetail, ChatMessageRequest, ChatRename, ChatTurn
from attic.schemas.document import StatusResponse
from attic.schemas.stream import ChatEvent, ErrorEvent
from attic.services import chat_service

router = APIRouter(prefix="/chats", tags=["chats"])
"""Routes under `/api/chats`."""


@router.get("")
def list_chats(conn: DbConn) -> list[Chat]:
    """Every chat, most recently active first."""
    return chat_service.list_chats(conn)


@router.post("")
def create_chat(conn: DbConn, request: ChatCreate) -> Chat:
    """Start a new, empty chat."""
    return chat_service.create_chat(conn, request.title)


@router.get("/{chat_id}")
def get_chat(conn: DbConn, chat_id: str) -> ChatDetail:
    """One chat with all its messages, oldest first."""
    return chat_service.get_chat(conn, chat_id)


@router.patch("/{chat_id}")
def rename_chat(conn: DbConn, chat_id: str, request: ChatRename) -> Chat:
    """Rename a chat."""
    return chat_service.rename_chat(conn, chat_id, request.title)


@router.delete("/{chat_id}")
def delete_chat(conn: DbConn, chat_id: str) -> StatusResponse:
    """Delete a chat and its messages. Documents are not touched."""
    chat_service.delete_chat(conn, chat_id)
    return StatusResponse()


@router.post("/{chat_id}/messages")
def send_message(conn: DbConn, paths: ArchivePaths, chat_id: str, request: ChatMessageRequest) -> ChatTurn:
    """Ask a question or follow-up in a chat. Returns the stored question and answer."""
    return chat_service.send_message(conn, paths, chat_id, request.text)


@router.post("/{chat_id}/messages/stream")
def stream_message(paths: ArchivePaths, chat_id: str, request: ChatMessageRequest) -> StreamingResponse:
    """Ask a question or follow-up in a chat, streaming progress as Server-Sent Events.

    Events: `step` (a finished graph step), `token` (answer text as it is written), then
    `turn` (the stored question and answer) or `error`. An unknown chat or a blank
    message is refused with a normal HTTP error before the stream starts.

    The answer runs in its own thread, which owns the database connection, and keeps
    going if the browser disconnects, so the answer is still saved.
    """
    conn = open_conn(paths)
    try:
        chat_service.check_message(conn, chat_id, request.text)
    except AppException:
        conn.close()
        raise
    events: queue.Queue[ChatEvent | None] = queue.Queue()

    def work() -> None:
        try:
            for event in chat_service.send_message_stream(conn, paths, chat_id, request.text):
                events.put(event)
        except AppException as exc:
            events.put(ErrorEvent(message=exc.message, detail=exc.detail))
        except Exception:
            logger.exception("Streaming answer failed")
            events.put(ErrorEvent(message="An unexpected error occurred"))
        finally:
            conn.close()
            events.put(None)

    threading.Thread(target=work, daemon=True).start()

    async def body() -> AsyncIterator[str]:
        while (event := await anyio.to_thread.run_sync(events.get)) is not None:
            yield f"event: {event.type}\ndata: {event.model_dump_json()}\n\n"

    # no-transform keeps compression middleware (e.g. the Next.js proxy) from buffering it.
    headers = {"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"}
    return StreamingResponse(body(), media_type="text/event-stream", headers=headers)
