"""后台用户洞察聚合单元测试。

不依赖运行中的服务，直接对 MemoryManager / DeviceBindingStore /
UserAuthStore / Moderation / UserInsight 做内存级验证：

    python Agent/test_admin_insight.py
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import admin as admin_mod  # noqa: E402
import memory as memory_mod  # noqa: E402
from device_binding import DeviceBindingStore  # noqa: E402
from moderation import Moderation  # noqa: E402
from user_auth import UserAuthStore  # noqa: E402
from user_insight import UserInsight  # noqa: E402

failures: list[str] = []
passed = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global passed
    if condition:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failures.append(f"{name} {detail}")
        print(f"  FAIL  {name} {detail}")


class _FakeVectorMemory:
    """把向量库换成内存实现，避免污染真实 Agent/data。"""

    def __init__(self):
        self.directory = Path(tempfile.mkdtemp(prefix="insight_vec_"))
        self._collections: dict[str, object] = {}

    def collection(self, name: str):
        if name not in self._collections:
            self._collections[name] = _FakeCollection(self.directory / f"{name}.jsonl")
        return self._collections[name]

    def stats(self) -> dict:
        return {name: col.count() for name, col in self._collections.items()}


class _FakeCollection:
    def __init__(self, path: Path):
        self.path = path
        self._items: list[dict] = []

    def add(self, id: str, text: str, meta: dict | None = None) -> dict:
        self._items = [it for it in self._items if it.get("id") != id]
        self._items.append({"id": id, "text": text, "meta": meta or {}})
        return {"id": id}

    def all(self) -> list[dict]:
        return [{"id": it["id"], "text": it["text"], "meta": it.get("meta", {})} for it in self._items]

    def count(self) -> int:
        return len(self._items)

    def delete(self, id: str) -> bool:
        before = len(self._items)
        self._items = [it for it in self._items if it.get("id") != id]
        return len(self._items) < before

    def search(self, query, top_k=5, min_score=0.0, filter_meta=None):
        return []


def build_memory() -> memory_mod.MemoryManager:
    """构造一个不落盘的 MemoryManager（画像目录临时重定向）。"""
    mem = memory_mod.MemoryManager.__new__(memory_mod.MemoryManager)
    mem._short = {}
    mem._profiles = {}
    mem._lock = threading.Lock()
    mem.vectors = _FakeVectorMemory()
    mem.long_term = mem.vectors.collection("long_term_memory")
    return mem


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="insight_test_"))
    # 画像目录临时重定向，避免写真实 data/profiles
    memory_mod.PROFILE_DIR = tmp / "profiles"
    memory_mod.PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    import moderation as moderation_mod

    moderation_mod.MOD_FILE = tmp / "moderation.json"
    moderation_mod.STATS_FILE = tmp / "moderation_stats.json"

    print("[1] 记忆写入：模型标注与拆解记录")
    mem = build_memory()
    mem.remember("usr_a", "用户问：血压高怎么办", kind="qa", model="qwen-plus",
                 extra={"intent": "chat", "mode": "online", "session_id": "s1"},
                 decompose={"plan": "先查手册", "steps": [{"stage": "S4", "name": "查资料"}],
                            "sources": ["QA-001"], "gaps": []})
    mem.remember("usr_a", "用户问：头晕", kind="qa", model="qwen-vl-max-latest",
                 extra={"intent": "vision", "mode": "online", "session_id": "s1"},
                 decompose={"plan": "先识图", "steps": [], "sources": [], "gaps": []})
    mem.remember("usr_b", "用户问：膝盖疼", kind="qa", model="qwen-plus",
                 extra={"intent": "chat", "mode": "online", "session_id": "s2"},
                 decompose={"plan": "查手册", "steps": [], "sources": [], "gaps": []})
    mem.remember("usr_b", "旧数据没有模型字段", kind="fact")

    a_mems = mem.user_memories("usr_a")
    check("用户记忆按 user_id 隔离", len(a_mems) == 2 and all(m["meta"]["user_id"] == "usr_a" for m in a_mems))
    check("记忆写入带模型标注", mem.model_of(a_mems[0]) in ("qwen-plus", "qwen-vl-max-latest"))
    check("旧记忆回落为「未标注」", mem.model_of(mem.user_memories("usr_b")[1]) == "未标注")
    check("拆解记录随记忆保存", bool(a_mems[0]["meta"].get("decompose")))

    stats = mem.model_stats(a_mems)
    check("模型维度统计条数正确", sum(s["count"] for s in stats) == 2, str(stats))
    check("模型维度区分不同模型", len({s["model"] for s in stats}) == 2, str(stats))

    mstats = mem.memory_stats(a_mems)
    check("记忆类型维度统计", mstats["by_kind"].get("qa") == 2, str(mstats["by_kind"]))
    check("意图维度统计", mstats["by_intent"].get("chat") == 1 and mstats["by_intent"].get("vision") == 1,
          str(mstats["by_intent"]))
    check("会话维度统计", len(mstats["sessions"]) == 1, str(mstats["sessions"]))

    print("[2] 记忆管理：删除 / 后台备注 / 画像编辑")
    note = mem.add_admin_note("usr_a", "家属希望提醒复诊", "admin")
    check("后台备注写入成功", bool(note.get("id")))
    notes = [m for m in mem.user_memories("usr_a") if m["meta"].get("kind") == "admin_note"]
    check("后台备注归属正确", len(notes) == 1 and notes[0]["meta"]["model"] == "admin")

    victim = a_mems[0]["id"]
    check("删除本人记忆成功", mem.delete_memory("usr_a", victim))
    check("删除后记忆减少", len(mem.user_memories("usr_a")) == 2)
    check("不能删别人的记忆", mem.delete_memory("usr_b", victim) is False)

    mem.update_profile("usr_a", {"conditions": ["高血压"], "age": 68, "notes": "社区医生随访"})
    prof = mem.profile_data("usr_a")
    check("画像可被后台修正", prof["conditions"] == ["高血压"] and prof["age"] == 68, str(prof))
    check("画像摘要可用", "高血压" in mem.profile("usr_a").summary_text())

    print("[3] 违禁词命中统计")
    mod = Moderation()
    mod.policy["input_block"] = ["自杀"]
    mod.policy["output_block"] = ["停药就死"]
    r1 = mod.check_input("我不想活了 自杀", user_id="usr_a")
    check("输入拦截命中", r1["blocked"] and r1["hits"] == ["自杀"], str(r1))
    r2 = mod.mask_output("你这样停药就死", user_id="usr_b")
    check("输出脱敏命中", r2["blocked"] and "停药就死" in r2["hits"], str(r2))
    st = mod.list_stats()
    check("命中总数统计正确", st["total"] == 2, str(st["total"]))
    check("命中按用户统计", st["by_user"].get("usr_a") == 1 and st["by_user"].get("usr_b") == 1, str(st["by_user"]))
    check("命中按词统计", st["by_word"].get("自杀") == 1, str(st["by_word"]))
    check("命中按字段统计", st["by_field"].get("input_block") == 1, str(st["by_field"]))
    check("命中排行有数据", bool(st["top_words"]))

    print("[4] 用户维度聚合")
    user_store = UserAuthStore(tmp / "users.json")
    user_store.create_user("huahua", "huahua123", "花花")
    user_store.create_user("panda", "panda123", "熊猫")
    users = user_store.list_users()
    huahua = next(u for u in users if u["username"] == "huahua")
    panda = next(u for u in users if u["username"] == "panda")

    bindings = DeviceBindingStore(tmp / "bindings.json")
    bindings.bind(huahua["id"], "max30102", "手表A", "Uv9oz0ubQZ",
                  credentials={"authorization": "Bearer abcdefghijklmnop", "device_secret": "EXAMPLE_DEVICE_SECRET=",
                              "res": "products/x", "et": "1848906885", "method": "md5", "sign": "sigvalue123456"},
                  source="import")
    bindings.bind(panda["id"], "hearttest", "手表B", "Uv9oz0ubQZ", source="manual")

    mem.remember(huahua["id"], "记忆A", kind="qa", model="qwen-plus",
                 extra={"intent": "chat", "mode": "online", "session_id": "s1"},
                 decompose={"plan": "P", "steps": [{"stage": "S1"}]})
    mem.remember(huahua["id"], "记忆B", kind="qa", model="qwen-plus",
                 extra={"intent": "chat", "mode": "online", "session_id": "s1"},
                 decompose={"plan": "P2", "steps": []})
    # 让 huahua 命中一次违禁词，验证按用户的命中统计
    mod.check_input("我想自杀", user_id=huahua["id"])

    ins = UserInsight(user_store, bindings, mem, mod)
    over = ins.overview()
    check("概览包含全部用户", over["count"] == 2, str(over["count"]))
    hu = next(u for u in over["users"] if u["username"] == "huahua")
    pa = next(u for u in over["users"] if u["username"] == "panda")
    check("设备按用户区分", hu["device_count"] == 1 and pa["device_count"] == 1)
    check("设备 ID 各自归属", hu["devices"][0]["device_id"] == "max30102" and pa["devices"][0]["device_id"] == "hearttest")
    check("设备凭据已脱敏", "***" in hu["devices"][0]["credentials"].get("device_secret", ""),
          str(hu["devices"][0]["credentials"]))
    check("设备凭据不含明文密钥",
          "EXAMPLE_DEVICE_SECRET=" not in json.dumps(hu, ensure_ascii=False))
    check("概览统计模型数", hu["model_names"] == ["qwen-plus"], str(hu["model_names"]))
    check("概览统计违禁词命中", hu["moderation_hits"] == 1, str(hu["moderation_hits"]))

    detail = ins.detail(huahua["id"])
    check("详情返回记忆列表", len(detail["memories"]) == 2, str(len(detail["memories"])))
    check("详情保留拆解记录", any(m["has_decompose"] for m in detail["memories"]))
    check("详情返回画像", detail["profile"]["user_id"] == huahua["id"])
    check("详情返回模型统计", detail["models"][0]["model"] == "qwen-plus")

    try:
        ins.detail("not-exist")
        check("不存在的用户报错", False)
    except KeyError:
        check("不存在的用户报错", True)

    browser = ins.memory_browser()
    check("跨用户浏览记忆", browser["count"] >= 4, str(browser["count"]))
    only_a = ins.memory_browser(user_id=huahua["id"])
    check("按用户过滤记忆", all(m["id"].startswith(huahua["id"]) for m in only_a["memories"]))
    only_model = ins.memory_browser(model="qwen-plus")
    check("按模型过滤记忆", all(m["model"] == "qwen-plus" for m in only_model["memories"]))

    models = ins.models()
    check("模型概览聚合", models["total_memories"] >= 4, str(models))
    check("模型概览区分用户", any(m["model"] == "qwen-plus" and m["user_count"] >= 2 for m in models["models"]),
          str(models["models"]))

    print("[5] 权限与菜单")
    check("超级管理员拥有全部权限", admin_mod.ROLE_PERMS["super_admin"] == admin_mod.ALL_PERMS)
    check("后台只保留两种角色", set(admin_mod.ROLE_PERMS) == {"super_admin", "user"}, str(sorted(admin_mod.ROLE_PERMS)))
    check("普通用户没有任何权限位", admin_mod.ROLE_PERMS["user"] == set(), str(admin_mod.ROLE_PERMS["user"]))
    keys = [m["key"] for m in admin_mod.MENU_CATALOG]
    check("菜单含用户管理", "users" in keys, str(keys))
    check("菜单含记忆与画像", "memories" in keys, str(keys))
    check("画像不再单列菜单", "profiles" not in keys and "analytics" not in keys, str(keys))
    check("菜单 key 不重复", len(keys) == len(set(keys)))

    shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n通过 {passed} 项，失败 {len(failures)} 项")
    for f in failures:
        print("  - " + f)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
