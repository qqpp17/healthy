/**
 * 导入设备的 MQTT 订阅管理器。
 *
 * 每个导入设备用自己的 OneNET token 连接 Broker，订阅硬件上报主题
 * （$sys/{productId}/{deviceId}/thing/property/post），收到消息直接标准化后回调，
 * 从而替代 5s 一次的 OneNET HTTP 轮询。
 *
 * 兼容与降级：
 * - 后端连接使用独立 clientId（带随机后缀），不会把正在上报的硬件设备踢下线。
 * - 订阅失败、断连或 fallbackAfterMs 内没有收到消息时，自动通知 DeviceRegistry
 *   回退到 HTTP 轮询；恢复后切回 MQTT。
 * - 不支持 MQTT 的设备（无凭据/未启用）完全走原有轮询链路。
 */
const crypto = require('crypto');
const mqtt = require('mqtt');
const { parseWeartData } = require('./weart-parser');

const DEFAULT_HOST = 'mqtts.heclouds.com';
const DEFAULT_PORT = 1883;
const RETRY_DELAY_MS = 60000;
const MAX_CONNECT_FAILURES = 5;

function safeId(value) {
  return String(value || '').replace(/[^A-Za-z0-9_-]/g, '_').slice(0, 48);
}

function buildBrokerUrl(value, portHint, protocolHint) {
  const raw = String(value || '').trim();
  if (!raw) return null;
  const scheme = String(protocolHint || 'mqtt').replace(/:$/, '');
  const withScheme = /^[a-z]+:\/\//i.test(raw) ? raw : `${scheme}://${raw}`;
  try {
    const url = new URL(withScheme);
    if (!url.hostname) return null;
    return {
      url,
      protocol: url.protocol,
      host: url.hostname,
      port: Number(url.port) || Number(portHint) || (url.protocol === 'mqtts:' ? 8883 : DEFAULT_PORT),
    };
  } catch (e) {
    return null;
  }
}

class DeviceMqttManager {
  constructor(options = {}) {
    this.config = options || {};
    const subscriptions = this.config.deviceSubscriptions || {};
    this.settings = {
      enabled: subscriptions.enabled !== false,
      fallbackAfterMs: Number(subscriptions.fallbackAfterMs) || 15000,
      clientIdPrefix: subscriptions.clientIdPrefix || 'backend_sub',
      retryDelayMs: Number(subscriptions.retryDelayMs) || RETRY_DELAY_MS,
      connectTimeout: Number(this.config.connectTimeout) || 10000,
      reconnectPeriod: Number(this.config.reconnectPeriod) || 5000,
    };

    /** @type {Map<string, object>} key -> 连接记录 */
    this.clients = new Map();
    this.onData = null;
    this.onError = null;
    this.onActive = null;
    this.onInactive = null;

    this.watchdogTimer = setInterval(() => this._checkStale(), 5000);
    this.watchdogTimer.unref?.();
  }

  /** 该设备是否具备 MQTT 订阅所需凭据 */
  supports(entry) {
    if (!this.settings.enabled || !entry) return false;
    const creds = entry.credentials || {};
    return Boolean(
      (entry.productId || entry.product_id) &&
      (entry.deviceId || entry.device_id) &&
      (creds.authorization || creds.mqtt?.password || this.config.password),
    );
  }

  /** 连接参数指纹：凭据或主题变化时重连 */
  fingerprint(entry) {
    const opts = this.buildOptions(entry);
    if (!opts) return '';
    return JSON.stringify([opts.url, opts.username, opts.password, opts.topic]);
  }

  /** 根据导入凭据组装 MQTT 连接参数 */
  buildOptions(entry) {
    const creds = entry.credentials || {};
    const mqttCfg = creds.mqtt || {};
    const defaultBroker = this.config.brokerUrl || `mqtt://${DEFAULT_HOST}:${DEFAULT_PORT}`;
    const defaultParsed = buildBrokerUrl(defaultBroker) || {};
    const broker = buildBrokerUrl(
      mqttCfg.broker || mqttCfg.host || defaultBroker,
      mqttCfg.port || defaultParsed.port,
      mqttCfg.protocol || defaultParsed.protocol,
    );
    if (!broker) return null;

    const subCfg = this.config.deviceSubscriptions || {};
    const productId = entry.productId || entry.product_id || this.config.productId || '';
    const deviceId = entry.deviceId || entry.device_id || this.config.deviceName || '';
    // 优先使用显式配置的「订阅专用凭据」（如产品级 token / 自建 Broker 账号），
    // 没有时退回设备 txt 中的凭据。
    const username =
      mqttCfg.subscribe_username || subCfg.username || mqttCfg.username || productId || this.config.username || '';
    const password =
      mqttCfg.subscribe_password || subCfg.password || mqttCfg.password || creds.authorization || this.config.password || '';
    const topic =
      mqttCfg.subscribe_topic ||
      subCfg.subscribe_topic ||
      mqttCfg.publish_topic ||
      mqttCfg.publishTopic ||
      (productId && deviceId ? `$sys/${productId}/${deviceId}/thing/property/post` : this.config.topic || '');

    if (!topic || !password) return null;

    return {
      url: broker.url,
      protocol: broker.protocol,
      host: broker.host,
      port: broker.port,
      username,
      password,
      topic,
      clientId: `${safeId(this.settings.clientIdPrefix)}_${safeId(deviceId)}_${crypto.randomBytes(4).toString('hex')}`,
    };
  }

