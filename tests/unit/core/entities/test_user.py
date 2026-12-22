import pytest

from app.core.entities.user import User
from app.core.exceptions import InvalidUserError, PermissionDeniedError
from app.core.value_objects.email import Email, InvalidEmailError
from app.core.value_objects.id import ID
from app.core.value_objects.password import PasswordHash


@pytest.fixture
def valid_data():
    return {
        "name": "Test",
        "email": Email("test@gmail.com"),
        "password": PasswordHash("hash"),
    }


def test_if_generates_unique_id_for_new_users(valid_data):
    user1 = User(**valid_data, id=ID.generate())
    user2 = User(**valid_data, id=ID.generate())
    assert user1.id != user2.id


@pytest.mark.parametrize(
    "invalid_email",
    [
        ("invalid"),
        ("@"),
        ("@.com"),
        ("bla.com"),
        ("@bla.com"),
    ],
)
def test_if_raises_when_email_is_invalid(invalid_email):
    with pytest.raises(InvalidEmailError):
        Email(invalid_email)


def test_if_raises_when_name_is_blank(valid_data):
    valid_data["name"] = "  "
    with pytest.raises(InvalidUserError):
        User(**valid_data, id=ID.generate())


def test_if_allows_the_owner(valid_data):
    user = User(**valid_data, id=ID.generate())
    assert User.ensure_owned_by(user.id, user.id) is None


def test_if_denies_another_actor(valid_data):
    user = User(**valid_data, id=ID.generate())
    with pytest.raises(PermissionDeniedError):
        User.ensure_owned_by(user.id, ID.generate())


def test_if_changing_email_returns_a_new_user_and_keeps_the_rest(valid_data):
    user = User(**valid_data, id=ID.generate())
    changed = user.change_email(Email("new@gmail.com"))

    assert changed.email == Email("new@gmail.com")
    assert (changed.id, changed.name, changed.password) == (user.id, user.name, user.password)
    assert user.email == Email("test@gmail.com")


def test_if_renaming_validates_the_name(valid_data):
    user = User(**valid_data, id=ID.generate())
    assert user.rename("New").name == "New"
    with pytest.raises(InvalidUserError):
        user.rename("")
