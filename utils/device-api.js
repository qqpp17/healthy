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

export function unbindDevice(deviceId) {
  return request('/api/user/devices/unbind', {
    method: 'POST',
    data: { device_id: deviceId },
  });
}

export default { getBoundDevices, bindDevice, unbindDevice };
