"""设备 txt 导入端到端冒烟测试。

需要 Agent(8001) 与后端(3000) 都在运行：
    python Agent/test_device_import_e2e.py

覆盖：注册 → 解析 txt → 导入绑定 → 后端登记 → 绑定文件落盘 → 解绑 → 后端注销。
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

AGENT = "http://127.0.0.1:8001"
SERVER = "http://127.0.0.1:3000"
BINDING_FILE = Path(__file__).resolve().parent / "data" / "device_bindings.json"

SAMPLE_TXT = """产品ID：Uv9oz0ubQZ
设备ID:	max30102
设备密钥：EXAMPLE_DEVICE_SECRET=

token生成信息：
res格式：products/Uv9oz0ubQZ/devices/max30102
时间戳:1848906885
个人生成的token：
version=2018-10-31&res=products%2FUv9oz0ubQZ%2Fdevices%2Fmax30102&et=1848906885&method=md5&sign=EXAMPLE_FAKE_SIGN%3D%3D
"""

failures: list[str] = []


def call(url, method="GET", payload=None, token=""):
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "ignore")
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, {"raw": raw}
    except Exception as exc:  # 服务没起来
        return 0, {"error": str(exc)}


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        print(f"  PASS  {name}")
    else:
        failures.append(f"{name} {detail}")
        print(f"  FAIL  {name} {detail}")


def bound_by_others(device_id: str) -> bool:
    """该设备是否仍被其他账号绑定。"""
    if not BINDING_FILE.exists():
        return False
    try:
        raw = json.loads(BINDING_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return any(
        d.get("device_id") == device_id
        for devices in raw.values()
        for d in devices
        if isinstance(d, dict)
    )


def main() -> int:
    print("[1] 注册测试账号")
    username = f"imp_{int(time.time()) % 1000000}"
    status, reg = call(
        f"{AGENT}/api/auth/register",
        "POST",
        {"username": username, "password": "test123456", "nickname": "导入冒烟"},
    )
    check("注册成功", status == 200 and reg.get("code") == 0, f"{status} {reg}")
    token = reg.get("token") or ""
    check("拿到 token", bool(token))

    print("[2] 解析 txt（不绑定）")
    status, parsed = call(
        f"{AGENT}/api/user/devices/import/parse",
        "POST",
        {"content": SAMPLE_TXT, "filename": "onenet.txt"},
        token,
    )
    check("解析接口 200", status == 200, f"{status} {parsed}")
    info = parsed.get("profile") or {}
    check("产品 ID", info.get("product_id") == "Uv9oz0ubQZ", str(info.get("product_id")))
    check("设备 ID", info.get("device_id") == "max30102", str(info.get("device_id")))
    check("识别到 token", info.get("has_authorization") is True)
    check(
        "密钥脱敏",
        "EXAMPLE_DEVICE_SECRET=" not in json.dumps(info, ensure_ascii=False),
    )

    print("[3] 导入并绑定")
    status, imported = call(
        f"{AGENT}/api/user/devices/import",
        "POST",
        {"content": SAMPLE_TXT, "filename": "onenet.txt"},
        token,
    )
    check("导入接口 200", status == 200, f"{status} {imported}")
    device = imported.get("device") or {}
    check("绑定 device_id", device.get("device_id") == "max30102", str(device.get("device_id")))
    check("绑定 product_id", device.get("product_id") == "Uv9oz0ubQZ", str(device.get("product_id")))
    check("来源标记 import", device.get("source") == "import", str(device.get("source")))
    check("凭据已保存", bool((device.get("credentials") or {}).get("authorization")))
    check("后端已登记", imported.get("registered") is True, str(imported.get("registered")))

    print("[4] 账号绑定列表")
    status, bound = call(f"{AGENT}/api/user/devices", "GET", None, token)
    devices = bound.get("devices") or []
    check("绑定列表含该设备", any(d.get("device_id") == "max30102" for d in devices))

    print("[5] 后端设备清单")
    status, backend = call(f"{SERVER}/api/devices")
    list_data = backend.get("data") or []
    check("后端返回设备列表", isinstance(list_data, list) and len(list_data) >= 1, str(list_data)[:200])
    target = next((d for d in list_data if d.get("deviceId") == "max30102"), {})
    check("后端含导入设备", bool(target), str(list_data)[:300])
    check("后端记录产品 ID", target.get("productId") == "Uv9oz0ubQZ", str(target.get("productId")))

    print("[6] 绑定文件落盘")
    if BINDING_FILE.exists():
        raw = json.loads(BINDING_FILE.read_text(encoding="utf-8"))
        found = [
            d for devices in raw.values() for d in devices
            if isinstance(d, dict) and d.get("device_id") == "max30102"
        ]
        check("文件含该设备", len(found) > 0)
        check("文件含 token", bool((found[0].get("credentials") or {}).get("authorization")) if found else False)
    else:
        check("绑定文件存在", False, str(BINDING_FILE))

    print("[7] 解绑")
    status, _ = call(f"{AGENT}/api/user/devices/unbind", "POST", {"device_id": "max30102"}, token)
    check("解绑成功", status == 200, str(status))
    time.sleep(1)

    status, backend = call(f"{SERVER}/api/devices")
    list_data = backend.get("data") or []
    still = any(d.get("deviceId") == "max30102" and d.get("source") == "import" for d in list_data)
    if bound_by_others("max30102"):
        check("其他账号仍绑定，后端保留轮询", still, str(list_data)[:200])
    else:
        check("后端已注销导入设备", not still, str(list_data)[:200])

    print("-" * 50)
    print(f"失败项：{len(failures)}")
    for item in failures:
        print("  -", item)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
