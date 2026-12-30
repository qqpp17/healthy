const express = require('express');
const http = require('http');
const WebSocket = require('ws');
const mqtt = require('mqtt');
const cors = require('cors');
const config = require('./config');
const { parseWeartData } = require('./weart-parser');
const { setDeviceProperty } = require('./onenet-client');
const { DeviceRegistry } = require('./device-registry');
const { DeviceMqttManager } = require('./device-mqtt');

const app = express();
app.use(cors());
app.use(express.json());

let latestData = {
  heartRate: 0,
  bloodOxygen: 0,
  accX: 0,
  accY: 0,
  accZ: 0,
  status: '等待数据',
  battery: 100,
  deviceName: 'Heart Test',
  online: false,
  timestamp: Date.now(),
};

// 区分初始占位数据与真实设备快照，避免客户端刚连上就收到 0 心率/0 血氧。
let hasDeviceData = false;

const historyData = [];
let mqttClient = null;
// 按设备抑制重复云端错误，避免一台设备鉴权失败掩盖其他设备的问题
const onenetErrorStates = new Map();

// 每台设备独立的状态：最新数据、在线标记、离线归零定时器
const deviceStates = new Map();

// 导入设备按自身凭据订阅 MQTT（不可用时自动回退 HTTP 轮询）
const deviceMqtt = new DeviceMqttManager(config.mqtt);

// 设备登记表：默认设备 + Agent 导入的设备
const registry = new DeviceRegistry({
  bindingFile: DeviceRegistry.resolveBindingFile(config.deviceBindingFile),
  pollInterval: config.onenet.pollInterval,
  offlineThresholdMs: config.onenet.offlineThresholdMs,
  mqtt: deviceMqtt,
});

const PRIMARY_KEY = DeviceRegistry.key(config.onenet.productId, config.onenet.deviceName);

registry.register(
  {
    product_id: config.onenet.productId,
    device_id: config.onenet.deviceName,
    name: config.onenet.deviceName,
    credentials: {
      authorization: config.onenet.authorization,
      device_secret: config.onenet.deviceSecret,
    },
  },
  { source: 'config' },
);

function resetOneNetErrorState(key) {
  if (key) onenetErrorStates.delete(key);
}

function handleOneNetError(err, entry = null) {
  const message = err?.message || String(err);
  const deviceLabel = entry?.deviceId ? `[${entry.deviceId}] ` : '';
  const isConfigMismatch = String(err?.code) === '10403';
  const errorKey = entry?.key || entry?.deviceId || '__global__';

  const now = Date.now();
  const state = onenetErrorStates.get(errorKey) || { message: '', lastLoggedAt: 0, suppressed: 0 };
  if (message === state.message && now - state.lastLoggedAt < 60000) {
    state.suppressed += 1;
    onenetErrorStates.set(errorKey, state);
    return;
  }

  if (isConfigMismatch) {
    console.error(
      `[OneNET] ${deviceLabel}设备配置不匹配（10403: device not belong the product），已停止该设备的云端轮询。` +
        ' 请核对产品 ID、设备 ID 和 token；服务继续运行，未收到设备数据时显示 0。',
    );
  } else {
    const suppressedText = state.suppressed
      ? `（此前已抑制 ${state.suppressed} 次同类错误）`
      : '';
    console.error(`[OneNET] ${deviceLabel}轮询失败: ${message}${suppressedText}`);
  }
  onenetErrorStates.set(errorKey, { message, lastLoggedAt: now, suppressed: 0 });
}

function connectOneNET() {
  registry.start(
    (key, data) => {
      resetOneNetErrorState(key);
      updateData(key, data);
    },
    (err, entry) => {
      handleOneNetError(err, entry);
    },
  );
}

function connectMQTT() {
  if (!config.mqtt.enabled) {
    console.log('[MQTT] 已禁用，使用 OneNET HTTP 轮询 + /api/weart/data 接收数据');
    return;
  }

  console.log(`[MQTT] 正在连接: ${config.mqtt.brokerUrl}`);

  mqttClient = mqtt.connect(config.mqtt.brokerUrl, {
    clientId: config.mqtt.clientId,
    username: config.mqtt.username,
    password: config.mqtt.password,
    clean: true,
  });

  mqttClient.on('connect', () => {
    console.log('[MQTT] 连接成功');
    mqttClient.subscribe(config.mqtt.topic, (err) => {
      if (err) console.error('[MQTT] 订阅失败:', err.message);
      else console.log(`[MQTT] 已订阅: ${config.mqtt.topic}`);
    });
  });

  mqttClient.on('message', (topic, message) => {
    try {
      const raw = JSON.parse(message.toString());
      console.log('[MQTT] 收到原始数据:', raw);
      const data = parseWeartData(raw);
      if (data) updateData(PRIMARY_KEY, data);
    } catch (e) {
      console.error('[MQTT] 数据解析失败:', e.message);
    }
  });

  mqttClient.on('error', (err) => {
    console.error('[MQTT] 连接错误:', err.message);
  });
}

