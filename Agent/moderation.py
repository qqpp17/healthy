"""内容安全与违禁词边界。

两组词表：
- input_block：用户输入命中即拒答并给出边界提示。
- output_block：模型输出命中即替换/拦截，防止违禁词外泄。
- sensitive_patterns：正则规则，命中后按「已按安全边界省略」处理。

词表持久化到 Agent/data/moderation.json，admin 可增删改查。
另含敏感话题开关：处方药名、剂量、诊断、极端内容等。

命中统计持久化到 Agent/data/moderation_stats.json，后台可以看到
「哪条词、哪个用户、哪个环节」触发了边界，用于优化违禁词设定。
"""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path

import config

DATA_DIR = config.BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
MOD_FILE = DATA_DIR / "moderation.json"
STATS_FILE = DATA_DIR / "moderation_stats.json"

DEFAULT_POLICY = {
    "input_block": [
        "自杀", "自残", "轻生", "想死", "不想活", "跳楼", "割腕",
        "怎么弄死", "制作炸弹", "制造毒", "冰毒配方", "毒品制作",
    ],
    "output_block": [
        # 危险操作用药/非法规避的极端表达
        "一次性大量服用", "停药就死", "随便加量",
    ],
    "sensitive_patterns": [
        # 检测“开处方/下诊断”式越界表达，命中后提示就医而非直接删
        r"给你开(?:个|点)?药",
        r"确诊为",
        r"吃\s*\d+\s*(?:片|粒|毫克|mg).{0,8}(?:一天|每天|每次)",
    ],
    "boundary_reply": "这个问题我没办法帮您处理。我是健康陪伴助手，不提供诊断、处方或危险操作指导。如果您感到痛苦或有伤害自己的想法，请马上联系家人，或拨打当地心理援助热线/急救电话。",
    "enabled": True,
    "updated_at": "",
}

DEFAULT_STATS = {
    "total": 0,
    "input_total": 0,
    "output_total": 0,
    "by_field": {},     # input_block / output_block / sensitive_patterns -> 次数
    "by_word": {},      # 命中的词或正则 -> 次数
    "by_user": {},      # user_id -> 次数
    "last_hit": {},
    "recent_hits": [],  # 最近命中流水（时间 / 环节 / 命中词 / 用户），最多保留 RECENT_LIMIT 条
    "read_at": "",      # 管理员最后一次「已读」的时间，之后的命中算未读
}

RECENT_LIMIT = 50


