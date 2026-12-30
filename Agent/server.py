"""福禄寿 AI 助手服务入口（DeepAgent 版）。

启动方式：在 fulvshou/Agent 目录下执行 python server.py
前端 utils/config.js 的 AGENT_PORT 默认指向 8001，与此处一致。

在原有 HTTP 接口基础上：
- 对话/语音/识物/每日推荐改由 DeepAgent 编排（规划→工具→校验→反思→交付）
- 新增用户画像、长期记忆、违禁词边界、admin 管理接口
"""

import base64
import json
import os
import sys
import tempfile
import urllib.error
import urllib.request
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

# 部分 Python 运行时不把脚本目录加入 sys.path（isolated 模式），手动补上。
_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

import admin as admin_mod
import config
import asr_engine
import device_binding as device_binding_mod
import onenet_profile
import user_auth as user_auth_mod
import user_insight as user_insight_mod
from deepagent import DeepAgent
from mcp_client import MCPClient
from memory import MemoryManager
from moderation import Moderation
from prompt_loader import prompt_manifest
from rag import KnowledgeBase
from tools import build_registry

kb = KnowledgeBase()
mcp = MCPClient()
registry = build_registry(kb, mcp)
memory = MemoryManager()
moderation = Moderation()
admin_store = admin_mod.AdminStore()
user_store = user_auth_mod.UserAuthStore()
binding_store = device_binding_mod.DeviceBindingStore()
insight = user_insight_mod.UserInsight(user_store, binding_store, memory, moderation)
agent = DeepAgent(kb, registry, mcp, memory, moderation, max_steps=config.DEEPAGENT_MAX_STEPS)


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    mcp.close()


app = FastAPI(title="福禄寿 AI 助手 DeepAgent", version="3.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)


# ------------------------------------------------------------------ models
class ChatRequest(BaseModel):
    message: str = Field(default="", max_length=2000)
    session_id: str = Field(default="default")
    user_id: str = Field(default="default")
    intent: str = Field(default="chat")
    device_context: dict[str, Any] | None = Field(default=None)
    hint_text: str = Field(default="")
    dialect_hint: str = Field(default="")
    recent_ids: list[str] = Field(default_factory=list)
    day: str = Field(default="")


class LoginRequest(BaseModel):
    username: str
    password: str


class UserRegisterRequest(BaseModel):
    username: str
    password: str
    nickname: str = ""


class UserLoginRequest(BaseModel):
    username: str
    password: str


class CreateAppUserRequest(BaseModel):
    username: str
    password: str
    nickname: str = ""


class BindDeviceRequest(BaseModel):
    device_id: str
    name: str = ""
    product_id: str = ""


class UnbindDeviceRequest(BaseModel):
    device_id: str


class DeviceImportRequest(BaseModel):
    content: str = Field(default="", max_length=200000)
    filename: str = ""
    name: str = ""


class WordsRequest(BaseModel):
    field: str  # input_block | output_block | sensitive_patterns
    words: list[str] = Field(default_factory=list)


class EnabledRequest(BaseModel):
    enabled: bool


class ReplyRequest(BaseModel):
    reply: str


class CreateAdminRequest(BaseModel):
    username: str
    password: str
    role: str = "user"


class RoleRequest(BaseModel):
    username: str
    role: str


class ProfileUpdateRequest(BaseModel):
    """后台修改用户画像（未传的字段保持原值）。"""

    name: str | None = None
    age: int | None = None
    gender: str | None = None
    region: str | None = None
    dialect: str | None = None
    conditions: list[str] | None = None
    allergies: list[str] | None = None
    taboos: list[str] | None = None
    interests: list[str] | None = None
    notes: str | None = None


class NoteRequest(BaseModel):
    text: str = Field(default="", max_length=1000)


class UserProfileRequest(BaseModel):
    """用户自助维护的个人资料（空值表示不改）。"""

    nickname: str = ""
    gender: str = ""
    age: int | None = None


class AvatarRequest(BaseModel):
    data_url: str = Field(default="", max_length=4_500_000)


# ------------------------------------------------------------------ helpers
def _collect(payload: dict) -> dict:
    final = None
    for event in agent.run(payload):
        if event["event"] == "answer":
            final = event["data"]
    if not final:
        raise HTTPException(status_code=500, detail="智能体未产生最终回答")
    return final


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def _save_upload(file: UploadFile | None, suffix: str) -> str:
    if file is None:
        return ""
    content = file.file.read()
    if not content:
        return ""
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(content)
        return tmp.name


def _cleanup(path: str) -> None:
    if not path:
        return
    try:
        Path(path).unlink(missing_ok=True)
    except OSError:
        pass


def require_admin(authorization: str = Header(default="")) -> str:
    token = authorization.replace("Bearer ", "").strip()
    user = admin_store.check_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="管理员未登录或令牌失效")
    return user


