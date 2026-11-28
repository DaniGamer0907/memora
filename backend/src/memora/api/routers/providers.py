from __future__ import annotations

from fastapi import APIRouter

from memora.api.deps import NOT_IMPLEMENTED, not_implemented
from memora.domain.models import ProvidersResponse, ProviderTestRequest, ProviderTestResponse

router = APIRouter(prefix="/providers", tags=["providers"], responses=NOT_IMPLEMENTED)


@router.get("", response_model=ProvidersResponse, summary="Estado y configuración no secreta")
def list_providers() -> ProvidersResponse:
    not_implemented("Sprint 3")


@router.post("/test", response_model=ProviderTestResponse, summary="Probar conexión a proveedor")
def test_provider(body: ProviderTestRequest | None = None) -> ProviderTestResponse:
    not_implemented("Sprint 3")
