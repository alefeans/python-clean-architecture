from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm

from app.config import get_settings
from app.core.dtos.user import UserResponse
from app.core.exceptions import UserNotFoundError
from app.core.value_objects.id import InvalidIDError
from app.infra.api.dependencies.usecases.user import GetUser as GetUserUsecase
from app.infra.auth.jwt import InvalidToken, JWTProvider


def get_token_provider() -> JWTProvider:
    settings = get_settings()
    return JWTProvider(
        settings.JWT_SECRET_KEY.get_secret_value(),
        settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES,
        settings.JWT_ALGORITHM,
    )


TokenProvider = Annotated[JWTProvider, Depends(get_token_provider)]
Oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token")
Oauth2Token = Annotated[str, Depends(Oauth2_scheme)]
Oauth2Form = Annotated[OAuth2PasswordRequestForm, Depends()]


async def get_current_user(
    usecase: GetUserUsecase, token: Oauth2Token, token_provider: TokenProvider
) -> UserResponse:
    try:
        user_id = token_provider.get_sub(token)
        return await usecase.execute(user_id, actor_id=user_id)
    except (InvalidToken, InvalidIDError, UserNotFoundError) as exc:
        raise HTTPException(
            status_code=401,
            detail="Invalid Token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


CurrentUser = Annotated[UserResponse, Depends(get_current_user)]
