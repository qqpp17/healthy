/**
 * 设备登记表：管理需要轮询的 OneNET 设备。
 *
 * 设备来源：
 * 1. backend/config.js onenet 里配置的默认设备
 * 2. Agent 导入 txt 后推送过来的设备（POST /api/devices/register）
 * 3. Agent 绑定文件里的设备（定时读取 agent/data/device_bindings.json）
 *
 * 每台设备用自己的凭据（authorization）查询云端物模型属性，
 * 心率/血氧解析沿用 weart-parser。
 */
const fs = require('fs');
const path = require('path');
const { queryDeviceProperty, apiResponseToWeartRaw } = require('./onenet-client');
const { parseWeartData } = require('./weart-parser');

class DeviceRegistry {
  constructor(options = {}) {
    this.bindingFile = options.bindingFile || '';
    this.pollInterval = options.pollInterval || 5000;
    this.offlineThresholdMs = options.offlineThresholdMs || 30000;
    this.pollOnStart = options.pollOnStart !== false;
    this.devices = new Map();
    this.timers = new Map();
    this.fingerprints = new Map();
    this.bindingSignature = '';
    this.reloadTimer = null;
    this.onData = null;
    this.onError = null;
    this.polling = false;
    // 可选：导入设备的 MQTT 订阅管理器；未传入时完全保持纯轮询行为
    this.mqtt = options.mqtt || null;
    if (this.mqtt) {
      this.mqtt.onActive = (key, entry) => this._onMqttActive(key, entry);
      this.mqtt.onInactive = (key, entry) => this._onMqttInactive(key, entry);
    }
  }

  static key(productId, deviceId) {
    return `${productId || ''}/${deviceId || ''}`;
  }

  /** 凭据指纹：token / MQTT 参数改变时重建订阅与轮询 */
  _fingerprint(entry) {
    return JSON.stringify([
      entry.credentials?.authorization || '',
      entry.credentials?.device_secret || '',
      entry.credentials?.mqtt || {},
    ]);
  }

  _onMqttActive(key, entry) {
    const current = this.devices.get(key);
    if (!current) return;
    this.stopPolling(key);
    current.transport = 'mqtt';
    console.log(`[DeviceRegistry] ${entry?.deviceId || key} 切换到 MQTT 实时订阅`);
  }

  _onMqttInactive(key, entry) {
    const current = this.devices.get(key);
    if (!current) return;
    current.transport = 'polling';
    this.startPolling(key, current);
  }

  /** 按当前凭据选择 MQTT 订阅或 HTTP 轮询 */
  syncDevice(key) {
    const entry = this.devices.get(key);
    if (!entry) return;
    if (this.mqtt?.supports(entry)) {
      this.stopPolling(key);
      this.mqtt.ensure(key, entry);
      if (!this.mqtt.isActive(key)) entry.transport = 'mqtt_connecting';
    } else {
      this.mqtt?.remove(key);
      this.startPolling(key, entry);
    }
  }

  /** 登记一台设备；已存在时更新凭据与名称 */
  register(device, options = {}) {
    const productId = (device.product_id || device.productId || '').trim();
    const deviceId = (device.device_id || device.deviceId || '').trim();
    if (!deviceId) return null;

    const key = DeviceRegistry.key(productId, deviceId);
    const credentials = device.credentials || {};
    const existing = this.devices.get(key);

    const entry = existing || {
      key,
      deviceId,
      productId,
      name: device.name || deviceId,
      source: options.source || 'manual',
      credentials: {},
      data: null,
      online: false,
      lastError: '',
      lastPollAt: 0,
    };

    entry.productId = productId || entry.productId;
    entry.deviceId = deviceId || entry.deviceId;
    entry.name = device.name || entry.name;
    entry.source = options.source || entry.source;
    entry.credentials = {
      authorization: credentials.authorization || '',
      device_secret: credentials.device_secret || '',
      res: credentials.res || '',
      et: credentials.et || 0,
      method: credentials.method || '',
      sign: credentials.sign || '',
      mqtt: credentials.mqtt || {},
    };

    const fingerprint = this._fingerprint(entry);
    const changed = this.fingerprints.get(key) !== fingerprint;
    this.fingerprints.set(key, fingerprint);
    this.devices.set(key, entry);

    // POST /api/devices/register 或绑定文件重载时，凭据变化立即生效，无需重启后端
    if (this.polling && changed) this.syncDevice(key);
    return entry;
  }

