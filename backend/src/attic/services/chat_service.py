"""Application service for chats: conversations with the archive.

A follow-up like "how much was the second one?" can't be searched on its own, so
before answering, the model rewrites it into a standalone question using the last
few turns. That question then goes through the ask graph unchanged. A turn is stored
only once the answer exists, so a failed question leaves the chat as it was.
"""

import json
import sqlite3
from collections.abc import Iterator

from ulid import ULID

from attic.core import config, llm
from attic.core.config import Paths
from attic.core.db import now
from attic.core.exceptions import (
    AskStateError,
    InvalidRequestError,
    ModelUnavailableError,
    ResourceNotFoundError,
)
from attic.core.logging import logger
from attic.repositories import chat_repository
from attic.schemas.ask import Answer
from attic.schemas.chat import Chat, ChatDetail, ChatMessage, ChatTurn
from attic.schemas.stream import StepEvent, TokenEvent, TurnEvent
from attic.services.ask_service import ask_stream

REWRITE_PROMPT = """You rewrite the user's latest message in a conversation about their personal \
document archive into one standalone question that makes sense without the conversation.
- Replace words like "it", "that one", "the second one", "they", "there" with what they refer to.
- Keep names, dates, amounts, and document titles from the conversation when they are meant.
- If the message already stands alone, return it unchanged.
- Return only the question, with no explanation and no quotation marks."""
"""System prompt for turning a follow-up into a standalone question."""

# --- start private functions ---


def _to_chat(row: sqlite3.Row) -> Chat:
    """Build a `Chat` from a `chats` row."""
    return Chat(
        chat_id=row["chat_id"], title=row["title"], created_at=row["created_at"], updated_at=row["updated_at"]
    )


def _to_message(row: sqlite3.Row) -> ChatMessage:
    """Build a `ChatMessage` from a `messages` row, decoding its JSON columns."""
    return ChatMessage(
        message_id=row["message_id"],
        chat_id=row["chat_id"],
        role=row["role"],
        text=row["text"],
        created_at=row["created_at"],
        standalone=row["standalone"],
        route=row["route"],
        sql=row["sql"],
        note=row["note"],
        sources=json.loads(row["sources_json"]) if row["sources_json"] else [],
        rows=json.loads(row["rows_json"]) if row["rows_json"] else [],
    )


def _require_chat(conn: sqlite3.Connection, chat_id: str) -> Chat:
    """Return the chat, or raise if it doesn't exist.

    Args:
        conn (sqlite3.Connection): Open archive database.
        chat_id (str): Chat to read.

    Returns:
        Chat: The chat.

    Raises:
        ResourceNotFoundError: If there is no such chat.
    """
    row = chat_repository.get_chat(conn, chat_id)
    if row is None:
        raise ResourceNotFoundError("Chat", detail=f"no chat {chat_id}")
    return _to_chat(row)


def _rewrite(question: str, history: list[tuple[str, str]]) -> str:
    """Rewrite a follow-up into a standalone question, using the conversation so far.

    Args:
        question (str): The user's latest message.
        history (list[tuple[str, str]]): Earlier (role, text) turns, oldest first.

    Returns:
        str: The standalone question; the original if the model returns nothing usable.

    Raises:
        ModelUnavailableError: If the local model couldn't be reached.
    """
    turns = "\n".join(f"{'User' if role == 'user' else 'Assistant'}: {text}" for role, text in history)
    user = f"Conversation:\n{turns}\n\nLatest message: {question}"
    try:
        rewritten = llm.chat_text(REWRITE_PROMPT, user, model=config.CHAT_REWRITE_MODEL).strip('"').strip()
    except Exception as exc:
        raise ModelUnavailableError(detail=str(exc)) from exc
    return rewritten or question


def _title(question: str) -> str:
    """A chat title from its first question, cut at a word boundary to `CHAT_TITLE_CHARS`."""
    title = " ".join(question.split())
    if len(title) <= config.CHAT_TITLE_CHARS:
        return title
    return title[: config.CHAT_TITLE_CHARS].rsplit(" ", 1)[0] + "…"


# --- end private functions ---


def create_chat(conn: sqlite3.Connection, title: str | None = None) -> Chat:
    """Start a new, empty chat.

    Args:
        conn (sqlite3.Connection): Open archive database.
        title (str | None): Title; None for `CHAT_DEFAULT_TITLE` until the first question.

    Returns:
        Chat: The new chat.
    """
    ts = now()
    chat = Chat(
        chat_id=str(ULID()),
        title=(title or "").strip() or config.CHAT_DEFAULT_TITLE,
        created_at=ts,
        updated_at=ts,
    )
    chat_repository.insert_chat(conn, chat.chat_id, chat.title, ts)
    return chat


def list_chats(conn: sqlite3.Connection) -> list[Chat]:
    """Every chat, most recently active first."""
    return [_to_chat(row) for row in chat_repository.list_chats(conn)]


