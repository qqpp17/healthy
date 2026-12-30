/**
 * 全局数据状态管理
 * 对接 server/config.js → OneNET/weart 硬件数据
 */
import { reactive, readonly, watch } from 'vue';
import config from './config.js';
import api from './api.js';
import { authState, isGuest } from './auth.js';
import { getBoundDevices } from './device-api.js';

const GUEST_USER = {
  nickname: '用户',
  gender: '未设置',
  guardians: 1,
  devices: 1,
};

// ============ 响应式状态 ============
function zeroDeviceData() {
  return {
    heartRate: 0,
    bloodOxygen: 0,
    accX: 0,
    accY: 0,
    accZ: 0,
    status: '等待数据',
    battery: 100,
    deviceName: config.DEVICE_NAME,
    online: false,
    timestamp: Date.now(),
  };
}

const state = reactive({
  deviceData: zeroDeviceData(),

  history: [],

  // 设备列表按账号隔离：只含当前账号绑定的设备，游客为空
  devices: [],

  // 后端登记的全部设备（含最新数据与在线状态），用于判断哪些绑定设备真的在上报
  backendDevices: [],

  user: { ...GUEST_USER },

  connected: false,

  currentDateIndex: 3,
});

function syncAuthUser() {
  const user = authState.user;
  state.user = user ? {
    ...GUEST_USER,
    id: user.id,
    username: user.username,
    nickname: user.nickname || user.username,
    gender: user.gender || '未设置',
    age: user.age ?? null,
    avatar: user.avatar || '',
    avatar_ts: user.avatar_ts || 0,
    guardians: user.guardians ?? 1,
    devices: state.devices.length,
  } : { ...GUEST_USER };
}

watch(() => authState.user, syncAuthUser, { deep: true, immediate: true });

/**
 * 当前账号能否看到实时设备数据：
 * 必须绑定了后端正在轮询的设备（手动绑定或 txt 导入都算）
 */
function canSeeDeviceData() {
  if (!authState.user || isGuest()) return false;
  return state.devices.some(d => state.backendDevices.some(b => b.deviceId === d.deviceId));
}

/** 主设备：绑定列表里第一台后端也在轮询的设备 */
function primaryBoundDevice() {
  return state.devices.find(d => state.backendDevices.some(b => b.deviceId === d.deviceId)) || null;
}

/** 拉取后端设备清单（默认设备 + txt 导入的设备） */
async function fetchBackendDevices() {
  try {
    const list = await api.getDevices();
    state.backendDevices = Array.isArray(list) ? list : [];
  } catch (e) {
    console.log('[Store] 拉取后端设备清单失败');
  }
}

/** 按账号刷新设备绑定：游客/未登录清空；已登录取自己的绑定列表 */
async function syncDevicesForUser() {
  if (!authState.user || isGuest()) {
    state.devices = [];
    state.backendDevices = [];
    state.deviceData = zeroDeviceData();
    return;
  }
  let bound = [];
  try {
    bound = await getBoundDevices();
  } catch (e) {
    console.log('[Store] 拉取绑定设备失败');
  }
  await fetchBackendDevices();

  state.devices = bound.map((d, i) => {
    const live = state.backendDevices.find(b => b.deviceId === d.device_id) || {};
    return {
      id: i + 1,
      name: live.name || d.name || d.device_id,
      deviceId: d.device_id,
      productId: d.product_id || '',
      source: d.source || 'manual',
      battery: live.battery ?? 100,
      online: !!live.online,
      heartRate: live.heartRate ?? 0,
      bloodOxygen: live.bloodOxygen ?? 0,
      status: live.status || '等待数据',
      lastUpdate: live.lastUpdate || 0,
    };
  });
  if (canSeeDeviceData()) {
    fetchLatestData();
  } else {
    state.deviceData = zeroDeviceData();
  }
}

watch(() => authState.user && authState.user.id, () => {
  syncDevicesForUser();
});

// 绑定设备变化（导入 / 解绑 / 切换账号）后同步 WebSocket 订阅范围
watch(() => state.devices.map(d => d.deviceId).join(','), () => {
  sendDeviceSubscription();
});

// ============ WebSocket 连接 ============
let wsConnecting = false;
let handlersRegistered = false;
let reconnectTimer = null;
let reconnectAttempts = 0;
let httpPollTimer = null;
const MAX_RECONNECT_ATTEMPTS = 10;
const BASE_RECONNECT_DELAY = 5000;

