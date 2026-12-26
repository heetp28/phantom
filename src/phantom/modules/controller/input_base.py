"""Abstract interfaces for modular mouse, keyboard, and gamepad backends."""

from __future__ import annotations

from abc import ABC, abstractmethod

from .protocol import ControllerState


class MouseBackend(ABC):
    @abstractmethod
    def move(self, dx: float, dy: float) -> None: ...

    @abstractmethod
    def click(self, button: str, action: str) -> None: ...

    @abstractmethod
    def scroll(self, dx: float, dy: float) -> None: ...

    @abstractmethod
    def release_all(self) -> None: ...


class KeyboardBackend(ABC):
    @abstractmethod
    def type_text(self, text: str) -> None: ...

    @abstractmethod
    def key_event(self, key: str, action: str) -> None: ...

    @abstractmethod
    def release_all(self) -> None: ...


class GamepadBackend(ABC):
    @abstractmethod
    def apply_state(self, state: ControllerState) -> None: ...

    @abstractmethod
    def release_all(self) -> None: ...


class InputHub:
    """Coordinates mouse, keyboard, and gamepad adapters with a unified release_all()."""

    def __init__(
        self,
        mouse: MouseBackend,
        keyboard: KeyboardBackend,
        gamepad: GamepadBackend,
    ) -> None:
        self.mouse = mouse
        self.keyboard = keyboard
        self.gamepad = gamepad

    def release_all(self) -> None:
        self.mouse.release_all()
        self.keyboard.release_all()
        self.gamepad.release_all()
