#ifndef __ESP8266_H__
#define __ESP8266_H__

#include "stm32f10x.h"
/* WiFi / OneNET 凭据集中在本地 esp8266_config.h，见 esp8266_config.example.h */
#include "esp8266_config.h"

/* 硬件上报主题与指令订阅主题，随产品 ID / 设备 ID 自动拼接 */
#define WEART_TOPIC_BASE        "$sys/" WEART_ONENET_PRODUCT_ID "/" WEART_ONENET_DEVICE_ID "/thing"
#define WEART_TOPIC_POST        WEART_TOPIC_BASE "/post"
#define WEART_TOPIC_POST_REPLY  WEART_TOPIC_POST "/reply"
#define WEART_TOPIC_SET         WEART_TOPIC_BASE "/set"

void ESP8266_Init(void);
void MQTT_Init(void);
void MQTT_Publish_Data(uint8_t heartrate, uint8_t bloodoxygen);
uint8_t MQTT_Get_Data(const char *name, const char *data1, const char *data2);
uint8_t ESP_WaitResp(const char *wait_str, uint16_t timeout_ms);

extern uint8_t ESP8266_Init_Success;
extern uint8_t MQTT_Init_Success;

#endif