  /** 注销设备（解绑时调用），停止轮询与 MQTT 订阅 */
  unregister(deviceId, productId = '') {
    for (const [key, entry] of this.devices.entries()) {
      if (entry.deviceId !== deviceId) continue;
      if (productId && entry.productId && entry.productId !== productId) continue;
      this.stopPolling(key);
      this.mqtt?.remove(key);
      this.devices.delete(key);
      this.fingerprints.delete(key);
      return true;
    }
    return false;
  }

  get(key) {
    return this.devices.get(key) || null;
  }

  /** 对外暴露的设备清单（含最新数据） */
  list() {
    return Array.from(this.devices.values()).map((entry) => ({
      id: entry.deviceId,
      deviceId: entry.deviceId,
      name: entry.name,
      productId: entry.productId,
      source: entry.source,
      transport: entry.transport || 'idle',
      online: entry.online,
      battery: entry.data?.battery ?? 100,
      heartRate: entry.data?.heartRate ?? 0,
      bloodOxygen: entry.data?.bloodOxygen ?? 0,
      status: entry.data?.status ?? '等待数据',
      lastUpdate: entry.data?.timestamp ?? 0,
      lastError: entry.lastError,
    }));
  }

  /**
   * 从 Agent 的绑定文件恢复设备清单。
   * 绑定文件形如 { user_id: [{ device_id, name, product_id, credentials }] }。
   */
  loadFromBindingFile() {
    if (!this.bindingFile) return 0;
    let raw;
    try {
      raw = fs.readFileSync(this.bindingFile, 'utf-8');
    } catch (err) {
      return 0;
    }

    let parsed;
    try {
      parsed = JSON.parse(raw);
    } catch (err) {
      console.warn('[DeviceRegistry] 绑定文件解析失败:', err.message);
      return 0;
    }
    if (!parsed || typeof parsed !== 'object') return 0;

    let added = 0;
    for (const devices of Object.values(parsed)) {
      if (!Array.isArray(devices)) continue;
      for (const device of devices) {
        const credentials = device.credentials || {};
        // 带 token 或 MQTT 密码的设备才能获取云端数据
        if (!credentials.authorization && !credentials.mqtt?.password) continue;
        const entry = this.register(device, { source: device.source || 'import' });
        if (entry) added += 1;
      }
    }
    return added;
  }

  /** 计算绑定文件的精简指纹，只在设备或凭据变化时重载 */
  _bindingFileSignature() {
    try {
      const raw = JSON.parse(require('fs').readFileSync(this.bindingFile, 'utf-8'));
      if (!raw || typeof raw !== 'object') return '';
      const list = [];
      for (const devices of Object.values(raw)) {
        if (!Array.isArray(devices)) continue;
        for (const device of devices) {
          const creds = device.credentials || {};
          if (!creds.authorization && !creds.mqtt?.password) continue;
          list.push([
            device.product_id || '',
            device.device_id || '',
            creds.authorization || '',
            creds.mqtt?.password || '',
            creds.mqtt?.broker || '',
            creds.mqtt?.publish_topic || '',
          ].join('|'));
        }
      }
      return list.sort().join('\n');
    } catch (e) {
      return '';
    }
  }