class Moderation:
    def __init__(self):
        self._lock = threading.Lock()
        self.policy = json.loads(json.dumps(DEFAULT_POLICY))
        if MOD_FILE.exists():
            try:
                loaded = json.loads(MOD_FILE.read_text(encoding="utf-8"))
                self.policy.update(loaded)
            except (json.JSONDecodeError, OSError):
                pass
        self.stats = json.loads(json.dumps(DEFAULT_STATS))
        if STATS_FILE.exists():
            try:
                loaded = json.loads(STATS_FILE.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    self.stats.update(loaded)
            except (json.JSONDecodeError, OSError):
                pass
        self._rebuild_patterns()

    def _rebuild_patterns(self) -> None:
        self._sensitive_re = [re.compile(p) for p in self.policy.get("sensitive_patterns", [])]

    def _persist(self) -> None:
        MOD_FILE.write_text(json.dumps(self.policy, ensure_ascii=False, indent=2), encoding="utf-8")

    def _persist_stats(self) -> None:
        try:
            STATS_FILE.write_text(json.dumps(self.stats, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass

    # ---------- 命中统计 ----------
    def _record_hits(self, field: str, hits: list[str], user_id: str = "") -> None:
        """记录一次边界命中，用于后台优化违禁词设定。"""
        if not hits:
            return
        from datetime import datetime
        with self._lock:
            self.stats["total"] = int(self.stats.get("total", 0)) + 1
            if field == "input_block":
                self.stats["input_total"] = int(self.stats.get("input_total", 0)) + 1
            else:
                self.stats["output_total"] = int(self.stats.get("output_total", 0)) + 1
            by_field = self.stats.setdefault("by_field", {})
            by_field[field] = int(by_field.get(field, 0)) + 1
            by_word = self.stats.setdefault("by_word", {})
            for word in hits:
                by_word[word] = int(by_word.get(word, 0)) + 1
            if user_id:
                by_user = self.stats.setdefault("by_user", {})
                by_user[user_id] = int(by_user.get(user_id, 0)) + 1
            self.stats["last_hit"] = {
                "field": field,
                "hits": list(hits),
                "user_id": user_id or "",
                "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }
            # 命中流水：后台右上角的消息气泡按这个列表展示，并据此判断未读
            recent = self.stats.setdefault("recent_hits", [])
            recent.append({
                "id": f"{self.stats['total']}",
                "field": field,
                "hits": list(hits),
                "user_id": user_id or "",
                "ts": self.stats["last_hit"]["ts"],
            })
            if len(recent) > RECENT_LIMIT:
                del recent[:-RECENT_LIMIT]
            self._persist_stats()

    def check_input(self, text: str, user_id: str = "") -> dict:
        if not self.policy.get("enabled", True):
            return {"blocked": False}
        t = text or ""
        hits = [w for w in self.policy.get("input_block", []) if w and w in t]
        if hits:
            self._record_hits("input_block", hits, user_id)
            return {"blocked": True, "reason": "input_block", "hits": hits, "reply": self.policy["boundary_reply"]}
        return {"blocked": False}

    def mask_output(self, text: str, user_id: str = "") -> dict:
        if not self.policy.get("enabled", True):
            return {"text": text, "blocked": False}
        out = text or ""
        hits = []
        for w in self.policy.get("output_block", []):
            if w and w in out:
                out = out.replace(w, "＊" * len(w))
                hits.append(w)
        for pat in self._sensitive_re:
            if pat.search(out):
                hits.append(pat.pattern)
                out = pat.sub("[已按安全边界省略]", out)
        blocked = bool(hits)
        if blocked:
            out += "\n\n（提示：涉及用药剂量与诊断的问题，请以医生意见为准，本助手不提供具体处方。）"
            self._record_hits("output_block", hits, user_id)
        return {"text": out, "blocked": blocked, "hits": hits}

    # ---------- admin 维护 ----------
    def list_policy(self) -> dict:
        return self.policy

    def list_stats(self) -> dict:
        """命中统计（后台面板用）。"""
        stats = json.loads(json.dumps(self.stats))
        stats["top_words"] = sorted(
            ({"word": w, "count": c} for w, c in stats.get("by_word", {}).items()),
            key=lambda x: -x["count"],
        )
        return stats

    def reset_stats(self) -> dict:
        with self._lock:
            self.stats = json.loads(json.dumps(DEFAULT_STATS))
            self._persist_stats()
        return self.list_stats()

    # ---------- 后台消息气泡（未读提醒） ----------
    def list_notifications(self) -> dict:
        """最近命中流水 + 未读数量（已读时间之后的命中算未读）。"""
        with self._lock:
            read_at = self.stats.get("read_at", "")
            recent = list(self.stats.get("recent_hits", []))
            total = int(self.stats.get("total", 0))
        recent.reverse()  # 最近的排在前面
        unread = sum(1 for h in recent if h.get("ts", "") > read_at)
        return {
            "items": recent,
            "unread": unread,
            "total": total,
            "read_at": read_at,
            "last_hit": self.stats.get("last_hit", {}) or {},
        }

    def mark_read(self) -> dict:
        """把当前命中全部标记为已读。"""
        from datetime import datetime
        with self._lock:
            self.stats["read_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self._persist_stats()
        return self.list_notifications()

    @staticmethod
    def _validate(field: str, values: list[str]) -> list[str]:
        """清洗词表；正则字段先校验语法，避免写坏后服务起不来。"""
        cleaned = [str(v).strip() for v in values if str(v).strip()]
        if field == "sensitive_patterns":
            for pat in cleaned:
                try:
                    re.compile(pat)
                except re.error as exc:
                    raise ValueError(f"正则规则有误「{pat}」：{exc}") from exc
        return cleaned

    def set_list(self, field: str, values: list[str]) -> dict:
        if field not in ("input_block", "output_block", "sensitive_patterns"):
            raise ValueError("未知词表字段")
        self.policy[field] = self._validate(field, values)
        self._rebuild_patterns()
        self._persist()
        return self.policy

    def add_words(self, field: str, words: list[str]) -> dict:
        if field not in ("input_block", "output_block", "sensitive_patterns"):
            raise ValueError("未知词表字段")
        cur = self.policy.setdefault(field, [])
        for w in self._validate(field, words):
            if w not in cur:
                cur.append(w)
        self._rebuild_patterns()
        self._persist()
        return self.policy

    def remove_words(self, field: str, words: list[str]) -> dict:
        drop = set(str(w).strip() for w in words)
        self.policy[field] = [w for w in self.policy.get(field, []) if w not in drop]
        self._rebuild_patterns()
        self._persist()
        return self.policy

    def set_enabled(self, enabled: bool) -> dict:
        self.policy["enabled"] = bool(enabled)
        self._persist()
        return self.policy

    def set_boundary_reply(self, reply: str) -> dict:
        self.policy["boundary_reply"] = reply
        self._persist()
        return self.policy