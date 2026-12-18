from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.core.dtos.user import CreateUserRequest, UpdateUser, UserResponse
from app.infra.api.dependencies.auth import CurrentUser
from app.infra.api.dependencies.usecases.user import (
    CreateUser as CreateUserUsecase,
)
from app.infra.api.dependencies.usecases.user import (
    DeleteUser as DeleteUserUsecase,
)
from app.infra.api.dependencies.usecases.user import (
    GetUser as GetUserUsecase,
)
from app.infra.api.dependencies.usecases.user import (
    UpdateUser as UpdateUserUsecase,
)

router = APIRouter()

UNAUTHORIZED = {"description": "Missing or invalid token"}
FORBIDDEN = {"description": "Not your account"}


@router.post(
    "",
    status_code=201,
    summary="Creates new User",
    responses={
        201: {"description": "User created successfully"},
        400: {"description": "Invalid user data"},
        409: {"description": "User already exists"},
    },
)
async def create(dto: CreateUserRequest, usecase: CreateUserUsecase) -> UserResponse:
    return await usecase.execute(dto)


@router.get(
    "/{user_id}",
    summary="Gets User information",
    responses={
        200: {"description": "User found"},
        401: UNAUTHORIZED,
        403: FORBIDDEN,
        404: {"description": "User not found"},
    },
)
async def get(
    user_id: UUID, current_user: CurrentUser, usecase: GetUserUsecase
) -> UserResponse:
    return await usecase.execute(str(user_id), current_user.id)


@router.delete(
    "/{user_id}",
    status_code=204,
    summary="Deletes User",
    responses={
        204: {"description": "User deleted successfully"},
        401: UNAUTHORIZED,
        403: FORBIDDEN,
        404: {"description": "User not found"},
    },
)
async def delete(user_id: UUID, current_user: CurrentUser, usecase: DeleteUserUsecase) -> None:
    deleted = await usecase.execute(str(user_id), current_user.id)
    if not deleted:
        raise HTTPException(status_code=404, detail="User not found")


@router.patch(
    "/{user_id}",
    summary="Updates User information",
    responses={
        200: {"description": "User updated"},
        400: {"description": "Invalid user data"},
        401: UNAUTHORIZED,
        403: FORBIDDEN,
        404: {"description": "User not found"},
    },
)
async def patch(
    user_id: UUID, dto: UpdateUser, current_user: CurrentUser, usecase: UpdateUserUsecase
) -> UserResponse:
    return await usecase.execute(str(user_id), current_user.id, dto)
