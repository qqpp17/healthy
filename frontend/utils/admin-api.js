/**
 * 后台管理接口封装。
 *
 * 只对接 Agent(8001) 的 /api/admin/* 接口；后台令牌存在内存里，
 * 刷新页面即失效（与服务端的内存 token 生命周期一致）。
 */
import config from './config.js';

const AGENT = config.AGENT_BASE_URL;

let token = '';

export function setToken(value) {
	token = value || '';
}

export function getToken() {
	return token;
}

function request(method, path, body) {
	return new Promise((resolve) => {
		uni.request({
			url: AGENT + path,
			method,
			data: body || {},
			header: token ? { Authorization: 'Bearer ' + token } : {},
			timeout: 15000,
			success: (res) => resolve({ status: res.statusCode, data: res.data || {} }),
			fail: () => resolve({ status: 0, data: { detail: '网络错误，请检查服务是否启动' } }),
		});
	});
}

const enc = encodeURIComponent;

export const adminApi = {
	// ---------- 登录 / 账号 ----------
	login: (username, password) => request('POST', '/api/admin/login', { username, password }),
	logout: () => request('POST', '/api/admin/logout', {}),
	me: () => request('GET', '/api/admin/me'),
	roles: () => request('GET', '/api/admin/roles'),
	adminUsers: () => request('GET', '/api/admin/users'),
	createAdminUser: (payload) => request('POST', '/api/admin/users', payload),
	setAdminRole: (username, role) => request('POST', '/api/admin/users/role', { username, role }),
	deleteAdminUser: (username) => request('DELETE', '/api/admin/users/' + enc(username)),
	appUsers: () => request('GET', '/api/admin/app-users'),
	createAppUser: (payload) => request('POST', '/api/admin/app-users', payload),
	deleteAppUser: (id, purge) => request('DELETE', '/api/admin/app-users/' + enc(id) + (purge ? '?purge=1' : '')),

	// ---------- 用户洞察（设备 / 记忆 / 画像） ----------
	overview: () => request('GET', '/api/admin/insight/users'),
	userDetail: (id) => request('GET', '/api/admin/insight/users/' + enc(id)),
	updateProfile: (id, patch) => request('POST', '/api/admin/insight/users/' + enc(id) + '/profile', patch),
	addNote: (id, text) => request('POST', '/api/admin/insight/users/' + enc(id) + '/notes', { text }),
	deleteMemory: (id, memId) =>
		request('DELETE', '/api/admin/insight/users/' + enc(id) + '/memories/' + enc(memId)),
	unbindDevice: (id, deviceId) =>
		request('DELETE', '/api/admin/insight/users/' + enc(id) + '/devices/' + enc(deviceId)),
	memories: (params) => {
		const q = [];
		if (params && params.user_id) q.push('user_id=' + enc(params.user_id));
		if (params && params.model) q.push('model=' + enc(params.model));
		if (params && params.kind) q.push('kind=' + enc(params.kind));
		if (params && params.limit) q.push('limit=' + params.limit);
		if (params && params.offset) q.push('offset=' + params.offset);
		return request('GET', '/api/admin/insight/memories' + (q.length ? '?' + q.join('&') : ''));
	},
	models: () => request('GET', '/api/admin/insight/models'),

	// ---------- 画像 / 分析 ----------
	analytics: () => request('GET', '/api/admin/analytics'),

	// ---------- 违禁词边界 ----------
	moderation: () => request('GET', '/api/admin/moderation'),
	moderationStats: () => request('GET', '/api/admin/moderation/stats'),
	resetModerationStats: () => request('POST', '/api/admin/moderation/stats/reset', {}),
	// 右上角消息气泡：最近命中流水 + 未读数量
	notifications: () => request('GET', '/api/admin/moderation/notifications'),
	readNotifications: () => request('POST', '/api/admin/moderation/notifications/read', {}),
	addWords: (field, words) => request('POST', '/api/admin/moderation/words', { field, words }),
	removeWords: (field, words) => request('POST', '/api/admin/moderation/words/remove', { field, words }),
	setWords: (field, words) => request('POST', '/api/admin/moderation/set', { field, words }),
	setEnabled: (enabled) => request('POST', '/api/admin/moderation/enabled', { enabled }),
	setReply: (reply) => request('POST', '/api/admin/moderation/reply', { reply }),
};

export default adminApi;