  /** 定时重载绑定文件，新导入/凭据更新的设备无需重启后端即可生效 */
  startBindingReload(intervalMs = 15000) {
    if (!this.bindingFile || this.reloadTimer) return;
    this.bindingSignature = this._bindingFileSignature();
    this.reloadTimer = setInterval(() => {
      const signature = this._bindingFileSignature();
      if (signature !== this.bindingSignature) {
        this.bindingSignature = signature;
        const before = this.devices.size;
        this.loadFromBindingFile();
        if (this.devices.size !== before) {
          console.log(`[DeviceRegistry] 设备清单已更新，共 ${this.devices.size} 台`);
        }
        for (const key of this.devices.keys()) this.syncDevice(key);
      }
    }, intervalMs);
    this.reloadTimer.unref?.();
  }

  /** 启动所有设备的数据通道（MQTT 订阅优先，失败/无凭据回退 HTTP 轮询） */
  start(onData, onError) {
    this.onData = onData;
    this.onError = onError;
    if (this.mqtt) {
      this.mqtt.onData = onData;
      this.mqtt.onError = onError;
    }
    this.polling = true;
    this.loadFromBindingFile();
    for (const key of this.devices.keys()) this.syncDevice(key);
    this.startBindingReload();
  }

  stop() {
    this.polling = false;
    for (const timer of this.timers.values()) clearInterval(timer);
    this.timers.clear();
    this.mqtt?.stopAll();
    if (this.reloadTimer) {
      clearInterval(this.reloadTimer);
      this.reloadTimer = null;
    }
  }

  /** 单台设备的轮询循环（MQTT 活跃时暂停） */
  startPolling(key, entry) {
    if (this.timers.has(key)) return;
    if (this.mqtt?.isActive(key)) return;
    if (!entry.credentials.authorization) {
      console.warn(`[DeviceRegistry] 设备 ${entry.deviceId} 没有 token，跳过轮询`);
      return;
    }
    entry.transport = 'polling';

    const onenet = {
      productId: entry.productId,
      deviceName: entry.deviceId,
      authorization: entry.credentials.authorization,
      apiKey: '',
      pollInterval: this.pollInterval,
    };

    console.log(`[DeviceRegistry] 开始轮询设备 ${entry.deviceId}（产品 ${entry.productId || '未指定'}），间隔 ${this.pollInterval}ms`);

    let polling = false;
    const poll = async () => {
      if (polling) return;
      polling = true;
      try {
        const response = await queryDeviceProperty(onenet);
        entry.lastPollAt = Date.now();
        entry.lastError = '';
        const raw = apiResponseToWeartRaw(response);
        if (!raw) return;
        const parsed = parseWeartData(raw);
        if (!parsed) return;
        parsed.deviceId = entry.deviceId;
        parsed.productId = entry.productId;
        this.onData?.(key, parsed, entry);
      } catch (err) {
        const message = err?.message || String(err);
        entry.lastPollAt = Date.now();
        // 同一设备的重复错误抑制日志与回调，避免刷屏
        if (entry.lastError !== message) {
          entry.lastError = message;
          this.onError?.(err, entry);
          // 鉴权/配置类错误（不可重试）停止该设备的轮询，其余设备不受影响
          if (err?.retryable === false) {
            this.stopPolling(key);
            console.warn(`[DeviceRegistry] 设备 ${entry.deviceId} 轮询已停止：${message}`);
          }
        }
      } finally {
        polling = false;
      }
    };

    if (this.pollOnStart) poll();
    const timer = setInterval(poll, this.pollInterval);
    timer.unref?.();
    this.timers.set(key, timer);
  }

  stopPolling(key) {
    const timer = this.timers.get(key);
    if (timer) {
      clearInterval(timer);
      this.timers.delete(key);
    }
  }

  /** 绑定文件的绝对路径（相对 backend/ 目录） */
  static resolveBindingFile(configured) {
    if (!configured) return '';
    return path.isAbsolute(configured) ? configured : path.resolve(__dirname, configured);
  }
}

module.exports = { DeviceRegistry };