function isDeviceOnline(data) {
  if (data.online === false) return false;
  if (data.online === true) return true;

  const reportTime = data.reportTime ?? data.timestamp;
  if (!reportTime) return false;

  const threshold = config.onenet.offlineThresholdMs ?? 30000;
  return Date.now() - reportTime < threshold;
}

function ensureDeviceState(key) {
  let state = deviceStates.get(key);
  if (!state) {
    state = { key, data: null, online: false, offlineTimer: null };
    deviceStates.set(key, state);
  }
  return state;
}

function updateData(deviceKey, data) {
  const reportTime = data.reportTime ?? data.timestamp ?? Date.now();
  const online = isDeviceOnline({ ...data, reportTime });
  const state = ensureDeviceState(deviceKey);

  // 云端轮询可能返回旧缓存，不覆盖更新的数据（如 /api/weart/data 或刚上报的 MQTT）
  if (state.data?.timestamp && reportTime < state.data.timestamp) {
    return;
  }

  const prev = state.data || {};
  const next = {
    heartRate: online ? (data.heartRate ?? prev.heartRate ?? 0) : 0,
    bloodOxygen: online ? (data.bloodOxygen ?? prev.bloodOxygen ?? 0) : 0,
    accX: online ? (data.accX ?? prev.accX ?? 0) : 0,
    accY: online ? (data.accY ?? prev.accY ?? 0) : 0,
    accZ: online ? (data.accZ ?? prev.accZ ?? 0) : 0,
    status: online ? (data.status ?? prev.status ?? '等待数据') : '设备离线',
    battery: data.battery ?? prev.battery ?? 100,
    deviceName: data.deviceName ?? prev.deviceName ?? 'Heart Test',
    deviceId: data.deviceId ?? prev.deviceId ?? '',
    productId: data.productId ?? prev.productId ?? '',
    online,
    timestamp: reportTime,
  };

  const unchanged =
    prev.heartRate === next.heartRate &&
    prev.bloodOxygen === next.bloodOxygen &&
    prev.online === next.online &&
    prev.status === next.status &&
    prev.timestamp === next.timestamp;

  if (unchanged) return;

  state.data = next;
  state.online = online;

  // 多设备时，全局最新数据取最近上报的一台
  if (!hasDeviceData || next.timestamp >= latestData.timestamp) {
    latestData = { ...next };
  }
  hasDeviceData = true;
  scheduleOfflineReset(deviceKey, reportTime, online);
  historyData.push({ ...next });
  if (historyData.length > 50) historyData.shift();

  const label = next.deviceId ? `[${next.deviceId}] ` : '';
  console.log(`[Data] ${label}${online ? '设备在线，数据已更新' : '设备离线'}:`, next);
  broadcastData(next);
}

function scheduleOfflineReset(deviceKey, reportTime, online) {
  const state = ensureDeviceState(deviceKey);
  if (state.offlineTimer) {
    clearTimeout(state.offlineTimer);
    state.offlineTimer = null;
  }
  if (!online) return;

  const threshold = config.onenet.offlineThresholdMs ?? 30000;
  const remaining = Math.max(0, reportTime + threshold - Date.now());
  state.offlineTimer = setTimeout(() => {
    state.offlineTimer = null;
    if (!state.online || state.data?.timestamp !== reportTime) return;

    const next = {
      ...state.data,
      heartRate: 0,
      bloodOxygen: 0,
      status: '设备离线',
      online: false,
    };
    state.data = next;
    state.online = false;

    historyData.push({ ...next });
    if (historyData.length > 50) historyData.shift();

    const label = next.deviceId ? `[${next.deviceId}] ` : '';
    console.log(`[Data] ${label}设备超时未上报，读数已归零:`, next);
    broadcastData(next);
  }, remaining);
  state.offlineTimer.unref?.();
}


app.get('/api/health', (req, res) => {
  res.json({
    code: 0,
    data: {
      status: 'ok',
      dataSource: config.dataSource,
      onenetConfigured: !!(config.onenet.apiKey || config.onenet.authorization),
      productId: config.onenet.productId,
      deviceId: config.onenet.deviceName,
      deviceOnline: latestData.online,
      lastUpdate: latestData.timestamp,
      transports: registry.list().map((d) => ({
        deviceId: d.deviceId,
        transport: d.transport,
        online: d.online,
      })),
      mqttSubscriptions: deviceMqtt.stats(),
      wsClients: clients.size,
    },
  });
});

