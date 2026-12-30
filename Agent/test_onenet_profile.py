"""OneNET 设备 txt 解析器自测。

运行：python Agent/test_onenet_profile.py
不依赖 FastAPI，也不需要启动服务。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import onenet_profile as profile_mod

# 与 OneNET 控制台导出的设备信息 txt 同构（参考项目里的 onenet.txt）
SAMPLE_TXT = """产品ID：Uv9oz0ubQZ
设备ID:	max30102
设备密钥：EXAMPLE_DEVICE_SECRET=

token生成信息：
res格式：products/Uv9oz0ubQZ/devices/max30102
时间戳:1848906885
个人生成的token：
version=2018-10-31&res=products%2FUv9oz0ubQZ%2Fdevices%2Fmax30102&et=1848906885&method=md5&sign=EXAMPLE_FAKE_SIGN%3D%3D
基础AT指令步骤：
第一步：AT测试
AT

第二步：设置为STA模式
AT+CWMODE=1

第三步：连接WIFI
AT+CWJAP="名称","密码”

MQTT指令步骤：
第一步：设置用户属性
AT+MQTTUSERCFG=0,1,"max30102","Uv9oz0ubQZ","version=2018-10-31&res=products%2FUv9oz0ubQZ%2Fdevices%2Fmax30102&et=1848906885&method=md5&sign=EXAMPLE_FAKE_SIGN%3D%3D",0,0,""

第二步：连接OneNet服务器
AT+MQTTCONN=0,"mqtts.heclouds.com",1883,1

第三步：订阅主题
AT+MQTTSUB=0,"$sys/Uv9oz0ubQZ/max30102/thing/property/post/reply",0

AT+MQTTSUB=0,"$sys/Uv9oz0ubQZ/max30102/thing/property/set",0

第四步：发送MQTT数据
AT+MQTTPUBRAW=0,"$sys/Uv9oz0ubQZ/max30102/thing/property/post",79,0,0

{"id":"123456","params":{"heartrate":{"value":数据}}}

{"id":"123456","params":{"heartrate":{"value":70},"bloodoxygen":{"value":90}}}
"""

PASSED: list[str] = []
FAILED: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        PASSED.append(name)
        print(f"  PASS  {name}")
    else:
        FAILED.append(f"{name} {detail}")
        print(f"  FAIL  {name} {detail}")


def test_full_sample() -> None:
    print("[1] 完整 onenet.txt")
    result = profile_mod.parse_onenet_txt(SAMPLE_TXT)
    check("产品 ID", result["product_id"] == "Uv9oz0ubQZ", result["product_id"])
    check("设备 ID", result["device_id"] == "max30102", result["device_id"])
    check(
        "设备密钥",
        result["device_secret"] == "EXAMPLE_DEVICE_SECRET=",
        result["device_secret"],
    )
    check(
        "token 整行透传",
        result["authorization"].startswith("version=2018-10-31&res=products%2F"),
        result["authorization"],
    )
    check("res 路径", result["res"] == "products/Uv9oz0ubQZ/devices/max30102", result["res"])
    check("过期时间戳", result["et"] == 1848906885, str(result["et"]))
    check("MQTT 服务器", result["mqtt"]["broker"] == "mqtts.heclouds.com", result["mqtt"]["broker"])
    check("MQTT 端口", result["mqtt"]["port"] == 1883, str(result["mqtt"]["port"]))
    check("MQTT client id", result["mqtt"]["client_id"] == "max30102", result["mqtt"]["client_id"])
    check(
        "上报主题取 property/post",
        result["mqtt"]["publish_topic"] == "$sys/Uv9oz0ubQZ/max30102/thing/property/post",
        result["mqtt"]["publish_topic"],
    )
    check("订阅主题数", len(result["mqtt"]["subscribe_topics"]) == 2, str(result["mqtt"]["subscribe_topics"]))
    check("上报属性", result["properties"] == ["heartrate", "bloodoxygen"], str(result["properties"]))
    check("无告警", result["warnings"] == [], str(result["warnings"]))


def test_format_variants() -> None:
    print("[2] 格式变体：全角冒号、引号、空格")
    text = '产品 ID: "ABC123"\n设备ID ： my_device\n设备密钥: secret123\n'
    result = profile_mod.parse_onenet_txt(text)
    check("产品 ID 去引号", result["product_id"] == "ABC123", result["product_id"])
    check("设备 ID", result["device_id"] == "my_device", result["device_id"])
    check("设备密钥", result["device_secret"] == "secret123", result["device_secret"])
    check("缺 token 有告警", any("token" in w for w in result["warnings"]), str(result["warnings"]))
    check(
        "无 token 时补默认上报主题",
        result["mqtt"]["publish_topic"] == "$sys/ABC123/my_device/thing/property/post",
        result["mqtt"]["publish_topic"],
    )


def test_expired_token() -> None:
    print("[3] token 过期告警")
    text = (
        "产品ID：P\n设备ID：D\n设备密钥：S\n"
        "version=2018-10-31&res=products%2FP%2Fdevices%2FD&et=1000000000&method=md5&sign=abc"
    )
    result = profile_mod.parse_onenet_txt(text)
    check("过期告警", any("过期" in w for w in result["warnings"]), str(result["warnings"]))


def test_invalid_files() -> None:
    print("[4] 非法文件")
    for name, text in (
        ("无关文本", "这是一段无关的文字"),
        ("缺设备 ID", "产品ID：X\n"),
        ("空内容", "   \n  "),
    ):
        try:
            profile_mod.parse_onenet_txt(text)
            check(f"{name}应报错", False, "未抛出异常")
        except profile_mod.OnenetProfileError as exc:
            check(f"{name}报错", bool(str(exc)), str(exc))


def test_summary_masks_secret() -> None:
    print("[5] 摘要脱敏")
    result = profile_mod.parse_onenet_txt(SAMPLE_TXT)
    summary = profile_mod.profile_summary(result)
    check("摘要不含完整密钥", "EXAMPLE_DEVICE_SECRET=" not in str(summary))
    check("摘要标记有 token", summary["has_authorization"] is True)
    check("摘要产品 ID", summary["product_id"] == "Uv9oz0ubQZ")


def test_real_attachment() -> None:
    """若本机还留着原始附件，直接解析一遍。"""
    path = Path(
        r"C:\Users\hp\.minimax\v2\assets\2026\12\27"
        r"\22-43-46-685-asset_20261227-224346-685_f9c515f5aa7d_82a361b8-onenet(1).txt"
    )
    if not path.exists():
        print("[6] 原始附件不存在，跳过")
        return
    print("[6] 原始附件")
    result = profile_mod.parse_onenet_txt(path.read_text(encoding="utf-8"))
    check("附件产品 ID", result["product_id"] == "Uv9oz0ubQZ", result["product_id"])
    check("附件设备 ID", result["device_id"] == "max30102", result["device_id"])


def main() -> int:
    test_full_sample()
    test_format_variants()
    test_expired_token()
    test_invalid_files()
    test_summary_masks_secret()
    test_real_attachment()

    print("-" * 50)
    print(f"通过 {len(PASSED)} 项，失败 {len(FAILED)} 项")
    for item in FAILED:
        print(f"  失败：{item}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
