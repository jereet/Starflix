from fastapi import APIRouter
from pydantic import BaseModel

from app.pipeline.coordinator import CurationCoordinator


class HealthResponse(BaseModel):
    status: str
    service: str
    curationStatus: str
    runId: str | None
    dataVersion: str | None
    phase: str | None


def build_health_router(coordinator: CurationCoordinator) -> APIRouter:
    """Liveness del proceso más el estado de la curación (D9).

    Siempre responde `200` mientras el proceso HTTP esté sano, aunque la curación esté
    en curso o degradada, igual que `indexStatus` en recommendation-service.
    """
    router = APIRouter()

    @router.get("/health", response_model=HealthResponse)
    async def health() -> HealthResponse:
        snap = coordinator.snapshot
        return HealthResponse(
            status="ok",
            service="cleaning-service",
            curationStatus=snap.status,
            runId=snap.run_id,
            dataVersion=snap.data_version,
            phase=snap.phase,
        )

    return router
