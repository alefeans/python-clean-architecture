from fastapi import APIRouter, HTTPException, Request

from app.core.dtos.auth import TokenResponse
from app.core.dtos.user import UserResponse
from app.core.exceptions import AuthenticationFailedError, TooManyLoginAttemptsError
from app.infra.api.dependencies.auth import CurrentUser, Oauth2Form, TokenProvider
from app.infra.api.dependencies.usecases.user import (
    AuthenticateUser as AuthenticateUserUsecase,
)

router = APIRouter()


@router.post(
    "/token",
    summary="Creates access Token",
    responses={
        200: {"description": "User authenticated"},
        401: {"description": "User unauthorized"},
        429: {"description": "Too many failed logins"},
    },
    operation_id="Credentials",
)
async def token(
    request: Request,
    usecase: AuthenticateUserUsecase,
    form_data: Oauth2Form,
    token_provider: TokenProvider,
) -> TokenResponse:
    client = request.client.host if request.client else "unknown"
    try:
        user = await usecase.execute(form_data.username, form_data.password, client)
        return token_provider.create_access_token({"sub": f"user_id:{user.id}"})
    except TooManyLoginAttemptsError as exc:
        raise HTTPException(
            status_code=429,
            detail="Too many failed logins, try again later",
            headers={"Retry-After": str(exc.retry_after)},
        )
    except AuthenticationFailedError:
        raise HTTPException(
            status_code=401,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )


@router.get(
    "/me",
    summary="Gets authenticated User information",
    responses={
        200: {"description": "User info"},
        401: {"description": "User unauthorized"},
    },
)
async def get_current_user(current_user: CurrentUser) -> UserResponse:
    return current_user
