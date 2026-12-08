"""The fixed value lists the UI offers in its dropdowns."""

from pydantic import BaseModel


class Meta(BaseModel):
    """Allowed values for the document editor.

    Attributes:
        doc_types (list[str]): Document types.
        categories (list[str]): Spending categories.
        services (list[str]): Vehicle services.
        amount_kinds (list[str]): Money kinds.
    """

    doc_types: list[str]
    categories: list[str]
    services: list[str]
    amount_kinds: list[str]
