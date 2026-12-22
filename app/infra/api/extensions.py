from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.exceptions import (
    AuthenticationFailedError,
    DomainException,
    InvalidValueError,
    PermissionDeniedError,
    UserAlreadyExistsError,
    UserNotFoundError,
)


def adapt_type_error(message: str) -> str:
    return message[message.index("missing") :].replace("positional argument", "field")


def adapt_message(error: dict[str, str]) -> str:
    msg = error.get("msg", "")
    if msg and error.get("type") == "type_error":
        return adapt_type_error(msg)
    return msg


async def validation_exception_handler(
    _: Request, exc: RequestValidationError
) -> JSONResponse:
    errors = []
    for error in exc.errors():
        error.update({"msg": adapt_message(error)})
        if error.get("type") == "value_error":
            # Dataclass validators attach the exception and the entire request body.
            error.pop("ctx", None)
            error.pop("input", None)
        errors.append(error)
    return JSONResponse({"detail": errors}, status_code=422)


DOMAIN_ERROR_RESPONSES: dict[type[DomainException], tuple[int, str | None]] = {
    InvalidValueError: (400, None),
    AuthenticationFailedError: (401, "Incorrect username or password"),
    PermissionDeniedError: (403, "Not allowed to access this user"),
    UserNotFoundError: (404, "User not found"),
    UserAlreadyExistsError: (409, "User already exists"),
}


async def domain_exception_handler(_: Request, exc: DomainException) -> JSONResponse:
    """Map each domain error to its HTTP response once, so routers need no try/except."""
    for error_type in type(exc).__mro__:
        if error_type in DOMAIN_ERROR_RESPONSES:
            status_code, detail = DOMAIN_ERROR_RESPONSES[error_type]  # ty: ignore[invalid-argument-type]
            headers = {"WWW-Authenticate": "Bearer"} if status_code == 401 else None
            return JSONResponse(
                {"detail": detail or str(exc)}, status_code=status_code, headers=headers
            )
    # Unmapped errors propagate so the server logs the traceback and answers 500.
    raise exc
