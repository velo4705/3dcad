"""Asset and component endpoints."""

from fastapi import APIRouter, HTTPException

from app.api.deps import DbSession
from app.schemas import Asset, Component
from app.services import asset_service

router = APIRouter(prefix="/assets", tags=["assets"])


@router.get("", response_model=list[Asset])
def list_assets(db: DbSession) -> list[Asset]:
    return [Asset.model_validate(asset) for asset in asset_service.list_assets(db)]


@router.get("/{asset_id}", response_model=Asset)
def get_asset(asset_id: str, db: DbSession) -> Asset:
    asset = asset_service.get_asset(db, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    return Asset.model_validate(asset)


@router.get("/{asset_id}/components", response_model=list[Component])
def list_components(asset_id: str, db: DbSession) -> list[Component]:
    if asset_service.get_asset(db, asset_id) is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    return [Component.model_validate(c) for c in asset_service.list_components(db, asset_id)]
