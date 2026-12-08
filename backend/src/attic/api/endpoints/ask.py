"""Questions answered from the archive by the ask graph."""

from fastapi import APIRouter
from fastapi.responses import PlainTextResponse

from attic.core.dependencies import ArchivePaths, DbConn
from attic.graphs.ask_graph import ask_graph
from attic.schemas.ask import Answer, AskRequest
from attic.services.ask_service import ask

router = APIRouter(prefix="/ask", tags=["ask"])
"""Routes under `/api/ask`."""


@router.post("")
def post_ask(conn: DbConn, paths: ArchivePaths, request: AskRequest) -> Answer:
    """Answer a question, via text-to-SQL or graded retrieval."""
    return ask(conn, paths, request.question)


@router.get("/graph", response_class=PlainTextResponse)
def get_ask_graph() -> str:
    """The ask graph as Mermaid source. Paste it into any Mermaid viewer to see it.

    Rendered here as text, not an image: LangGraph's PNG renderer sends the graph to an
    outside web service, and nothing leaves this machine.
    """
    return ask_graph.get_graph().draw_mermaid()
