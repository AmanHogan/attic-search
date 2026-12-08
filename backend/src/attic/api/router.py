"""Every API route, under `/api`."""

from fastapi import APIRouter

from attic.api.endpoints import ask, chats, documents, health, pages, search, stats

api_router = APIRouter(prefix="/api")
"""The root router; `main.create_app` mounts it."""

for module in (health, stats, documents, pages, search, ask, chats):
    api_router.include_router(module.router)