def _bearer_token(authorization: str) -> str:
    value = (authorization or "").strip()
    return value[7:].strip() if value.lower().startswith("bearer ") else value


def require_user(authorization: str = Header(default="")) -> dict:
    user = user_store.check_token(_bearer_token(authorization))
    if not user:
        raise HTTPException(status_code=401, detail="登录已失效，请重新登录")
    return user


def require_perm(perm: str):
    """生成一个依赖：校验登录且具备指定权限，否则 403。"""
    def _dep(authorization: str = Header(default="")) -> str:
        token = authorization.replace("Bearer ", "").strip()
        user = admin_store.check_token(token)
        if not user:
            raise HTTPException(status_code=401, detail="管理员未登录或令牌失效")
        if not admin_store.has_perm(user, perm):
            raise HTTPException(status_code=403, detail=f"无权限：{perm}")
        return user
    return _dep


# ------------------------------------------------------------------ health
@app.get("/api/health")
def health():
    return {
        "code": 0, "status": "ok", "name": "小花", "version": "3.0.0",
        "framework": "DeepAgent",
        "api_configured": config.has_usable_key(),
        "api_key_display": config.mask(config.DASHSCOPE_API_KEY),
        "offline_mode": not config.has_usable_key(),
        "mcp": mcp.describe(),
        "rag": {"collections": kb.names(), "counts": kb.stats(), "mode": config.RAG_MODE, "backend": kb.backend_info()},
        "vector": memory.vectors.stats(),
        "tools": registry.describe(),
        "prompts": prompt_manifest(),
        "moderation": {"enabled": moderation.policy.get("enabled", True),
                       "input_words": len(moderation.policy.get("input_block", [])),
                       "output_words": len(moderation.policy.get("output_block", []))},
        "asr": asr_engine.status(),
        "hint": "模型密钥可用，联网能力已开启" if config.has_usable_key() else "DASHSCOPE_API_KEY 仍是占位符，服务处于离线验收模式",
    }


# ------------------------------------------------------------------ agent
@app.post("/api/agent/chat")
def chat(req: ChatRequest):
    return {"code": 0, **_collect(req.model_dump())}


