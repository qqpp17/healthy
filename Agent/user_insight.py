"""用户维度洞察聚合。

后台「用户管理」需要把同一个 user_id 名下的几类数据串起来看：
- 小程序账号（注册信息）
- 绑定设备（不同用户各自的设备，凭据脱敏）
- 模型记忆（不同用户 / 不同模型 / 不同记忆类型的区分，含拆解记录）
- 用户画像（结构化字段，可由后台修正）
- 违禁词命中（哪个用户触发了哪条边界）

本模块只做聚合与展示层，不改变底层存储；写操作仍由 memory / binding_store 负责。
"""

from __future__ import annotations

import memory as memory_mod
from onenet_profile import mask_secret

# 设备凭据里可以展示（已脱敏）的字段
CREDENTIAL_DISPLAY = ("authorization", "device_secret", "sign", "res", "et", "method", "version")
# 需要脱敏的字段
CREDENTIAL_SECRET = ("authorization", "device_secret", "sign")


class UserInsight:
    """按用户聚合的后台视图。"""

    def __init__(self, user_store, binding_store, memory, moderation):
        self.user_store = user_store
        self.binding_store = binding_store
        self.memory = memory
        self.moderation = moderation

    # ------------------------------------------------------------------ 工具
    def _masked_devices(self, user_id: str) -> list[dict]:
        """该用户绑定的设备，凭据一律脱敏。"""
        out = []
        for d in self.binding_store.list_devices(user_id):
            cred = d.get("credentials") or {}
            masked = {}
            for key in CREDENTIAL_DISPLAY:
                value = cred.get(key)
                if value in (None, "", {}, []):
                    continue
                masked[key] = mask_secret(str(value)) if key in CREDENTIAL_SECRET else value
            mqtt = cred.get("mqtt") or {}
            out.append({
                "device_id": d.get("device_id", ""),
                "name": d.get("name", ""),
                "product_id": d.get("product_id", ""),
                "source": d.get("source", "manual"),
                "bound_at": d.get("bound_at", ""),
                "has_credentials": bool(cred),
                "credentials": masked,
                "mqtt_host": mqtt.get("host", ""),
                "mqtt_port": mqtt.get("port", ""),
            })
        return out

    def _profile_view(self, user_id: str) -> dict:
        data = self.memory.profile_data(user_id) or {}
        prof = self.memory.profile(user_id)
        return {
            "user_id": user_id,
            "name": data.get("name", "") or "",
            "age": data.get("age"),
            "gender": data.get("gender", "") or "",
            "region": data.get("region", "") or "",
            "dialect": data.get("dialect", "") or "",
            "conditions": data.get("conditions", []) or [],
            "allergies": data.get("allergies", []) or [],
            "taboos": data.get("taboos", []) or [],
            "interests": data.get("interests", []) or [],
            "notes": data.get("notes", "") or "",
            "ask_count": int(data.get("ask_count", 0) or 0),
            "top_topics": data.get("top_topics", {}) or {},
            "created_at": data.get("created_at", ""),
            "updated_at": data.get("updated_at", ""),
            "summary": prof.summary_text() if data else "暂无画像信息",
            "exists": bool(data),
        }

    def _memory_view(self, items: list[dict]) -> list[dict]:
        """把长期记忆整理成后台可读的结构，保留拆解记录。"""
        out = []
        for item in items:
            meta = item.get("meta", {}) or {}
            decompose = meta.get("decompose") or {}
            out.append({
                "id": item.get("id", ""),
                "text": item.get("text", ""),
                "kind": meta.get("kind") or "unknown",
                "kind_label": memory_mod.kind_label(meta.get("kind") or ""),
                "model": self.memory.model_of(item),
                "models": meta.get("models", []) or [],
                "intent": meta.get("intent", ""),
                "mode": meta.get("mode", ""),
                "session_id": meta.get("session_id", ""),
                "operator": meta.get("operator", ""),
                "moderation": meta.get("moderation", "") or "",
                "ts": meta.get("ts", ""),
                "decompose": decompose,
                "has_decompose": bool(decompose),
            })
        out.sort(key=lambda x: x["ts"], reverse=True)
        return out

    def _user_record(self, user: dict, memories: list[dict], devices: list[dict], mod_stats: dict) -> dict:
        profile = self._profile_view(user["id"])
        model_stats = self.memory.model_stats(memories)
        last_ts = max((m.get("ts", "") for m in memories), default="")
        return {
            "id": user["id"],
            "username": user.get("username", ""),
            "nickname": user.get("nickname") or user.get("username", ""),
            "gender": user.get("gender", ""),
            "created_at": user.get("created_at", ""),
            "is_guest": bool(user.get("is_guest")),
            "device_count": len(devices),
            "devices": devices,
            "memory_count": len(memories),
            "models": model_stats,
            "model_names": [m["model"] for m in model_stats],
            "last_memory_at": last_ts,
            "ask_count": profile["ask_count"],
            "profile": profile,
            "moderation_hits": int((mod_stats.get("by_user", {}) or {}).get(user["id"], 0)),
        }

    # ------------------------------------------------------------------ 列表
    def overview(self) -> dict:
        """所有小程序用户的聚合概览。"""
        users = self.user_store.list_users()
        grouped = self.memory.memories_by_user()
        bindings = self.binding_store.all_bindings()
        mod_stats = self.moderation.list_stats()

        records = []
        for user in users:
            memories = grouped.get(user["id"], [])
            devices = self._masked_devices(user["id"])
            records.append(self._user_record(user, memories, devices, mod_stats))

        # 设备按 user_id 分组统计（同一台设备可能被多个账号绑定）
        device_owner: dict[str, list[str]] = {}
        for uid, devices in bindings.items():
            for d in devices:
                device_owner.setdefault(d.get("device_id", ""), []).append(uid)

        totals = {
            "user_count": len(records),
            "device_count": len({d.get("device_id", "") for devices in bindings.values() for d in devices}),
            "binding_count": sum(len(v) for v in bindings.values()),
            "memory_count": sum(r["memory_count"] for r in records),
            "model_count": len({m for r in records for m in r["model_names"]}),
            "moderation_hits": int(mod_stats.get("total", 0)),
        }
        return {"count": len(records), "users": records, "totals": totals,
                "device_owners": {k: v for k, v in device_owner.items() if k}}

    # ------------------------------------------------------------------ 详情
    def detail(self, user_id: str) -> dict:
        """单个用户的完整视图：账号 + 设备 + 画像 + 记忆拆解 + 违禁词命中。"""
        user = next(
            (u for u in self.user_store.list_users() if u["id"] == user_id or u.get("username") == user_id),
            None,
        )
        if not user:
            raise KeyError("用户不存在")

        memories = self.memory.user_memories(user_id)
        devices = self._masked_devices(user_id)
        mod_stats = self.moderation.list_stats()
        record = self._user_record(user, memories, devices, mod_stats)

        memory_items = self._memory_view(memories)
        stats = self.memory.memory_stats(memories)
        stats["by_kind_label"] = {
            memory_mod.kind_label(k): v for k, v in (stats.get("by_kind") or {}).items()
        }
        user_hits = {
            "total": int((mod_stats.get("by_user", {}) or {}).get(user["id"], 0)),
            "words": [],
        }
        for word, count in (mod_stats.get("by_word", {}) or {}).items():
            user_hits["words"].append({"word": word, "count": count})

        return {
            "user": record,
            "profile": record["profile"],
            "devices": devices,
            "memories": memory_items,
            "memory_stats": stats,
            "models": record["models"],
            "moderation": user_hits,
        }

    # ------------------------------------------------------------------ 记忆
    def memory_browser(self, user_id: str = "", model: str = "", kind: str = "",
                       limit: int = 200, offset: int = 0) -> dict:
        """跨用户浏览记忆，可按用户 / 模型 / 类型过滤，并支持分页。"""
        if user_id:
            items = self.memory.user_memories(user_id)
        else:
            items = []
            for mems in self.memory.memories_by_user().values():
                items.extend(mems)
        if model:
            items = [it for it in items if self.memory.model_of(it) == model]
        if kind:
            items = [it for it in items if (it.get("meta", {}) or {}).get("kind") == kind]
        view = self._memory_view(items)
        stats = self.memory.memory_stats(items)
        stats["by_kind_label"] = {memory_mod.kind_label(k): v for k, v in (stats.get("by_kind") or {}).items()}
        owner_names = {u["id"]: (u.get("nickname") or u.get("username", "")) for u in self.user_store.list_users()}
        for item in view:
            item["owner"] = owner_names.get(item["id"].split(":")[0], item["id"].split(":")[0])
        # 分页：count 是过滤后的总条数，memories 只返回当前页
        total = len(view)
        size = max(1, int(limit or 20))
        start = max(0, int(offset or 0))
        if start >= total and total > 0:
            start = (total // size) * size  # 越界时回退到最后一页
        return {
            "count": total,
            "total": total,
            "offset": start,
            "limit": size,
            "page": start // size + 1,
            "pages": (total + size - 1) // size if total else 0,
            "memories": view[start:start + size],
            "stats": stats,
            "models": self.memory.model_stats(items),
        }

    def models(self) -> dict:
        """模型使用概览：每个模型被哪些用户用了多少次。"""
        grouped = self.memory.memories_by_user()
        names = {u["id"]: (u.get("nickname") or u.get("username", "")) for u in self.user_store.list_users()}
        buckets: dict[str, dict] = {}
        for user_id, items in grouped.items():
            for item in items:
                model = self.memory.model_of(item)
                meta = item.get("meta", {}) or {}
                bucket = buckets.setdefault(model, {"model": model, "count": 0, "users": {}, "kinds": {}})
                bucket["count"] += 1
                key = names.get(user_id, user_id)
                bucket["users"][key] = bucket["users"].get(key, 0) + 1
                kind = meta.get("kind") or "unknown"
                bucket["kinds"][kind] = bucket["kinds"].get(kind, 0) + 1
        rows = []
        for bucket in buckets.values():
            rows.append({
                "model": bucket["model"],
                "count": bucket["count"],
                "user_count": len(bucket["users"]),
                "users": [{"name": k, "count": v} for k, v in sorted(bucket["users"].items(), key=lambda x: -x[1])],
                "kinds": bucket["kinds"],
                "kind_labels": {memory_mod.kind_label(k): v for k, v in bucket["kinds"].items()},
            })
        rows.sort(key=lambda x: (-x["count"], x["model"]))
        return {"count": len(rows), "models": rows,
                "total_memories": sum(r["count"] for r in rows)}

    # ------------------------------------------------------------------ 写操作
    def update_profile(self, user_id: str, patch: dict) -> dict:
        return self.memory.update_profile(user_id, patch)

    def add_note(self, user_id: str, text: str, operator: str = "") -> dict:
        return self.memory.add_admin_note(user_id, text, operator)

    def delete_memory(self, user_id: str, mem_id: str) -> bool:
        return self.memory.delete_memory(user_id, mem_id)

    def unbind_device(self, user_id: str, device_id: str) -> bool:
        """解绑设备；返回是否真的解绑了。"""
        return self.binding_store.unbind(user_id, device_id)
