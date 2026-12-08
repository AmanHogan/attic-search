"""Application errors. Each carries the HTTP status the API answers with."""

from fastapi import status


class AppException(Exception):
    """Base for every application error.

    Attributes:
        message (str): Short, user-facing description.
        status_code (int): HTTP status the API returns.
        detail (str | None): Specifics for debugging (which ID, which query).
    """

    def __init__(
        self,
        message: str = "An unexpected error occurred",
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail: str | None = None,
    ) -> None:
        self.message = message
        self.status_code = status_code
        self.detail = detail
        super().__init__(message)


class ResourceNotFoundError(AppException):
    """A document, page, chat, or file that doesn't exist."""

    def __init__(self, resource: str, detail: str | None = None) -> None:
        super().__init__(f"{resource} not found", status.HTTP_404_NOT_FOUND, detail)


class InvalidRequestError(AppException):
    """A request the archive can't carry out, e.g. merging a document with itself."""

    def __init__(self, detail: str | None = None) -> None:
        super().__init__("Invalid request", status.HTTP_400_BAD_REQUEST, detail)


class ArchiveMissingError(AppException):
    """There is no archive database yet."""

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(
            "No archive yet; run `attic init` first", status.HTTP_503_SERVICE_UNAVAILABLE, detail
        )


class ModelUnavailableError(AppException):
    """The local model (Ollama) couldn't answer: not running, or failed mid-request."""

    def __init__(self, detail: str | None = None) -> None:
        super().__init__("Could not reach the local model", status.HTTP_503_SERVICE_UNAVAILABLE, detail)


class ModelOutputError(AppException):
    """The model's reply didn't match the structured output it was asked for."""

    def __init__(self, detail: str | None = None) -> None:
        super().__init__("The local model returned an unexpected reply", status.HTTP_502_BAD_GATEWAY, detail)


class AskStateError(AppException):
    """The ask graph's state is missing something a node needs (a wiring bug, not user error)."""

    def __init__(self, detail: str | None = None) -> None:
        super().__init__("The question couldn't be answered", status.HTTP_500_INTERNAL_SERVER_ERROR, detail)
