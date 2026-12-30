/**
 * 选择本地图片（头像上传用）。
 *
 * H5：自建 <input type="file" accept="image/*">，在用户点击手势里同步弹出系统文件框，
 *     再用 FileReader 读成 data URL（与 txt-file.js 同一套思路，避开「用户激活」丢失的问题）。
 * 微信小程序：uni.chooseImage + FileSystemManager.readFile（base64）。
 *
 * 统一返回 { name, dataUrl, mime }，dataUrl 可直接交给后端保存。
 */

const PLATFORM = typeof process !== 'undefined' && process.env ? process.env.UNI_PLATFORM || '' : '';

function isMiniProgram() {
	if (PLATFORM === 'mp-weixin') return true;
	return typeof uni !== 'undefined'
		&& typeof uni.chooseImage === 'function'
		&& typeof document === 'undefined';
}

function toError(err, fallback) {
	if (err instanceof Error) return err;
	const message = typeof err === 'string' ? err : (err?.errMsg || err?.message || fallback);
	return new Error(message);
}

function readAsDataUrl(file) {
	return new Promise((resolve, reject) => {
		const reader = new FileReader();
		reader.onload = () => resolve(String(reader.result || ''));
		reader.onerror = () => reject(new Error('读取图片失败'));
		reader.readAsDataURL(file);
	});
}

function pickViaDomInput() {
	return new Promise((resolve, reject) => {
		if (typeof document === 'undefined') {
			reject(new Error('当前平台不支持选择图片'));
			return;
		}
		const input = document.createElement('input');
		input.type = 'file';
		input.accept = 'image/*';
		input.style.cssText = 'position:fixed;left:0;top:0;width:1px;height:1px;opacity:0;';
		document.body.appendChild(input);

		const cleanup = () => {
			try {
				input.remove();
			} catch (err) {
				/* 忽略移除异常 */
			}
		};

		input.addEventListener('cancel', () => {
			cleanup();
			reject(new Error('chooseImage:fail cancel'));
		});

		input.addEventListener('change', async () => {
			const file = input.files && input.files[0];
			cleanup();
			if (!file) {
				reject(new Error('chooseImage:fail cancel'));
				return;
			}
			try {
				const dataUrl = await readAsDataUrl(file);
				resolve({ name: file.name || 'avatar', dataUrl, mime: file.type || 'image/jpeg' });
			} catch (err) {
				reject(new Error(err?.message || '读取图片失败'));
			}
		});

		// 必须与用户点击手势同步，浏览器才允许弹出选择框
		input.click();
	});
}

function pickViaUniChooseImage() {
	return new Promise((resolve, reject) => {
		if (typeof uni === 'undefined' || typeof uni.chooseImage !== 'function') {
			reject(new Error('当前平台不支持选择图片'));
			return;
		}
		uni.chooseImage({
			count: 1,
			sizeType: ['compressed'],
			sourceType: ['album', 'camera'],
			success: (res) => {
				const path = (res.tempFilePaths || [])[0];
				if (!path) {
					reject(new Error('未选择图片'));
					return;
				}
				uni.getFileSystemManager().readFile({
					filePath: path,
					encoding: 'base64',
					success: (data) => {
						const ext = (path.split('.').pop() || 'jpg').toLowerCase();
						const mime = ext === 'png' ? 'image/png' : ext === 'webp' ? 'image/webp' : 'image/jpeg';
						resolve({
							name: `avatar.${ext}`,
							dataUrl: `data:${mime};base64,${data.data}`,
							mime,
						});
					},
					fail: (err) => reject(toError(err, '读取图片失败')),
				});
			},
			fail: (err) => reject(toError(err, '选择图片失败')),
		});
	});
}

/**
 * 选择本地图片，返回 { name, dataUrl, mime }。
 * 必须在用户点击手势里直接调用。
 */
export function pickImageFile() {
	if (isMiniProgram()) return pickViaUniChooseImage();
	return pickViaDomInput();
}

/** 用户主动取消时 errMsg 里带 cancel */
export function isCancelError(err) {
	return /cancel/i.test(err?.message || err?.errMsg || '');
}

export default { pickImageFile, isCancelError };
