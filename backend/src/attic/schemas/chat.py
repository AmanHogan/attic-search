"""Chats: conversations with the archive, and their messages."""

from typing import Literal

from pydantic import BaseModel, Field

from attic.schemas.ask import SqlValue
from attic.schemas.search import Source


class Chat(BaseModel):
    """A conversation.

    Attributes:
        chat_id (str): ULID.
        title (str): The first question, or `CHAT_DEFAULT_TITLE` before there is one.
        created_at (str): When it was started (ISO timestamp).
        updated_at (str): When its last message was added (ISO timestamp).
    """

    chat_id: str
    title: str
    created_at: str
    updated_at: str


class ChatMessage(BaseModel):
    """One turn in a chat.

    Attributes:
        message_id (str): ULID. Messages are read in insertion order (SQLite rowid): a question
            and its answer get IDs in the same millisecond, which ULIDs don't order.
        chat_id (str): Chat it belongs to.
        role (str): "user" or "assistant".
        text (str): What was asked, or the answer.
        created_at (str): When it was added (ISO timestamp).
        standalone (str | None): User only: the follow-up as rewritten for search, or None.
        route (str | None): Assistant only: "rag" or "sql".
        sql (str | None): Assistant only: the query that ran.
        note (str | None): Assistant only: e.g. that SQL fell back to search.
        sources (list[Source]): Assistant only: the cited pages.
        rows (list[dict[str, SqlValue]]): Assistant only: the query's rows.
    """

    message_id: str
    chat_id: str
    role: Literal["user", "assistant"]
    text: str
    created_at: str
    standalone: str | None = None
    route: Literal["rag", "sql"] | None = None
    sql: str | None = None
    note: str | None = None
    sources: list[Source] = Field(default_factory=list)
    rows: list[dict[str, SqlValue]] = Field(default_factory=list)


class ChatDetail(BaseModel):
    """A chat with all its messages, oldest first.

    Attributes:
        chat (Chat): The chat.
        messages (list[ChatMessage]): Its messages.
    """

    chat: Chat
    messages: list[ChatMessage]


class ChatTurn(BaseModel):
    """A question and its answer, as stored.

    Attributes:
        user (ChatMessage): The question.
        assistant (ChatMessage): The answer.
    """

    user: ChatMessage
    assistant: ChatMessage


class ChatCreate(BaseModel):
    """A new chat.

    Attributes:
        title (str | None): Title; omitted means it is named after its first question.
    """

    title: str | None = None


class ChatRename(BaseModel):
    """A chat's new title.

    Attributes:
        title (str): The title.
    """

    title: str


class ChatMessageRequest(BaseModel):
    """A message in a chat.

    Attributes:
        text (str): The question or follow-up, in plain English.
    """

    text: str = Field(min_length=1)
