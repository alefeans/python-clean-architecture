from dataclasses import dataclass
from typing import ClassVar, Final

# JSON escaping can expand one character to six bytes. Leave room for the envelope.
MAX_MESSAGE_LENGTH: Final = 100_000


def validate_text(text: str) -> None:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Message text must be a nonblank string")
    if len(text) > MAX_MESSAGE_LENGTH:
        raise ValueError(f"Message text must contain at most {MAX_MESSAGE_LENGTH} characters")


@dataclass(frozen=True, kw_only=True)
class PublishRequest:
    text: str

    def __post_init__(self) -> None:
        validate_text(self.text)


@dataclass(frozen=True, kw_only=True)
class MessagePublished:
    EVENT_TYPE: ClassVar[str] = "message.published"
    VERSION: ClassVar[int] = 1

    text: str

    def __post_init__(self) -> None:
        validate_text(self.text)
