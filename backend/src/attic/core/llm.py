"""The local chat model, through LangChain's `ChatOllama`. Everything runs on this Mac's Ollama.

Every model is built with an explicit context window: Ollama's default is small, and a
prompt longer than it is cut off without an error.
"""

from functools import lru_cache

from langchain_ollama import ChatOllama
from pydantic import BaseModel

from attic.core import config
from attic.core.exceptions import ModelOutputError

TEXT_TAG = "answer_text"
"""Tag on free-text model calls, so a streamed graph can pass their tokens on to the user."""


@lru_cache
def get_llm(model: str = config.ASK_MODEL) -> ChatOllama:
    """Return the chat model, built once per model name.

    Args:
        model (str): Ollama model name.

    Returns:
        ChatOllama: The model, with temperature 0 and `ASK_NUM_CTX` tokens of context.
    """
    return ChatOllama(model=model, temperature=0, num_ctx=config.ASK_NUM_CTX)


def chat[T: BaseModel](system: str, user: str, schema: type[T]) -> T:
    """Ask the model a question whose answer must follow a JSON schema (structured output).

    Args:
        system (str): System prompt.
        user (str): User message.
        schema (type[T]): Pydantic model the answer must match.

    Returns:
        T: The validated answer.

    Raises:
        ModelOutputError: If the model's reply doesn't match the schema.
    """
    result = (
        get_llm()
        .with_structured_output(schema, method="json_schema")
        .invoke([("system", system), ("human", user)])
    )
    if not isinstance(result, schema):
        raise ModelOutputError(detail=f"expected {schema.__name__}, got {type(result).__name__}")
    return result


def chat_text(system: str, user: str, model: str = config.ASK_MODEL) -> str:
    """Ask the model for a free-text answer.

    Args:
        system (str): System prompt.
        user (str): User message.
        model (str): Ollama model name; the question-answering model by default.

    Returns:
        str: The model's answer, stripped.
    """
    reply = get_llm(model).invoke([("system", system), ("human", user)], config={"tags": [TEXT_TAG]})
    return reply.text.strip()
