from collections import defaultdict
from threading import Lock
from typing import Any, Callable

from phantom.core.logging import get_logger

logger = get_logger("events")


class EventBus:
    """Thread-safe publish/subscribe event bus for Phantom modules."""

    def __init__(self) -> None:
        self._listeners: dict[str, list[Callable[[Any], None]]] = defaultdict(list)
        self._lock = Lock()

    def subscribe(self, event_type: str, callback: Callable[[Any], None]) -> None:
        """Register a callback for a specific event type."""
        with self._lock:
            if callback not in self._listeners[event_type]:
                self._listeners[event_type].append(callback)

    def unsubscribe(self, event_type: str, callback: Callable[[Any], None]) -> None:
        """Unregister a callback for an event type."""
        with self._lock:
            if callback in self._listeners[event_type]:
                self._listeners[event_type].remove(callback)

    def publish(self, event_type: str, data: Any = None) -> None:
        """Publish an event to all registered listeners."""
        with self._lock:
            callbacks = list(self._listeners.get(event_type, []))

        for callback in callbacks:
            try:
                callback(data)
            except Exception as exc:
                logger.error(
                    "Error executing event listener for '%s': %s",
                    event_type,
                    exc,
                    exc_info=True,
                )


# Global singleton instance
bus = EventBus()
