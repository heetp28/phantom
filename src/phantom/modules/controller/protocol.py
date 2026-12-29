"""Protocol v1 parsing, validation, and constants."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from typing import Any

PROTOCOL_VERSION = 1

DEFAULT_TCP_PORT = 47500
DEFAULT_UDP_PORT = 47501
DEFAULT_DISCOVERY_PORT = 47502
MAX_TCP_LINE_BYTES = 16384
MAX_UDP_BYTES = 2048

MAX_TEXT_LENGTH = 4096
MAX_MOUSE_DELTA = 500.0
MAX_SCROLL_DELTA = 500.0

VALID_BUTTONS = frozenset({
    "A", "B", "X", "Y",
    "L1", "R1", "L2", "R2", "L3", "R3",
    "DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT",
    "START", "BACK", "HOME",
})

VALID_MOUSE_BUTTONS = frozenset({"left", "right", "middle"})
VALID_CLICK_ACTIONS = frozenset({"tap", "double", "down", "up"})
VALID_KEY_ACTIONS = frozenset({"tap", "down", "up"})

# Explicit key allowlist (no arbitrary strings ever reach SendInput).
ALLOWED_KEYS = frozenset({
    "ENTER", "BACKSPACE", "TAB", "ESCAPE", "SPACE",
    "DELETE", "INSERT", "HOME", "END", "PAGE_UP", "PAGE_DOWN",
    "UP", "DOWN", "LEFT", "RIGHT",
    "CTRL", "ALT", "SHIFT", "WIN",
    "F1", "F2", "F3", "F4", "F5", "F6",
    "F7", "F8", "F9", "F10", "F11", "F12",
    "CAPS_LOCK", "PRINT_SCREEN",
    "VOLUME_UP", "VOLUME_DOWN", "VOLUME_MUTE",
    "MEDIA_PLAY_PAUSE", "MEDIA_NEXT", "MEDIA_PREV",
    *"ABCDEFGHIJKLMNOPQRSTUVWXYZ",
    *"0123456789",
})

AUTHENTICATED_TYPES = frozenset({
    "ping",
    "pong",
    "controller_state",
    "mouse_move",
    "mouse_scroll",
    "mouse_click",
    "ghost_cursor_move",
    "ghost_cursor_click",
    "text_input",
    "key",
    "set_gamepad_mapping",
    "clipboard_get",
    "clipboard_set",
    "bookmarks_list",
    "bookmark_open",
    "quick_action",
    "release_all",
})


class ProtocolError(ValueError):
    """Structured error raised when an incoming packet is invalid."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class StickState:
    x: float
    y: float


@dataclass(frozen=True)
class TriggerState:
    l2: float
    r2: float


@dataclass(frozen=True)
class ControllerState:
    left_stick: StickState
    right_stick: StickState
    buttons: frozenset[str]
    triggers: TriggerState


def encode_message(payload: dict[str, Any]) -> bytes:
    """Serialize a v1 message as compact UTF-8 JSON."""
    data = {"version": PROTOCOL_VERSION, **payload}
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def encode_tcp_line(payload: dict[str, Any]) -> bytes:
    """Serialize a v1 message as newline-delimited JSON for TCP."""
    return encode_message(payload) + b"\n"


def decode_json_object(raw: bytes, max_bytes: int) -> dict[str, Any]:
    """Decode raw bytes into a validated JSON object dict."""
    if not raw:
        raise ProtocolError("empty_payload", "Empty message payload.")
    if len(raw) > max_bytes:
        raise ProtocolError("payload_too_large", f"Payload exceeds {max_bytes} bytes.")
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProtocolError("invalid_json", f"Malformed JSON payload: {exc}") from exc
    if not isinstance(obj, dict):
        raise ProtocolError("invalid_payload", "Message root must be a JSON object.")
    version = obj.get("version")
    if version != PROTOCOL_VERSION:
        raise ProtocolError(
            "bad_version",
            f"Unsupported protocol version {version!r}; expected {PROTOCOL_VERSION}.",
        )
    msg_type = obj.get("type")
    if not isinstance(msg_type, str) or not msg_type:
        raise ProtocolError("missing_type", "Message must include a non-empty string 'type'.")
    return obj


def _require_number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ProtocolError("invalid_payload", f"Field '{name}' must be a number.")
    num = float(value)
    if not math.isfinite(num):
        raise ProtocolError("invalid_payload", f"Field '{name}' must be finite.")
    return num


def _clamp(value: float, low: float, high: float) -> float:
    if value < low:
        return low
    if value > high:
        return high
    return value


def parse_sequence(msg: dict[str, Any]) -> int | None:
    """Validate optional UDP sequence number."""
    seq = msg.get("sequence")
    if seq is None:
        return None
    if isinstance(seq, bool) or not isinstance(seq, int) or seq < 0:
        raise ProtocolError("invalid_payload", "Field 'sequence' must be a non-negative integer.")
    return seq


