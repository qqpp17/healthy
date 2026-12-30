/**
 * 设备传输链路优化验收脚本（无需外部 MQTT Broker / OneNET 网络）。
 *
 * 运行：cd backend && node test_transport.mjs
 *
 * 覆盖：
 * 1. DeviceMqttManager：凭据组装、独立 clientId、启用/禁用判断
 * 2. DeviceRegistry：MQTT 活跃时暂停 HTTP 轮询、回退自动恢复轮询、凭据热更新、解绑清理
 * 3. 真实后端 HTTP + WebSocket：旧版全量推送兼容、subscribe/unsubscribe 按设备过滤、
 *    /api/devices/register & unregister、/api/health 传输状态字段
 */
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { DeviceRegistry } = require('./device-registry.js');
const { DeviceMqttManager } = require('./device-mqtt.js');
const WebSocket = require('ws');

const passed = [];
const failed = [];

function check(name, fn) {
  try {
    fn();
    passed.push(name);
    console.log(`  PASS  ${name}`);
  } catch (err) {
    failed.push(`${name}: ${err.message}`);
    console.log(`  FAIL  ${name}: ${err.message}`);
  }
}

async function checkAsync(name, fn) {
  try {
    await fn();
    passed.push(name);
    console.log(`  PASS  ${name}`);
  } catch (err) {
    failed.push(`${name}: ${err.message}`);
    console.log(`  FAIL  ${name}: ${err.message}`);
  }
}

const SAMPLE_ENTRY = {
  product_id: 'PID1',
  device_id: 'DEV_A',
  name: 'DEV_A',
  source: 'import',
  credentials: {
    authorization: 'version=2018-10-31&res=products%2FPID1%2Fdevices%2FDEV_A&et=1848906885&method=md5&sign=abc',
    mqtt: {
      broker: 'mqtts.heclouds.com',
      port: 1883,
      username: 'PID1',
      password: 'tokenA',
      publish_topic: '$sys/PID1/DEV_A/thing/property/post',
      subscribe_topics: ['$sys/PID1/DEV_A/thing/property/set'],
    },
  },
};

/** 不连真实 Broker 的假管理器，用于验证 Registry 的传输切换 */
class FakeMqttManager {
  constructor() {
    this.active = false;
    this.clients = new Map();
    this.onData = null;
    this.onActive = null;
    this.onInactive = null;
  }
  supports(entry) {
    return Boolean(entry.credentials?.authorization);
  }
  isActive(key) {
    return this.active && this.clients.has(key);
  }
  ensure(key, entry) {
    this.clients.set(key, entry);
    if (this.active) this.onActive?.(key, entry);
    return true;
  }
  remove(key) {
    this.clients.delete(key);
  }
  stopAll() {
    this.clients.clear();
    this.active = false;
  }
  activate(key, entry) {
    this.active = true;
    this.ensure(key, entry);
    this.onActive?.(key, entry);
  }
  deactivate(key, entry) {
    this.active = false;
    this.onInactive?.(key, entry);
  }
}

// ---------------------------------------------------------------- [1] MQTT 参数组装
console.log('[1] DeviceMqttManager 凭据组装');
const manager = new DeviceMqttManager({
  brokerUrl: 'mqtt://mqtts.heclouds.com:1883',
  username: 'PID_DEFAULT',
  deviceSubscriptions: { enabled: true, fallbackAfterMs: 5000 },
});
const opts = manager.buildOptions(SAMPLE_ENTRY);

check('支持带凭据的导入设备', () => assert.equal(manager.supports(SAMPLE_ENTRY), true));
check('使用 txt 中的 Broker 与端口', () => {
  assert.equal(opts.host, 'mqtts.heclouds.com');
  assert.equal(opts.port, 1883);
});
check('使用 txt 中的 username/password/topic', () => {
  assert.equal(opts.username, 'PID1');
  assert.equal(opts.password, 'tokenA');
  assert.equal(opts.topic, '$sys/PID1/DEV_A/thing/property/post');
});
check('clientId 与硬件设备不同（不会踢掉设备）', () => {
  assert.notEqual(opts.clientId, 'DEV_A');
  assert.ok(opts.clientId.startsWith('backend_sub_DEV_A_'));
});
check('无凭据时不支持 MQTT', () => {
  assert.equal(manager.supports({ productId: 'P', deviceId: 'D', credentials: {} }), false);
});
const disabledManager = new DeviceMqttManager({ deviceSubscriptions: { enabled: false } });
check('可全局关闭设备 MQTT 订阅', () => assert.equal(disabledManager.supports(SAMPLE_ENTRY), false));
const subManager = new DeviceMqttManager({
  deviceSubscriptions: { enabled: true, username: 'SUB_USER', password: 'SUB_TOKEN', subscribe_topic: '$sys/PID1/#', clientIdPrefix: 'prod_sub' },
});
const subOpts = subManager.buildOptions(SAMPLE_ENTRY);
check('支持配置订阅专用凭据与主题', () => {
  assert.equal(subOpts.username, 'SUB_USER');
  assert.equal(subOpts.password, 'SUB_TOKEN');
  assert.equal(subOpts.topic, '$sys/PID1/#');
  assert.ok(subOpts.clientId.startsWith('prod_sub_'));
});
manager.stopAll();
disabledManager.stopAll();
subManager.stopAll();

