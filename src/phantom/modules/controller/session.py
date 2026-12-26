"""Active session state, UDP sequence tracking, and deadman timeout handling."""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass, field


@dataclass
class Session:
    session_id: str
    device_id: str
    device_name: str
    client_ip: str
    created_at: float = field(default_factory=time.monotonic)
    last_activity: float = field(default_factory=time.monotonic)
    udp_sequences: dict[str, int] = field(default_factory=dict)
    released: bool = True

    def touch(self) -> None:
        self.last_activity = time.monotonic()

    def accept_sequence(self, stream_type: str, sequence: int | None) -> bool:
        if sequence is None:
            return True
        last = self.udp_sequences.get(stream_type)
        if last is not None and sequence <= last:
            return False
        self.udp_sequences[stream_type] = sequence
        return True

    def is_expired(self, timeout_seconds: float) -> bool:
        return (time.monotonic() - self.last_activity) >= timeout_seconds


class SessionManager:
    """Tracks authenticated sessions and supports single active controller safety."""

    def __init__(self, deadman_timeout_ms: int = 500) -> None:
        self._deadman_seconds = deadman_timeout_ms / 1000.0
        self._sessions: dict[str, Session] = {}

    @property
    def deadman_timeout_seconds(self) -> float:
        return self._deadman_seconds

    def create(self, device_id: str, device_name: str, client_ip: str) -> Session:
        session_id = f"s_{secrets.token_hex(8)}"
        session = Session(
            session_id=session_id,
            device_id=device_id,
            device_name=device_name,
            client_ip=client_ip,
        )
        self._sessions[session_id] = session
        return session

    def get(self, session_id: str | None) -> Session | None:
        if not session_id or not isinstance(session_id, str):
            return None
        return self._sessions.get(session_id)

    def remove(self, session_id: str) -> Session | None:
        return self._sessions.pop(session_id, None)

    def expired_active_sessions(self) -> list[Session]:
        return [
            session
            for session in self._sessions.values()
            if not session.released and session.is_expired(self._deadman_seconds)
        ]

    def active_count(self) -> int:
        return len(self._sessions)
