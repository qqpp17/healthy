"""普通用户账号、密码校验与登录会话。

与 admin.py 的后台 RBAC 账号隔离：这里注册的账号只用于小程序端，不能访问管理接口。
账号数据保存在 Agent/data/users.json；密码使用 PBKDF2-SHA256 加盐哈希，不保存明文。

用户可自助维护的资料：昵称、性别、年龄；头像存到 Agent/data/avatars/<user_id>.<ext>。
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from pathlib import Path

import config

USER_FILE = config.BASE_DIR / "data" / "users.json"
AVATAR_DIR = config.BASE_DIR / "data" / "avatars"
USERNAME_RE = re.compile(r"^[\w\-\u4e00-\u9fff]{3,24}$")
PASSWORD_ITERATIONS = 120_000
TOKEN_TTL_SECONDS = 7 * 24 * 3600

# 头像允许的图片类型
AVATAR_TYPES = {
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/gif": "gif",
}
# 单张头像最大 3MB（base64 之后约 4MB）
AVATAR_MAX_BYTES = 3 * 1024 * 1024

GENDERS = ("男", "女", "未设置")


class UserAuthStore:
    def __init__(self, file_path: Path | None = None):
        self.path = Path(file_path) if file_path else USER_FILE
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.avatar_dir = self.path.parent / "avatars"
        self.avatar_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._tokens: dict[str, dict] = {}
        self.accounts: dict[str, dict] = {}
        # 游客账号只存在内存中，不写入 users.json，服务重启后游客会话自然失效。
        self._guests: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self.accounts = raw
        except (OSError, json.JSONDecodeError):
            self.accounts = {}

    def _persist(self) -> None:
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(self.accounts, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    @staticmethod
    def _username(value: str) -> str:
        username = (value or "").strip()
        if not USERNAME_RE.fullmatch(username):
            raise ValueError("用户名需为 3-24 位中文、字母、数字、下划线或短横线")
        return username

    @staticmethod
    def _password(value: str) -> str:
        password = value or ""
        if len(password) < 6:
            raise ValueError("密码至少需要 6 位")
        if len(password) > 72:
            raise ValueError("密码不能超过 72 位")
        return password

    @staticmethod
    def _hash(password: str, salt: str) -> str:
        return hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt), PASSWORD_ITERATIONS
        ).hex()

    @staticmethod
    def _public(account: dict) -> dict:
        is_guest = bool(account.get("is_guest"))
        return {
            "id": account["id"],
            "username": account["username"],
            "nickname": account.get("nickname") or account["username"],
            "gender": account.get("gender") or "未设置",
            "age": account.get("age"),
            "avatar": account.get("avatar") or "",
            "guardians": 1,
            "role": "guest" if is_guest else "user",
            "is_guest": is_guest,
            "created_at": account.get("created_at", ""),
        }

    def _issue_token(self, key: str) -> str:
        now = time.time()
        for token, record in list(self._tokens.items()):
            if record["exp"] <= now:
                self._tokens.pop(token, None)
        token = secrets.token_urlsafe(32)
        self._tokens[token] = {"account": key, "exp": now + TOKEN_TTL_SECONDS}
        return token

    def _create_account(self, username: str, password: str, nickname: str = "") -> tuple[str, dict]:
        username = self._username(username)
        password = self._password(password)
        key = username.casefold()
        display_name = (nickname or "").strip() or username
        if len(display_name) > 24:
            raise ValueError("昵称不能超过 24 个字符")

        with self._lock:
            if key in self.accounts:
                raise ValueError("该用户名已注册")
            salt = secrets.token_hex(16)
            account = {
                "id": "usr_" + secrets.token_hex(8),
                "username": username,
                "nickname": display_name,
                "gender": "未设置",
                "age": None,
                "avatar": "",
                "salt": salt,
                "password_hash": self._hash(password, salt),
                "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            self.accounts[key] = account
            self._persist()
            return key, account

    def register(self, username: str, password: str, nickname: str = "") -> tuple[str, dict]:
        with self._lock:
            key, account = self._create_account(username, password, nickname)
            token = self._issue_token(key)
            return token, self._public(account)

    def guest_login(self) -> tuple[str, dict]:
        with self._lock:
            guest_id = "guest_" + secrets.token_hex(6)
            account = {
                "id": guest_id,
                "username": guest_id,
                "nickname": "游客",
                "is_guest": True,
                "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            self._guests[guest_id] = account
            token = self._issue_token(guest_id)
            return token, self._public(account)

    def list_users(self) -> list[dict]:
        with self._lock:
            users = [self._public(a) for a in self.accounts.values()]
        return sorted(users, key=lambda u: u.get("created_at", ""), reverse=True)

    def create_user(self, username: str, password: str, nickname: str = "") -> dict:
        with self._lock:
            _, account = self._create_account(username, password, nickname)
            return self._public(account)

    def delete_user(self, user_id: str) -> bool:
        user_id = (user_id or "").strip()
        with self._lock:
            key = next(
                (k for k, a in self.accounts.items()
                 if a["id"] == user_id or k == user_id.casefold()),
                None,
            )
            if not key:
                return False
            self.accounts.pop(key)
            self._persist()
            for token, record in list(self._tokens.items()):
                if record["account"] == key:
                    self._tokens.pop(token, None)
            return True

    def login(self, username: str, password: str) -> tuple[str, dict]:
        key = (username or "").strip().casefold()
        with self._lock:
            account = self.accounts.get(key)
            if not account or not hmac.compare_digest(
                self._hash(password or "", account["salt"]), account["password_hash"]
            ):
                raise ValueError("用户名或密码错误")
            return self._issue_token(key), self._public(account)

    # ---------- 个人资料（用户自助维护） ----------
    def _find_account(self, user_id: str) -> tuple[str, dict] | None:
        """按 user_id 找账号，返回 (存储 key, 账号)。"""
        with self._lock:
            for key, account in self.accounts.items():
                if account.get("id") == user_id:
                    return key, account
            for key, account in self._guests.items():
                if account.get("id") == user_id:
                    return key, account
            return None

    def update_profile(self, user_id: str, nickname: str = "", gender: str = "", age=None) -> dict:
        """更新昵称 / 性别 / 年龄。传空字符串表示不改。"""
        found = self._find_account(user_id)
        if not found:
            raise ValueError("用户不存在")
        key, account = found
        with self._lock:
            if nickname:
                name = nickname.strip()
                if not name:
                    raise ValueError("昵称不能为空")
                if len(name) > 24:
                    raise ValueError("昵称不能超过 24 个字符")
                account["nickname"] = name
            if gender:
                if gender not in GENDERS:
                    raise ValueError("性别只能是 男 / 女 / 未设置")
                account["gender"] = gender
            if age is not None:
                try:
                    value = int(age)
                except (TypeError, ValueError):
                    raise ValueError("年龄必须是数字")
                if value < 0 or value > 120:
                    raise ValueError("年龄需要在 0-120 之间")
                account["age"] = value
            if key in self.accounts:
                self._persist()
            return self._public(account)

    # ---------- 头像 ----------
    def _avatar_path(self, user_id: str) -> Path | None:
        for suffix in AVATAR_TYPES.values():
            path = self.avatar_dir / f"{user_id}.{suffix}"
            if path.exists():
                return path
        return None

    def avatar_file(self, user_id: str) -> Path | None:
        """取头像文件路径，没有则返回 None。"""
        if not user_id or "/" in user_id or "\\" in user_id:
            return None
        return self._avatar_path(user_id)

    def save_avatar(self, user_id: str, data_url: str) -> str:
        """保存 base64 图片，返回头像文件名。

        data_url 形如 data:image/png;base64,xxxx，也接受纯 base64。
        """
        found = self._find_account(user_id)
        if not found:
            raise ValueError("用户不存在")
        if not data_url:
            raise ValueError("头像数据为空")
        text = data_url.strip()
        mime = ""
        if text.startswith("data:"):
            header, _, payload = text.partition(",")
            if "," not in header:
                raise ValueError("头像数据格式不正确")
            mime = header[5:].split(";")[0].strip().lower()
            text = payload
        if not mime:
            mime = "image/jpeg"
        if mime not in AVATAR_TYPES:
            raise ValueError("只支持 jpg / png / webp / gif 格式的头像")
        try:
            raw = base64.b64decode(text, validate=True)
        except (binascii.Error, ValueError):
            raise ValueError("头像数据不是合法的 base64")
        if not raw:
            raise ValueError("头像数据为空")
        if len(raw) > AVATAR_MAX_BYTES:
            raise ValueError("头像不能超过 3MB")

        suffix = AVATAR_TYPES[mime]
        target = self.avatar_dir / f"{user_id}.{suffix}"
        # 清掉旧格式的头像，避免残留多份
        for old in AVATAR_TYPES.values():
            old_path = self.avatar_dir / f"{user_id}.{old}"
            if old_path != target and old_path.exists():
                try:
                    old_path.unlink()
                except OSError:
                    pass
        target.write_bytes(raw)

        key, account = found
        with self._lock:
            account["avatar"] = f"{user_id}.{suffix}"
            if key in self.accounts:
                self._persist()
        return account["avatar"]

    def delete_avatar(self, user_id: str) -> bool:
        found = self._find_account(user_id)
        path = self.avatar_file(user_id)
        removed = False
        if path and path.exists():
            try:
                path.unlink()
                removed = True
            except OSError:
                removed = False
        if found:
            key, account = found
            with self._lock:
                account["avatar"] = ""
                if key in self.accounts:
                    self._persist()
        return removed

    def check_token(self, token: str) -> dict | None:
        if not token:
            return None
        with self._lock:
            record = self._tokens.get(token)
            if not record:
                return None
            if record["exp"] <= time.time():
                self._tokens.pop(token, None)
                return None
            account = self.accounts.get(record["account"]) or self._guests.get(record["account"])
            return self._public(account) if account else None

    def logout(self, token: str) -> None:
        with self._lock:
            self._tokens.pop(token or "", None)
