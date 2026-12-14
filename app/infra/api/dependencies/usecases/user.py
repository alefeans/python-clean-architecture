from typing import Annotated

from fastapi import Depends

from app.core.usecases.user import (
    AuthenticateUserUsecase,
    CreateUserUsecase,
    DeleteUserUsecase,
    GetUserUsecase,
    UpdateUserUsecase,
)
from app.infra.api.dependencies.crypto import Hasher
from app.infra.api.dependencies.login_attempts import LoginAttempts
from app.infra.api.dependencies.user import Repo, UnitOfWork


def get_create_user_usecase(uow: UnitOfWork, hasher: Hasher) -> CreateUserUsecase:
    return CreateUserUsecase(uow, hasher)


def get_get_user_usecase(repo: Repo) -> GetUserUsecase:
    return GetUserUsecase(repo)


def get_update_user_usecase(uow: UnitOfWork) -> UpdateUserUsecase:
    return UpdateUserUsecase(uow)


def get_delete_user_usecase(uow: UnitOfWork) -> DeleteUserUsecase:
    return DeleteUserUsecase(uow)


def get_authenticate_user_usecase(
    repo: Repo, hasher: Hasher, attempts: LoginAttempts
) -> AuthenticateUserUsecase:
    return AuthenticateUserUsecase(repo, hasher, attempts)


CreateUser = Annotated[CreateUserUsecase, Depends(get_create_user_usecase)]
GetUser = Annotated[GetUserUsecase, Depends(get_get_user_usecase)]
UpdateUser = Annotated[UpdateUserUsecase, Depends(get_update_user_usecase)]
DeleteUser = Annotated[DeleteUserUsecase, Depends(get_delete_user_usecase)]
AuthenticateUser = Annotated[AuthenticateUserUsecase, Depends(get_authenticate_user_usecase)]
