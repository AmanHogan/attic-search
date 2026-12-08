"""The FastAPI application: routes, CORS, and error handling.

Everything stays on localhost. The archive is personal and there is no authentication.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from attic.api.router import api_router
from attic.core.exception_handlers import register_exception_handlers

CORS_ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000"]
"""The Next.js dev server, which calls the API from another port."""


def create_app() -> FastAPI:
    """Build the application.

    Returns:
        FastAPI: The app, with CORS, error handlers, and every route.
    """
    app = FastAPI(title="attic", description="Local archive of scanned paper.")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_exception_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()
"""The application uvicorn serves."""


def serve(host: str = "127.0.0.1", port: int = 8000, reload: bool = False) -> None:
    """Run the API server.

    Args:
        host (str): Address to bind; localhost only by default.
        port (int): Port to listen on.
        reload (bool): Restart automatically when the code changes.
    """
    import uvicorn

    uvicorn.run("attic.main:app" if reload else app, host=host, port=port, reload=reload)