app.get('/api/data', (req, res) => {
  res.json({ code: 0, data: latestData });
});

app.get('/api/data/history', (req, res) => {
  res.json({ code: 0, data: historyData });
});

app.get('/api/device', (req, res) => {
  const primary = registry.get(PRIMARY_KEY);
  const data = primary?.data || latestData;
  res.json({
    code: 0,
    data: {
      name: data.deviceName || config.onenet.deviceName,
      productId: config.onenet.productId,
      deviceId: config.onenet.deviceName,
      heartRate: data.heartRate,
      bloodOxygen: data.bloodOxygen,
      status: data.status,
      battery: data.battery,
      online: data.online,
      lastUpdate: data.timestamp,
    },
  });
});

app.get('/api/onenet/device', (req, res) => {
  const primary = registry.get(PRIMARY_KEY);
  const data = primary?.data || latestData;
  res.json({
    code: 0,
    data: {
      productId: config.onenet.productId,
      deviceId: config.onenet.deviceName,
      mqttTopic: config.mqtt.topic,
      mqttReplyTopic: `$sys/${config.onenet.productId}/${config.onenet.deviceName}/thing/property/post/reply`,
      mqttSetTopic: `$sys/${config.onenet.productId}/${config.onenet.deviceName}/thing/property/set`,
      deviceName: data.deviceName,
      online: data.online,
      heartRate: data.heartRate,
      bloodOxygen: data.bloodOxygen,
      status: data.status,
      lastUpdate: data.timestamp,
    },
  });
});

// 设备清单：默认设备 + 导入的设备，各自带最新数据与在线状态
app.get('/api/devices', (req, res) => {
  res.json({ code: 0, data: registry.list() });
});

// Agent 导入 txt 后推送设备过来，后端登记并开始轮询
app.post('/api/devices/register', (req, res) => {
  const body = req.body || {};
  const entry = registry.register(body, { source: body.source || 'import' });
  if (!entry) {
    return res.json({ code: 1, message: '缺少设备 ID，无法登记' });
  }
  registry.startPolling(entry.key, entry);
  console.log(`[DeviceRegistry] 已登记设备 ${entry.deviceId}（产品 ${entry.productId || '未指定'}），来源 ${entry.source}`);
  res.json({
    code: 0,
    message: '设备已登记，开始轮询',
    device: { deviceId: entry.deviceId, productId: entry.productId, name: entry.name },
  });
});

// 设备解绑后注销，停止轮询
app.post('/api/devices/unregister', (req, res) => {
  const body = req.body || {};
  const deviceId = body.device_id || body.deviceId || '';
  const productId = body.product_id || body.productId || '';
  const removed = registry.unregister(deviceId, productId);
  if (removed) {
    for (const [key, state] of deviceStates.entries()) {
      if (state.key.endsWith(`/${deviceId}`) && (!productId || state.key === `${productId}/${deviceId}`)) {
        if (state.offlineTimer) clearTimeout(state.offlineTimer);
        deviceStates.delete(key);
      }
    }
    console.log(`[DeviceRegistry] 已注销设备 ${deviceId}`);
  }
  res.json({ code: 0, message: removed ? '设备已注销' : '设备不存在', removed });
});

app.get('/api/user', (req, res) => {
  res.json({
    code: 0,
    data: {
      nickname: '用户',
      gender: '未设置',
      guardians: 1,
      devices: 1,
      avatar: '',
    },
  });
});

function resolveDataKey(data) {
  return data?.deviceId || data?.productId
    ? DeviceRegistry.key(data.productId, data.deviceId)
    : PRIMARY_KEY;
}

app.post('/api/data', (req, res) => {
  const data = parseWeartData(req.body) || req.body;
  updateData(resolveDataKey(data), data);
  res.json({ code: 0, message: '数据已更新' });
});

app.post('/api/weart/data', (req, res) => {
  const data = parseWeartData(req.body);
  if (!data) {
    return res.json({ code: 1, message: '数据格式错误，需要 OneNET 物模型格式' });
  }
  console.log('[Webhook] 收到 weart 数据:', data);
  updateData(resolveDataKey(data), data);
  res.json({ code: 0, message: 'weart 数据已更新', data });
});

app.post('/api/weart/led', async (req, res) => {
  const on = req.body.on === true || req.body.on === 'on' || req.body.LED === 'on';
  const value = on ? 'on' : 'off';

  if (!config.onenet.apiKey && !config.onenet.authorization) {
    return res.json({ code: 1, message: '未配置 OneNET authorization，无法下发 LED 控制' });
  }

  try {
    await setDeviceProperty(config.onenet, { LED: value });
    res.json({ code: 0, message: `LED 已设为 ${value}` });
  } catch (err) {
    console.error('[OneNET] LED 下发失败:', err.message);
    res.json({ code: 1, message: err.message });
  }
});

