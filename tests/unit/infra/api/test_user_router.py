from uuid import uuid4

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.core.dtos.user import UserResponse
from app.infra.api.app import register_extensions
from app.infra.api.dependencies.auth import get_current_user
from app.infra.api.dependencies.usecases.user import get_delete_user_usecase
from app.infra.api.routers.v1.user import router


class DeleteFindingNobody:
    async def execute(self, user_id: str, actor_id: str) -> bool:
        return False


async def test_deleting_a_missing_user_answers_like_every_other_missing_resource():
    app = register_extensions(FastAPI())
    app.include_router(router, prefix="/users")
    app.dependency_overrides[get_current_user] = lambda: UserResponse(
        id=str(uuid4()), name="Test", email="test@test.com"
    )
    app.dependency_overrides[get_delete_user_usecase] = DeleteFindingNobody
    client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")

    async with client:
        response = await client.delete(f"/users/{uuid4()}")

    assert (response.status_code, response.json()) == (404, {"detail": "Not found"})
