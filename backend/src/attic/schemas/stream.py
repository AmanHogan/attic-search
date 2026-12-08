"""Events sent while a chat answer is being worked out (Server-Sent Events)."""

from typing import Literal

from pydantic import BaseModel

from attic.schemas.chat import ChatTurn


class StepEvent(BaseModel):
    """One finished step of the ask graph, in words.

    Attributes:
        type (str): Always "step".
        node (str): The graph node, e.g. "plan" or "grade".
        label (str): What it did, e.g. "Searching for: theory of computation".
    """

    type: Literal["step"] = "step"
    node: str
    label: str


class TokenEvent(BaseModel):
    """A piece of the answer as the model writes it.

    Attributes:
        type (str): Always "token".
        text (str): The new text.
    """

    type: Literal["token"] = "token"
    text: str


class TurnEvent(BaseModel):
    """The saved question and answer; the last event of a successful stream.

    Attributes:
        type (str): Always "turn".
        turn (ChatTurn): The stored messages.
    """

    type: Literal["turn"] = "turn"
    turn: ChatTurn


class ErrorEvent(BaseModel):
    """Answering failed; the last event of a failed stream. Nothing was saved.

    Attributes:
        type (str): Always "error".
        message (str): Short description.
        detail (str | None): Specifics.
    """

    type: Literal["error"] = "error"
    message: str
    detail: str | None = None


ChatEvent = StepEvent | TokenEvent | TurnEvent | ErrorEvent
"""Any event of a chat stream."""
