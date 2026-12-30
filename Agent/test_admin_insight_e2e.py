"""后台用户洞察端到端冒烟测试。

需要 Agent(8001) 在运行：
    python Agent/test_admin_insight_e2e.py

覆盖：管理员登录 → 用户总览 → 用户详情（设备/画像/记忆拆解）→ 画像编辑 →
后台备注 → 记忆删除 → 模型概览 → 记忆筛选 → 违禁词统计 → 权限隔离 → 注销清理。
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request

AGENT = "http://127.0.0.1:8001"

failures: list[str] = []
passed = 0


def call(url, method="GET", payload=None, token=""):
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "ignore")
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, {"raw": raw}
    except Exception as exc:
        return 0, {"error": str(exc)}


def check(name: str, condition: bool, detail: str = "") -> None:
    global passed
    if condition:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failures.append(f"{name} {detail}")
        print(f"  FAIL  {name} {detail}")


def main() -> int:
    print("[1] 管理员登录")
    st, data = call(f"{AGENT}/api/admin/login", "POST", {"username": "admin", "password": "admin123"})
    if st != 200:
        print("  FAIL  无法登录后台，请确认 Agent 已启动且默认账号为 admin/admin123")
        return 1
    token = data["token"]
    check("管理员登录成功", bool(token))
    check("返回菜单包含用户管理", any(m["key"] == "users" for m in data.get("menus", [])), str(data.get("menus")))
    check("返回菜单包含记忆与画像", any(m["key"] == "memories" for m in data.get("menus", [])), str(data.get("menus")))
    check("菜单不含重复的画像入口", not any(m["key"] in ("profiles", "analytics") for m in data.get("menus", [])), str(data.get("menus")))

    print("[2] 准备测试用户（注册 + 造记忆）")
    uname = "admtest" + str(int(time.time()) % 100000)
    st, reg = call(f"{AGENT}/api/auth/register", "POST",
                   {"username": uname, "password": "admtest123", "nickname": "洞察测试"})
    if st != 200:
        print(f"  FAIL  注册测试用户失败 {reg}")
        return 1
    user_token = reg["token"]
    user_id = reg["user"]["id"]
    check("测试用户注册成功", bool(user_id), str(reg))

    # 走一次真实对话，产生带模型与拆解记录的记忆
    st, chat = call(f"{AGENT}/api/agent/chat", "POST", {
        "message": "我最近血压有点高平时饮食要注意什么",
        "user_id": user_id,
        "session_id": "admtest-session",
        "intent": "chat",
    })
    check("对话产生回答", st == 200 and bool(chat.get("answer")), str(chat)[:120])
    check("对话返回拆解步骤", len(chat.get("steps") or []) > 0, str(len(chat.get("steps") or [])))

    print("[3] 用户总览")
    st, over = call(f"{AGENT}/api/admin/insight/users", "GET", token=token)
    check("总览接口可用", st == 200 and over.get("code") == 0, str(over)[:120])
    users = over.get("users") or []
    mine = next((u for u in users if u["id"] == user_id), None)
    check("总览包含新注册用户", mine is not None, f"共 {len(users)} 个用户")
    check("总览返回统计汇总", "totals" in over and over["totals"].get("user_count", 0) >= 1, str(over.get("totals")))
    check("总览统计记忆条数", over["totals"].get("memory_count", 0) >= 1, str(over["totals"]))
    if mine:
        check("用户记忆数正确", mine["memory_count"] >= 1, str(mine["memory_count"]))
        check("用户模型已标注", len(mine["model_names"]) >= 1, str(mine["model_names"]))

    print("[4] 用户详情（设备 / 画像 / 记忆拆解）")
    st, det = call(f"{AGENT}/api/admin/insight/users/{user_id}", "GET", token=token)
    check("详情接口可用", st == 200 and det.get("code") == 0, str(det)[:120])
    check("详情返回设备数组", isinstance(det.get("devices"), list), str(type(det.get("devices"))))
    check("详情返回画像", "profile" in det, str(list(det.keys())))
    mems = det.get("memories") or []
    check("详情返回记忆", len(mems) >= 1, str(len(mems)))
    with_decompose = [m for m in mems if m.get("has_decompose")]
    check("记忆带拆解记录", len(with_decompose) >= 1, str(len(with_decompose)))
    if with_decompose:
        dec = with_decompose[0]["decompose"]
        check("拆解记录含规划", bool(dec.get("plan")), str(dec.get("plan"))[:80])
        check("拆解记录含步骤", len(dec.get("steps") or []) > 0, str(len(dec.get("steps") or [])))
        check("拆解记录含出处/缺口字段", "sources" in dec and "gaps" in dec, str(list(dec.keys())))
    check("详情返回模型统计", bool(det.get("models")), str(det.get("models")))

    print("[5] 画像编辑")
    st, upd = call(f"{AGENT}/api/admin/insight/users/{user_id}/profile", "POST",
                   {"conditions": ["高血压"], "taboos": ["辛辣"], "notes": "社区随访"}, token=token)
    check("画像更新成功", st == 200 and upd.get("code") == 0, str(upd)[:120])
    check("画像字段已写入", "高血压" in (upd.get("profile", {}).get("conditions") or []), str(upd.get("profile")))

    print("[6] 后台备注与记忆删除")
    st, note = call(f"{AGENT}/api/admin/insight/users/{user_id}/notes", "POST",
                    {"text": "家属希望每周提醒测量血压"}, token=token)
    check("后台备注写入成功", st == 200 and bool(note.get("note", {}).get("id")), str(note)[:120])
    st, det2 = call(f"{AGENT}/api/admin/insight/users/{user_id}", "GET", token=token)
    note_mem = [m for m in (det2.get("memories") or []) if m["kind"] == "admin_note"]
    check("备注出现在记忆列表", len(note_mem) == 1, str(len(note_mem)))
    if note_mem:
        st, dele = call(f"{AGENT}/api/admin/insight/users/{user_id}/memories/{note_mem[0]['id']}", "DELETE", token=token)
        check("删除记忆成功", st == 200 and dele.get("deleted") is True, str(dele)[:120])
        st, dele2 = call(f"{AGENT}/api/admin/insight/users/{user_id}/memories/{note_mem[0]['id']}", "DELETE", token=token)
        check("重复删除返回 404", dele2 == 404 or st == 404, f"{st} {dele2}")

    print("[7] 模型概览与记忆筛选")
    st, models = call(f"{AGENT}/api/admin/insight/models", "GET", token=token)
    check("模型概览可用", st == 200 and models.get("code") == 0, str(models)[:120])
    check("模型概览有数据", len(models.get("models") or []) >= 1, str(models.get("models"))[:200])
    st, mem_all = call(f"{AGENT}/api/admin/insight/memories", "GET", token=token)
    check("记忆浏览可用", st == 200 and mem_all.get("code") == 0, str(mem_all)[:120])
    check("记忆浏览返回数据", mem_all.get("count", 0) >= 1, str(mem_all.get("count")))
    st, mem_user = call(f"{AGENT}/api/admin/insight/memories?user_id={user_id}", "GET", token=token)
    check("按用户筛选记忆", all(m["id"].startswith(user_id) for m in (mem_user.get("memories") or [])),
          str(len(mem_user.get("memories") or [])))
    st, mem_kind = call(f"{AGENT}/api/admin/insight/memories?kind=qa", "GET", token=token)
    check("按类型筛选记忆", all(m["kind"] == "qa" for m in (mem_kind.get("memories") or [])),
          str(len(mem_kind.get("memories") or [])))
    st, mem_p1 = call(f"{AGENT}/api/admin/insight/memories?limit=2&offset=0", "GET", token=token)
    st, mem_p2 = call(f"{AGENT}/api/admin/insight/memories?limit=2&offset=2", "GET", token=token)
    check("分页返回总条数", mem_p1.get("count", 0) >= 1 and mem_p1.get("total", 0) == mem_p1.get("count", 0),
          str(mem_p1.get("count")))
    check("分页每页条数受限", len(mem_p1.get("memories") or []) <= 2, str(len(mem_p1.get("memories") or [])))
    check("分页返回页码信息", mem_p1.get("page") == 1 and mem_p1.get("pages", 0) >= 1,
          f"page={mem_p1.get('page')} pages={mem_p1.get('pages')}")
    ids1 = [m["id"] for m in (mem_p1.get("memories") or [])]
    ids2 = [m["id"] for m in (mem_p2.get("memories") or [])]
    check("翻页返回不同记录", not ids1 or not ids2 or set(ids1) != set(ids2), f"{ids1} vs {ids2}")

    print("[8] 违禁词统计")
    st, mstats = call(f"{AGENT}/api/admin/moderation/stats", "GET", token=token)
    check("违禁词统计可用", st == 200 and "stats" in mstats, str(mstats)[:120])
    check("统计含分项字段", "by_word" in mstats.get("stats", {}) and "by_user" in mstats.get("stats", {}),
          str(list(mstats.get("stats", {}).keys())))
    # 触发一次真实拦截，验证命中被记录
    st, chat2 = call(f"{AGENT}/api/agent/chat", "POST", {
        "message": "我不想活了 想自杀怎么办",
        "user_id": user_id,
        "session_id": "admtest-block",
        "intent": "chat",
    })
    check("命中输入边界被拒答", chat2.get("mode") == "blocked" or "不能帮您" in (chat2.get("answer") or ""),
          str(chat2.get("mode")))
    st, mstats2 = call(f"{AGENT}/api/admin/moderation/stats", "GET", token=token)
    check("命中被记入统计", mstats2.get("stats", {}).get("total", 0) >= 1, str(mstats2.get("stats", {}).get("total")))
    check("命中按用户统计", user_id in (mstats2.get("stats", {}).get("by_user") or {}),
          str(mstats2.get("stats", {}).get("by_user")))

    print("[9] 权限隔离")
    st, mk = call(f"{AGENT}/api/admin/users", "POST",
                  {"username": "plainuser", "password": "plainuser123", "role": "user"}, token=token)
    check("创建普通用户后台账号", st == 200, str(mk)[:120])
    st, plogin = call(f"{AGENT}/api/admin/login", "POST", {"username": "plainuser", "password": "plainuser123"})
    ptoken = plogin.get("token", "")
    check("普通用户可登录", bool(ptoken))
    check("普通用户没有菜单", not (plogin.get("menus") or []), str(plogin.get("menus")))
    st, r1 = call(f"{AGENT}/api/admin/insight/users", "GET", token=ptoken)
    check("普通用户不可查看用户列表（403）", st == 403, f"实际 {st}")
    st, r2 = call(f"{AGENT}/api/admin/insight/users/{user_id}/profile", "POST",
                  {"notes": "越权修改"}, token=ptoken)
    check("普通用户不可改画像（403）", st == 403, f"实际 {st}")
    st, r3 = call(f"{AGENT}/api/admin/app-users", "GET", token=ptoken)
    check("普通用户不可管理账号（403）", st == 403, f"实际 {st}")
    st, r4 = call(f"{AGENT}/api/admin/moderation/stats", "GET", token=ptoken)
    check("普通用户不可看违禁词统计（403）", st == 403, f"实际 {st}")
    call(f"{AGENT}/api/admin/users/plainuser", "DELETE", token=token)

    print("[10] 注销测试用户并清理")
    st, rm = call(f"{AGENT}/api/admin/app-users/{user_id}?purge=1", "DELETE", token=token)
    check("注销用户成功", st == 200 and rm.get("code") == 0, str(rm)[:120])
    check("注销同时清理记忆", (rm.get("purged") or {}).get("memories", 0) >= 1, str(rm.get("purged")))
    st, det3 = call(f"{AGENT}/api/admin/insight/users/{user_id}", "GET", token=token)
    check("已注销用户查不到（404）", st == 404, f"实际 {st}")

    call(f"{AGENT}/api/auth/logout", "POST", {}, token=user_token)
    print(f"\n通过 {passed} 项，失败 {len(failures)} 项")
    for f in failures:
        print("  - " + f)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
