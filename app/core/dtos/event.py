from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, kw_only=True)
class Event[T]:
    id: UUID
    event_type: str
    version: int
    payload: T