/** 告诉后端只推送当前账号绑定的设备；旧版后端忽略该消息，保持全量推送 */
function sendDeviceSubscription() {
  if (!state.connected) return;
  const deviceIds = state.devices.map(d => d.deviceId).filter(Boolean);
  if (!deviceIds.length) return;
  try {
    uni.sendSocketMessage({
      data: JSON.stringify({ type: 'subscribe', deviceIds }),
      fail: () => {},
    });
  } catch (e) {
    // 不支持 sendSocketMessage 的平台继续走 HTTP 轮询兜底
  }
}

function registerSocketHandlers() {
  if (handlersRegistered) return;
  handlersRegistered = true;

  uni.onSocketOpen(() => {
    console.log('[Store] WebSocket 连接成功');
    wsConnecting = false;
    state.connected = true;
    reconnectAttempts = 0;
    clearReconnect();
    sendDeviceSubscription();
  });

  uni.onSocketMessage((res) => {
    try {
      const msg = JSON.parse(res.data);
      if (msg.type === 'data') {
        updateDeviceData(msg.payload);
      }
    } catch (e) {
      console.error('[Store] 数据解析失败:', e);
    }
  });

  uni.onSocketClose(() => {
    console.log('[Store] WebSocket 连接断开');
    wsConnecting = false;
    state.connected = false;
    scheduleReconnect();
  });

  uni.onSocketError((err) => {
    console.error('[Store] WebSocket 错误:', err);
    wsConnecting = false;
    state.connected = false;
  });
}

function connectWebSocket() {
  if (config.USE_MOCK) {
    console.log('[Store] 使用前端模拟数据模式');
    state.connected = true;
    startMockData();
    return;
  }

  if (state.connected || wsConnecting) return;

  registerSocketHandlers();
  wsConnecting = true;

  try {
    uni.connectSocket({
      url: config.WS_URL,
      complete: () => {},
    });
  } catch (e) {
    console.error('[Store] WebSocket 创建失败:', e);
    wsConnecting = false;
    startHttpPolling();
  }
}

function scheduleReconnect() {
  if (reconnectTimer) return;
  if (reconnectAttempts >= MAX_RECONNECT_ATTEMPTS) {
    console.warn('[Store] 已达最大重连次数，改用 HTTP 轮询');
    startHttpPolling();
    return;
  }
  const delay = BASE_RECONNECT_DELAY * Math.pow(2, reconnectAttempts);
  reconnectAttempts++;
  console.log(`[Store] 将在 ${delay / 1000}s 后第 ${reconnectAttempts} 次重连`);
  reconnectTimer = setTimeout(() => {
    reconnectTimer = null;
    connectWebSocket();
  }, delay);
}

function clearReconnect() {
  if (reconnectTimer) {
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }
}

function startHttpPolling() {
  if (httpPollTimer) return;
  console.log(`[Store] 启动 HTTP 轮询，间隔 ${config.REFRESH_INTERVAL}ms`);
  fetchLatestData();
  httpPollTimer = setInterval(fetchLatestData, config.REFRESH_INTERVAL);
}

function stopHttpPolling() {
  if (httpPollTimer) {
    clearInterval(httpPollTimer);
    httpPollTimer = null;
  }
}

// ============ 模拟数据 ============
let mockTimer = null;

function startMockData() {
  if (mockTimer) return;
  generateMockData();
  mockTimer = setInterval(generateMockData, config.REFRESH_INTERVAL);
}

function generateMockData() {
  const statuses = ['正常', '心率异常', '血氧偏低', '正常'];
  updateDeviceData({
    heartRate: Math.floor(65 + Math.random() * 30),
    bloodOxygen: Math.floor(95 + Math.random() * 5),
    status: statuses[Math.floor(Math.random() * 4)],
    battery: 100,
    deviceName: config.DEVICE_NAME,
    online: true,
    timestamp: Date.now(),
  });
}

function stopMockData() {
  if (mockTimer) {
    clearInterval(mockTimer);
    mockTimer = null;
  }
}