def parse_controller_state(msg: dict[str, Any]) -> ControllerState:
    """Parse and clamp a controller_state message."""
    left_raw = msg.get("left_stick", {})
    right_raw = msg.get("right_stick", {})
    if not isinstance(left_raw, dict) or not isinstance(right_raw, dict):
        raise ProtocolError("invalid_payload", "Stick fields must be objects.")

    lx = _clamp(_require_number(left_raw.get("x", 0.0), "left_stick.x"), -1.0, 1.0)
    ly = _clamp(_require_number(left_raw.get("y", 0.0), "left_stick.y"), -1.0, 1.0)
    rx = _clamp(_require_number(right_raw.get("x", 0.0), "right_stick.x"), -1.0, 1.0)
    ry = _clamp(_require_number(right_raw.get("y", 0.0), "right_stick.y"), -1.0, 1.0)

    buttons_raw = msg.get("buttons", [])
    if not isinstance(buttons_raw, list):
        raise ProtocolError("invalid_payload", "Field 'buttons' must be a list.")
    buttons: set[str] = set()
    for item in buttons_raw:
        if not isinstance(item, str) or item not in VALID_BUTTONS:
            raise ProtocolError("invalid_button", f"Unknown gamepad button {item!r}.")
        buttons.add(item)

    triggers_raw = msg.get("triggers", {})
    if not isinstance(triggers_raw, dict):
        raise ProtocolError("invalid_payload", "Field 'triggers' must be an object.")
    l2 = _clamp(_require_number(triggers_raw.get("L2", 0.0), "triggers.L2"), 0.0, 1.0)
    r2 = _clamp(_require_number(triggers_raw.get("R2", 0.0), "triggers.R2"), 0.0, 1.0)

    return ControllerState(
        left_stick=StickState(x=lx, y=ly),
        right_stick=StickState(x=rx, y=ry),
        buttons=frozenset(buttons),
        triggers=TriggerState(l2=l2, r2=r2),
    )


def parse_mouse_delta(msg: dict[str, Any], limit: float = MAX_MOUSE_DELTA) -> tuple[float, float]:
    """Parse and clamp dx/dy for mouse_move or mouse_scroll."""
    dx = _clamp(_require_number(msg.get("dx", 0.0), "dx"), -limit, limit)
    dy = _clamp(_require_number(msg.get("dy", 0.0), "dy"), -limit, limit)
    return dx, dy


def parse_mouse_click(msg: dict[str, Any]) -> tuple[str, str]:
    """Parse button and action for mouse_click."""
    button = msg.get("button")
    action = msg.get("action", "tap")
    if not isinstance(button, str) or button not in VALID_MOUSE_BUTTONS:
        raise ProtocolError("invalid_payload", f"Invalid mouse button {button!r}.")
    if not isinstance(action, str) or action not in VALID_CLICK_ACTIONS:
        raise ProtocolError("invalid_payload", f"Invalid mouse click action {action!r}.")
    return button, action


def parse_text_input(msg: dict[str, Any]) -> str:
    """Parse and validate text_input payload."""
    text = msg.get("text")
    if not isinstance(text, str):
        raise ProtocolError("invalid_payload", "Field 'text' must be a string.")
    if len(text) > MAX_TEXT_LENGTH:
        raise ProtocolError("payload_too_large", f"Text exceeds {MAX_TEXT_LENGTH} characters.")
    return text


def parse_key_event(msg: dict[str, Any]) -> tuple[str, str]:
    """Parse and validate key event against ALLOWED_KEYS."""
    key = msg.get("key")
    action = msg.get("action", "tap")
    if not isinstance(key, str):
        raise ProtocolError("invalid_key", "Field 'key' must be a string.")
    normalized = key.upper()
    if normalized not in ALLOWED_KEYS:
        raise ProtocolError("invalid_key", f"Key {key!r} is not in the allowlist.")
    if not isinstance(action, str) or action not in VALID_KEY_ACTIONS:
        raise ProtocolError("invalid_payload", f"Invalid key action {action!r}.")
    return normalized, action


def parse_gamepad_mapping(
    msg: dict[str, Any],
) -> tuple[dict[str, str], dict[str, str], float | None]:
    """Validate button_map, trigger_mouse_map, and optional right_stick_mouse_speed."""
    button_map_raw = msg.get("button_map", {})
    if not isinstance(button_map_raw, dict):
        raise ProtocolError("invalid_payload", "Field 'button_map' must be an object.")
    button_map: dict[str, str] = {}
    for btn, key in button_map_raw.items():
        if not isinstance(btn, str) or btn.upper() not in VALID_BUTTONS:
            raise ProtocolError("invalid_button", f"Unknown gamepad button {btn!r}.")
        if not isinstance(key, str) or key.upper() not in ALLOWED_KEYS:
            raise ProtocolError("invalid_key", f"Key {key!r} is not in the allowlist.")
        button_map[btn.upper()] = key.upper()

    trigger_raw = msg.get("trigger_mouse_map", {})
    if not isinstance(trigger_raw, dict):
        raise ProtocolError("invalid_payload", "Field 'trigger_mouse_map' must be an object.")
    trigger_map: dict[str, str] = {}
    for trig, mouse_btn in trigger_raw.items():
        if not isinstance(trig, str) or trig.upper() not in {"L2", "R2"}:
            raise ProtocolError("invalid_payload", f"Invalid trigger {trig!r}.")
        if not isinstance(mouse_btn, str) or mouse_btn.lower() not in VALID_MOUSE_BUTTONS:
            raise ProtocolError("invalid_payload", f"Invalid mouse button {mouse_btn!r}.")
        trigger_map[trig.upper()] = mouse_btn.lower()

    speed: float | None = None
    if "right_stick_mouse_speed" in msg and msg["right_stick_mouse_speed"] is not None:
        speed = _clamp(_require_number(msg["right_stick_mouse_speed"], "right_stick_mouse_speed"), 2.0, 60.0)

    return button_map, trigger_map, speed


def error_response(code: str, message: str) -> dict[str, Any]:
    """Build a structured v1 error message."""
    return {"type": "error", "code": code, "message": message}
