/**
 * 选择并读取本地 txt 文件（OneNET 设备信息 txt）。
 *
 * H5：自建 <input type="file">，在用户点击手势里同步弹出系统文件框。
 *     不用 uni.chooseFile：它在 H5 下走异步 API 封装，点击手势会丢失「用户激活」，
 *     浏览器直接拒绝弹出文件框（控制台报 "文件选择器对话框只能在由用户激活时显示"），
 *     表现为选了「从 txt 文件导入」却没有任何反应。
 * 微信小程序：uni.chooseMessageFile + FileSystemManager.readFile。
 *
 * 统一返回 { name, content }，content 为 utf-8 文本。
 */

const PLATFORM = typeof process !== 'undefined' && process.env ? process.env.UNI_PLATFORM || '' : '';

function isMiniProgram() {
  if (PLATFORM === 'mp-weixin') return true;
  return typeof uni !== 'undefined'
    && typeof uni.chooseMessageFile === 'function'
    && typeof uni.chooseFile !== 'function';
}

/**
 * 统一把各端回调值转成 Error。
 * H5 的 uni.chooseFile 取消时直接 reject 一个字符串 "chooseFile:fail cancel"，
 * 小程序则是 { errMsg: "chooseMessageFile:fail cancel" }，两种都要认得出取消。
 */
function toError(err, fallback) {
  if (err instanceof Error) return err;
  const message = typeof err === 'string'
    ? err
    : (err?.errMsg || err?.message || fallback);
  return new Error(message);
}

/**
 * H5：自建 input 选文件。
 * input 保持在 DOM 里（只用 opacity 隐藏，不设 display:none / visibility:hidden），
 * 这样自动化测试可以直接给该 input 赋文件，走完整的 change 事件链路。
 */
function pickViaDomInput() {
  return new Promise((resolve, reject) => {
    if (typeof document === 'undefined') {
      reject(new Error('当前平台不支持选择文件'));
      return;
    }

    const input = document.createElement('input');
    input.type = 'file';
    input.accept = '.txt,text/plain';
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
      reject(new Error('chooseFile:fail cancel'));
    });

    input.addEventListener('change', async () => {
      const file = input.files && input.files[0];
      cleanup();
      if (!file) {
        reject(new Error('chooseFile:fail cancel'));
        return;
      }
      try {
        resolve({ name: file.name || 'device.txt', content: await file.text() });
      } catch (err) {
        reject(new Error(err?.message || '读取文件失败'));
      }
    });

    // 必须在用户点击手势里同步调用，浏览器才允许弹出文件框
    input.click();
  });
}

function readMiniProgramFile(res) {
  return new Promise((resolve, reject) => {
    const file = (res.tempFiles || [])[0];
    if (!file || !file.path) {
      reject(new Error('未选择文件'));
      return;
    }
    uni.getFileSystemManager().readFile({
      filePath: file.path,
      encoding: 'utf-8',
      success: (data) => resolve({ name: file.name || 'device.txt', content: data.data }),
      fail: (err) => reject(toError(err, '读取文件失败')),
    });
  });
}

/** H5 兜底：DOM 不可用时再退回 uni.chooseFile */
function pickViaUniChooseFile() {
  return new Promise((resolve, reject) => {
    if (typeof uni === 'undefined' || typeof uni.chooseFile !== 'function') {
      reject(new Error('当前平台不支持选择文件'));
      return;
    }
    uni.chooseFile({
      count: 1,
      // type 只支持 all / image / video，用 all 时 accept 会是 ".txt"
      type: 'all',
      extension: ['.txt'],
      success: (res) => {
        const tempFile = (res.tempFiles || [])[0];
        const filePath = res.tempFilePaths && res.tempFilePaths[0];
        if (tempFile && typeof tempFile.text === 'function') {
          tempFile.text()
            .then((content) => resolve({ name: tempFile.name || 'device.txt', content }))
            .catch((err) => reject(new Error(err?.message || '读取文件失败')));
          return;
        }
        if (filePath) {
          fetch(filePath)
            .then((response) => response.text())
            .then((content) => resolve({ name: 'device.txt', content }))
            .catch((err) => reject(new Error(err?.message || '读取文件失败')));
          return;
        }
        reject(new Error('未读取到文件内容'));
      },
      fail: (err) => reject(toError(err, '选择文件失败')),
    });
  });
}

/**
 * 选择本地 txt 文件，返回 { name, content }。
 * 必须在用户点击手势里直接调用（不要先 await 别的异步操作），否则浏览器不弹文件框。
 */
export function pickTextFile() {
  if (isMiniProgram()) {
    return new Promise((resolve, reject) => {
      uni.chooseMessageFile({
        count: 1,
        type: 'file',
        // 微信要求扩展名不带点号
        extension: ['txt'],
        success: (res) => {
          readMiniProgramFile(res).then(resolve).catch(reject);
        },
        fail: (err) => reject(toError(err, '选择文件失败')),
      });
    });
  }

  return pickViaDomInput().catch((err) => {
    if (isCancelError(err)) throw err;
    return pickViaUniChooseFile();
  });
}

/** 用户主动取消选择文件时，errMsg 里带 cancel */
export function isCancelError(err) {
  return /cancel/i.test(err?.message || err?.errMsg || '');
}

export default { pickTextFile, isCancelError };
