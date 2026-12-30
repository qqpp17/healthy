/**
 * 服务器配置模板（可提交到 Git，不包含任何真实密钥）。
 *
 * 首次使用：复制本文件为同目录下的 config.js，再填写自己的 OneNET/MQTT 配置。
 * PowerShell：Copy-Item config.example.js config.js
 *
 * config.js 已写入根目录 .gitignore，只保存在本机，不要强制提交。
 * 设备链路：STM32 + MAX30102 + ESP8266 采集数据并上报 OneNET。
 */
const os = require('os');

/** 自动取当前机器的局域网 IPv4，排除 WSL、Hyper-V、VMware 等虚拟网卡。 */
function detectLanHost() {
  const virtualAdapter = /vEthernet|Hyper-V|WSL|VMware|VMnet|VirtualBox|VBox|Docker|Loopback|Bluetooth|蓝牙|本地连接\s*\*/i;
  const wirelessAdapter = /WLAN|Wi-?Fi|Wireless|无线/i;
  const ethernetAdapter = /Ethernet|以太网/i;
  const privateIpv4 = /^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/;
  const candidates = [];

  for (const [name, list] of Object.entries(os.networkInterfaces())) {
    for (const info of list || []) {
      if (info.family !== 'IPv4' || info.internal || info.address.startsWith('169.254.')) continue;
      let score = privateIpv4.test(info.address) ? 10 : 0;
      if (virtualAdapter.test(name)) score -= 100;
      else if (wirelessAdapter.test(name)) score += 100;
      else if (ethernetAdapter.test(name)) score += 80;
      candidates.push({ address: info.address, score, name });
    }
  }

  candidates.sort((a, b) => b.score - a.score || a.name.localeCompare(b.name));
  return candidates[0]?.address || 'localhost';
}

module.exports = {
  port: Number(process.env.PORT) || 3000,
  // 仅用于启动日志展示；可在环境变量 LAN_HOST 中手动覆盖
  lanHost: process.env.LAN_HOST || detectLanHost(),

  dataSource: 'weart',

  /**
   * Agent 写入的设备绑定文件路径（相对 backend/ 目录，也可写绝对路径）。
   * 后端会定时读取该文件，把 Agent 导入的 txt 设备加入轮询清单，
   * 因此 Agent 导入的设备无需重启后端即可开始上报数据。
   */
  deviceBindingFile: '../agent/data/device_bindings.json',

  onenet: {
    // 从 OneNET 控制台的产品与设备信息中填写，不要使用示例占位符启动云端轮询。
    productId: 'YOUR_PRODUCT_ID',
    deviceName: 'YOUR_DEVICE_NAME',

    // 设备级凭据：来自 OneNET 对应产品的设备详情，仅保存在本地 config.js。
    deviceSecret: 'YOUR_DEVICE_SECRET',

    // 设备鉴权 Token；与后端 Master-APIkey 是不同凭据。留空且 apiKey 也为空时只接收本地推送。
    authorization: '',

    /**
     * OneNET 产品 Master-APIkey，供后端调用 OneNET REST API 查询设备数据。
     * 来源：OneNET 控制台 → 产品管理 → 对应产品 → 产品详情 → Master-APIkey。
     * 这里不是 STM32、MAX30102 或 ESP8266 固件中的密钥，请勿填写 deviceSecret。
     */
    apiKey: '',

    pollInterval: 5000,
    // 超过 15ms 没有收到新的设备推送，立即将心率/血氧归零并标记离线。
    offlineThresholdMs: 15,
  },

  mqtt: {
    brokerUrl: 'mqtt://mqtts.heclouds.com:1883',
    productId: 'YOUR_PRODUCT_ID',
    deviceName: 'YOUR_DEVICE_NAME',
    topic: '$sys/YOUR_PRODUCT_ID/YOUR_DEVICE_NAME/thing/property/post',
    clientId: 'YOUR_DEVICE_NAME',
    username: 'YOUR_PRODUCT_ID',
    password: 'YOUR_ONENET_DEVICE_TOKEN',
    enabled: false,

    /**
     * 导入设备的数据接入优化：
     * 用 txt 中的 token / MQTT 参数，为每台导入设备建立独立 MQTT 订阅，
     * 订阅成功时暂停该设备的 HTTP 轮询；订阅失败或长时间无数据时自动回退轮询。
     */
    deviceSubscriptions: {
      enabled: process.env.MQTT_DEVICE_SUBSCRIPTIONS !== 'false',
      // 可选：订阅专用凭据（产品级 subscriber token / 自建 Broker 账号）。
      // 留空时沿用 txt 中的设备凭据；OneNET 设备 token 要求 clientId=设备名，
      // 与硬件冲突时会自动回退 HTTP 轮询，配置产品级订阅凭据后即可实时 MQTT。
      username: '',
      password: '',
      // MQTT 静默超过该时长（ms）即回退到 HTTP 轮询
      fallbackAfterMs: 15000,
      // 后端订阅客户端 ID 前缀（实际会追加设备 ID 与随机后缀，避免踢掉硬件）
      clientIdPrefix: 'backend_sub',
      // 单条设备 MQTT 连接重试间隔（ms）
      retryDelayMs: 60000,
    },
    connectTimeout: 10000,
  },

  websocket: {
    path: '/ws',
  },

};
