from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.core.dtos.message import PublishRequest
from app.core.exceptions import PublicationError
from app.infra.api.dependencies.auth import CurrentUser
from app.infra.api.dependencies.usecases.message import PublishMessage

router = APIRouter()


@router.post("", status_code=202)
async def publish(
    dto: PublishRequest, user: CurrentUser, usecase: PublishMessage
) -> dict[str, UUID]:
    try:
        return {"id": await usecase.execute(dto.text)}
    except PublicationError as exc:
        raise HTTPException(503, detail="Publication unavailable") from exc
