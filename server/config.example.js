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
  port: 3000,
  // 仅用于启动日志展示；可在环境变量 LAN_HOST 中手动覆盖
  lanHost: process.env.LAN_HOST || detectLanHost(),

  dataSource: 'weart',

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
  },

  websocket: {
    path: '/ws',
  },

  useMockData: false,
  mockInterval: 5000,
};
