from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis

from app.infra.api.dependencies.login_attempts import get_login_attempts
from app.infra.auth import login_attempts
from app.infra.auth.login_attempts import RedisLoginAttempts


@pytest.fixture
def auth_route():
    return "/api/v1/auth"


@pytest.fixture
def user_route():
    return "/api/v1/users"


@pytest.fixture
def create_user_payload():
    return {
        "name": "Test",
        "email": "test@gmail.com",
        "password": "password",
    }


@pytest.fixture
def token_payload(create_user_payload):
    return {
        "username": create_user_payload["email"],
        "password": create_user_payload["password"],
    }


@pytest.fixture
def auth_token_payload(create_user_payload):
    del create_user_payload["name"]
    return create_user_payload


async def test_if_fails_to_get_access_token_for_non_existing_user(client, auth_route):
    unknown = {"username": "test@test.com", "password": "test@test"}
    response = await client.post(f"{auth_route}/token", data=unknown)

    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect username or password"


async def test_if_fails_to_get_access_token_for_wrong_credentials(
    client, user_route, auth_route, create_user_payload
):
    create_response = await client.post(user_route, json=create_user_payload)
    status_code = create_response.status_code

    assert status_code == 201

    payload = {"username": create_user_payload["email"], "password": "wrong"}
    response = await client.post(f"{auth_route}/token", data=payload)

    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect username or password"

    payload = {"username": "wrong@test.com", "password": create_user_payload["password"]}
    response = await client.post(f"{auth_route}/token", data=payload)

    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect username or password"


async def test_if_get_access_token_for_existing_user(
    client, user_route, auth_route, create_user_payload, token_payload
):
    create_response = await client.post(user_route, json=create_user_payload)

    assert create_response.status_code == 201

    response = await client.post(f"{auth_route}/token", data=token_payload)

    assert response.status_code == 200
    assert response.json()["access_token"] is not None


async def test_if_fails_to_get_authenticated_user_with_invalid_token(
    client, user_route, auth_route, create_user_payload, token_payload
):
    create_response = await client.post(user_route, json=create_user_payload)

    assert create_response.status_code == 201

    token_response = await client.post(f"{auth_route}/token", data=token_payload)

    assert token_response.status_code == 200

    headers = {"Authorization": "Bearer invalid"}
    response = await client.get(f"{auth_route}/me", headers=headers)

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid Token"


async def test_if_get_authenticated_user_with_valid_token(
    client, user_route, auth_route, create_user_payload, token_payload
):
    create_response = await client.post(user_route, json=create_user_payload)

    assert create_response.status_code == 201

    token_response = await client.post(f"{auth_route}/token", data=token_payload)
    token, status_code = token_response.json()["access_token"], token_response.status_code

    assert status_code == 200
    assert token is not None

    headers = {"Authorization": f"Bearer {token}"}
    response = await client.get(f"{auth_route}/me", headers=headers)
    assert response.status_code == 200
    assert response.json()["name"] == create_user_payload["name"]
    assert response.json()["email"] == create_user_payload["email"]


async def test_if_blocks_login_after_too_many_failures(
    client, app, user_route, auth_route, create_user_payload, token_payload
):
    await client.post(user_route, json=create_user_payload)
    wrong = {**token_payload, "password": "wrong"}
    for _ in range(5):
        response = await client.post(f"{auth_route}/token", data=wrong)
        assert response.status_code == 401

    # Blocked even with the right password, so guessing stops being useful.
    response = await client.post(f"{auth_route}/token", data=token_payload)

    assert response.status_code == 429
    assert 0 < int(response.headers["Retry-After"]) <= 15 * 60

    # The limit is per email and client: another client still logs in.
    transport = ASGITransport(app=app, client=("10.9.9.9", 4000))
    async with AsyncClient(transport=transport, base_url="http://test") as other:
        response = await other.post(f"{auth_route}/token", data=token_payload)
    assert response.status_code == 200


async def test_if_successful_login_resets_failures(
    client, user_route, auth_route, create_user_payload, token_payload
):
    await client.post(user_route, json=create_user_payload)
    wrong = {**token_payload, "password": "wrong"}
    for _ in range(2):
        for _ in range(4):
            response = await client.post(f"{auth_route}/token", data=wrong)
            assert response.status_code == 401

        response = await client.post(f"{auth_route}/token", data=token_payload)
        assert response.status_code == 200


async def test_if_failure_window_expires(client, app):
    redis = app.state.redis
    attempts = RedisLoginAttempts(redis, max_failures=2, window_seconds=900)
    for _ in range(2):
        await attempts.record_failure("key")
    assert 0 < await attempts.blocked_for("key") <= 900

    # The window starts at the first failure; later failures don't extend it.
    await redis.expire("login-failures:key", 1)
    await attempts.record_failure("key")
    assert await redis.ttl("login-failures:key") == 1

    await redis.delete("login-failures:key")
    assert await attempts.blocked_for("key") is None


async def test_if_login_fails_open_when_redis_is_down(
    client, app, user_route, auth_route, create_user_payload, token_payload
):
    await client.post(user_route, json=create_user_payload)
    down = Redis.from_url("redis://127.0.0.1:1/0", socket_connect_timeout=1)
    app.dependency_overrides[get_login_attempts] = lambda: RedisLoginAttempts(down, 1, 900)
    wrong = {**token_payload, "password": "wrong"}

    with patch.object(login_attempts.logger, "warning") as warning:
        for _ in range(3):
            response = await client.post(f"{auth_route}/token", data=wrong)
            assert response.status_code == 401
        response = await client.post(f"{auth_route}/token", data=token_payload)

    assert response.status_code == 200
    warning.assert_any_call("login_throttle_unavailable", operation="blocked_for")
    warning.assert_any_call("login_throttle_unavailable", operation="record_failure")
    warning.assert_any_call("login_throttle_unavailable", operation="reset")
    await down.aclose()
