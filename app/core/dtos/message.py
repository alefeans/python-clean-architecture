import re
from dataclasses import dataclass
from typing import Annotated, ClassVar, Final

from pydantic import Field

# JSON escaping can expand one character to six bytes. Leave room for the envelope.
MAX_MESSAGE_LENGTH: Final = 100_000
type MessageText = Annotated[
    str, Field(pattern=re.compile(r"\S"), max_length=MAX_MESSAGE_LENGTH)
]


@dataclass(frozen=True, kw_only=True)
class PublishRequest:
    text: MessageText


@dataclass(frozen=True, kw_only=True)
class MessagePublished:
    EVENT_TYPE: ClassVar[str] = "message.published"
    VERSION: ClassVar[int] = 1

    text: MessageText