// ---------------------------------------------------------------- [2] Registry 传输切换
console.log('[2] DeviceRegistry 传输切换与回退');
const fake = new FakeMqttManager();
const registry = new DeviceRegistry({ pollInterval: 60000, pollOnStart: false, mqtt: fake });
const received = [];
registry.start((key, data) => received.push({ key, data }), () => {});

const registered = registry.register(SAMPLE_ENTRY, { source: 'import' });
const key = registered.key;
registry.syncDevice(key);

check('MQTT 可用时不启动 HTTP 轮询定时器', () => {
  assert.equal(registry.timers.has(key), false);
  assert.equal(fake.clients.has(key), true);
});

fake.activate(key, registered);
check('MQTT 激活后 transport=mqtt 且仍无轮询', () => {
  assert.equal(registry.get(key).transport, 'mqtt');
  assert.equal(registry.timers.has(key), false);
});

fake.deactivate(key, registered);
check('MQTT 回退时自动启动 HTTP 轮询', () => {
  assert.equal(registry.get(key).transport, 'polling');
  assert.equal(registry.timers.has(key), true);
});

fake.activate(key, registered);
check('MQTT 恢复时停止 HTTP 轮询', () => {
  assert.equal(registry.timers.has(key), false);
});

const updated = {
  ...SAMPLE_ENTRY,
  credentials: { ...SAMPLE_ENTRY.credentials, authorization: 'new_token' },
};
registry.register(updated, { source: 'import' });
check('token 变更触发凭据热更新', () => {
  assert.equal(registry.fingerprints.get(key), registry._fingerprint(registry.get(key)));
  assert.ok(registry.fingerprints.get(key).includes('new_token'));
});

check('设备清单包含传输状态字段', () => {
  const item = registry.list().find((d) => d.deviceId === 'DEV_A');
  assert.equal(item.transport, 'mqtt');
  assert.equal(item.deviceId, 'DEV_A');
});

registry.unregister('DEV_A', 'PID1');
check('解绑后清理 MQTT 与轮询定时器', () => {
  assert.equal(registry.get(key), null);
  assert.equal(fake.clients.has(key), false);
  assert.equal(registry.timers.has(key), false);
});
registry.stop();

// ---------------------------------------------------------------- [3] 真实服务 HTTP + WS
const PORT = 3471;
const BASE = `http://127.0.0.1:${PORT}`;
const WS_URL = `ws://127.0.0.1:${PORT}/ws`;

function request(url, { method = 'GET', data } = {}) {
  return new Promise((resolve, reject) => {
    const target = new URL(url);
    const body = data === undefined ? null : JSON.stringify(data);
    const req = require('node:http').request(
      {
        hostname: target.hostname,
        port: target.port,
        path: `${target.pathname}${target.search}`,
        method,
        headers: body ? { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(body) } : {},
      },
      (res) => {
        let raw = '';
        res.on('data', (chunk) => { raw += chunk; });
        res.on('end', () => {
          try { resolve(JSON.parse(raw)); } catch (e) { reject(new Error(`非法响应: ${raw.slice(0, 120)}`)); }
        });
      },
    );
    req.on('error', reject);
    if (body) req.write(body);
    req.end();
  });
}

function openWs() {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(WS_URL);
    const messages = [];
    ws.on('message', (raw) => messages.push(JSON.parse(raw.toString())));
    ws.on('open', () => resolve({ ws, messages }));
    ws.on('error', reject);
  });
}

function waitFor(predicate, timeoutMs = 2500) {
  const start = Date.now();
  return new Promise((resolve, reject) => {
    const tick = () => {
      if (predicate()) return resolve();
      if (Date.now() - start > timeoutMs) return reject(new Error('等待消息超时'));
      setTimeout(tick, 30);
    };
    tick();
  });
}

