/**
 * 前端「设备 txt 导入」模块验收测试。
 *
 * 运行：cd frontend && node test_device_import.mjs
 *
 * 用真实的 Agent 服务（本机 8001）跑通 utils/device-api.js 与 utils/txt-file.js：
 * 选文件 → 解析 → 导入绑定 → 后端登记，并覆盖「用户取消选文件」分支。
 * 不依赖任何测试框架，也不需要启动前端。
 */
import http from 'node:http';

const AGENT = 'http://127.0.0.1:8001';

const SAMPLE_TXT = `产品ID：Uv9oz0ubQZ
设备ID:	max30102
设备密钥：EXAMPLE_DEVICE_SECRET=

token生成信息：
res格式：products/Uv9oz0ubQZ/devices/max30102
时间戳:1848906885
个人生成的token：
version=2018-10-31&res=products%2FUv9oz0ubQZ%2Fdevices%2Fmax30102&et=1848906885&method=md5&sign=EXAMPLE_FAKE_SIGN%3D%3D
`;

const passed = [];
const failed = [];

function check(name, condition, detail = '') {
  if (condition) {
    passed.push(name);
    console.log(`  PASS  ${name}`);
  } else {
    failed.push(`${name} ${detail}`);
    console.log(`  FAIL  ${name} ${detail}`);
  }
}

// ---------------------------------------------------------------- uni 桩
const storage = new Map();
const toasts = [];
let chooseFileMode = 'ok';

function httpRequest(url, { method = 'GET', data, headers = {} } = {}) {
  return new Promise((resolve, reject) => {
    const target = new URL(url);
    const body = data === undefined ? null : JSON.stringify(data);
    const req = http.request(
      {
        hostname: target.hostname,
        port: target.port,
        path: `${target.pathname}${target.search}`,
        method,
        headers: {
          ...(body ? { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(body) } : {}),
          ...headers,
        },
      },
      (res) => {
        let raw = '';
        res.on('data', (chunk) => { raw += chunk; });
        res.on('end', () => {
          try {
            resolve({ statusCode: res.statusCode, data: JSON.parse(raw) });
          } catch (e) {
            resolve({ statusCode: res.statusCode, data: { raw } });
          }
        });
      },
    );
    req.on('error', reject);
    if (body) req.write(body);
    req.end();
  });
}

globalThis.uni = {
  getStorageSync: (key) => storage.get(key) || '',
  setStorageSync: (key, value) => storage.set(key, value),
  removeStorageSync: (key) => storage.delete(key),

  request: ({ url, method = 'GET', data, header = {}, success, fail }) => {
    httpRequest(url, { method, data, headers: header })
      .then((res) => success(res))
      .catch((err) => fail({ errMsg: String(err) }));
  },

  showLoading: () => {},
  hideLoading: () => {},
  showToast: (options) => { toasts.push(options); },
  showModal: (options) => { options.success?.({ confirm: true, content: '' }); },

  // H5 兜底路径用的选文件桩
  chooseFile: ({ success, fail }) => {
    if (chooseFileMode === 'cancel') {
      // 浏览器取消时 uni 传的是纯字符串，不是带 errMsg 的对象
      fail('chooseFile:fail cancel');
      return;
    }
    success({
      tempFiles: [{ name: 'onenet.txt', text: async () => SAMPLE_TXT }],
      tempFilePaths: [],
    });
  },
};

// ---------------------------------------------------------------- 测试
async function main() {
  console.log('[1] 准备测试账号');
  const username = `ft_${Date.now() % 1000000}`;
  const registered = await httpRequest(`${AGENT}/api/auth/register`, {
    method: 'POST',
    data: { username, password: 'test123456', nickname: '前端验收' },
  });
  check('注册测试账号', registered.statusCode === 200 && registered.data?.code === 0, JSON.stringify(registered.data).slice(0, 120));
  const token = registered.data?.token || '';
  check('拿到 token', Boolean(token));

  const { authState } = await import('./utils/auth.js');
  authState.token = token;

  const { pickTextFile, isCancelError } = await import('./utils/txt-file.js');
  const { parseDeviceFile, importDeviceFile } = await import('./utils/device-api.js');

  console.log('[2] 选文件');
  const file = await pickTextFile();
  check('读到文件名', file.name === 'onenet.txt', file.name);
  check('读到文件内容', file.content.includes('Uv9oz0ubQZ'), file.content.slice(0, 60));

  console.log('[3] 解析 txt');
  const profile = await parseDeviceFile(file.content, file.name);
  check('产品 ID', profile.product_id === 'Uv9oz0ubQZ', profile.product_id);
  check('设备 ID', profile.device_id === 'max30102', profile.device_id);
  check('识别到 token', profile.has_authorization === true, String(profile.has_authorization));
  check('密钥脱敏', !JSON.stringify(profile).includes('EXAMPLE_DEVICE_SECRET='));

  console.log('[4] 导入并绑定');
  const imported = await importDeviceFile(file.content, file.name);
  check('导入成功', imported.code === 0, JSON.stringify(imported).slice(0, 160));
  check('绑定设备 ID', imported.device?.device_id === 'max30102', imported.device?.device_id);
  check('绑定产品 ID', imported.device?.product_id === 'Uv9oz0ubQZ', imported.device?.product_id);
  check('来源标记 import', imported.device?.source === 'import', imported.device?.source);
  check('保存了凭据', Boolean(imported.device?.credentials?.authorization));
  check('后端已登记设备', imported.registered === true, String(imported.registered));

  console.log('[5] 取消选文件');
  chooseFileMode = 'cancel';
  let cancelError = null;
  try {
    await pickTextFile();
  } catch (err) {
    cancelError = err;
  }
  check('取消会抛错', Boolean(cancelError), String(cancelError));
  check('取消被识别为 cancel', isCancelError(cancelError), cancelError?.message);

  console.log('[6] 解绑清理');
  const { unbindDevice } = await import('./utils/device-api.js');
  const unbound = await unbindDevice('max30102');
  check('解绑成功', unbound.code === 0, JSON.stringify(unbound));

  console.log('-'.repeat(50));
  console.log(`通过 ${passed.length} 项，失败 ${failed.length} 项`);
  failed.forEach((item) => console.log(`  失败：${item}`));
  process.exit(failed.length ? 1 : 0);
}

main().catch((err) => {
  console.error('测试异常终止:', err);
  process.exit(1);
});
