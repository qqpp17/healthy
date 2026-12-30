"""记忆系统：短期记忆 + 用户画像 + 长期记忆。

- 短期记忆：滑动窗口会话历史（内存，重启清空）。
- 用户画像：结构化字段（姓名/年龄/慢病/忌口/方言偏好/关注点），随交互增量更新。
- 长期记忆：把重要事实与画像快照写入向量数据库（Agent/data/vector/*.jsonl），
  通过语义检索在后续对话中召回。

每条长期记忆都带 meta 标注：
- user_id：归属哪个用户（不同用户的记忆天然隔离）
- model：产生这条记忆的模型（不同用户/不同场景可能命中不同模型）
- kind：记忆类型（qa / profile_snapshot / fact / admin_note …）
- decompose：这条记忆的「拆解记录」，记录规划、工具、证据与每一步的耗时

画像与长期记忆落盘到 Agent/data，服务重启后保留。
"""

from __future__ import annotations

import json
import secrets
import threading
import time
from collections import deque
from datetime import date
from pathlib import Path

import config
from vector_store import VectorMemory

DATA_DIR = config.BASE_DIR / "data"
VECTOR_DIR = DATA_DIR / "vector"
PROFILE_DIR = DATA_DIR / "profiles"
for _d in (DATA_DIR, VECTOR_DIR, PROFILE_DIR):
    _d.mkdir(parents=True, exist_ok=True)

SHORT_TERM_LIMIT = 20
PROFILE_FIELDS = ("name", "age", "gender", "region", "dialect", "conditions", "allergies", "taboos", "interests", "notes")

# 记忆类型的中文名，后台展示用
MEMORY_KIND_LABEL = {
    "qa": "问答记忆",
    "profile_snapshot": "画像快照",
    "fact": "事实记忆",
    "admin_note": "后台备注",
}

# 未标注模型的旧数据（升级前写入的记忆没有 model 字段）
UNKNOWN_MODEL = "未标注"


def kind_label(kind: str) -> str:
    return MEMORY_KIND_LABEL.get(kind or "", kind or "未知")


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


class UserProfile:
    """单个用户的结构化画像，持久化为 JSON。"""

    def __init__(self, user_id: str):
        self.user_id = user_id
        self.path = PROFILE_DIR / f"{user_id}.json"
        self.data: dict = {
            "user_id": user_id,
            "name": "",
            "age": None,
            "gender": "",
            "region": "",
            "dialect": "",
            "conditions": [],   # 慢病
            "allergies": [],    # 过敏源
            "taboos": [],       # 忌口/禁忌
            "interests": [],    # 关注话题
            "notes": "",
            "ask_count": 0,
            "top_topics": {},
            "created_at": _now(),
            "updated_at": _now(),
        }
        if self.path.exists():
            try:
                self.data.update(json.loads(self.path.read_text(encoding="utf-8")))
            except (json.JSONDecodeError, OSError):
                pass

    def save(self) -> None:
        self.data["updated_at"] = _now()
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")

    def observe(self, message: str, intent: str, entities: dict | None = None) -> None:
        """从单轮对话增量更新画像。"""
        self.data["ask_count"] = int(self.data.get("ask_count", 0)) + 1
        # 记录关注话题
        topic = intent if intent != "chat" else "general"
        top = self.data.setdefault("top_topics", {})
        top[topic] = int(top.get(topic, 0)) + 1
        # 从消息中抽取简单实体
        if entities:
            for key in ("age", "gender", "region", "dialect"):
                if entities.get(key) and not self.data.get(key):
                    self.data[key] = entities[key]
            for key in ("conditions", "allergies", "taboos", "interests"):
                val = entities.get(key)
                if val:
                    bucket = self.data.setdefault(key, [])
                    for v in (val if isinstance(val, list) else [val]):
                        v = str(v).strip()
                        if v and v not in bucket:
                            bucket.append(v)
        self.save()

    def summary_text(self) -> str:
        d = self.data
        parts = []
        if d.get("name"):
            parts.append(f"称呼{d['name']}")
        if d.get("age"):
            parts.append(f"{d['age']}岁")
        if d.get("gender"):
            parts.append(d["gender"])
        if d.get("region"):
            parts.append(f"地区{d['region']}")
        if d.get("dialect"):
            parts.append(f"常用方言{d['dialect']}")
        if d.get("conditions"):
            parts.append("慢病" + "、".join(d["conditions"]))
        if d.get("allergies"):
            parts.append("过敏" + "、".join(d["allergies"]))
        if d.get("taboos"):
            parts.append("忌口" + "、".join(d["taboos"]))
        if d.get("interests"):
            parts.append("关注" + "、".join(d["interests"]))
        return "；".join(parts) if parts else "暂无画像信息"


