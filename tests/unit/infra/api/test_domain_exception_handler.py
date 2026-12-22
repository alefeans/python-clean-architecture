import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.core.exceptions import (
    AuthenticationFailedError,
    DomainException,
    EventAlreadyProcessedError,
    InvalidUserError,
    NotFoundError,
    PermissionDeniedError,
    UserAlreadyExistsError,
    UserNotFoundError,
)
from app.core.value_objects.email import InvalidEmailError
from app.core.value_objects.id import InvalidIDError
from app.core.value_objects.password import InvalidPasswordError
from app.infra.api.app import register_extensions


def client_raising(error: Exception) -> AsyncClient:
    app = register_extensions(FastAPI())

    @app.get("/")
    async def route():
        raise error

    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.mark.parametrize(
    ("error", "status", "detail"),
    [
        (InvalidEmailError("Invalid email address x"), 400, "Invalid email address x"),
        (InvalidPasswordError("too short"), 400, "too short"),
        (InvalidIDError("Invalid UUID: x"), 400, "Invalid UUID: x"),
        (InvalidUserError("Name cannot be empty"), 400, "Name cannot be empty"),
        (
            AuthenticationFailedError("Invalid credentials"),
            401,
            "Incorrect username or password",
        ),
        (PermissionDeniedError("private"), 403, "Not allowed to access this user"),
        (UserNotFoundError("private"), 404, "Not found"),
        (UserAlreadyExistsError("private"), 409, "Already exists"),
    ],
)
async def test_domain_errors_map_to_one_http_response(error, status, detail):
    async with client_raising(error) as client:
        response = await client.get("/")

    assert (response.status_code, response.json()) == (status, {"detail": detail})


async def test_authentication_failure_asks_for_a_bearer_token():
    async with client_raising(AuthenticationFailedError("x")) as client:
        response = await client.get("/")

    assert response.headers["WWW-Authenticate"] == "Bearer"


async def test_unmapped_domain_error_propagates_so_the_server_logs_it():
    async with client_raising(EventAlreadyProcessedError("secret")) as client:
        with pytest.raises(EventAlreadyProcessedError):
            await client.get("/")


def test_every_domain_error_shares_the_base_class():
    for error in (InvalidEmailError, InvalidIDError, InvalidPasswordError, InvalidUserError):
        assert issubclass(error, DomainException)


async def test_a_new_error_under_a_base_needs_no_mapping():
    class OrderNotFoundError(NotFoundError):
        pass

    async with client_raising(OrderNotFoundError("private")) as client:
        response = await client.get("/")

    assert (response.status_code, response.json()) == (404, {"detail": "Not found"})