const server = http.createServer(app);
const wss = new WebSocket.Server({ server, path: config.websocket.path });
const clients = new Set();

/**
 * 客户端订阅匹配规则：
 * - 未发送 subscribe 的旧客户端保持全量推送（完全兼容）
 * - 发送 subscribe 后只推送指定 deviceId / productId/deviceId 的数据
 */
function matchesSubscription(subscription, data) {
  if (!subscription || subscription.size === 0) return true;
  const deviceKey = data?.productId ? `${data.productId}/${data.deviceId}` : '';
  return subscription.has(data?.deviceId) ||
    subscription.has(deviceKey) ||
    (deviceKey && subscription.has(`/${data?.deviceId}`));
}

function sendSnapshot(ws, data) {
  if (ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ type: 'data', payload: data }));
  }
}

function handleSubscriptionMessage(ws, raw) {
  let msg;
  try {
    msg = JSON.parse(String(raw));
  } catch (e) {
    return;
  }
  if (!msg || typeof msg !== 'object') return;

  const ids = []
    .concat(msg.deviceIds || [], msg.deviceKeys || [], msg.deviceId || [], msg.deviceKey || [])
    .map((id) => String(id || '').trim())
    .filter(Boolean);

  if (msg.type === 'subscribe') {
    if (!ids.length) return;
    ws.deviceIds = new Set([...(ws.deviceIds || []), ...ids]);
    // 订阅后立即补发已在线设备的最新快照，避免等待下一次上报
    for (const state of deviceStates.values()) {
      if (state.data && matchesSubscription(ws.deviceIds, state.data)) sendSnapshot(ws, state.data);
    }
    if (hasDeviceData && matchesSubscription(ws.deviceIds, latestData)) {
      sendSnapshot(ws, latestData);
    }
    if (ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: 'subscribed', deviceIds: Array.from(ws.deviceIds) }));
    }
  } else if (msg.type === 'unsubscribe') {
    if (!ids.length) {
      ws.deviceIds = null;
      return;
    }
    if (!ws.deviceIds) return;
    for (const id of ids) ws.deviceIds.delete(id);
    if (ws.deviceIds.size === 0) ws.deviceIds = null;
  }
}

wss.on('connection', (ws) => {
  console.log('[WS] 新客户端连接，当前连接数:', clients.size + 1);
  ws.deviceIds = null; // null = 旧版全量推送
  clients.add(ws);
  if (hasDeviceData) {
    sendSnapshot(ws, latestData);
  }

  ws.on('message', (raw) => handleSubscriptionMessage(ws, raw));

  ws.on('close', () => {
    clients.delete(ws);
    console.log('[WS] 客户端断开，当前连接数:', clients.size);
  });

  ws.on('error', (err) => {
    console.error('[WS] 错误:', err.message);
    clients.delete(ws);
  });
});

function broadcastData(data) {
  const message = JSON.stringify({ type: 'data', payload: data });
  clients.forEach((client) => {
    if (client.readyState === WebSocket.OPEN && matchesSubscription(client.deviceIds, data)) {
      client.send(message);
    }
  });
}

server.on('error', (err) => {
  if (err.code === 'EADDRINUSE') {
    console.error(`[ERROR] 端口 ${config.port} 已被占用，请先关闭占用进程或修改 config.port`);
  } else {
    console.error('[ERROR]', err.message);
  }
  process.exit(1);
});

server.listen(config.port, '0.0.0.0', () => {
  const lan = config.lanHost || 'localhost';
  console.log('========================================');
  console.log('  福禄寿健康监测后端已启动');
  console.log(`  本机:      http://localhost:${config.port}`);
  console.log(`  局域网:    http://${lan}:${config.port}`);
  console.log(`  WebSocket: ws://${lan}:${config.port}${config.websocket.path}`);
  console.log(`  数据源:    ${config.dataSource} (hearttest / OneNET)`);
  const hasKey = !!(config.onenet.apiKey || config.onenet.authorization);
  console.log(`  OneNET:    ${hasKey ? 'HTTP 轮询已启用' : '未配置 apiKey，请配置或使用 /api/weart/data'}`);
  console.log(`  设备MQTT:  ${deviceMqtt.stats().enabled ? '导入设备优先 MQTT 订阅，失败自动回退轮询' : '已关闭，使用 HTTP 轮询'}`);
  console.log('========================================');

  connectOneNET();
  connectMQTT();
});

process.on('SIGINT', () => {
  registry.stop();
  for (const state of deviceStates.values()) {
    if (state.offlineTimer) clearTimeout(state.offlineTimer);
  }
  if (mqttClient) mqttClient.end();
  process.exit(0);
});
