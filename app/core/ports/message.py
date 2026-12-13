from typing import Protocol
from uuid import UUID


class MessageRecorder(Protocol):
    def record(self, message_id: UUID, text: str) -> None:
        """Record a received message or raise if recording fails."""
        ...
