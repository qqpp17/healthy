"""用户与设备的绑定关系。

持久化到 Agent/data/device_bindings.json：{ user_id: [device, ...] }。
游客会话不落库，绑定接口对游客返回空列表/拒绝写入。
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import config

BINDING_FILE = config.BASE_DIR / "data" / "device_bindings.json"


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

    def bind(self, user_id: str, device_id: str, name: str = "", product_id: str = "") -> dict:
        device_id = (device_id or "").strip()
        if not device_id:
            raise ValueError("设备 ID 不能为空")
        with self._lock:
            devices = self._bindings.setdefault(user_id, [])
            for d in devices:
                if d["device_id"] == device_id:
                    if name:
                        d["name"] = name
                        self._persist()
                    return dict(d)
            device = {
                "device_id": device_id,
                "name": (name or "").strip() or device_id,
                "product_id": (product_id or "").strip(),
                "bound_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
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