@app.post("/api/agent/chat/stream")
def chat_stream(req: ChatRequest):
    payload = req.model_dump()

    def generator():
        for event in agent.run(payload):
            yield _sse(event["event"], event["data"])
        yield _sse("done", {"code": 0})

    return StreamingResponse(generator(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"})


@app.post("/api/agent/voice")
async def voice(
    file: UploadFile | None = File(default=None),
    session_id: str = Form(default="default"),
    user_id: str = Form(default="default"),
    device_context: str = Form(default=""),
    hint_text: str = Form(default=""),
    dialect_hint: str = Form(default=""),
    reference_text: str = Form(default=""),
):
    suffix = Path(file.filename or "voice.mp3").suffix if file else ".mp3"
    path = _save_upload(file, suffix or ".mp3")
    try:
        ctx = None
        if device_context:
            try:
                ctx = json.loads(device_context)
            except json.JSONDecodeError:
                ctx = None
        payload = {"intent": "dialect", "message": hint_text, "session_id": session_id, "user_id": user_id,
                   "device_context": ctx, "hint_text": hint_text, "dialect_hint": dialect_hint, "audio_path": path}
        result = _collect(payload)
        norm = result.get("detail", {}).get("dialect.normalize", {})
        asr_data = result.get("detail", {}).get("asr.transcribe", {})
        raw = norm.get("raw") or asr_data.get("text", "")
        evaluation = asr_engine.evaluate(reference_text.strip(), raw) if reference_text.strip() else None
        candidates = registry.call("dialect.candidates", raw_text=raw, dialect_hint=dialect_hint, top_k=5).data.get("candidates", [])
        return {"code": 0, "text": raw, "mandarin": norm.get("mandarin", ""), "dialect": norm.get("region", "未判定"),
                "confidence": norm.get("confidence", 0), "asr_provider": asr_data.get("provider", "none"),
                "asr_confidence": asr_data.get("confidence", 0), "duration": asr_data.get("duration", 0),
                "matched": norm.get("matched", []), "fuzzy": norm.get("fuzzy", []), "candidates": candidates,
                "evaluation": evaluation, "answer": result["answer"], "steps": result["steps"],
                "sources": result["sources"], "session_id": result["session_id"], "mode": result["mode"]}
    finally:
        _cleanup(path)


@app.post("/api/agent/dialect/eval")
async def dialect_eval(reference: str = Form(default=""), hypothesis: str = Form(default="")):
    if not reference.strip():
        raise HTTPException(status_code=400, detail="缺少标准答案文本")
    return {"code": 0, **asr_engine.evaluate(reference.strip(), hypothesis.strip())}


@app.post("/api/agent/vision")
async def vision(
    file: UploadFile | None = File(default=None),
    session_id: str = Form(default="default"),
    user_id: str = Form(default="default"),
    device_context: str = Form(default=""),
    hint_text: str = Form(default=""),
):
    path = _save_upload(file, ".jpg")
    try:
        image_data_url = ""
        if path:
            mime = (file.content_type if file and file.content_type else "image/jpeg")
            raw = base64.b64encode(Path(path).read_bytes()).decode("ascii")
            image_data_url = f"data:{mime};base64,{raw}"
        ctx = None
        if device_context:
            try:
                ctx = json.loads(device_context)
            except json.JSONDecodeError:
                ctx = None
        payload = {"intent": "vision", "message": hint_text, "session_id": session_id, "user_id": user_id,
                   "device_context": ctx, "hint_text": hint_text, "image_data_url": image_data_url}
        result = _collect(payload)
        vis = result.get("detail", {}).get("vision.recognize", {})
        return {"code": 0, "name": vis.get("name", ""), "category": vis.get("category", ""),
                "confidence": vis.get("confidence", 0), "provider": vis.get("provider", "none"),
                "restricted": bool(vis.get("restricted")), "answer": result["answer"], "steps": result["steps"],
                "sources": result["sources"], "session_id": result["session_id"], "mode": result["mode"]}
    finally:
        _cleanup(path)


@app.get("/api/agent/daily")
def daily(user_id: str = "default", session_id: str = "default", day: str = "",
          heart_rate: float | None = None, blood_oxygen: float | None = None, online: bool | None = None):
    ctx: dict[str, Any] = {}
    if heart_rate is not None:
        ctx["heartRate"] = heart_rate
    if blood_oxygen is not None:
        ctx["bloodOxygen"] = blood_oxygen
    if online is not None:
        ctx["online"] = online
    payload = {"intent": "daily", "message": "今日养生推荐", "session_id": session_id, "user_id": user_id,
               "device_context": ctx or None, "day": day}
    result = _collect(payload)
    tip = result.get("detail", {}).get("health.daily_tip", {}).get("tip", {})
    return {"code": 0, "tip_id": tip.get("id", ""), "title": tip.get("title", ""), "content": tip.get("content", ""),
            "season": tip.get("meta", {}).get("season", "通用"), "answer": result["answer"], "steps": result["steps"],
            "sources": result["sources"], "mode": result["mode"]}


# ------------------------------------------------------------------ knowledge / memory
@app.get("/api/agent/knowledge")
def knowledge():
    return {"code": 0, "collections": kb.names(), "counts": kb.stats(), "dir": str(config.KNOWLEDGE_DIR)}


@app.get("/api/agent/knowledge/search")
def knowledge_search(q: str = "", collection: str = "", top_k: int = 5):
    if collection:
        return {"code": 0, "collection": collection, "hits": kb.search(collection, q, top_k)}
    return {"code": 0, "hits": {name: kb.search(name, q, top_k) for name in kb.names()}}


@app.get("/api/agent/mcp/tools")
def mcp_tools():
    return {"code": 0, **mcp.describe(), "tools": [t for t in registry.describe() if t["source"] == "mcp"]}


@app.get("/api/agent/memory/{user_id}")
def get_memory(user_id: str, session_id: str = "default", q: str = ""):
    return {"code": 0, "user_id": user_id, "session_id": session_id,
            "short_term": memory.short_turns(session_id), "profile": memory.profile(user_id).data,
            "long_term": memory.recall(user_id, q or user_id, top_k=6)}


# ------------------------------------------------------------------ ordinary user auth
@app.post("/api/auth/register")
def user_register(req: UserRegisterRequest):
    try:
        token, user = user_store.register(req.username, req.password, req.nickname)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"code": 0, "token": token, "user": user}


@app.post("/api/auth/login")
def user_login(req: UserLoginRequest):
    try:
        token, user = user_store.login(req.username, req.password)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc))
    return {"code": 0, "token": token, "user": user}