def get_chat(conn: sqlite3.Connection, chat_id: str) -> ChatDetail:
    """One chat and all its messages, oldest first.

    Args:
        conn (sqlite3.Connection): Open archive database.
        chat_id (str): Chat to read.

    Returns:
        ChatDetail: The chat and its messages.

    Raises:
        ResourceNotFoundError: If there is no such chat.
    """
    chat = _require_chat(conn, chat_id)
    return ChatDetail(
        chat=chat, messages=[_to_message(row) for row in chat_repository.list_messages(conn, chat_id)]
    )


def rename_chat(conn: sqlite3.Connection, chat_id: str, title: str) -> Chat:
    """Give a chat a new title.

    Args:
        conn (sqlite3.Connection): Open archive database.
        chat_id (str): Chat to rename.
        title (str): New title; blank means `CHAT_DEFAULT_TITLE`.

    Returns:
        Chat: The renamed chat.

    Raises:
        ResourceNotFoundError: If there is no such chat.
    """
    if not chat_repository.rename_chat(conn, chat_id, title.strip() or config.CHAT_DEFAULT_TITLE):
        raise ResourceNotFoundError("Chat", detail=f"no chat {chat_id}")
    return _require_chat(conn, chat_id)


def delete_chat(conn: sqlite3.Connection, chat_id: str) -> None:
    """Delete a chat and its messages. The archive's documents are not touched.

    Args:
        conn (sqlite3.Connection): Open archive database.
        chat_id (str): Chat to delete.

    Raises:
        ResourceNotFoundError: If there is no such chat.
    """
    if not chat_repository.delete_chat(conn, chat_id):
        raise ResourceNotFoundError("Chat", detail=f"no chat {chat_id}")
    logger.info("Deleted chat %s", chat_id)


def check_message(conn: sqlite3.Connection, chat_id: str, text: str) -> None:
    """Check a message can be sent before any work starts.

    Args:
        conn (sqlite3.Connection): Open archive database.
        chat_id (str): Chat to add to.
        text (str): The user's message.

    Raises:
        ResourceNotFoundError: If there is no such chat.
        InvalidRequestError: If the message is blank.
    """
    _require_chat(conn, chat_id)
    if not text.strip():
        raise InvalidRequestError(detail="message is empty")


def send_message_stream(
    conn: sqlite3.Connection, paths: Paths, chat_id: str, text: str
) -> Iterator[StepEvent | TokenEvent | TurnEvent]:
    """Ask a question in a chat, reporting progress, then store both turns.

    A follow-up is first rewritten to stand alone. The first question in a chat is used as
    written and becomes the chat's title if it still has the default one. Nothing is
    stored if answering fails.

    Args:
        conn (sqlite3.Connection): Open archive database.
        paths (Paths): Archive locations.
        chat_id (str): Chat to add to.
        text (str): The user's message.

    Yields:
        StepEvent | TokenEvent | TurnEvent: Progress and answer text; the stored turn last.

    Raises:
        ResourceNotFoundError: If there is no such chat.
        InvalidRequestError: If the message is blank.
        ModelUnavailableError: If the local model couldn't be reached.
    """
    check_message(conn, chat_id, text)
    chat = _require_chat(conn, chat_id)
    question = text.strip()
    rows = chat_repository.recent_turns(conn, chat_id, config.CHAT_HISTORY_TURNS * 2)
    history = [(row["role"], row["text"]) for row in reversed(rows)]
    standalone = _rewrite(question, history) if history else question
    if standalone != question:
        yield StepEvent(node="rewrite", label=f"Read as: {standalone}")

    answer = None
    for event in ask_stream(conn, paths, standalone):
        if isinstance(event, Answer):
            answer = event
        else:
            yield event
    if answer is None:
        raise AskStateError(detail="the graph finished without an answer")

    ts = now()
    user = ChatMessage(
        message_id=str(ULID()),
        chat_id=chat_id,
        role="user",
        text=question,
        created_at=ts,
        standalone=standalone if standalone != question else None,
    )
    reply = ChatMessage(
        message_id=str(ULID()),
        chat_id=chat_id,
        role="assistant",
        text=answer.text,
        created_at=ts,
        route=answer.route,
        sql=answer.sql,
        note=answer.note,
        sources=answer.sources,
        rows=answer.rows,
    )
    title = _title(question) if chat.title == config.CHAT_DEFAULT_TITLE else chat.title
    chat_repository.insert_turn(conn, user, reply, title)
    yield TurnEvent(turn=ChatTurn(user=user, assistant=reply))


def send_message(conn: sqlite3.Connection, paths: Paths, chat_id: str, text: str) -> ChatTurn:
    """Ask a question in a chat and store both turns; see `send_message_stream`.

    Args:
        conn (sqlite3.Connection): Open archive database.
        paths (Paths): Archive locations.
        chat_id (str): Chat to add to.
        text (str): The user's message.

    Returns:
        ChatTurn: The stored question and answer.

    Raises:
        ResourceNotFoundError: If there is no such chat.
        InvalidRequestError: If the message is blank.
        ModelUnavailableError: If the local model couldn't be reached.
    """
    turn = None
    for event in send_message_stream(conn, paths, chat_id, text):
        if isinstance(event, TurnEvent):
            turn = event.turn
    if turn is None:
        raise AskStateError(detail="no answer was stored")
    return turn
