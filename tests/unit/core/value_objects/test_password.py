import pytest

from app.core.exceptions import DomainException
from app.core.value_objects.password import InvalidPasswordError, PasswordHash, PlainPassword


def test_plain_password_keeps_its_value():
    assert PlainPassword("validpassword").value == "validpassword"


@pytest.mark.parametrize("password", ["12345678", "a" * 100])
def test_plain_password_accepts_the_length_limits(password):
    assert PlainPassword(password).value == password


@pytest.mark.parametrize("password", ["", "1234567", "a" * 101])
def test_plain_password_rejects_lengths_out_of_range(password):
    with pytest.raises(InvalidPasswordError, match="Password size must be between 8 and 100"):
        PlainPassword(password)


def test_password_hash_is_not_length_validated():
    assert PasswordHash("x").value == "x"


def test_password_hash_rejects_an_empty_value():
    with pytest.raises(InvalidPasswordError, match="Password hash cannot be empty"):
        PasswordHash("")


def test_password_error_is_a_domain_exception():
    assert issubclass(InvalidPasswordError, DomainException)
