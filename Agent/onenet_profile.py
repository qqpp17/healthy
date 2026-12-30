"""OneNET 设备凭据 txt 解析器。

识别 OneNET 控制台导出的设备信息文本（参考项目根目录的 onenet.txt）：

    产品ID：Uv9oz0ubQZ
    设备ID: max30102
    设备密钥：EXAMPLE_DEVICE_SECRET=

    token生成信息：
    res格式：products/Uv9oz0ubQZ/devices/max30102
    时间戳:1848906885
    个人生成的token：
    version=2018-10-31&res=products%2F...&et=1848906885&method=md5&sign=...

    基础AT指令步骤： AT / AT+CWMODE=1 / AT+CWJAP="名称","密码"
    MQTT指令步骤： AT+MQTTUSERCFG / AT+MQTTCONN / AT+MQTTSUB / AT+MQTTPUBRAW

解析出产品 ID、设备 ID、设备密钥、设备 token 以及 MQTT 接入信息，
供设备绑定（导入）接口与后端轮询使用。

不还原、不重算 token 的 sign：OneNET 控制台生成的 sign 与设备密钥的换算
规则未公开，本模块只做识别与透传，过期时给出提示而不是伪造新 token。
"""

from __future__ import annotations

import re
import time
from typing import Any

__all__ = [
    "OnenetProfileError",
    "parse_onenet_txt",
    "profile_summary",
    "mask_secret",
]


class OnenetProfileError(ValueError):
    """设备 txt 解析失败，message 可直接展示给用户。"""


# ------------------------------------------------------------------ 文本归一化
_FULLWIDTH_COLON = "："
_COLON_RE = re.compile(r"[:：]")
_BOM = "\ufeff"


def _clean_text(content: str) -> str:
    """去掉 BOM、统一换行、压缩空白（全角空格转半角）。"""
    text = (content or "").replace(_BOM, "").replace("\u3000", " ")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text.strip()


def _norm_key(key: str) -> str:
    """键名归一化：去空白、冒号、转小写。"""
    return re.sub(r"[\s:：\.]+", "", (key or "").lower())


def _strip_value(value: str) -> str:
    """取值：去空白、去成对引号、去尾随逗号。"""
    text = (value or "").strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        text = text[1:-1]
    return text.strip().rstrip(",").strip()


def _split_csv(value: str) -> list[str]:
    """按逗号切分，保留引号内的逗号（AT 指令参数用）。"""
    parts: list[str] = []
    buf: list[str] = []
    in_quote = False
    quote_char = ""
    for ch in value or "":
        if in_quote:
            if ch == quote_char:
                in_quote = False
            else:
                buf.append(ch)
        elif ch in "\"'":
            in_quote = True
            quote_char = ch
        elif ch == ",":
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf).strip())
    return parts


# ------------------------------------------------------------------ 字段映射
_KEY_MAP = {
    "产品id": "product_id",
    "产品标识": "product_id",
    "productid": "product_id",
    "设备id": "device_id",
    "设备名称": "device_id",
    "设备标识": "device_id",
    "deviceid": "device_id",
    "devicename": "device_id",
    "设备密钥": "device_secret",
    "设备密码": "device_secret",
    "密钥": "device_secret",
    "devicesecret": "device_secret",
    "secret": "device_secret",
    "res格式": "res",
    "res": "res",
    "资源路径": "res",
    "时间戳": "et",
    "过期时间": "et",
    "et": "et",
    "token": "token",
    "个人生成的token": "token",
    "设备token": "token",
    "method": "method",
    "sign": "sign",
    "version": "version",
}

# 形如 {"id":"123456","params":{"heartrate":{"value":数据}}} 的示例载荷 → 属性名
_PROPERTY_RE = re.compile(r'"([A-Za-z_][A-Za-z0-9_]*)"\s*:\s*\{\s*"value"')
# token 行：version=2018-10-31&res=...&et=...&method=md5&sign=...
_TOKEN_LINE_RE = re.compile(
    r"version=(?P<version>[^&\s]+)&res=(?P<res>[^&\s]+)&et=(?P<et>[^&\s]+)"
    r"&method=(?P<method>[^&\s]+)&sign=(?P<sign>[^\s]+)"
)
# 键值对形式的 token（部分平台导出为 res=...&et=...&method=...&sign=...）
_TOKEN_FIELDS_RE = re.compile(r"\b(res|et|method|sign|version)=([^&\s]+)")