@app.post("/api/auth/guest")
def user_guest_login():
    """游客一键进入：发放内存态游客会话，不写入用户库。"""
    token, user = user_store.guest_login()
    return {"code": 0, "token": token, "user": user}


@app.get("/api/auth/me")
def user_me(user: dict = Depends(require_user)):
    return {"code": 0, "user": user}


@app.post("/api/auth/logout")
def user_logout(authorization: str = Header(default="")):
    user_store.logout(_bearer_token(authorization))
    return {"code": 0}


# ------------------------------------------------------------------ user profile & avatar
@app.post("/api/user/profile")
def user_update_profile(req: UserProfileRequest, user: dict = Depends(require_user)):
    """用户自助修改昵称 / 性别 / 年龄。"""
    try:
        updated = user_store.update_profile(user["id"], req.nickname, req.gender, req.age)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"code": 0, "user": updated}


@app.post("/api/user/avatar")
def user_upload_avatar(req: AvatarRequest, user: dict = Depends(require_user)):
    """上传头像（base64 data URL），落盘到 Agent/data/avatars。"""
    try:
        filename = user_store.save_avatar(user["id"], req.data_url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"code": 0, "avatar": filename, "url": f"/api/user/avatar/{user['id']}"}


@app.delete("/api/user/avatar")
def user_delete_avatar(user: dict = Depends(require_user)):
    user_store.delete_avatar(user["id"])
    return {"code": 0}


@app.get("/api/user/avatar/{user_id}")
def user_avatar(user_id: str):
    """按 user_id 返回头像图片（供前端 <image> 直接引用）。"""
    path = user_store.avatar_file(user_id)
    if not path or not path.exists():
        raise HTTPException(status_code=404, detail="头像不存在")
    return FileResponse(path)


# ------------------------------------------------------------------ user device binding
def _device_payload(device: dict, credentials: dict | None = None) -> dict:
    """把绑定记录整理成后端（Node）能识别的设备注册信息。"""
    creds = credentials if credentials is not None else (device.get("credentials") or {})
    return {
        "product_id": device.get("product_id", ""),
        "device_id": device.get("device_id", ""),
        "name": device.get("name", ""),
        "credentials": {
            "authorization": creds.get("authorization", ""),
            "device_secret": creds.get("device_secret", ""),
            "res": creds.get("res", ""),
            "et": creds.get("et", 0),
            "method": creds.get("method", ""),
            "sign": creds.get("sign", ""),
            "mqtt": creds.get("mqtt", {}),
        },
    }


