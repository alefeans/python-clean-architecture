from typing import Annotated

from fastapi import Depends, Request

from app.config import Settings
from app.core.ports import login_attempts
from app.infra.auth.login_attempts import RedisLoginAttempts


def get_login_attempts(request: Request) -> login_attempts.LoginAttempts:
    settings: Settings = request.app.state.settings
    return RedisLoginAttempts(
        request.app.state.redis,
        settings.LOGIN_MAX_FAILURES,
        settings.LOGIN_FAILURE_WINDOW_MINUTES * 60,
    )


LoginAttempts = Annotated[login_attempts.LoginAttempts, Depends(get_login_attempts)]
