from dataclasses import dataclass
from typing import ClassVar


@dataclass(frozen=True, kw_only=True)
class MessagePublished:
    EVENT_TYPE: ClassVar[str] = "message.published"
    VERSION: ClassVar[int] = 1

    text: str