  /** 确保某个设备存在对应的 MQTT 订阅；凭据变化会重建连接 */
  ensure(key, entry) {
    if (!this.supports(entry)) {
      this.remove(key);
      return false;
    }
    const opts = this.buildOptions(entry);
    if (!opts) return false;

    const existing = this.clients.get(key);
    if (existing && existing.fingerprint === this.fingerprint(entry)) return true;

    this.remove(key, false);
    const normalized = {
      ...entry,
      productId: entry.productId || entry.product_id || '',
      deviceId: entry.deviceId || entry.device_id || '',
    };
    const record = {
      key,
      entry: normalized,
      opts,
      fingerprint: this.fingerprint(entry),
      client: null,
      active: false,
      subscribed: false,
      lastMessageAt: 0,
      failures: 0,
      retryTimer: null,
    };
    this.clients.set(key, record);
    this._connect(record);
    return true;
  }

  _connect(record) {
    if (record.retryTimer) {
      clearTimeout(record.retryTimer);
      record.retryTimer = null;
    }
    if (record.client) {
      try { record.client.end(true); } catch (e) { /* ignore */ }
      record.client = null;
    }

    const { opts } = record;
    const client = mqtt.connect(opts.url, {
      clientId: opts.clientId,
      username: opts.username,
      password: opts.password,
      protocol: opts.protocol === 'mqtts:' ? 'mqtts' : 'mqtt',
      host: opts.host,
      port: opts.port,
      clean: true,
      connectTimeout: this.settings.connectTimeout,
      reconnectPeriod: this.settings.reconnectPeriod,
    });
    record.client = client;

    client.on('connect', () => {
      record.failures = 0;
      client.subscribe(opts.topic, { qos: 0 }, (err) => {
        if (err) {
          this._deactivate(record, `MQTT 订阅失败: ${err.message}`);
          this._scheduleRetry(record);
          return;
        }
        record.active = true;
        record.subscribed = true;
        record.lastMessageAt = Date.now();
        console.log(`[DeviceMQTT] 已订阅 ${record.entry.deviceId}: ${opts.topic}`);
        this.onActive?.(record.key, record.entry);
      });
    });

    client.on('message', (topic, message) => {
      if (topic !== opts.topic) return;
      try {
        const raw = JSON.parse(message.toString());
        const parsed = parseWeartData(raw);
        if (!parsed) return;
        parsed.deviceId = record.entry.deviceId;
        parsed.productId = record.entry.productId;
        parsed.reportTime = parsed.reportTime ?? Date.now();
        record.lastMessageAt = Date.now();
        this.onData?.(record.key, parsed, record.entry);
      } catch (e) {
        console.warn(`[DeviceMQTT] ${record.entry.deviceId} 数据解析失败: ${e.message}`);
      }
    });

    client.on('reconnect', () => {
      this._deactivate(record, '');
    });

    client.on('error', (err) => {
      this._deactivate(record, err?.message || String(err));
      // 鉴权失败或反复失败时停止自动重连，避免刷屏；由轮询兜底并延迟重试
      if (err?.code === 5 || ++record.failures >= MAX_CONNECT_FAILURES) {
        this._scheduleRetry(record);
      }
    });

    client.on('close', () => {
      this._deactivate(record, '');
    });
  }

  _deactivate(record, reason) {
    const wasActive = record.active || record.subscribed;
    record.active = false;
    record.subscribed = false;
    if (reason) {
      const label = record.entry.deviceId;
      if (reason !== record.lastError) {
        console.warn(`[DeviceMQTT] ${label} 已回退轮询：${reason}`);
        record.lastError = reason;
      }
    }
    if (wasActive) this.onInactive?.(record.key, record.entry);
  }

  _scheduleRetry(record) {
    if (record.retryTimer || !this.clients.has(record.key)) return;
    try { record.client?.end(true); } catch (e) { /* ignore */ }
    record.client = null;
    record.retryTimer = setTimeout(() => {
      record.retryTimer = null;
      if (this.clients.get(record.key) === record && this.supports(record.entry)) {
        this._connect(record);
      }
    }, this.settings.retryDelayMs);
    record.retryTimer.unref?.();
  }

  /** MQTT 已连接且未超过静默阈值时，暂停该设备的 HTTP 轮询 */
  isActive(key) {
    const record = this.clients.get(key);
    if (!record || !record.active || !record.subscribed) return false;
    if (Date.now() - record.lastMessageAt > this.settings.fallbackAfterMs) {
      // 订阅成功但云端不转发上报消息时，回退到轮询兜底
      console.warn(`[DeviceMQTT] ${record.entry.deviceId} ${this.settings.fallbackAfterMs}ms 无 MQTT 数据，回退轮询`);
      this._deactivate(record, '长时间未收到 MQTT 数据');
      this._scheduleRetry(record);
      return false;
    }
    return true;
  }

  _checkStale() {
    for (const key of this.clients.keys()) this.isActive(key);
  }

  /** 移除单个设备（解绑或凭据更新）；notify=false 用于内部重建，避免触发轮询抖动 */
  remove(key, notify = true) {
    const record = this.clients.get(key);
    if (!record) return;
    this.clients.delete(key);
    if (record.retryTimer) clearTimeout(record.retryTimer);
    if (record.client) {
      try { record.client.end(true); } catch (e) { /* ignore */ }
    }
    if (notify && (record.active || record.subscribed)) this.onInactive?.(key, record.entry);
  }

  stopAll() {
    clearInterval(this.watchdogTimer);
    this.watchdogTimer = null;
    for (const key of Array.from(this.clients.keys())) this.remove(key);
  }

  stats() {
    let active = 0;
    for (const key of this.clients.keys()) {
      if (this.isActive(key)) active += 1;
    }
    return {
      enabled: this.settings.enabled,
      total: this.clients.size,
      active,
    };
  }
}

module.exports = { DeviceMqttManager };
