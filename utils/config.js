/**
 * 前端配置文件
 *
 * 服务地址按「当前访问页面的主机」自动推导，换电脑、换 WiFi 都不需要改代码：
 * - H5：浏览器访问 localhost 就连本机，访问 172.x.x.x 就连那台电脑的后端和 Agent
 * - 小程序：没有 window，默认 localhost（开发者工具可用）；真机联调在 .env.local 里配 VITE_SERVER_HOST
 *
 * 后端与 Agent 均监听 0.0.0.0，端口见 server/config.js 与 Agent/.env。
 */

const SERVER_PORT = 3000;
// Agent 服务端口，需与 Agent/.env 的 AGENT_PORT 一致
const AGENT_PORT = 8001;

// 可选覆盖：在 .env.local 里写 VITE_SERVER_HOST=192.168.x.x，用于真机/跨主机联调
const OVERRIDE_HOST =
  typeof import.meta !== 'undefined' && import.meta.env && import.meta.env.VITE_SERVER_HOST
    ? String(import.meta.env.VITE_SERVER_HOST).trim()
    : '';

const BROWSER_HOST =
  typeof window !== 'undefined' && window.location && window.location.hostname
    ? window.location.hostname
    : '';

const SERVER_HOST = OVERRIDE_HOST || BROWSER_HOST || 'localhost';
const HTTP_PROTOCOL =
  typeof window !== 'undefined' && window.location && window.location.protocol === 'https:'
    ? 'https'
    : 'http';
const WS_PROTOCOL = HTTP_PROTOCOL === 'https' ? 'wss' : 'ws';

const BASE_URL = `${HTTP_PROTOCOL}://${SERVER_HOST}:${SERVER_PORT}`;
const WS_URL = `${WS_PROTOCOL}://${SERVER_HOST}:${SERVER_PORT}/ws`;
const AGENT_BASE_URL = `${HTTP_PROTOCOL}://${SERVER_HOST}:${AGENT_PORT}`;

const AGENT_NAME = '小花';

const REFRESH_INTERVAL = 5000;

// 前端模拟数据开关。开启时 store.js 自己生成心率血氧，不连 WebSocket。
const USE_MOCK = true;

// OneNET 设备信息（与 server/config.js onenet 一致）
const DEVICE_NAME = 'Heart Test';
const ONENET_PRODUCT = 'Uv9oz0ubQZ';
const ONENET_DEVICE = 'hearttest';

// 小程序/前端可调用的 API 路径（BASE_URL + 路径）
const API = {
  DATA: '/api/data',
  DATA_HISTORY: '/api/data/history',
  DEVICE: '/api/device',
  DEVICES: '/api/devices',
  ONENET_DEVICE: '/api/onenet/device',
  USER: '/api/user',
  HEALTH: '/api/health',
  WEART_DATA: '/api/weart/data',
  WEART_LED: '/api/weart/led',
};

// 小花 AI 助手接口（AGENT_BASE_URL + 路径）
const AGENT_API = {
  CHAT: '/api/agent/chat',
  STREAM: '/api/agent/chat/stream',
  VOICE: '/api/agent/voice',
  DIALECT_EVAL: '/api/agent/dialect/eval',
  DIALECT_BATCH: '/api/agent/dialect/batch',
  VISION: '/api/agent/vision',
  DAILY: '/api/agent/daily',
  MCP_TOOLS: '/api/agent/mcp/tools',
  KNOWLEDGE: '/api/agent/knowledge',
  MEMORY: '/api/agent/memory',
  HEALTH: '/api/health',
};

export default {
  SERVER_HOST,
  BASE_URL,
  WS_URL,
  AGENT_BASE_URL,
  AGENT_NAME,
  USE_MOCK,
  REFRESH_INTERVAL,
  DEVICE_NAME,
  ONENET_PRODUCT,
  ONENET_DEVICE,
  API,
  AGENT_API,
};
