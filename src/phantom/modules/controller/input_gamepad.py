"""Driverless keyboard & mouse gamepad mapping backend."""

from __future__ import annotations

import logging
from typing import Any

from .input_base import GamepadBackend, KeyboardBackend, MouseBackend
from .protocol import ControllerState, StickState, TriggerState

logger = logging.getLogger(__name__)

_NEUTRAL_STATE = ControllerState(
    left_stick=StickState(0.0, 0.0),
    right_stick=StickState(0.0, 0.0),
    buttons=frozenset(),
    triggers=TriggerState(0.0, 0.0),
)

DEFAULT_BUTTON_KEY_MAP: dict[str, str] = {
    "A": "SPACE",
    "B": "CTRL",
    "X": "R",
    "Y": "F",
    "L1": "Q",
    "R1": "E",
    "L3": "SHIFT",
    "R3": "V",
    "DPAD_UP": "UP",
    "DPAD_DOWN": "DOWN",
    "DPAD_LEFT": "LEFT",
    "DPAD_RIGHT": "RIGHT",
    "START": "ESCAPE",
    "BACK": "TAB",
    "HOME": "WIN",
}

DEFAULT_TRIGGER_MOUSE_MAP: dict[str, str] = {
    "L2": "right",
    "R2": "left",
}


class KeyboardMouseGamepadBackend(GamepadBackend):
    def __init__(
        self,
        keyboard: KeyboardBackend,
        mouse: MouseBackend,
        config: dict[str, Any] | None = None,
    ) -> None:
        cfg = config or {}
        self._keyboard = keyboard
        self._mouse = mouse

        self._stick_threshold = float(cfg.get("left_stick_threshold", 0.25))
        self._trigger_threshold = float(cfg.get("trigger_threshold", 0.5))
        self._right_stick_speed = float(cfg.get("right_stick_mouse_speed", 16.0))
        self._right_stick_deadzone = float(cfg.get("right_stick_deadzone", 0.12))

        self._button_map: dict[str, str] = {
            **DEFAULT_BUTTON_KEY_MAP,
            **{k.upper(): str(v).upper() for k, v in cfg.get("button_map", {}).items()},
        }
        self._trigger_mouse_map: dict[str, str] = {
            **DEFAULT_TRIGGER_MOUSE_MAP,
            **{k.upper(): str(v).lower() for k, v in cfg.get("trigger_mouse_map", {}).items()},
        }

        self._pressed_keys: set[str] = set()
        self._pressed_mouse_buttons: set[str] = set()
        self.last_state: ControllerState = _NEUTRAL_STATE

    def apply_state(self, state: ControllerState) -> None:
        desired_keys: set[str] = set()
        desired_mouse: set[str] = set()

        if state.left_stick.y < -self._stick_threshold:
            desired_keys.add("W")
        elif state.left_stick.y > self._stick_threshold:
            desired_keys.add("S")

        if state.left_stick.x < -self._stick_threshold:
            desired_keys.add("A")
        elif state.left_stick.x > self._stick_threshold:
            desired_keys.add("D")

        for btn in state.buttons:
            key = self._button_map.get(btn)
            if key:
                desired_keys.add(key)

        if state.triggers.l2 >= self._trigger_threshold:
            mouse_btn = self._trigger_mouse_map.get("L2")
            if mouse_btn:
                desired_mouse.add(mouse_btn)
        if state.triggers.r2 >= self._trigger_threshold:
            mouse_btn = self._trigger_mouse_map.get("R2")
            if mouse_btn:
                desired_mouse.add(mouse_btn)

        for key in self._pressed_keys - desired_keys:
            self._keyboard.key_event(key, "up")
        for key in desired_keys - self._pressed_keys:
            self._keyboard.key_event(key, "down")
        self._pressed_keys = desired_keys

        for mb in self._pressed_mouse_buttons - desired_mouse:
            self._mouse.click(mb, "up")
        for mb in desired_mouse - self._pressed_mouse_buttons:
            self._mouse.click(mb, "down")
        self._pressed_mouse_buttons = desired_mouse

        rx = state.right_stick.x
        ry = state.right_stick.y
        if abs(rx) >= self._right_stick_deadzone or abs(ry) >= self._right_stick_deadzone:
            dx = rx * self._right_stick_speed if abs(rx) >= self._right_stick_deadzone else 0.0
            dy = ry * self._right_stick_speed if abs(ry) >= self._right_stick_deadzone else 0.0
            self._mouse.move(dx, dy)

        self.last_state = state

    def update_mapping(
        self,
        button_map: dict[str, str] | None = None,
        trigger_mouse_map: dict[str, str] | None = None,
        right_stick_speed: float | None = None,
    ) -> None:
        self.release_all()
        if button_map is not None:
            self._button_map.update({k.upper(): v.upper() for k, v in button_map.items()})
        if trigger_mouse_map is not None:
            self._trigger_mouse_map.update(
                {k.upper(): v.lower() for k, v in trigger_mouse_map.items()}
            )
        if right_stick_speed is not None:
            self._right_stick_speed = max(2.0, min(60.0, float(right_stick_speed)))

    def release_all(self) -> None:
        for key in list(self._pressed_keys):
            self._keyboard.key_event(key, "up")
        self._pressed_keys.clear()

        for mb in list(self._pressed_mouse_buttons):
            self._mouse.click(mb, "up")
        self._pressed_mouse_buttons.clear()

        self.last_state = _NEUTRAL_STATE
