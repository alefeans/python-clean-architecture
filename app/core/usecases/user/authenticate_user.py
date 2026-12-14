from dataclasses import dataclass

from app.core.dtos.user import UserResponse
from app.core.exceptions import AuthenticationFailedError, TooManyLoginAttemptsError
from app.core.ports.crypto import Hasher
from app.core.ports.login_attempts import LoginAttempts
from app.core.ports.user import UserRepo
from app.core.value_objects.email import Email, InvalidEmailError
from app.logger import setup_logger

logger = setup_logger(__name__)


@dataclass(frozen=True)
class AuthenticateUserUsecase:
    user_repo: UserRepo
    hasher: Hasher
    attempts: LoginAttempts

    async def execute(self, email_str: str, password_str: str, client: str) -> UserResponse:
        """Authenticates a user.

        Args:
            email_str: The user's email string.
            password_str: The user's password string.
            client: The caller's address. Failures are counted per email and client.

        Returns:
            UserResponse: The authenticated user data.

        Raises:
            TooManyLoginAttemptsError: If this email and client failed too often recently.
            AuthenticationFailedError: If authentication fails.
        """
        key = f"{email_str.strip().lower()}|{client}"
        # Check before the password, so a blocked caller learns nothing from more guesses.
        if retry_after := await self.attempts.blocked_for(key):
            logger.warning("login_blocked", email=email_str, client=client)
            raise TooManyLoginAttemptsError(retry_after)

        user = None
        try:
            user = await self.user_repo.get_by_email(Email(email_str))
        except InvalidEmailError:
            pass
        if not user or not self.hasher.verify(password_str, user.password.value):
            await self.attempts.record_failure(key)
            raise AuthenticationFailedError("Invalid credentials")

        await self.attempts.reset(key)
        logger.info("user_authenticated", email=email_str)
        return UserResponse(id=str(user.id), name=user.name, email=user.email.value)