def _notify_backend(path: str, payload: dict) -> tuple[bool, str]:
    """通知后端登记/注销设备，让它开始（或停止）轮询这台设备的云端数据。

    HEALTH_API_BASE 指向本机后端；若该地址不通，再退回回环地址试一次。
    """
    targets = [config.HEALTH_API_BASE]
    fallback = "http://127.0.0.1:3000"
    if targets[0] != fallback:
        targets.append(fallback)

    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    last_error = ""
    for base in targets:
        request = urllib.request.Request(
            f"{base}{path}",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=3) as response:
                return 200 <= response.status < 300, ""
        except urllib.error.HTTPError as exc:
            last_error = f"HTTP {exc.code}"
        except Exception as exc:  # 连接失败/超时等
            last_error = str(exc)
    return False, last_error


@app.get("/api/user/devices")
def user_devices(user: dict = Depends(require_user)):
    """当前账号绑定的设备列表。游客没有绑定，返回空。"""
    if user.get("is_guest"):
        return {"code": 0, "devices": []}
    return {"code": 0, "devices": binding_store.list_devices(user["id"])}


@app.post("/api/user/devices/import/parse")
def user_parse_device(req: DeviceImportRequest, user: dict = Depends(require_user)):
    """解析 OneNET 设备 txt，返回识别结果供用户确认（不写库）。"""
    try:
        profile = onenet_profile.parse_onenet_txt(req.content)
    except onenet_profile.OnenetProfileError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {
        "code": 0,
        "filename": req.filename,
        "profile": onenet_profile.profile_summary(profile),
    }


@app.post("/api/user/devices/import")
def user_import_device(req: DeviceImportRequest, user: dict = Depends(require_user)):
    """导入 txt 设备：识别 → 绑定到当前账号 → 通知后端开始上报。"""
    if user.get("is_guest"):
        raise HTTPException(status_code=403, detail="游客模式不能导入设备，请先注册账号")

    try:
        profile = onenet_profile.parse_onenet_txt(req.content)
    except onenet_profile.OnenetProfileError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    credentials = {
        "authorization": profile["authorization"],
        "device_secret": profile["device_secret"],
        "res": profile["res"],
        "et": profile["et"],
        "method": profile["method"],
        "sign": profile["sign"],
        "version": profile["version"],
        "mqtt": profile["mqtt"],
    }
    name = (req.name or "").strip() or profile["device_id"]

    try:
        device = binding_store.bind(
            user["id"],
            profile["device_id"],
            name,
            profile["product_id"],
            credentials=credentials,
            source="import",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    registered, error = _notify_backend("/api/devices/register", _device_payload(device, credentials))
    warnings = list(profile["warnings"])
    if not registered:
        warnings.append(f"后端暂未登记该设备（{error}），稍后会自动从绑定记录重新加载")

    return {
        "code": 0,
        "device": device,
        "profile": onenet_profile.profile_summary(profile),
        "registered": registered,
        "warnings": warnings,
    }


@app.post("/api/user/devices/bind")
def user_bind_device(req: BindDeviceRequest, user: dict = Depends(require_user)):
    if user.get("is_guest"):
        raise HTTPException(status_code=403, detail="游客模式不能绑定设备，请先注册账号")
    try:
        device = binding_store.bind(user["id"], req.device_id, req.name, req.product_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"code": 0, "device": device}


@app.post("/api/user/devices/unbind")
def user_unbind_device(req: UnbindDeviceRequest, user: dict = Depends(require_user)):
    if user.get("is_guest"):
        raise HTTPException(status_code=403, detail="游客模式不能解绑设备")
    if not binding_store.unbind(user["id"], req.device_id):
        raise HTTPException(status_code=404, detail="未绑定该设备")

    # 该设备仍被其他账号绑定时，后端继续轮询，不用注销
    still_bound = any(
        d.get("device_id") == req.device_id for d in binding_store.list_all_devices()
    )
    if not still_bound:
        _notify_backend(
            "/api/devices/unregister",
            {"device_id": req.device_id},
        )
    return {"code": 0}


# ------------------------------------------------------------------ admin auth
@app.post("/api/admin/login")
def admin_login(req: LoginRequest):
    token = admin_store.login(req.username, req.password)
    if not token:
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    return {"code": 0, "token": token, **_me_payload(req.username.strip())}


def _me_payload(username: str) -> dict:
    """当前登录账号的角色与菜单。

    后台只保留两种角色：super_admin（全部权限）与 user（普通用户，零后台权限）。
    普通用户可以登录成功拿到令牌，但菜单为空、任何后台数据接口都返回 403，
    这样既保证“未授权=403 而不是 401”，也不会泄露任何后台数据。
    """
    return admin_store.me(username)


@app.post("/api/admin/logout")
def admin_logout(authorization: str = Header(default="")):
    admin_store.logout(authorization.replace("Bearer ", "").strip())
    return {"code": 0}


@app.get("/api/admin/me")
def admin_me(user: str = Depends(require_admin)):
    return {"code": 0, **_me_payload(user)}


@app.get("/api/admin/roles")
def admin_roles(_: str = Depends(require_perm("user:manage"))):
    return {"code": 0, "roles": [
        {"role": r, "label": admin_mod.ROLE_LABEL.get(r, r), "permissions": sorted(admin_mod.ROLE_PERMS.get(r, set()))}
        for r in admin_mod.ROLE_PERMS
    ]}


@app.get("/api/admin/users")
def admin_users(_: str = Depends(require_perm("user:manage"))):
    return {"code": 0, "users": admin_store.list_users()}


@app.post("/api/admin/users")
def admin_create_user(req: CreateAdminRequest, _: str = Depends(require_perm("user:manage"))):
    try:
        created = admin_store.create_user(req.username, req.password, req.role)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"code": 0, **created}


