/** 小程序端普通用户登录状态与账号接口。 */
import { reactive } from 'vue';
import config from './config.js';
import { setUserId } from './agent-api.js';

const TOKEN_KEY = 'fulushou_auth_token';
const USER_KEY = 'fulushou_auth_user';

function readStorage(key, fallback) {
  try {
    const value = uni.getStorageSync(key);
    return value || fallback;
  } catch (e) {
    return fallback;
  }
}

function writeStorage(key, value) {
  try {
    if (value) uni.setStorageSync(key, value);
    else uni.removeStorageSync(key);
  } catch (e) { /* storage may be unavailable in private mode */ }
}

export const authState = reactive({
  token: readStorage(TOKEN_KEY, ''),
  user: readStorage(USER_KEY, null),
  ready: false,
});

function errorMessage(data, fallback) {
  if (data && typeof data.detail === 'string') return data.detail;
  if (data && typeof data.message === 'string') return data.message;
  return fallback;
}

function request(path, options = {}) {
  const { method = 'GET', data = undefined, auth = true } = options;
  const header = {};
  if (method !== 'GET') header['Content-Type'] = 'application/json';
  if (auth && authState.token) header.Authorization = 'Bearer ' + authState.token;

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
        const error = new Error(errorMessage(res.data, '账号服务请求失败'));
        error.statusCode = res.statusCode;
        reject(error);
      },
      fail: () => reject(new Error('无法连接账号服务，请检查网络和服务地址')),
    });
  });
}

function saveSession(token, user) {
  authState.token = token || '';
  authState.user = user || null;
  authState.ready = true;
  writeStorage(TOKEN_KEY, authState.token);
  writeStorage(USER_KEY, authState.user);
  if (authState.user && authState.user.id) setUserId(authState.user.id);
}

function clearSession() {
  authState.token = '';
  authState.user = null;
  authState.ready = true;
  writeStorage(TOKEN_KEY, '');
  writeStorage(USER_KEY, '');
  setUserId('');
}

/** 只更新用户资料（不动 token），用于昵称 / 性别 / 头像变更后同步本地会话。 */
export function saveUser(user) {
  if (!user) return;
  authState.user = { ...(authState.user || {}), ...user };
  writeStorage(USER_KEY, authState.user);
}

export function hasSession() {
  return Boolean(authState.token);
}

export async function login(username, password) {
  const body = await request('/api/auth/login', {
    method: 'POST',
    data: { username, password },
    auth: false,
  });
  saveSession(body.token, body.user);
  return body.user;
}

export async function register(username, password, nickname = '') {
  const body = await request('/api/auth/register', {
    method: 'POST',
    data: { username, password, nickname },
    auth: false,
  });
  saveSession(body.token, body.user);
  return body.user;
}

/** 游客一键进入：拿到的是内存态游客会话，可随时退出再注册正式账号。 */
export async function loginGuest() {
  const body = await request('/api/auth/guest', {
    method: 'POST',
    data: {},
    auth: false,
  });
  saveSession(body.token, body.user);
  return body.user;
}

export function isGuest() {
  return Boolean(authState.user && (authState.user.is_guest || authState.user.role === 'guest'));
}

export async function restoreSession() {
  if (!authState.token) {
    authState.ready = true;
    return false;
  }
  try {
    const body = await request('/api/auth/me');
    saveSession(authState.token, body.user);
    return true;
  } catch (error) {
    if (error.statusCode === 401) {
      clearSession();
      return false;
    }
    // Agent 暂时离线时保留本地会话，恢复连接后仍可继续使用。
    authState.ready = true;
    if (authState.user && authState.user.id) setUserId(authState.user.id);
    return Boolean(authState.user);
  }
}

export async function logout() {
  try {
    if (authState.token) await request('/api/auth/logout', { method: 'POST', data: {} });
  } catch (e) { /* local logout must still succeed */ }
  clearSession();
}

export function clearSessionIfUnauthorized() {
  clearSession();
}

export default {
  state: authState,
  hasSession,
  login,
  register,
  loginGuest,
  isGuest,
  restoreSession,
  logout,
};
