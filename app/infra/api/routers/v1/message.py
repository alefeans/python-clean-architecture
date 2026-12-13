import re
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.exceptions import PublicationError
from app.infra.api.dependencies.auth import CurrentUser
from app.infra.api.dependencies.usecases.message import PublishMessage

router = APIRouter()


class PublishRequest(BaseModel):
    text: str = Field(pattern=re.compile(r"\S"))


@router.post("/messages", status_code=202, tags=["Messages"])
async def publish(
    dto: PublishRequest, user: CurrentUser, usecase: PublishMessage
) -> dict[str, UUID]:
    try:
        return {"id": await usecase.execute(dto.text)}
    except PublicationError as exc:
        raise HTTPException(503, detail="Publication unavailable") from exc
