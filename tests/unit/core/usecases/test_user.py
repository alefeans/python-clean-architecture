from uuid import uuid4

import pytest

from app.core.dtos.user import UpdateUser
from app.core.entities.user import User
from app.core.exceptions import (
    AuthenticationFailedError,
    PermissionDeniedError,
    UserNotFoundError,
)
from app.core.usecases.user import (
    AuthenticateUserUsecase,
    DeleteUserUsecase,
    GetUserUsecase,
    UpdateUserUsecase,
)
from app.core.value_objects.email import Email, InvalidEmailError
from app.core.value_objects.id import ID, InvalidIDError
from app.core.value_objects.password import PasswordHash
from tests.unit.fakes import FakeHasher, InMemoryUserRepo, InMemoryUserUnitOfWork


@pytest.fixture
def hasher():
    return FakeHasher()


@pytest.fixture
def user(hasher):
    return User(
        id=ID.generate(),
        name="Test",
        email=Email("test@test.com"),
        password=PasswordHash(hasher.hash("password")),
    )


@pytest.fixture
def repo(user):
    return InMemoryUserRepo([user])


@pytest.fixture
def uow(user):
    return InMemoryUserUnitOfWork([user])


async def test_if_get_user_by_id(repo, user):
    result = await GetUserUsecase(user_repo=repo).execute(str(user.id), str(user.id))

    assert (result.id, result.name, result.email) == (str(user.id), "Test", "test@test.com")


async def test_if_raises_when_getting_nonexisting_user():
    user_id = str(uuid4())

    with pytest.raises(UserNotFoundError):
        await GetUserUsecase(user_repo=InMemoryUserRepo()).execute(user_id, user_id)


async def test_if_returns_false_when_deleting_nonexisting_user():
    uow = InMemoryUserUnitOfWork()
    user_id = str(uuid4())

    assert await DeleteUserUsecase(uow=uow).execute(user_id, user_id) is False


async def test_if_deletes_existing_user_and_commits(uow, repo, user):
    result = await DeleteUserUsecase(uow=uow).execute(str(user.id), str(user.id))

    assert result is True
    assert await uow.user_repo.get_by_id(user.id) is None
    assert uow.commits == 1


async def test_if_updates_user_name(uow, user):
    result = await UpdateUserUsecase(uow=uow).execute(
        str(user.id), str(user.id), UpdateUser("changed")
    )

    assert (result.id, result.name, result.email) == (str(user.id), "changed", "test@test.com")
    assert (await uow.user_repo.get_by_id(user.id)).name == "changed"


async def test_if_updates_user_email(uow, user):
    result = await UpdateUserUsecase(uow=uow).execute(
        str(user.id), str(user.id), UpdateUser(email="changed@mail.com")
    )

    assert (result.name, result.email) == ("Test", "changed@mail.com")
    assert (await uow.user_repo.get_by_id(user.id)).email == Email("changed@mail.com")


async def test_if_fully_updates_user(uow, user):
    result = await UpdateUserUsecase(uow=uow).execute(
        str(user.id), str(user.id), UpdateUser("changed", email="changed@mail.com")
    )

    assert (result.name, result.email) == ("changed", "changed@mail.com")


async def test_if_keeps_password_unchanged_when_updating(uow, user):
    await UpdateUserUsecase(uow=uow).execute(str(user.id), str(user.id), UpdateUser("changed"))

    assert (await uow.user_repo.get_by_id(user.id)).password == user.password


async def test_if_raises_when_updating_nonexisting_user():
    uow = InMemoryUserUnitOfWork()
    user_id = str(uuid4())

    with pytest.raises(UserNotFoundError):
        await UpdateUserUsecase(uow=uow).execute(user_id, user_id, UpdateUser("changed"))

    assert uow.rollbacks == 1


async def test_if_raises_domain_error_when_updating_with_invalid_email(uow, user):
    with pytest.raises(InvalidEmailError):
        await UpdateUserUsecase(uow=uow).execute(
            str(user.id), str(user.id), UpdateUser(email="invalid")
        )

    assert (await uow.user_repo.get_by_id(user.id)).email == user.email
    assert uow.rollbacks == 1


async def test_if_authenticates_user(repo, hasher, user):
    result = await AuthenticateUserUsecase(user_repo=repo, hasher=hasher).execute(
        "test@test.com", "password"
    )

    assert result.id == str(user.id)
    assert result.email == "test@test.com"


async def test_if_rejects_authenticating_nonexisting_user(hasher):
    with pytest.raises(AuthenticationFailedError):
        await AuthenticateUserUsecase(user_repo=InMemoryUserRepo(), hasher=hasher).execute(
            "test@test.com", "password"
        )


async def test_if_rejects_authenticating_with_wrong_password(repo, hasher):
    with pytest.raises(AuthenticationFailedError):
        await AuthenticateUserUsecase(user_repo=repo, hasher=hasher).execute(
            "test@test.com", "wrong_password"
        )


async def test_if_denies_getting_another_user(repo, user):
    with pytest.raises(PermissionDeniedError):
        await GetUserUsecase(user_repo=repo).execute(str(user.id), str(uuid4()))


async def test_if_denies_updating_another_user(uow, user):
    with pytest.raises(PermissionDeniedError):
        await UpdateUserUsecase(uow=uow).execute(str(user.id), str(uuid4()), UpdateUser("x"))

    assert (await uow.user_repo.get_by_id(user.id)).name == "Test"


async def test_if_denies_deleting_another_user(uow, user):
    with pytest.raises(PermissionDeniedError):
        await DeleteUserUsecase(uow=uow).execute(str(user.id), str(uuid4()))

    assert await uow.user_repo.get_by_id(user.id) == user


async def test_if_rejects_malformed_actor_id(repo, user):
    with pytest.raises(InvalidIDError):
        await GetUserUsecase(user_repo=repo).execute(str(user.id), "not-a-uuid")
