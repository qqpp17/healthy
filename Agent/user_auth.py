"""普通用户账号、密码校验与登录会话。

与 admin.py 的后台 RBAC 账号隔离：这里注册的账号只用于小程序端，不能访问管理接口。
账号数据保存在 Agent/data/users.json；密码使用 PBKDF2-SHA256 加盐哈希，不保存明文。
"""

from __future__ import annotations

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
USERNAME_RE = re.compile(r"^[\w\-\u4e00-\u9fff]{3,24}$")
PASSWORD_ITERATIONS = 120_000
TOKEN_TTL_SECONDS = 7 * 24 * 3600


class UserAuthStore:
    def __init__(self, file_path: Path | None = None):
        self.path = Path(file_path) if file_path else USER_FILE
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._tokens: dict[str, dict] = {}
        self.accounts: dict[str, dict] = {}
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
        return {
            "id": account["id"],
            "username": account["username"],
            "nickname": account.get("nickname") or account["username"],
            "gender": account.get("gender") or "未设置",
            "guardians": 1,
            "role": "user",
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

    def register(self, username: str, password: str, nickname: str = "") -> tuple[str, dict]:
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
                "salt": salt,
                "password_hash": self._hash(password, salt),
                "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            self.accounts[key] = account
            self._persist()
            token = self._issue_token(key)
            return token, self._public(account)

    def login(self, username: str, password: str) -> tuple[str, dict]:
        key = (username or "").strip().casefold()
        with self._lock:
            account = self.accounts.get(key)
            if not account or not hmac.compare_digest(
                self._hash(password or "", account["salt"]), account["password_hash"]
            ):
                raise ValueError("用户名或密码错误")
            return self._issue_token(key), self._public(account)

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
            account = self.accounts.get(record["account"])
            return self._public(account) if account else None

    def logout(self, token: str) -> None:
        with self._lock:
            self._tokens.pop(token or "", None)
