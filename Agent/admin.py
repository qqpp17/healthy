"""管理员认证、角色权限（RBAC）与画像分析。

账号信息持久化到 Agent/data/admin.json。首次运行用 .env 的默认账号初始化。
密码用 salted SHA-256 存储，不存明文。登录发放内存令牌（重启失效）。

角色与权限（后台只保留两种角色）：
- super_admin  超级管理员，全部权限（用户管理、画像查看/分析、记忆拆解、违禁词管理、账号管理）
- user         普通用户，无任何后台权限（可登录拿到令牌，但菜单为空、后台接口一律 403）

权限位：
- profile:read      查看用户画像
- profile:write     修改用户画像
- analytics:read    查看画像聚合分析
- moderation:read   查看违禁词策略
- moderation:write  增删改违禁词与边界
- user:read         查看小程序用户列表与详情
- user:manage       管理小程序用户与后台账号（增删改）
- memory:read       查看用户记忆与拆解记录
- memory:write      增删用户记忆（后台备注、删除记忆）
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import threading
import time
from pathlib import Path

import config

DATA_DIR = config.BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
ADMIN_FILE = DATA_DIR / "admin.json"

DEFAULT_USER = os.getenv("ADMIN_USERNAME", "admin").strip() or "admin"
DEFAULT_PASS = os.getenv("ADMIN_PASSWORD", "admin123").strip() or "admin123"

# 权限全集
ALL_PERMS = {
    "profile:read",
    "profile:write",
    "analytics:read",
    "moderation:read",
    "moderation:write",
    "user:read",
    "user:manage",
    "memory:read",
    "memory:write",
}

# 角色 -> 权限（后台只保留两种角色：超级管理员 / 普通用户）
ROLE_PERMS: dict[str, set[str]] = {
    "super_admin": set(ALL_PERMS),
    "user": set(),
}

# 权限 -> 菜单（前端据此渲染侧边栏）
# icon 字段是线性图标的标识名（对应前端 utils/line-icons.js 里的图标表），
# 不再使用 emoji，保证后台视觉统一。
# 菜单按职责收敛：画像查看/编辑统一放在「用户管理」的用户详情里，
# 跨用户的记忆浏览与画像分布分析合并到「记忆与画像」，不再单列重复入口。
MENU_CATALOG = [
    {"key": "dashboard", "label": "概览", "perm": "analytics:read", "icon": "grid"},
    {"key": "users", "label": "用户管理", "perm": "user:read", "icon": "users"},
    {"key": "memories", "label": "记忆与画像", "perm": "memory:read", "icon": "layers"},
    {"key": "moderation", "label": "违禁词边界", "perm": "moderation:read", "icon": "shield"},
    {"key": "accounts", "label": "账号管理", "perm": "user:manage", "icon": "gear"},
]

ROLE_LABEL = {
    "super_admin": "超级管理员",
    "user": "普通用户",
}


def _hash(password: str, salt: str) -> str:
    return hashlib.sha256((salt + password).encode("utf-8")).hexdigest()


class AdminStore:
    def __init__(self):
        self._lock = threading.Lock()
        self._tokens: dict[str, dict] = {}  # token -> {user, exp}
        self.accounts: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        if ADMIN_FILE.exists():
            try:
                self.accounts = json.loads(ADMIN_FILE.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                self.accounts = {}
        # 迁移旧角色：admin -> super_admin；其它已废弃角色（analyst/moderator）降为普通用户
        migrated = False
        for acc in self.accounts.values():
            role = acc.get("role")
            if role == "admin":
                acc["role"] = "super_admin"
                migrated = True
            elif role not in ROLE_PERMS:
                acc["role"] = "user"
                migrated = True
        if migrated:
            self._persist()
        if not self.accounts:
            self.create_user(DEFAULT_USER, DEFAULT_PASS, role="super_admin")

    def _persist(self) -> None:
        ADMIN_FILE.write_text(json.dumps(self.accounts, ensure_ascii=False, indent=2), encoding="utf-8")

    def create_user(self, username: str, password: str, role: str = "user") -> dict:
        username = username.strip()
        if not username or not password:
            raise ValueError("用户名和密码不能为空")
        if role not in ROLE_PERMS:
            raise ValueError(f"未知角色: {role}")
        salt = secrets.token_hex(8)
        self.accounts[username] = {
            "username": username,
            "role": role,
            "salt": salt,
            "password_hash": _hash(password, salt),
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        self._persist()
        return {"username": username, "role": role}

    def set_role(self, username: str, role: str) -> dict:
        if role not in ROLE_PERMS:
            raise ValueError(f"未知角色: {role}")
        acc = self.accounts.get(username.strip())
        if not acc:
            raise ValueError("账号不存在")
        acc["role"] = role
        self._persist()
        return {"username": acc["username"], "role": role}

    def delete_user(self, username: str) -> bool:
        username = username.strip()
        if username == DEFAULT_USER:
            raise ValueError("默认管理员账号不可删除")
        existed = self.accounts.pop(username, None) is not None
        if existed:
            self._persist()
        return existed

    def verify(self, username: str, password: str) -> bool:
        acc = self.accounts.get((username or "").strip())
        if not acc:
            return False
        return _hash(password, acc["salt"]) == acc["password_hash"]

    def login(self, username: str, password: str, ttl_seconds: int = 8 * 3600) -> str | None:
        if not self.verify(username, password):
            return None
        token = secrets.token_urlsafe(24)
        self._tokens[token] = {"user": username.strip(), "exp": time.time() + ttl_seconds}
        return token

    def check_token(self, token: str) -> str | None:
        rec = self._tokens.get(token)
        if not rec:
            return None
        if rec["exp"] < time.time():
            self._tokens.pop(token, None)
            return None
        return rec["user"]

    def logout(self, token: str) -> None:
        self._tokens.pop(token, None)

    def role_of(self, username: str) -> str:
        acc = self.accounts.get((username or "").strip())
        return acc["role"] if acc else "user"

    def perms_of(self, username: str) -> set[str]:
        return set(ROLE_PERMS.get(self.role_of(username), set()))

    def has_perm(self, username: str, perm: str) -> bool:
        return perm in self.perms_of(username)

    def menus_for(self, username: str) -> list[dict]:
        perms = self.perms_of(username)
        return [m for m in MENU_CATALOG if m["perm"] in perms]

    def me(self, username: str) -> dict:
        role = self.role_of(username)
        return {
            "username": username,
            "role": role,
            "role_label": ROLE_LABEL.get(role, role),
            "permissions": sorted(self.perms_of(username)),
            "menus": self.menus_for(username),
        }

    def list_users(self) -> list[dict]:
        return [
            {"username": a["username"], "role": a["role"], "role_label": ROLE_LABEL.get(a["role"], a["role"]),
             "created_at": a.get("created_at", "")}
            for a in self.accounts.values()
        ]