def mask_secret(value: str) -> str:
    """设备密钥脱敏展示。"""
    text = (value or "").strip()
    if not text:
        return ""
    if len(text) <= 8:
        return text[:2] + "***"
    return text[:4] + "***" + text[-4:]


def _parse_token_line(line: str) -> dict[str, str]:
    """从 token 行里取出 version/res/et/method/sign。"""
    match = _TOKEN_LINE_RE.search(line)
    if match:
        return match.groupdict()
    fields = {k: v for k, v in _TOKEN_FIELDS_RE.findall(line)}
    return fields


def _parse_at_commands(lines: list[str]) -> tuple[list[str], dict[str, Any]]:
    """提取 AT 指令，并解析出 MQTT 接入参数。"""
    commands: list[str] = []
    mqtt: dict[str, Any] = {
        "broker": "",
        "port": 1883,
        "client_id": "",
        "username": "",
        "password": "",
        "publish_topic": "",
        "publish_topics": [],
        "subscribe_topics": [],
    }

    for raw in lines:
        line = raw.strip()
        if not line.upper().startswith("AT"):
            continue
        commands.append(line)

        body = line[line.index("=") + 1:] if "=" in line else ""
        head = line[3:line.index("=")] if "=" in line else ""
        head = head.strip().upper()
        args = _split_csv(body)

        if head == "MQTTCONN" and len(args) >= 3:
            mqtt["broker"] = args[1].strip()
            try:
                mqtt["port"] = int(args[2])
            except ValueError:
                pass
        elif head == "MQTTUSERCFG" and len(args) >= 5:
            mqtt["client_id"] = args[2].strip()
            mqtt["username"] = args[3].strip()
            mqtt["password"] = args[4].strip()
        elif head == "MQTTSUB" and len(args) >= 2:
            topic = args[1].strip()
            if topic and topic not in mqtt["subscribe_topics"]:
                mqtt["subscribe_topics"].append(topic)
        elif head == "MQTTPUBRAW" and len(args) >= 2:
            topic = args[1].strip()
            if topic and topic not in mqtt["publish_topics"]:
                mqtt["publish_topics"].append(topic)

    # 上报主题优先取 property/post，其次第一条
    publish_topics = mqtt["publish_topics"]
    if publish_topics:
        post_topics = [t for t in publish_topics if t.endswith("/thing/property/post")]
        mqtt["publish_topic"] = post_topics[0] if post_topics else publish_topics[0]

    return commands, mqtt