// ============ 数据更新 ============
function updateDeviceData(data) {
  // 未绑定设备的账号（含游客）不展示其他用户的设备数据
  if (!canSeeDeviceData()) return;

  const online = data.online ?? state.deviceData.online;
  const next = {
    heartRate: online ? (data.heartRate ?? state.deviceData.heartRate) : 0,
    bloodOxygen: online ? (data.bloodOxygen ?? state.deviceData.bloodOxygen) : 0,
    accX: online ? (data.accX ?? state.deviceData.accX) : 0,
    accY: online ? (data.accY ?? state.deviceData.accY) : 0,
    accZ: online ? (data.accZ ?? state.deviceData.accZ) : 0,
    status: data.status ?? state.deviceData.status,
    battery: data.battery ?? state.deviceData.battery,
    deviceName: data.deviceName ?? state.deviceData.deviceName,
    online,
    timestamp: data.timestamp ?? Date.now(),
  };

  const deviceId = data.deviceId || '';
  let updateGlobal = true;

  if (deviceId) {
    // 按设备 ID 归属：只更新自己绑定的那台设备
    const index = state.devices.findIndex(d => d.deviceId === deviceId);
    if (index < 0) return;
    const device = state.devices[index];
    state.devices[index] = {
      ...device,
      name: next.deviceName || device.name,
      battery: next.battery,
      online: next.online,
      heartRate: next.heartRate,
      bloodOxygen: next.bloodOxygen,
      status: next.status,
      lastUpdate: next.timestamp,
    };
    const primary = primaryBoundDevice();
    updateGlobal = !primary || primary.deviceId === deviceId;
  } else {
    // 没有设备标识的推送（如 /api/weart/data）：更新第一台绑定设备
    const index = state.devices.length ? 0 : -1;
    if (index >= 0) {
      const device = state.devices[index];
      state.devices[index] = {
        ...device,
        battery: next.battery,
        online: next.online,
        heartRate: next.heartRate,
        bloodOxygen: next.bloodOxygen,
        status: next.status,
        lastUpdate: next.timestamp,
      };
    }
  }

  if (!updateGlobal) return;

  const last = state.history[state.history.length - 1];
  const unchanged = last &&
    last.heartRate === next.heartRate &&
    last.bloodOxygen === next.bloodOxygen &&
    last.online === next.online &&
    last.status === next.status &&
    last.timestamp === next.timestamp;

  state.deviceData = next;

  if (!unchanged) {
    state.history.push({ ...state.deviceData });
    if (state.history.length > 50) {
      state.history.shift();
    }
  }
}

// ============ API 请求（委托 utils/api.js）============
async function fetchLatestData() {
  try {
    const data = await api.getLatestData();
    updateDeviceData(data);
  } catch (e) {
    console.log('[Store] 拉取最新数据失败，等待 WebSocket 推送');
  }
}

async function fetchHistory() {
  // 历史数据同样按绑定隔离：未绑定设备的账号不看全局历史
  if (!canSeeDeviceData()) {
    state.history = [];
    return;
  }
  try {
    const data = await api.getHistory();
    if (Array.isArray(data) && data.length > 0) {
      state.history = data;
    }
  } catch (e) {
    console.log('[Store] 拉取历史数据失败');
  }
}

async function fetchDevices() {
  // 设备列表改为按账号绑定关系获取，不再使用全局设备列表
  await syncDevicesForUser();
}

async function fetchUser() {
  if (authState.user) {
    syncAuthUser();
    return;
  }
  try {
    state.user = await api.getUser();
  } catch (e) {
    console.log('[Store] 使用默认用户信息');
  }
}

/** App 启动时统一初始化：WebSocket + HTTP 兜底 + 首次拉取 */
function initApp() {
  connectWebSocket();
  fetchBackendDevices();
  fetchLatestData();
  fetchHistory();
  fetchDevices();
  fetchUser();

  if (!config.USE_MOCK && !httpPollTimer) {
    httpPollTimer = setInterval(() => {
      fetchLatestData();
      fetchBackendDevices();
    }, config.REFRESH_INTERVAL);
  }
}

// ============ 导出 ============
export function useStore() {
  return {
    state: readonly(state),
    initApp,
    connectWebSocket,
    disconnect() {
      stopMockData();
      stopHttpPolling();
      clearReconnect();
      reconnectAttempts = MAX_RECONNECT_ATTEMPTS;
      wsConnecting = false;
      state.connected = false;
      uni.closeSocket({});
    },
    fetchLatestData,
    fetchHistory,
    fetchDevices,
    fetchBackendDevices,
    fetchUser,
    updateDeviceData,
    api,
  };
}

export default {
  state: readonly(state),
  initApp,
  connectWebSocket,
};