const child = spawn(process.execPath, ['index.js'], {
  cwd: new URL('.', import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1'),
  env: { ...process.env, PORT: String(PORT), MQTT_DEVICE_SUBSCRIPTIONS: 'false' },
  stdio: ['ignore', 'pipe', 'pipe'],
});
let serverOutput = '';
child.stdout.on('data', (d) => { serverOutput += d.toString(); });
child.stderr.on('data', (d) => { serverOutput += d.toString(); });

try {
  await waitFor(() => serverOutput.includes('福禄寿健康监测后端已启动'), 8000);
  console.log('[3] 真实服务 WebSocket 按设备推送');

  const health = await request(`${BASE}/api/health`);
  await checkAsync('/api/health 返回传输状态字段', async () => {
    assert.equal(health.code, 0);
    assert.ok(Array.isArray(health.data.transports));
    assert.equal(health.data.mqttSubscriptions.enabled, false);
    assert.equal(typeof health.data.wsClients, 'number');
  });

  const legacy = await openWs();
  const filtered = await openWs();
  filtered.ws.send(JSON.stringify({ type: 'subscribe', deviceIds: ['DEV_SUB'] }));
  await waitFor(() => filtered.messages.some((m) => m.type === 'subscribed'), 2000);

  await checkAsync('注册设备后 /api/devices 可见并带 transport', async () => {
    const res = await request(`${BASE}/api/devices/register`, {
      method: 'POST',
      data: { ...SAMPLE_ENTRY, device_id: 'DEV_SUB' },
    });
    assert.equal(res.code, 0);
    const list = await request(`${BASE}/api/devices`);
    const item = list.data.find((d) => d.deviceId === 'DEV_SUB');
    assert.ok(item);
    assert.ok(['polling', 'mqtt', 'idle', 'mqtt_connecting'].includes(item.transport));
  });

  // 推送订阅设备的数据
  await request(`${BASE}/api/weart/data`, {
    method: 'POST',
    data: { id: '1', deviceId: 'DEV_SUB', productId: 'PID1', params: { heartrate: { value: 72 }, bloodoxygen: { value: 98 } } },
  });
  await waitFor(() => legacy.messages.some((m) => m.type === 'data' && m.payload?.deviceId === 'DEV_SUB'));
  await waitFor(() => filtered.messages.some((m) => m.type === 'data' && m.payload?.deviceId === 'DEV_SUB'));

  await checkAsync('旧版客户端（未 subscribe）仍收到全量推送', async () => {
    assert.ok(legacy.messages.some((m) => m.type === 'data' && m.payload?.deviceId === 'DEV_SUB'));
  });
  await checkAsync('已订阅客户端收到订阅设备的数据', async () => {
    const msg = filtered.messages.find((m) => m.type === 'data' && m.payload?.deviceId === 'DEV_SUB');
    assert.equal(msg.payload.heartRate, 72);
    assert.equal(msg.payload.bloodOxygen, 98);
  });

  // 推送非订阅设备的数据
  const before = filtered.messages.filter((m) => m.type === 'data').length;
  await request(`${BASE}/api/weart/data`, {
    method: 'POST',
    data: { id: '2', deviceId: 'DEV_OTHER', productId: 'PID1', params: { heartrate: { value: 88 }, bloodoxygen: { value: 95 } } },
  });
  await waitFor(() => legacy.messages.some((m) => m.type === 'data' && m.payload?.deviceId === 'DEV_OTHER'));
  await checkAsync('已订阅客户端不会收到未订阅设备的数据', async () => {
    assert.equal(filtered.messages.filter((m) => m.type === 'data').length, before);
  });

  filtered.ws.send(JSON.stringify({ type: 'unsubscribe' }));
  await request(`${BASE}/api/weart/data`, {
    method: 'POST',
    data: { id: '3', deviceId: 'DEV_THIRD', productId: 'PID1', params: { heartrate: { value: 66 }, bloodoxygen: { value: 97 } } },
  });
  await waitFor(() => filtered.messages.some((m) => m.type === 'data' && m.payload?.deviceId === 'DEV_THIRD'));
  await checkAsync('取消订阅后恢复全量推送', async () => {
    assert.ok(filtered.messages.some((m) => m.type === 'data' && m.payload?.deviceId === 'DEV_THIRD'));
  });

  await checkAsync('注销设备后 /api/devices 移除该设备', async () => {
    const res = await request(`${BASE}/api/devices/unregister`, {
      method: 'POST',
      data: { device_id: 'DEV_SUB', product_id: 'PID1' },
    });
    assert.equal(res.removed, true);
    const list = await request(`${BASE}/api/devices`);
    assert.equal(list.data.some((d) => d.deviceId === 'DEV_SUB'), false);
  });

  legacy.ws.close();
  filtered.ws.close();
} finally {
  child.kill('SIGINT');
}

console.log('-'.repeat(50));
console.log(`通过 ${passed.length} 项，失败 ${failed.length} 项`);
failed.forEach((item) => console.log(`  失败：${item}`));
process.exit(failed.length ? 1 : 0);
