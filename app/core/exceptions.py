"""Core domain exceptions."""


class DomainException(Exception):
    """Base exception for domain errors."""


class UserNotFoundError(DomainException):
    """Raised when a user is not found."""


class UserAlreadyExistsError(DomainException):
    """Raised when attempting to create a user that already exists."""


class AuthenticationFailedError(DomainException):
    """Raised when authentication fails."""


class PermissionDeniedError(DomainException):
    """Raised when a user acts on an account that is not their own."""


class TooManyLoginAttemptsError(DomainException):
    """Raised when too many logins failed recently."""

    def __init__(self, retry_after: int) -> None:
        super().__init__(f"Too many failed logins, retry in {retry_after}s")
        self.retry_after = retry_after


class InvalidUserError(DomainException):
    """Raised when user data is invalid."""


class PublicationError(DomainException):
    """Message delivery could not be confirmed."""
