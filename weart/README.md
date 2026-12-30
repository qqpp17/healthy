# Weart 硬件端固件（STM32F103C8）

心率 / 血氧采集与 OneNET 上报固件，对应整条数据链路的最上游：

```
MAX30102（心率/血氧） ──I2C──▶ STM32F103C8 ──USART1 AT──▶ ESP8266 ──MQTT──▶ OneNET
                                      │                                      │
                                      └──OLED 显示 / PC13 LED 指令控制        ▼
                                                              后端 backend/device-registry.js
                                                              → WebSocket → 前端
```

## 目录结构

| 目录/文件 | 作用 |
|---|---|
| `USER/main.c` | 主循环：MAX30102 采样、滤波与 Maxim 心率/血氧算法、OLED 显示、5s 定时上报、LED 指令处理 |
| `SYSTEM/serial.c` | USART1 115200 与 ESP8266 通信；带边界保护的中断接收缓冲与 `Serial_ResetRxBuffer()` |
| `SYSTEM/Timer.c` | TIM2 1ms 定时，每 5000ms 置 `MQTT_Publish_Flag`（上报节奏） |
| `SYSTEM/delay.c`、`sys.c` | 延时与位带操作 |
| `HARDWARE/max30102.c` | MAX30102 驱动与心率/血氧算法 |
| `HARDWARE/oled.c`、`oledfont.h` | OLED 显示驱动与字库 |
| `HARDWARE/led.c` | PC13 LED 开关（接收 OneNET `property/set` 的 `LED` 指令） |
| `HARDWARE/esp8266.c` | ESP8266 AT 初始化、WiFi 连接、OneNET MQTT 连接/订阅/发布 |
| `HARDWARE/esp8266.h` | MQTT 主题宏定义（由产品 ID/设备 ID 拼接） |
| `HARDWARE/esp8266_config.example.h` | 凭据模板；复制为 `esp8266_config.h` 后填写真实 WiFi / OneNET 凭据 |
| `STM32F10x_FWLib`、`CORE` | STM32F10x 标准外设库（仅保留实际使用的 gpio/rcc/tim/usart/misc） |
| `Weart.uvprojx` | Keil MDK 5（ARMCC 5.06）工程文件，目标芯片 STM32F103C8 |

## 接线（按源码宏定义）

| 外设 | STM32 引脚 |
|---|---|
| MAX30102 SCL / SDA / INT | PB7 / PB8 / PB9（3.3V） |
| OLED SCL / SDA | PB11 / PB10 |
| ESP8266 TX / RX | PA10 (RXNE) / PA9 (TX)，USART1 115200 |
| LED | PC13（低电平点亮） |

## 凭据配置（勿提交真实凭据）

1. 复制模板：`weart/HARDWARE/esp8266_config.example.h` → `weart/HARDWARE/esp8266_config.h`
2. 填写 `WEART_WIFI_NAME`、`WEART_WIFI_PASSWORD`（仅支持 2.4GHz）、`WEART_ONENET_PRODUCT_ID`、`WEART_ONENET_DEVICE_ID`、`WEART_ONENET_TOKEN`
3. `esp8266_config.h` 已加入根目录 `.gitignore`，Only local 生效

OneNET 设备级 token 校验 `clientId == deviceId`，因此固件侧必须保持 `WEART_MQTT_CLIENT_ID = WEART_ONENET_DEVICE_ID`。后端若需要订阅同一设备，请使用产品级订阅凭据，避免与硬件 clientId 冲突把设备踢下线（详见根目录 `README.md` 的 `mqtt.deviceSubscriptions`）。

## 编译与烧录

1. 用 Keil MDK 5 打开 `Weart.uvprojx`
2. 确认 `esp8266_config.h` 已填写真实凭据
3. 编译（Project → Build），通过 ST-Link /串口下载到 STM32F103C8
4. OLED 依次显示 `AT` → `OK` → `RST` → `CWMODE` → `WiFi` → `MQTT USER` → `MQTT CONN` → `SUB:reply` → `SUB:set` → `SEND OK` 表示联网与上报正常

## 数据协议

上报主题：`$sys/{productId}/{deviceId}/thing/property/post`

```json
{"id":"123456","params":{"heartrate":{"value":72},"bloodoxygen":{"value":98}}}
```

- 上报周期：TIM2 每 5000ms 触发一次，仅在心率与血氧均有效时上报
- 指令订阅：`$sys/{productId}/{deviceId}/thing/property/set`，识别 `{"LED":"on"}` / `{"LED":"off"}`
- 应答订阅：`$sys/{productId}/{deviceId}/thing/property/post/reply`
- 后端解析：`backend/weart-parser.js`；导入同格式 txt 凭据见根目录 `README.md`

## 本次优化说明

- **凭据安全化**：WiFi 与 OneNET token 从 `esp8266.c/.h` 抽到 gitignore 的本地 `esp8266_config.h`，源码只留模板
- **通信健壮性**：USART1 中断接收加边界检查与 NUL 结束符，接收缓冲清理由 `Serial_ResetRxBuffer()` 短暂关中断保护，AT 指令用 `snprintf` 限长构造，防止缓冲溢出或读到未终止的旧数据；MAX30102 亮度归一化前增加除零保护
- **模块精简**：移除未参与编译的 18 组标准外设库（adc/bkp/can/cec/crc/dac/dbgmcu/dma/exti/flash/fsmc/i2c/iwdg/pwr/rtc/sdio/spi/wwdg）、无引用的 `bmp.h` 及未调用的 LED/串口辅助函数，并同步更新 `Weart.uvprojx` 与 `stm32f10x_conf.h`

上报节奏（5s）、硬件时序与 OLED 交互保持不变。
