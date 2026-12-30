/**
 * 设备绑定接口（Agent 服务）。
 * 设备数据按账号隔离：只能看到自己绑定的设备，游客没有任何设备。
 */
import config from './config.js';
import { authState } from './auth.js';

function request(path, options = {}) {
  const { method = 'GET', data = undefined } = options;
  const header = {};
  if (method !== 'GET') header['Content-Type'] = 'application/json';
  if (authState.token) header.Authorization = 'Bearer ' + authState.token;

  return new Promise((resolve, reject) => {
    uni.request({
      url: config.AGENT_BASE_URL + path,
      method,
      data,
      header,
      timeout: 15000,
      success: (res) => {
        if (res.statusCode >= 200 && res.statusCode < 300 && res.data && res.data.code === 0) {
          resolve(res.data);
          return;
        }
        const detail = res.data && (res.data.detail || res.data.message);
        reject(new Error(detail || '设备服务请求失败'));
      },
      fail: () => reject(new Error('无法连接设备服务')),
    });
  });
}

/** 当前账号绑定的设备列表（游客恒为空） */
export async function getBoundDevices() {
  const body = await request('/api/user/devices');
  return body.devices || [];
}

export function bindDevice(deviceId, name = '', productId = '') {
  return request('/api/user/devices/bind', {
    method: 'POST',
    data: { device_id: deviceId, name, product_id: productId },
  });
}

/**
 * 解析 OneNET 设备信息 txt（只识别，不绑定）。
 * @param {string} content - txt 文本内容
 * @param {string} filename - 原始文件名，用于展示
 * @returns {object} 识别结果：产品 ID、设备 ID、token、MQTT 信息、告警
 */
export async function parseDeviceFile(content, filename = '') {
  const body = await request('/api/user/devices/import/parse', {
    method: 'POST',
    data: { content, filename },
  });
  return body.profile || {};
}

/**
 * 导入 txt 设备：识别 → 绑定到当前账号 → 后端开始上报。
 * @returns {object} { device, profile, registered, warnings }
 */
export async function importDeviceFile(content, filename = '', name = '') {
  return request('/api/user/devices/import', {
    method: 'POST',
    data: { content, filename, name },
  });
}

export function unbindDevice(deviceId) {
  return request('/api/user/devices/unbind', {
    method: 'POST',
    data: { device_id: deviceId },
  });
}

export default { getBoundDevices, bindDevice, parseDeviceFile, importDeviceFile, unbindDevice };
