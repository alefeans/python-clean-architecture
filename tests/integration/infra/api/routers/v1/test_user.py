from uuid import uuid4

import pytest

USERS = "/api/v1/users"


@pytest.fixture
def create_user_payload():
    return {
        "name": "Test",
        "email": "test@gmail.com",
        "password": "password",
    }


@pytest.fixture
def update_user_payload():
    return {"name": "Updated", "email": "updated@gmail.com"}


async def register(client, payload):
    """Create a user and log in. Returns the user id and auth headers."""
    response = await client.post(USERS, json=payload)
    assert response.status_code == 201
    token = await client.post(
        "/api/v1/auth/token",
        data={"username": payload["email"], "password": payload["password"]},
    )
    return response.json()["id"], {"Authorization": f"Bearer {token.json()['access_token']}"}


@pytest.fixture
async def owner(client, create_user_payload):
    return await register(client, create_user_payload)


@pytest.fixture
async def other(client):
    return await register(
        client, {"name": "Other", "email": "other@gmail.com", "password": "password"}
    )


@pytest.mark.parametrize("method", ["get", "patch", "delete"])
async def test_requires_a_token(client, owner, method):
    user_id, _ = owner
    kwargs = {"json": {"name": "x"}} if method == "patch" else {}
    response = await getattr(client, method)(f"{USERS}/{user_id}", **kwargs)

    assert response.status_code == 401


@pytest.mark.parametrize("method", ["get", "patch", "delete"])
async def test_denies_access_to_another_user(client, owner, other, method):
    user_id, _ = owner
    _, other_headers = other
    kwargs = {"json": {"name": "x"}} if method == "patch" else {}
    response = await getattr(client, method)(
        f"{USERS}/{user_id}", headers=other_headers, **kwargs
    )

    assert response.status_code == 403
    assert response.json() == {"detail": "Not allowed to access this user"}


async def test_denies_unknown_ids_without_revealing_them(client, owner):
    _, headers = owner
    response = await client.get(f"{USERS}/{uuid4()}", headers=headers)

    assert response.status_code == 403


async def test_get_user_invalid_id(client, owner):
    _, headers = owner
    response = await client.get(f"{USERS}/invalid-id", headers=headers)
    data, status_code = response.json(), response.status_code

    assert status_code == 422
    error = data["detail"][0]
    assert error["loc"] == ["path", "user_id"]
    assert error["type"] == "uuid_parsing"


async def test_create_user_persistence(client, owner, create_user_payload):
    user_id, headers = owner
    response = await client.get(f"{USERS}/{user_id}", headers=headers)
    fetched = response.json()

    assert response.status_code == 200
    assert fetched["name"] == create_user_payload["name"]
    assert fetched["email"] == create_user_payload["email"]


async def test_create_user_conflict(client, create_user_payload):
    await client.post(USERS, json=create_user_payload)
    response = await client.post(USERS, json=create_user_payload)

    assert response.status_code == 409
    assert response.json() == {"detail": "User already exists"}


async def test_create_user_rejects_invalid_data(client, create_user_payload):
    create_user_payload["password"] = "short"
    response = await client.post(USERS, json=create_user_payload)

    assert response.status_code == 400


async def test_patch_user_rejects_invalid_email(client, owner):
    user_id, headers = owner
    response = await client.patch(
        f"{USERS}/{user_id}", json={"email": "not-an-email"}, headers=headers
    )

    assert response.status_code == 400


async def test_delete_user_successfully(client, owner):
    user_id, headers = owner
    delete_response = await client.delete(f"{USERS}/{user_id}", headers=headers)

    assert delete_response.status_code == 204
    # The account is gone, so its token no longer identifies anyone.
    assert (await client.get(f"{USERS}/{user_id}", headers=headers)).status_code == 401


async def test_patch_all_user_data_successfully(client, owner, update_user_payload):
    user_id, headers = owner
    response = await client.patch(
        f"{USERS}/{user_id}", json=update_user_payload, headers=headers
    )

    assert response.status_code == 200
    assert response.json()["name"] == update_user_payload["name"]
    assert response.json()["email"] == update_user_payload["email"]


async def test_patch_partial_user_data_successfully(
    client, owner, create_user_payload, update_user_payload
):
    user_id, headers = owner
    update_user_payload["email"] = create_user_payload["email"]
    response = await client.patch(
        f"{USERS}/{user_id}", json=update_user_payload, headers=headers
    )

    assert response.status_code == 200
    assert response.json()["name"] == update_user_payload["name"]
    assert response.json()["email"] == create_user_payload["email"]

    response = await client.patch(
        f"{USERS}/{user_id}", json={"name": "only name"}, headers=headers
    )

    assert response.status_code == 200
    assert response.json()["name"] == "only name"
    assert response.json()["email"] == create_user_payload["email"]
