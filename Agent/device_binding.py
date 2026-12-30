"""用户与设备的绑定关系。

持久化到 Agent/data/device_bindings.json：{ user_id: [device, ...] }。
游客会话不落库，绑定接口对游客返回空列表/拒绝写入。

从 txt 导入的设备会连同 OneNET 凭据（authorization 等）一起保存，
后端（Node）据此轮询每台设备的云端数据。
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import config

BINDING_FILE = config.BASE_DIR / "data" / "device_bindings.json"

# 凭据里允许保存的字段，其余内容一律丢弃
CREDENTIAL_KEYS = (
    "authorization",
    "device_secret",
    "res",
    "et",
    "method",
    "sign",
    "version",
    "mqtt",
)


def _clean_credentials(credentials: dict | None) -> dict:
    """只保留白名单字段，避免把整个 txt 塞进绑定记录。"""
    if not isinstance(credentials, dict):
        return {}
    cleaned = {}
    for key in CREDENTIAL_KEYS:
        value = credentials.get(key)
        if value in (None, "", {}, []):
            continue
        cleaned[key] = value
    return cleaned


class DeviceBindingStore:
    def __init__(self, file_path: Path | None = None):
        self.path = Path(file_path) if file_path else BINDING_FILE
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._bindings: dict[str, list[dict]] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self._bindings = {str(k): v for k, v in raw.items() if isinstance(v, list)}
        except (OSError, json.JSONDecodeError):
            self._bindings = {}

    def _persist(self) -> None:
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(self._bindings, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def list_devices(self, user_id: str) -> list[dict]:
        with self._lock:
            return [dict(d) for d in self._bindings.get(user_id, [])]

    def bind(
        self,
        user_id: str,
        device_id: str,
        name: str = "",
        product_id: str = "",
        credentials: dict | None = None,
        source: str = "manual",
    ) -> dict:
        device_id = (device_id or "").strip()
        if not device_id:
            raise ValueError("设备 ID 不能为空")
        cleaned = _clean_credentials(credentials)
        with self._lock:
            devices = self._bindings.setdefault(user_id, [])
            for d in devices:
                if d["device_id"] == device_id:
                    if name:
                        d["name"] = name
                    if product_id:
                        d["product_id"] = product_id
                    if cleaned:
                        d["credentials"] = cleaned
                    if source:
                        d["source"] = source
                    self._persist()
                    return dict(d)
            device = {
                "device_id": device_id,
                "name": (name or "").strip() or device_id,
                "product_id": (product_id or "").strip(),
                "source": source or "manual",
                "bound_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            if cleaned:
                device["credentials"] = cleaned
            devices.append(device)
            self._persist()
            return dict(device)

    def unbind(self, user_id: str, device_id: str) -> bool:
        with self._lock:
            devices = self._bindings.get(user_id, [])
            kept = [d for d in devices if d["device_id"] != device_id]
            if len(kept) == len(devices):
                return False
            self._bindings[user_id] = kept
            self._persist()
            return True

    def list_all_devices(self) -> list[dict]:
        """所有账号绑定的设备（按 product_id + device_id 去重）。

        后端用它还原需要轮询的设备清单；同一台设备被多个账号绑定时保留第一条。
        """
        with self._lock:
            seen: set[str] = set()
            result: list[dict] = []
            for devices in self._bindings.values():
                for device in devices:
                    key = f"{device.get('product_id', '')}/{device.get('device_id', '')}"
                    if key in seen:
                        continue
                    seen.add(key)
                    result.append(dict(device))
            return result

    def all_bindings(self) -> dict[str, list[dict]]:
        """按 user_id 分组的全部绑定（后台「不同用户的不同设备」视图用）。"""
        with self._lock:
            return {
                uid: [dict(d) for d in devices]
                for uid, devices in self._bindings.items()
            }