@app.post("/api/admin/users/role")
def admin_set_role(req: RoleRequest, _: str = Depends(require_perm("user:manage"))):
    try:
        return {"code": 0, **admin_store.set_role(req.username, req.role)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/admin/users/{username}")
def admin_delete_user(username: str, _: str = Depends(require_perm("user:manage"))):
    try:
        ok = admin_store.delete_user(username)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"code": 0, "deleted": ok}


# ------------------------------------------------------------------ admin: app user management
@app.get("/api/admin/app-users")
def admin_app_users(_: str = Depends(require_perm("user:manage"))):
    return {"code": 0, "users": user_store.list_users()}


@app.post("/api/admin/app-users")
def admin_create_app_user(req: CreateAppUserRequest, _: str = Depends(require_perm("user:manage"))):
    try:
        user = user_store.create_user(req.username, req.password, req.nickname)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"code": 0, "user": user}


@app.delete("/api/admin/app-users/{user_id}")
def admin_delete_app_user(user_id: str, purge: bool = False, _: str = Depends(require_perm("user:manage"))):
    if not user_store.delete_user(user_id):
        raise HTTPException(status_code=404, detail="用户不存在")
    # 连带清理该用户的设备绑定
    for d in binding_store.list_devices(user_id):
        binding_store.unbind(user_id, d["device_id"])
    purged = None
    if purge:
        # purge=1 时一并清掉该用户的长期记忆与画像
        purged = memory.purge_user(user_id)
    return {"code": 0, "purged": purged}


# ------------------------------------------------------------------ admin: 用户洞察（设备/记忆/画像）
@app.get("/api/admin/insight/users")
def admin_insight_users(_: str = Depends(require_perm("user:read"))):
    """小程序用户总览：每个用户的设备数、模型、记忆数、画像与违禁词命中。"""
    return {"code": 0, **insight.overview()}


@app.get("/api/admin/insight/users/{user_id}")
def admin_insight_user(user_id: str, _: str = Depends(require_perm("user:read"))):
    """单个用户详情：账号 + 设备 + 画像 + 记忆（含拆解记录）。"""
    try:
        return {"code": 0, **insight.detail(user_id)}
    except KeyError:
        raise HTTPException(status_code=404, detail="用户不存在")


