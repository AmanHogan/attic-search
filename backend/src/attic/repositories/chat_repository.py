"""SQL for `chats` and `messages`."""

import json
import sqlite3

from attic.schemas.chat import ChatMessage


def insert_chat(conn: sqlite3.Connection, chat_id: str, title: str, ts: str) -> None:
    """Add an empty chat.

    Args:
        conn (sqlite3.Connection): Open archive database.
        chat_id (str): ULID.
        title (str): Title.
        ts (str): Creation time (ISO timestamp), also its last update.
    """
    with conn:
        conn.execute(
            "INSERT INTO chats (chat_id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (chat_id, title, ts, ts),
        )


def list_chats(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Every chat, most recently active first.

    Args:
        conn (sqlite3.Connection): Open archive database.

    Returns:
        list[sqlite3.Row]: `chats` rows.
    """
    return conn.execute("SELECT * FROM chats ORDER BY updated_at DESC, chat_id DESC").fetchall()


def get_chat(conn: sqlite3.Connection, chat_id: str) -> sqlite3.Row | None:
    """One chat.

    Args:
        conn (sqlite3.Connection): Open archive database.
        chat_id (str): Chat to read.

    Returns:
        sqlite3.Row | None: Its row, or None if there is no such chat.
    """
    row: sqlite3.Row | None = conn.execute("SELECT * FROM chats WHERE chat_id = ?", (chat_id,)).fetchone()
    return row


def list_messages(conn: sqlite3.Connection, chat_id: str) -> list[sqlite3.Row]:
    """A chat's messages in the order they were added.

    Args:
        conn (sqlite3.Connection): Open archive database.
        chat_id (str): Chat to read.

    Returns:
        list[sqlite3.Row]: `messages` rows.
    """
    return conn.execute("SELECT * FROM messages WHERE chat_id = ? ORDER BY rowid", (chat_id,)).fetchall()


def recent_turns(conn: sqlite3.Connection, chat_id: str, limit: int) -> list[sqlite3.Row]:
    """The latest messages of a chat, newest first, with follow-ups as they were searched.

    Args:
        conn (sqlite3.Connection): Open archive database.
        chat_id (str): Chat to read.
        limit (int): Most messages to return.

    Returns:
        list[sqlite3.Row]: Rows with `role` and `text`.
    """
    return conn.execute(
        "SELECT role, coalesce(standalone, text) AS text FROM messages"
        " WHERE chat_id = ? ORDER BY rowid DESC LIMIT ?",
        (chat_id, limit),
    ).fetchall()


def rename_chat(conn: sqlite3.Connection, chat_id: str, title: str) -> bool:
    """Give a chat a new title.

    Args:
        conn (sqlite3.Connection): Open archive database.
        chat_id (str): Chat to rename.
        title (str): New title.

    Returns:
        bool: True if the chat exists.
    """
    with conn:
        return conn.execute("UPDATE chats SET title = ? WHERE chat_id = ?", (title, chat_id)).rowcount > 0


def delete_chat(conn: sqlite3.Connection, chat_id: str) -> bool:
    """Delete a chat and its messages.

    Args:
        conn (sqlite3.Connection): Open archive database.
        chat_id (str): Chat to delete.

    Returns:
        bool: True if it existed.
    """
    with conn:
        conn.execute("DELETE FROM messages WHERE chat_id = ?", (chat_id,))
        return conn.execute("DELETE FROM chats WHERE chat_id = ?", (chat_id,)).rowcount > 0


def insert_turn(conn: sqlite3.Connection, user: ChatMessage, reply: ChatMessage, title: str) -> None:
    """Store a question and its answer, and update the chat's title and time, in one transaction.

    Args:
        conn (sqlite3.Connection): Open archive database.
        user (ChatMessage): The question.
        reply (ChatMessage): The answer.
        title (str): The chat's title after this turn.
    """
    sources = json.dumps([s.model_dump() for s in reply.sources], default=str)
    rows = json.dumps(reply.rows, default=str)
    with conn:
        conn.execute(
            "INSERT INTO messages (message_id, chat_id, role, text, standalone, created_at)"
            " VALUES (?, ?, 'user', ?, ?, ?)",
            (user.message_id, user.chat_id, user.text, user.standalone, user.created_at),
        )
        conn.execute(
            "INSERT INTO messages (message_id, chat_id, role, text, route, sql, note,"
            " sources_json, rows_json, created_at) VALUES (?, ?, 'assistant', ?, ?, ?, ?, ?, ?, ?)",
            (
                reply.message_id,
                reply.chat_id,
                reply.text,
                reply.route,
                reply.sql,
                reply.note,
                sources,
                rows,
                reply.created_at,
            ),
        )
        conn.execute(
            "UPDATE chats SET title = ?, updated_at = ? WHERE chat_id = ?",
            (title, reply.created_at, reply.chat_id),
        )