def parse_onenet_txt(content: str) -> dict[str, Any]:
    """解析 OneNET 设备 txt，返回结构化设备档案。

    失败时抛 OnenetProfileError，message 说明缺什么字段。
    """
    text = _clean_text(content)
    if not text:
        raise OnenetProfileError("文件内容为空，请选择 OneNET 设备信息 txt")

    lines = text.split("\n")
    fields: dict[str, str] = {}
    token_line = ""

    for raw in lines:
        line = raw.strip()
        if not line:
            continue

        # token 整行（version=...&res=...&et=...&method=...&sign=...）
        if "version=" in line and "sign=" in line:
            token_line = token_line or line
            continue

        if _COLON_RE.search(line):
            key_part, value_part = _COLON_RE.split(line, 1)
            normalized = _norm_key(key_part)
            if normalized in _KEY_MAP:
                fields.setdefault(_KEY_MAP[normalized], _strip_value(value_part))

    if not fields and not token_line:
        raise OnenetProfileError(
            "未识别到 OneNET 设备信息，请确认文件包含「产品ID」「设备ID」「设备密钥」等字段"
        )

    # token 行补齐字段
    token_fields = _parse_token_line(token_line) if token_line else {}
    for key in ("version", "res", "et", "method", "sign"):
        if not fields.get(key) and token_fields.get(key):
            fields[key] = token_fields[key]

    product_id = (fields.get("product_id") or "").strip()
    device_id = (fields.get("device_id") or "").strip()
    device_secret = (fields.get("device_secret") or "").strip()

    missing = []
    if not product_id:
        missing.append("产品ID")
    if not device_id:
        missing.append("设备ID")
    if missing:
        raise OnenetProfileError(f"txt 中缺少{'、'.join(missing)}，无法识别该设备")

    at_commands, mqtt = _parse_at_commands(lines)

    # 组装 Authorization：优先用 txt 里的整行 token，其次用拆出的字段拼装
    authorization = token_line.strip()
    if not authorization:
        res = fields.get("res") or f"products/{product_id}/devices/{device_id}"
        et = fields.get("et") or ""
        method = fields.get("method") or "md5"
        sign = fields.get("sign") or ""
        if sign:
            authorization = (
                f"version={fields.get('version') or '2018-10-31'}"
                f"&res={res}&et={et}&method={method}&sign={sign}"
            )

    # res 未给出时按 OneNET 约定补全
    res = fields.get("res") or f"products/{product_id}/devices/{device_id}"

    et_value: int | None = None
    if (fields.get("et") or "").isdigit():
        et_value = int(fields["et"])

    properties: list[str] = []
    for name in _PROPERTY_RE.findall(text):
        if name not in properties:
            properties.append(name)

    publish_topic = mqtt.get("publish_topic") or f"$sys/{product_id}/{device_id}/thing/property/post"

    warnings: list[str] = []
    if not authorization:
        warnings.append("txt 中未找到 token，设备可绑定但云端数据暂时拉不到")
    elif et_value and et_value < int(time.time()):
        warnings.append(
            "txt 中的 token 已于 "
            + time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(et_value))
            + " 过期，请在 OneNET 控制台重新生成后再导入"
        )
    if not device_secret:
        warnings.append("txt 中未找到设备密钥，仅能识别设备，无法校验凭据")
    if not properties:
        warnings.append("txt 中未识别到上报属性示例，将按心率/血氧默认处理")

    return {
        "product_id": product_id,
        "device_id": device_id,
        "device_secret": device_secret,
        "authorization": authorization,
        "res": res,
        "et": et_value,
        "method": fields.get("method") or "",
        "sign": fields.get("sign") or "",
        "version": fields.get("version") or "",
        "mqtt": {
            **mqtt,
            "publish_topic": publish_topic,
            "subscribe_topics": mqtt["subscribe_topics"]
            or [
                f"$sys/{product_id}/{device_id}/thing/property/post/reply",
                f"$sys/{product_id}/{device_id}/thing/property/set",
            ],
        },
        "properties": properties,
        "at_commands": at_commands,
        "warnings": warnings,
    }


def profile_summary(profile: dict[str, Any]) -> dict[str, Any]:
    """对外展示用的摘要（设备密钥脱敏，不回传完整凭据）。"""
    mqtt = profile.get("mqtt") or {}
    et = profile.get("et")
    return {
        "product_id": profile.get("product_id", ""),
        "device_id": profile.get("device_id", ""),
        "device_secret_masked": mask_secret(profile.get("device_secret", "")),
        "has_authorization": bool(profile.get("authorization")),
        "authorization_masked": mask_secret(profile.get("authorization", "")),
        "res": profile.get("res", ""),
        "et": et,
        "et_expired": bool(et and et < int(time.time())),
        "method": profile.get("method", ""),
        "mqtt": {
            "broker": mqtt.get("broker", ""),
            "port": mqtt.get("port", 1883),
            "publish_topic": mqtt.get("publish_topic", ""),
            "subscribe_topics": mqtt.get("subscribe_topics", []),
        },
        "properties": profile.get("properties", []),
        "warnings": profile.get("warnings", []),
    }