@app.post("/api/admin/insight/users/{user_id}/profile")
def admin_update_profile(user_id: str, req: ProfileUpdateRequest, _: str = Depends(require_perm("profile:write"))):
    """后台修正用户画像。"""
    try:
        profile = insight.update_profile(user_id, req.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"code": 0, "profile": profile}


@app.post("/api/admin/insight/users/{user_id}/notes")
def admin_add_note(user_id: str, req: NoteRequest, admin: str = Depends(require_perm("memory:write"))):
    """后台给用户补一条记忆备注。"""
    try:
        note = insight.add_note(user_id, req.text, admin)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"code": 0, "note": note}


@app.delete("/api/admin/insight/users/{user_id}/memories/{mem_id}")
def admin_delete_memory(user_id: str, mem_id: str, _: str = Depends(require_perm("memory:write"))):
    if not insight.delete_memory(user_id, mem_id):
        raise HTTPException(status_code=404, detail="记忆不存在或不属于该用户")
    return {"code": 0, "deleted": True}


@app.delete("/api/admin/insight/users/{user_id}/devices/{device_id}")
def admin_unbind_device(user_id: str, device_id: str, _: str = Depends(require_perm("user:manage"))):
    """后台解绑用户的设备；该设备若无人再绑定，同步通知后端注销轮询。"""
    if not insight.unbind_device(user_id, device_id):
        raise HTTPException(status_code=404, detail="未绑定该设备")
    still_bound = any(
        d.get("device_id") == device_id for d in binding_store.list_all_devices()
    )
    if not still_bound:
        _notify_backend("/api/devices/unregister", {"device_id": device_id})
    return {"code": 0, "unregistered": not still_bound}


@app.get("/api/admin/insight/memories")
def admin_insight_memories(
    user_id: str = "",
    model: str = "",
    kind: str = "",
    limit: int = 20,
    offset: int = 0,
    _: str = Depends(require_perm("memory:read")),
):
    """跨用户浏览记忆，可按用户 / 模型 / 类型过滤，支持 limit/offset 分页。"""
    return {"code": 0, **insight.memory_browser(user_id, model, kind, limit, offset)}


@app.get("/api/admin/insight/models")
def admin_insight_models(_: str = Depends(require_perm("memory:read"))):
    """模型使用概览：每个模型被哪些用户用了多少次。"""
    return {"code": 0, **insight.models()}


# ------------------------------------------------------------------ admin: 用户画像分析
@app.get("/api/admin/profiles")
def admin_profiles(_: str = Depends(require_perm("profile:read"))):
    return {"code": 0, "count": len(memory.list_profiles()), "profiles": memory.list_profiles()}


@app.get("/api/admin/profiles/{user_id}")
def admin_profile(user_id: str, _: str = Depends(require_perm("profile:read"))):
    prof = memory.profile(user_id)
    return {"code": 0, "profile": prof.data, "memories": memory.user_memories(user_id)}


@app.get("/api/admin/analytics")
def admin_analytics(_: str = Depends(require_perm("analytics:read"))):
    profile_dir = memory.vectors.directory.parent / "profiles"
    profiles = []
    if profile_dir.exists():
        for f in profile_dir.glob("*.json"):
            try:
                profiles.append(json.loads(f.read_text(encoding="utf-8")))
            except (json.JSONDecodeError, OSError):
                continue
    total_asks = sum(int(p.get("ask_count", 0)) for p in profiles)
    topic_counter: dict[str, int] = {}
    condition_counter: dict[str, int] = {}
    for p in profiles:
        for k, v in (p.get("top_topics") or {}).items():
            topic_counter[k] = topic_counter.get(k, 0) + int(v)
        for c in p.get("conditions", []):
            condition_counter[c] = condition_counter.get(c, 0) + 1
    age_bands = {"<60": 0, "60-69": 0, "70-79": 0, "80+": 0, "未知": 0}
    for p in profiles:
        age = p.get("age")
        if not isinstance(age, int):
            age_bands["未知"] += 1
        elif age < 60:
            age_bands["<60"] += 1
        elif age < 70:
            age_bands["60-69"] += 1
        elif age < 80:
            age_bands["70-79"] += 1
        else:
            age_bands["80+"] += 1
    return {"code": 0, "user_count": len(profiles), "total_asks": total_asks,
            "top_topics": dict(sorted(topic_counter.items(), key=lambda x: -x[1])),
            "conditions": dict(sorted(condition_counter.items(), key=lambda x: -x[1])),
            "age_bands": age_bands}


