"""Stub del endpoint POST /internal/ai/chat (fuera de alcance en esta iteración)."""

from fastapi import APIRouter

from app.errors import NotImplementedFeatureError

router = APIRouter()


@router.post("/internal/ai/chat")
async def chat_not_implemented() -> None:
    raise NotImplementedFeatureError(
        "El asistente cinéfilo conversacional aún no está habilitado en ai-service."
    )
