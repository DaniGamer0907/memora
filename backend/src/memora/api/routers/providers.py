from __future__ import annotations

from fastapi import APIRouter

from memora.api.deps import SettingsDep
from memora.domain.models import ProvidersResponse, ProviderTestRequest, ProviderTestResponse
from memora.providers.gateway import ModelGateway

router = APIRouter(prefix="/providers", tags=["providers"])


@router.get("", response_model=ProvidersResponse, summary="Estado y configuración no secreta")
def list_providers(settings: SettingsDep) -> ProvidersResponse:
    return ModelGateway(settings).list_info()


@router.post("/test", response_model=ProviderTestResponse, summary="Probar conexión a proveedor")
def test_provider(
    settings: SettingsDep, body: ProviderTestRequest | None = None
) -> ProviderTestResponse:
    return ModelGateway(settings).test_connection(body.provider if body else None)
