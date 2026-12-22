import uuid

import pytest

from app.core.dtos.user import CreateUserRequest, UserResponse
from app.core.entities.user import User
from app.core.exceptions import InvalidUserError, InvalidValueError, UserAlreadyExistsError
from app.core.usecases.user.create_user import CreateUserUsecase
from app.core.value_objects.email import Email, InvalidEmailError
from app.core.value_objects.id import ID
from app.core.value_objects.password import InvalidPasswordError, PasswordHash
from tests.unit.fakes import FakeHasher, InMemoryUserUnitOfWork


@pytest.fixture
def uow():
    return InMemoryUserUnitOfWork()


@pytest.fixture
def use_case(uow):
    return CreateUserUsecase(uow=uow, hasher=FakeHasher())


@pytest.fixture
def valid_dto():
    return CreateUserRequest(
        name="John Doe", email="john@example.com", password="validpassword123"
    )


async def test_create_user_success(use_case, valid_dto, uow):
    result = await use_case.execute(valid_dto)

    assert isinstance(result, UserResponse)
    assert (result.name, result.email) == ("John Doe", "john@example.com")
    assert uuid.UUID(result.id)

    saved = await uow.user_repo.get_by_email(Email("john@example.com"))
    assert saved is not None
    assert str(saved.id) == result.id
    assert uow.commits == 1

    (event,) = uow.outbox.events
    assert event.id != uuid.UUID(result.id)
    assert (event.event_type, event.version) == ("user.created", 1)
    assert event.payload.user_id == result.id


async def test_create_user_stores_the_hash_not_the_password(use_case, valid_dto, uow):
    await use_case.execute(valid_dto)

    saved = await uow.user_repo.get_by_email(Email("john@example.com"))
    assert saved.password == PasswordHash("hashed:validpassword123")


async def test_create_user_accepts_a_hash_shorter_than_the_password_minimum(uow, valid_dto):
    class ShortHasher:
        def hash(self, value: str) -> PasswordHash:
            return PasswordHash("h")

        def verify(self, value: str, hashed: PasswordHash) -> bool:
            return True

    await CreateUserUsecase(uow=uow, hasher=ShortHasher()).execute(valid_dto)

    saved = await uow.user_repo.get_by_email(Email("john@example.com"))
    assert saved.password == PasswordHash("h")


async def test_create_user_invalid_email(use_case, uow):
    dto = CreateUserRequest(
        name="John Doe", email="invalid-email", password="validpassword123"
    )

    with pytest.raises(InvalidEmailError, match="Invalid email"):
        await use_case.execute(dto)

    assert uow.user_repo.users == {}


class ExplodingHasher:
    def hash(self, value: str) -> PasswordHash:
        raise AssertionError("an invalid password must be rejected before hashing")

    def verify(self, value: str, hashed: PasswordHash) -> bool:
        raise AssertionError("not used")


@pytest.mark.parametrize("password", ["", "short", "p" * 101])
async def test_create_user_invalid_password(uow, password):
    dto = CreateUserRequest(name="John Doe", email="john@example.com", password=password)
    use_case = CreateUserUsecase(uow=uow, hasher=ExplodingHasher())

    with pytest.raises(InvalidPasswordError, match="Password size must be between 8 and 100"):
        await use_case.execute(dto)

    assert uow.user_repo.users == {}


async def test_create_user_already_exists(use_case, valid_dto, uow):
    await uow.user_repo.save(
        User(
            id=ID.generate(),
            name="Existing User",
            email=Email("john@example.com"),
            password=PasswordHash("hashedpassword"),
        )
    )

    with pytest.raises(
        UserAlreadyExistsError, match="User with email john@example.com already exists"
    ):
        await use_case.execute(valid_dto)

    assert len(uow.user_repo.users) == 1
    assert uow.outbox.events == []
    assert uow.rollbacks == 1


async def test_create_user_empty_name(use_case, uow):
    dto = CreateUserRequest(name="", email="john@example.com", password="validpassword123")

    with pytest.raises(InvalidUserError):
        await use_case.execute(dto)

    assert uow.outbox.events == []


@pytest.mark.parametrize(
    "dto",
    [
        CreateUserRequest(name="n", email="bad", password="validpassword123"),
        CreateUserRequest(name="n", email="john@example.com", password="x"),
        CreateUserRequest(name="", email="john@example.com", password="validpassword123"),
    ],
)
async def test_create_user_invalid_input_shares_one_base_error(use_case, dto):
    with pytest.raises(InvalidValueError):
        await use_case.execute(dto)