class MemoryManager:
    """统一记忆入口：短期会话 + 用户画像 + 长期向量记忆。"""

    def __init__(self):
        self._short: dict[str, deque] = {}
        self._profiles: dict[str, UserProfile] = {}
        self._lock = threading.Lock()
        self.vectors = VectorMemory(VECTOR_DIR)
        self.long_term = self.vectors.collection("long_term_memory")

    # ---------- 短期记忆 ----------
    def append_turn(self, session_id: str, role: str, text: str) -> None:
        with self._lock:
            dq = self._short.setdefault(session_id, deque(maxlen=SHORT_TERM_LIMIT))
            dq.append({"role": role, "text": (text or "")[:600], "ts": _now()})

    def short_block(self, session_id: str, limit: int = 6) -> str:
        turns = list(self._short.get(session_id, []))[-limit:]
        if not turns:
            return "无历史对话"
        return "\n".join(f"{t['role']}: {t['text']}" for t in turns)

    def short_turns(self, session_id: str) -> list[dict]:
        return list(self._short.get(session_id, []))

    # ---------- 用户画像 ----------
    def profile(self, user_id: str) -> UserProfile:
        if user_id not in self._profiles:
            self._profiles[user_id] = UserProfile(user_id)
        return self._profiles[user_id]

    def profile_data(self, user_id: str) -> dict:
        """只读取画像内容，不创建新画像文件（后台只读聚合用）。"""
        path = PROFILE_DIR / f"{user_id}.json"
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return {}
        return {}

    def list_profiles(self) -> list[dict]:
        """读取全部画像文件。"""
        out = []
        if PROFILE_DIR.exists():
            for f in sorted(PROFILE_DIR.glob("*.json")):
                try:
                    out.append(json.loads(f.read_text(encoding="utf-8")))
                except (OSError, json.JSONDecodeError):
                    continue
        return out

    def update_profile(self, user_id: str, patch: dict) -> dict:
        """后台编辑画像字段。空值不覆盖，未知字段忽略。"""
        prof = self.profile(user_id)
        for key in PROFILE_FIELDS:
            if key not in patch:
                continue
            value = patch[key]
            if key in ("conditions", "allergies", "taboos", "interests"):
                items = value if isinstance(value, list) else ([] if value in (None, "") else [value])
                prof.data[key] = [str(v).strip() for v in items if str(v).strip()]
            elif key == "age":
                if value in (None, ""):
                    prof.data[key] = None
                else:
                    try:
                        prof.data[key] = int(value)
                    except (TypeError, ValueError):
                        raise ValueError("年龄必须是数字")
            else:
                prof.data[key] = "" if value is None else str(value).strip()
        prof.save()
        return prof.data

    # ---------- 长期记忆 ----------
    def remember(
        self,
        user_id: str,
        text: str,
        kind: str = "fact",
        extra: dict | None = None,
        model: str = "",
        decompose: dict | None = None,
    ) -> dict:
        """写入一条长期记忆。

        model：产生这条记忆的模型名；decompose：该记忆的拆解记录（规划/步骤/证据）。
        """
        mem_id = f"{user_id}:{kind}:{int(time.time() * 1000)}:{secrets.token_hex(2)}"
        meta = {"user_id": user_id, "kind": kind, "ts": _now(), **(extra or {})}
        if model:
            meta["model"] = model
        if decompose:
            meta["decompose"] = decompose
        self.long_term.add(id=mem_id, text=text, meta=meta)
        return {"id": mem_id}

    def recall(self, user_id: str, query: str, top_k: int = 4) -> list[dict]:
        hits = self.long_term.search(query, top_k=top_k * 3, min_score=0.05)
        return [h for h in hits if h["meta"].get("user_id") == user_id][:top_k]

    def recall_block(self, user_id: str, query: str) -> str:
        hits = self.recall(user_id, query)
        if not hits:
            return "无相关长期记忆"
        return "\n".join(f"- {h['text']}" for h in hits)

    def forget(self, mem_id: str) -> bool:
        return self.long_term.delete(mem_id)

    def user_memories(self, user_id: str) -> list[dict]:
        return [it for it in self.long_term.all() if it["meta"].get("user_id") == user_id]

    def memories_by_user(self) -> dict[str, list[dict]]:
        """把所有长期记忆按 user_id 分组（后台聚合用）。"""
        grouped: dict[str, list[dict]] = {}
        for item in self.long_term.all():
            uid = item.get("meta", {}).get("user_id") or "unknown"
            grouped.setdefault(uid, []).append(item)
        return grouped

    @staticmethod
    def model_of(item: dict) -> str:
        """取记忆的模型标注；旧数据没有 model 字段时返回「未标注」。"""
        return (item.get("meta", {}) or {}).get("model") or UNKNOWN_MODEL

    def model_stats(self, items: list[dict]) -> list[dict]:
        """按模型统计记忆条数，并带上各模型的记忆类型分布。"""
        stats: dict[str, dict] = {}
        for item in items:
            model = self.model_of(item)
            meta = item.get("meta", {}) or {}
            bucket = stats.setdefault(model, {"model": model, "count": 0, "kinds": {}, "last_ts": ""})
            bucket["count"] += 1
            kind = meta.get("kind") or "unknown"
            bucket["kinds"][kind] = bucket["kinds"].get(kind, 0) + 1
            ts = meta.get("ts") or ""
            if ts > bucket["last_ts"]:
                bucket["last_ts"] = ts
        return sorted(stats.values(), key=lambda x: (-x["count"], x["model"]))

    def memory_stats(self, items: list[dict]) -> dict:
        """按类型/模型/意图/会话四个维度统计记忆。"""
        by_kind: dict[str, int] = {}
        by_model: dict[str, int] = {}
        by_intent: dict[str, int] = {}
        sessions: dict[str, dict] = {}
        for item in items:
            meta = item.get("meta", {}) or {}
            kind = meta.get("kind") or "unknown"
            by_kind[kind] = by_kind.get(kind, 0) + 1
            by_model[self.model_of(item)] = by_model.get(self.model_of(item), 0) + 1
            intent = meta.get("intent") or ""
            if intent:
                by_intent[intent] = by_intent.get(intent, 0) + 1
            sid = meta.get("session_id") or ""
            if sid:
                bucket = sessions.setdefault(sid, {"session_id": sid, "count": 0, "last_ts": ""})
                bucket["count"] += 1
                ts = meta.get("ts") or ""
                if ts > bucket["last_ts"]:
                    bucket["last_ts"] = ts
        return {
            "total": len(items),
            "by_kind": by_kind,
            "by_model": by_model,
            "by_intent": by_intent,
            "sessions": sorted(sessions.values(), key=lambda x: x["last_ts"], reverse=True),
        }

    def delete_memory(self, user_id: str, mem_id: str) -> bool:
        """删除某条记忆；只能删自己用户的记忆。"""
        for item in self.long_term.all():
            if item.get("id") == mem_id and (item.get("meta", {}) or {}).get("user_id") == user_id:
                return self.long_term.delete(mem_id)
        return False

    def add_admin_note(self, user_id: str, text: str, operator: str = "") -> dict:
        """后台人工补充一条记忆备注。"""
        text = (text or "").strip()
        if not text:
            raise ValueError("备注内容不能为空")
        return self.remember(
            user_id,
            f"[后台备注] {text}",
            kind="admin_note",
            model="admin",
            extra={"operator": operator or "admin"},
            decompose={"source": "admin", "note": text},
        )

    def purge_user(self, user_id: str) -> dict:
        """彻底删除某用户：长期记忆 + 画像文件（注销账号时调用）。"""
        removed = 0
        for item in self.long_term.all():
            if (item.get("meta", {}) or {}).get("user_id") == user_id:
                if self.long_term.delete(item.get("id", "")):
                    removed += 1
        path = PROFILE_DIR / f"{user_id}.json"
        profile_removed = path.exists()
        if profile_removed:
            try:
                path.unlink()
            except OSError:
                profile_removed = False
        self._profiles.pop(user_id, None)
        return {"memories": removed, "profile_removed": profile_removed}

    # ---------- 画像快照沉淀 ----------
    def snapshot_profile(self, user_id: str, model: str = "") -> dict:
        """把当前画像写成一条长期记忆，便于跨会话召回。"""
        prof = self.profile(user_id)
        summary = prof.summary_text()
        return self.remember(user_id, f"用户画像快照：{summary}", kind="profile_snapshot", model=model)