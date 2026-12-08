"""Turn application errors into JSON responses the frontend can show."""

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from attic.core.exceptions import AppException
from attic.core.logging import logger


def _body(error: str, message: str, detail: str | None) -> dict[str, str | None]:
    """The error body every handler returns.

    The frontend shows `detail` (falling back to `message`), so it stays readable.

    Args:
        error (str): Error class name.
        message (str): Short description.
        detail (str | None): Specifics.

    Returns:
        dict[str, str | None]: `error`, `message`, and `detail`.
    """
    return {"error": error, "message": message, "detail": detail}


def register_exception_handlers(app: FastAPI) -> None:
    """Attach the handlers for application errors, invalid requests, and anything unexpected.

    Args:
        app (FastAPI): The app.
    """

    @app.exception_handler(AppException)
    async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
        logger.error("%s: %s | detail=%s", type(exc).__name__, exc.message, exc.detail)
        return JSONResponse(_body(type(exc).__name__, exc.message, exc.detail), status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        logger.warning("Request validation failed: %s", exc.errors())
        return JSONResponse(
            _body("RequestValidationError", "Invalid request", str(exc.errors())),
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    @app.exception_handler(Exception)
    async def catch_all_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error: %s", exc)
        return JSONResponse(
            _body("InternalServerError", "An unexpected error occurred", None),
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
