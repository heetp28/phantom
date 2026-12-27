"""Device pairing, 6-digit code generation, token persistence, and rate limiting."""

from __future__ import annotations

import hmac
import json
import logging
import secrets
import time
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class TrustedDevice:
    device_id: str
    device_name: str
    token: str
    paired_at: float


class PairingError(ValueError):
    """Raised when pairing or token authentication fails."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class PairingManager:
    """Manages pairing codes, trusted device tokens, and attempt rate limits."""

    def __init__(
        self,
        store_path: Path | None = None,
        pairing_code: str | None = None,
        max_attempts: int = 5,
        lockout_seconds: float = 30.0,
        use_db: bool = True,
    ) -> None:
        self._store_path = store_path
        self._use_db = use_db
        self._pairing_code = pairing_code or self._generate_code()
        self._max_attempts = max_attempts
        self._lockout_seconds = lockout_seconds
        self._failed_attempts: dict[str, list[float]] = {}
        self._devices: dict[str, TrustedDevice] = {}
        self._load()

    @property
    def pairing_code(self) -> str:
        return self._pairing_code

    def rotate_code(self) -> str:
        self._pairing_code = self._generate_code()
        return self._pairing_code

    @staticmethod
    def _generate_code() -> str:
        return f"{secrets.randbelow(1_000_000):06d}"

    def _check_rate_limit(self, client_ip: str) -> None:
        now = time.monotonic()
        window_start = now - self._lockout_seconds
        attempts = [t for t in self._failed_attempts.get(client_ip, []) if t >= window_start]
        self._failed_attempts[client_ip] = attempts
        if len(attempts) >= self._max_attempts:
            raise PairingError(
                "rate_limited",
                f"Too many failed pairing attempts. Try again in {int(self._lockout_seconds)}s.",
            )

    def _record_failure(self, client_ip: str) -> None:
        self._failed_attempts.setdefault(client_ip, []).append(time.monotonic())

    def _clear_failures(self, client_ip: str) -> None:
        self._failed_attempts.pop(client_ip, None)

    def authenticate_or_pair(
        self,
        client_ip: str,
        device_id: str,
        device_name: str,
        pairing_code: str | None = None,
        device_token: str | None = None,
    ) -> tuple[TrustedDevice, bool]:
        if not isinstance(device_id, str) or not device_id.strip():
            raise PairingError("invalid_payload", "Field 'device_id' must be a non-empty string.")
        device_id = device_id.strip()[:128]
        device_name = (device_name or "Android Device").strip()[:64]

        self._check_rate_limit(client_ip)

        if device_token:
            existing = self._devices.get(device_id)
            if existing and hmac.compare_digest(existing.token, device_token):
                existing.device_name = device_name
                self._clear_failures(client_ip)
                self._save()
                return existing, False
            self._record_failure(client_ip)
            raise PairingError("unauthorized", "Invalid or revoked device token.")

        if pairing_code is None or not isinstance(pairing_code, str):
            self._record_failure(client_ip)
            raise PairingError("unauthorized", "Pairing code or device token is required.")

        if not hmac.compare_digest(pairing_code.strip(), self._pairing_code):
            self._record_failure(client_ip)
            raise PairingError("invalid_code", "Incorrect pairing code.")

        token = secrets.token_urlsafe(32)
        device = TrustedDevice(
            device_id=device_id,
            device_name=device_name,
            token=token,
            paired_at=time.time(),
        )
        self._devices[device_id] = device
        self._clear_failures(client_ip)
        self._save()
        logger.info("Paired new device %s (%s) from %s", device_name, device_id, client_ip)
        return device, True

    def list_devices(self) -> list[TrustedDevice]:
        return list(self._devices.values())

    def revoke_device(self, device_id: str) -> bool:
        removed = self._devices.pop(device_id, None) is not None
        if removed:
            if self._use_db:
                try:
                    from phantom.core.database import delete_trusted_device
                    delete_trusted_device(device_id)
                except Exception as exc:
                    logger.warning("Failed to delete trusted device %s from SQLite: %s", device_id, exc)
            else:
                self._save()
        return removed

    def _load_json_devices(self, path: Path) -> dict[str, TrustedDevice]:
        loaded: dict[str, TrustedDevice] = {}
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return loaded
        for device_id, info in raw.items():
            if not isinstance(info, dict):
                continue
            token = info.get("token")
            if not isinstance(token, str) or not token:
                continue
            loaded[device_id] = TrustedDevice(
                device_id=device_id,
                device_name=str(info.get("device_name", "Android Device")),
                token=token,
                paired_at=float(info.get("paired_at", 0.0)),
            )
        return loaded

    def _load(self) -> None:
        if self._use_db:
            try:
                from phantom.core.database import get_trusted_devices, upsert_trusted_device

                rows = get_trusted_devices()
                for row in rows:
                    self._devices[row["device_id"]] = TrustedDevice(
                        device_id=row["device_id"],
                        device_name=row["device_name"],
                        token=row["token"],
                        paired_at=float(row.get("paired_at", 0.0)),
                    )

                # One-time migration from legacy JSON file if DB table is empty
                if not self._devices and self._store_path and self._store_path.is_file():
                    legacy = self._load_json_devices(self._store_path)
                    for dev in legacy.values():
                        self._devices[dev.device_id] = dev
                        upsert_trusted_device(dev.device_id, dev.device_name, dev.token, dev.paired_at)
                    if legacy:
                        logger.info("Migrated %d trusted controller device(s) into SQLite.", len(legacy))
                return
            except Exception as exc:
                logger.warning("SQLite trusted devices unavailable, falling back to JSON: %s", exc)

        if not self._store_path or not self._store_path.exists():
            return
        try:
            self._devices = self._load_json_devices(self._store_path)
        except Exception as exc:
            logger.warning("Failed to load trusted devices from %s: %s", self._store_path, exc)

    def _save(self) -> None:
        if self._use_db:
            try:
                from phantom.core.database import upsert_trusted_device

                for d in self._devices.values():
                    upsert_trusted_device(d.device_id, d.device_name, d.token, d.paired_at)
                return
            except Exception as exc:
                logger.warning("Failed to save trusted devices to SQLite: %s", exc)

        if not self._store_path:
            return
        try:
            self._store_path.parent.mkdir(parents=True, exist_ok=True)
            data = {
                d.device_id: {
                    "device_name": d.device_name,
                    "token": d.token,
                    "paired_at": d.paired_at,
                }
                for d in self._devices.values()
            }
            self._store_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except Exception as exc:
            logger.warning("Failed to save trusted devices to %s: %s", self._store_path, exc)
