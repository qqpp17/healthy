/**
 * Weart 硬件联网凭据模板。
 *
 * 使用：复制本文件为 esp8266_config.h（已被 .gitignore 忽略），
 * 填入自己的 WiFi 与 OneNET 凭据后再编译烧录；不要提交真实凭据。
 *
 * 注意：OneNET 设备级 token 校验 clientId，必须保持
 * WEART_MQTT_CLIENT_ID 与设备 ID 一致；后端订阅需另用产品级凭据，
 * 否则会把本设备踢下线。
 */
#ifndef __ESP8266_CONFIG_H__
#define __ESP8266_CONFIG_H__

/* WiFi（2.4GHz，ESP8266 不支持 5GHz） */
#define WEART_WIFI_NAME         "YOUR_WIFI_NAME"
#define WEART_WIFI_PASSWORD     "YOUR_WIFI_PASSWORD"

/* OneNET MQTT 接入 */
#define WEART_ONENET_BROKER     "mqtts.heclouds.com"
#define WEART_ONENET_PORT       1883
#define WEART_ONENET_PRODUCT_ID "YOUR_PRODUCT_ID"
#define WEART_ONENET_DEVICE_ID  "YOUR_DEVICE_ID"
#define WEART_ONENET_TOKEN      "YOUR_ONENET_DEVICE_TOKEN"

/* 设备级 token 要求 clientId = deviceId、username = productId */
#define WEART_MQTT_CLIENT_ID    WEART_ONENET_DEVICE_ID
#define WEART_MQTT_USERNAME     WEART_ONENET_PRODUCT_ID
#define WEART_MQTT_PASSWORD     WEART_ONENET_TOKEN

#endif