# ------------------------------------------------------------------ admin: moderation
@app.get("/api/admin/moderation")
def admin_get_moderation(_: str = Depends(require_perm("moderation:read"))):
    return {"code": 0, "policy": moderation.list_policy()}


@app.post("/api/admin/moderation/words")
def admin_moderation_words(req: WordsRequest, _: str = Depends(require_perm("moderation:write"))):
    try:
        moderation.add_words(req.field, req.words)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"code": 0, "policy": moderation.list_policy()}


@app.post("/api/admin/moderation/words/remove")
def admin_moderation_words_remove(req: WordsRequest, _: str = Depends(require_perm("moderation:write"))):
    moderation.remove_words(req.field, req.words)
    return {"code": 0, "policy": moderation.list_policy()}


@app.post("/api/admin/moderation/set")
def admin_moderation_set(req: WordsRequest, _: str = Depends(require_perm("moderation:write"))):
    try:
        moderation.set_list(req.field, req.words)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"code": 0, "policy": moderation.list_policy()}


@app.post("/api/admin/moderation/enabled")
def admin_moderation_enabled(req: EnabledRequest, _: str = Depends(require_perm("moderation:write"))):
    moderation.set_enabled(req.enabled)
    return {"code": 0, "policy": moderation.list_policy()}


@app.post("/api/admin/moderation/reply")
def admin_moderation_reply(req: ReplyRequest, _: str = Depends(require_perm("moderation:write"))):
    moderation.set_boundary_reply(req.reply)
    return {"code": 0, "policy": moderation.list_policy()}


@app.get("/api/admin/moderation/stats")
def admin_moderation_stats(_: str = Depends(require_perm("moderation:read"))):
    """违禁词命中统计：按字段、按词、按用户。"""
    return {"code": 0, "stats": moderation.list_stats()}


@app.post("/api/admin/moderation/stats/reset")
def admin_moderation_stats_reset(_: str = Depends(require_perm("moderation:write"))):
    moderation.reset_stats()
    return {"code": 0, "stats": moderation.list_stats()}


@app.get("/api/admin/moderation/notifications")
def admin_moderation_notifications(_: str = Depends(require_perm("moderation:read"))):
    """右上角消息气泡：最近边界命中流水 + 未读数量。"""
    body = moderation.list_notifications()
    names = {u["id"]: (u.get("nickname") or u.get("username", "")) for u in user_store.list_users()}
    for item in body["items"]:
        uid = item.get("user_id", "")
        item["user_name"] = names.get(uid, uid or "未知用户")
    return {"code": 0, "notifications": body}


@app.post("/api/admin/moderation/notifications/read")
def admin_moderation_notifications_read(_: str = Depends(require_perm("moderation:read"))):
    """把当前命中标记为已读，未读角标清零。"""
    return {"code": 0, "notifications": moderation.mark_read()}


if __name__ == "__main__":
    import uvicorn

    print(f"福禄寿 AI 助手 (DeepAgent) 启动: http://{config.AGENT_HOST}:{config.AGENT_PORT}")
    print(f"模型密钥: {config.mask(config.DASHSCOPE_API_KEY)} | 知识库: {kb.stats()} | 向量库: {memory.vectors.stats()}")
    uvicorn.run(app, host=config.AGENT_HOST, port=config.AGENT_PORT, log_level="info")
