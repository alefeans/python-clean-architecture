"""Core domain exceptions."""


class DomainException(Exception):
    """Base exception for domain errors."""


class InvalidValueError(DomainException):
    """Raised when a value does not satisfy its rules."""


class NotFoundError(DomainException):
    """Raised when a requested resource does not exist."""


class ConflictError(DomainException):
    """Raised when an operation conflicts with existing state."""


class UserNotFoundError(NotFoundError):
    """Raised when a user is not found."""


class UserAlreadyExistsError(ConflictError):
    """Raised when attempting to create a user that already exists."""


class AuthenticationFailedError(DomainException):
    """Raised when authentication fails."""


class PermissionDeniedError(DomainException):
    """Raised when a user acts on an account that is not their own."""


class InvalidUserError(InvalidValueError):
    """Raised when user data is invalid."""


class EventAlreadyProcessedError(DomainException):
    """Raised when an event was already processed."""


class PublicationError(DomainException):
    """Message delivery could not be confirmed."""
