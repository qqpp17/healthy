/**
 * 用户个人资料接口（昵称 / 性别 / 年龄 / 头像）。
 *
 * 复用 auth.js 的登录态；改完资料后把最新 user 回写到本地会话，
 * 这样各页面的 store 与 <image> 都能立即反映出来。
 */
import config from './config.js';
import { authState, saveUser } from './auth.js';

function request(path, method = 'GET', data = undefined) {
	const header = {};
	if (method !== 'GET') header['Content-Type'] = 'application/json';
	if (authState.token) header.Authorization = 'Bearer ' + authState.token;

	return new Promise((resolve, reject) => {
		uni.request({
			url: config.AGENT_BASE_URL + path,
			method,
			data,
			header,
			timeout: 20000,
			success: (res) => {
				if (res.statusCode >= 200 && res.statusCode < 300 && res.data && res.data.code === 0) {
					resolve(res.data);
					return;
				}
				const detail = res.data && (res.data.detail || res.data.message);
				reject(new Error(detail || '操作失败'));
			},
			fail: () => reject(new Error('无法连接账号服务，请检查网络和服务地址')),
		});
	});
}

/** 保存昵称 / 性别 / 年龄；空值表示不修改该字段。 */
export async function updateProfile(patch) {
	const body = await request('/api/user/profile', 'POST', {
		nickname: patch.nickname || '',
		gender: patch.gender || '',
		age: patch.age === '' || patch.age === null || patch.age === undefined ? null : Number(patch.age),
	});
	saveUser(body.user);
	return body.user;
}

/** 上传头像（data URL），返回头像地址。 */
export async function uploadAvatar(dataUrl) {
	const body = await request('/api/user/avatar', 'POST', { data_url: dataUrl });
	const user = { ...(authState.user || {}), avatar: body.avatar || '' };
	saveUser(user);
	return body;
}

/** 删除头像，恢复默认。 */
export async function removeAvatar() {
	await request('/api/user/avatar', 'DELETE');
	const user = { ...(authState.user || {}), avatar: '' };
	saveUser(user);
	return true;
}

/** 头像图片地址（<image> 可直接用）；ts 用于绕过浏览器缓存。 */
export function avatarUrl(userId, ts = 0) {
	if (!userId) return '';
	const base = `${config.AGENT_BASE_URL}/api/user/avatar/${encodeURIComponent(userId)}`;
	return ts ? `${base}?t=${ts}` : base;
}

export default { updateProfile, uploadAvatar, removeAvatar, avatarUrl };
