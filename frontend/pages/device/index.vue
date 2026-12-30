<script setup>
import { ref, computed, watch, onMounted } from 'vue';
import { useStore } from '@/utils/store.js';
import config from '@/utils/config.js';
import { isGuest, logout } from '@/utils/auth.js';
import { unbindDevice, parseDeviceFile, importDeviceFile } from '@/utils/device-api.js';
import { pickTextFile, isCancelError } from '@/utils/txt-file.js';

const store = useStore();
const current = ref(0);
const guest = ref(isGuest());

// 导入设备信息面板
const importOpen = ref(false);
const pasteText = ref('');

function onClickItem(e) {
  current.value = e.currentIndex;
}

// 设备数据（从 store 同步）
const devices = ref(store.state.devices.map(d => ({ ...d, heartRate: 0, bloodOxygen: 0 })));

/**
 * 页签按实际绑定设备动态生成：
 * - 只有一台设备时不显示页签，直接展示该设备
 * - 多台设备时按设备展示名逐个生成页签
 */
const showTabs = computed(() => devices.value.length > 1);

/**
 * 设备展示名：优先用绑定记录里的名字；
 * 绑定名就是设备 ID（导入时用设备 ID 兜底）时退回默认设备名「Heart Test」。
 */
function displayName(device, index) {
  const name = (device.name || '').trim();
  if (name && name !== device.deviceId) return name;
  const fallback = config.DEVICE_NAME || '设备';
  return devices.value.length > 1 ? `${fallback} ${index + 1}` : fallback;
}

/** 页签标题（与设备标题一致） */
const tabValues = computed(() => devices.value.map((d, i) => displayName(d, i)));

function syncFromStore() {
  // 每台设备用自己的上报数据（store 里按 deviceId 归属）
  const storeDevices = store.state.devices;
  devices.value = storeDevices.map(sd => ({
    ...sd,
    heartRate: sd.heartRate ?? 0,
    bloodOxygen: sd.bloodOxygen ?? 0,
    battery: sd.battery ?? 0,
  }));
}

// 响应式监听 store 变化
watch(() => store.state.deviceData, () => {
  syncFromStore();
}, { deep: true });

watch(() => store.state.devices, () => {
  syncFromStore();
}, { deep: true });

// 设备被导入/删除后修正页签下标，避免越界
watch(() => devices.value.length, (len) => {
  if (current.value >= len) current.value = Math.max(0, len - 1);
});

onMounted(() => {
  syncFromStore();
});

async function goLogin() {
  // 先退出游客会话，再进入登录页，避免带着游客身份被送回首页
  await logout();
  uni.reLaunch({ url: '/pages/login/index' });
}

function emergencyCall() {
  uni.showModal({
    title: '紧急呼叫',
    content: '将立即通知你的主要守护人，确定发起呼叫吗？',
    confirmText: '呼叫',
    confirmColor: '#DD5959',
    success: (res) => {
      if (res.confirm) uni.showToast({ title: '已通知守护人', icon: 'success' });
    },
  });
}

function removeDevice(index) {
  const device = devices.value[index];
  if (!device || !device.deviceId) return;
  uni.showModal({
    title: '删除设备',
    content: `确定删除「${device.name}」吗？删除后将不再接收它的数据。`,
    confirmText: '删除',
    confirmColor: '#DD5959',
    success: async (res) => {
      if (!res.confirm) return;
      try {
        await unbindDevice(device.deviceId);
        await store.fetchDevices();
        uni.showToast({ title: '已删除', icon: 'success' });
      } catch (e) {
        uni.showToast({ title: e.message || '删除失败', icon: 'none' });
      }
    },
  });
}

/* ------------------------------------------------------------------ 导入设备信息 */
function openImport() {
  if (guest.value) {
    uni.showModal({
      title: '需要登录',
      content: '游客模式不能绑定设备，请先登录或注册正式账号。',
      confirmText: '去登录',
      success: (res) => {
        if (res.confirm) goLogin();
      },
    });
    return;
  }
  importOpen.value = true;
}

/**
 * 选择设备 txt → 识别 → 确认 → 绑定并开始上报。
 * pickTextFile() 必须在点击手势里同步调用（H5 下浏览器要求用户激活才弹文件框），
 * 所以这里不能先 await 其它异步操作，也不再走动作面板转发。
 */
async function importDeviceFromTxt() {
  let file;
  try {
    file = await pickTextFile();
  } catch (e) {
    if (isCancelError(e)) return;
    uni.showToast({ title: e.message || '选择文件失败', icon: 'none' });
    return;
  }

  uni.showLoading({ title: '识别中…', mask: true });
  let profile;
  try {
    profile = await parseDeviceFile(file.content, file.name);
  } catch (e) {
    uni.hideLoading();
    uni.showToast({ title: e.message || '识别失败', icon: 'none' });
    return;
  }
  uni.hideLoading();

  confirmImport(file, profile);
}

function confirmImport(file, profile) {
  const lines = [
    `文件：${file.name}`,
    `产品 ID：${profile.product_id || '未识别'}`,
    `设备 ID：${profile.device_id || '未识别'}`,
    `Token：${profile.has_authorization ? '已识别' : '未识别（无法上报数据）'}`,
  ];
  const warning = (profile.warnings || [])[0];
  if (warning) lines.push(warning);

  uni.showModal({
    title: '识别到设备',
    content: lines.join('\n'),
    confirmText: '确认导入',
    success: async (res) => {
      if (!res.confirm) return;
      uni.showLoading({ title: '导入中…', mask: true });
      try {
        const result = await importDeviceFile(file.content, file.name);
        uni.hideLoading();
        importOpen.value = false;
        await store.fetchDevices();
        uni.showToast({
          title: result.registered ? '导入成功' : '已绑定，等待上报',
          icon: 'none',
        });
      } catch (e) {
        uni.hideLoading();
        uni.showToast({ title: e.message || '导入失败', icon: 'none' });
      }
    },
  });
}

/**
 * 粘贴设备信息文本导入：文件选择框不可用时（内嵌浏览器 / 小程序拿不到文件）
 * 也能完成导入，识别与绑定逻辑与选文件完全一致。
 */
async function importDeviceFromPasted() {
  const content = (pasteText.value || '').trim();
  if (!content) {
    uni.showToast({ title: '请先粘贴设备信息文本', icon: 'none' });
    return;
  }

  uni.showLoading({ title: '识别中…', mask: true });
  let profile;
  try {
    profile = await parseDeviceFile(content, '粘贴的设备信息');
  } catch (e) {
    uni.hideLoading();
    uni.showToast({ title: e.message || '识别失败', icon: 'none' });
    return;
  }
  uni.hideLoading();

  confirmImport({ name: '粘贴的设备信息', content }, profile);
}
</script>

<template>
  <view class="device-page">
    <top>
      <!-- 右上角：导入设备信息入口 -->
      <template #right>
        <view class="top-action" @click="openImport">
          <text class="ta-ic">＋</text>
        </view>
      </template>
    </top>

    <!-- 未绑定任何设备（游客/新账号）：不展示其他用户的设备信息 -->
    <view v-if="!devices.length" class="empty-box">
      <text class="empty-title">暂未绑定设备</text>
      <text class="empty-sub">{{ guest ? '游客模式没有设备数据，登录账号并绑定设备后才能查看' : '当前账号下没有设备，导入设备信息后即可查看心率和血氧数据' }}</text>
      <button v-if="guest" class="login-btn btn" hover-class="login-btn-active" @click="goLogin">去登录</button>
      <button v-else class="import-btn btn" hover-class="import-btn-active" @click="openImport">导入设备信息</button>
    </view>

    <template v-else>
    <!-- 设备页签：按实际绑定数量动态生成，单设备时不显示 -->
    <view v-if="showTabs" class="margin-wrapper">
      <uni-segmented-control
        :current="current"
        :values="tabValues"
        style-type="text"
        active-color="#30BAA1"
        @clickItem="onClickItem"
      />
    </view>

    <!-- 设备详情：每台设备一屏 -->
    <view
      v-for="(device, index) in devices"
      :key="device.deviceId || device.id || index"
      v-show="current === index"
      class="device-detail"
    >
      <view class="device-header">
        <text class="device-name">{{ displayName(device, index) }}</text>
        <view :class="['status-dot', device.online ? 'online' : 'offline']"></view>
        <text class="status-text">{{ device.online ? '在线' : '离线' }}</text>
        <text v-if="device.source === 'import'" class="device-tag">txt 导入</text>
      </view>

      <view class="info-grid">
        <view class="info-card">
          <view class="card-icon" style="background: #ffe5dc;">
            <image class="icon" src="@/common/icon/heart.png"></image>
          </view>
          <text class="card-label">心率</text>
          <text class="card-value">{{ device.heartRate }}</text>
          <text class="card-unit">BPM</text>
        </view>
        <view class="info-card">
          <view class="card-icon" style="background: #d8f2ed;">
            <image class="icon" src="@/common/icon/temperature.png"></image>
          </view>
          <text class="card-label">血氧</text>
          <text class="card-value">{{ device.bloodOxygen }}</text>
          <text class="card-unit">%</text>
        </view>
      </view>

      <view class="battery-section">
        <text class="section-title">电量</text>
        <view class="battery-bar-wrapper">
          <view class="battery-bar">
            <view
              class="battery-fill"
              :style="{ width: (device.battery || 0) + '%' }"
              :class="{ low: (device.battery || 0) < 20 }"
            ></view>
          </view>
          <text class="battery-text">{{ device.battery || 0 }}%</text>
        </view>
      </view>

      <view v-if="!device.online" class="offline-tip">
        <text>设备离线，暂无数据</text>
      </view>

      <button class="call-btn btn" hover-class="btn-active" @click="emergencyCall">
        📞 紧急呼叫
      </button>
      <button class="import-btn btn" hover-class="import-btn-active" @click="openImport">
        导入设备信息
      </button>
      <button class="del-btn btn" hover-class="del-btn-active" @click="removeDevice(index)">
        删除设备
      </button>
    </view>
    </template>

    <!-- ============ 导入设备信息面板 ============ -->
    <view v-if="importOpen" class="sheet-mask" @click="importOpen = false">
      <view class="sheet" @click.stop>
        <view class="sheet-head">
          <text class="sheet-title">导入设备信息</text>
          <text class="sheet-close" @click="importOpen = false">✕</text>
        </view>
        <text class="sheet-tip">导入 OneNET 设备信息 txt 后，后台会用该设备的密钥读取心率与血氧。</text>
        <button class="sheet-btn file" hover-class="sheet-btn-active" @click="importDeviceFromTxt">
          📄 选择 txt 文件导入
        </button>
        <textarea
          class="sheet-text"
          v-model="pasteText"
          placeholder="也可以直接粘贴设备信息文本（产品ID / 设备ID / 设备密钥 / token）"
          :maxlength="-1"
        />
        <button class="sheet-btn paste" hover-class="sheet-btn-active" @click="importDeviceFromPasted">
          识别并导入（粘贴内容）
        </button>
      </view>
    </view>

    <xiaohua-agent />
  </view>
</template>

<style lang="scss" scoped>
@import "../../common/style/base-variable.scss";

.device-page {
  margin: 0 30rpx;
  &::before {
    content: '';
    display: table;
  }
}

// 右上角「导入设备」按钮
.top-action {
  width: 100rpx;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;

  .ta-ic {
    width: 60rpx;
    height: 60rpx;
    line-height: 60rpx;
    text-align: center;
    border-radius: 50%;
    background-color: #30BAA1;
    color: #fff;
    font-size: 40rpx;
    font-weight: bold;
  }
}

.margin-wrapper {
  margin: 32rpx 0 20rpx 0;
}

.empty-box {
  margin-top: 120rpx;
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 0 40rpx;

  .empty-title {
    font-size: 34rpx;
    font-weight: 700;
    color: #333;
  }

  .empty-sub {
    margin-top: 16rpx;
    font-size: 26rpx;
    line-height: 1.6;
    color: #999;
    text-align: center;
  }

  .login-btn {
    margin-top: 36rpx;
    width: 320rpx;
    height: 84rpx;
    line-height: 84rpx;
    border-radius: 20rpx;
    background-color: #30BAA1;
    color: #fff;
    font-size: 30rpx;
  }

  .login-btn-active {
    background-color: darken(#30BAA1, 10%);
  }

  .import-btn {
    margin-top: 36rpx;
    width: 320rpx;
    height: 84rpx;
    line-height: 84rpx;
    border-radius: 20rpx;
    background-color: #2A82E4;
    color: #fff;
    font-size: 30rpx;
  }

  .import-btn-active {
    background-color: darken(#2A82E4, 10%);
  }
}

.device-detail {
  .device-header {
    display: flex;
    align-items: center;
    padding: 30rpx 0;

    .device-name {
      font-size: 40rpx;
      font-weight: bold;
      margin-right: 20rpx;
    }

    .status-dot {
      width: 16rpx;
      height: 16rpx;
      border-radius: 50%;
      margin-right: 10rpx;

      &.online { background-color: #30BAA1; }
      &.offline { background-color: #ccc; }
    }

    .status-text {
      font-size: 26rpx;
      color: #999;
    }

    .device-tag {
      margin-left: 16rpx;
      padding: 2rpx 12rpx;
      border-radius: 8rpx;
      background: #eaf4ff;
      color: #2A82E4;
      font-size: 20rpx;
    }
  }

  .info-grid {
    display: flex;
    gap: 20rpx;
    margin-bottom: 30rpx;

    .info-card {
      flex: 1;
      background-color: #fff;
      border-radius: 20rpx;
      padding: 30rpx;
      display: flex;
      flex-direction: column;
      align-items: center;
      box-shadow: 0 4rpx 16rpx rgba(0, 0, 0, 0.05);

      .card-icon {
        width: 100rpx;
        height: 100rpx;
        border-radius: 50%;
        display: flex;
        align-items: center;
        justify-content: center;
        margin-bottom: 16rpx;

        .icon {
          width: 60rpx;
          height: 60rpx;
        }
      }

      .card-label {
        font-size: 24rpx;
        color: #999;
      }

      .card-value {
        font-size: 56rpx;
        font-weight: bold;
        color: #333;
      }

      .card-unit {
        font-size: 24rpx;
        color: #bbb;
      }
    }
  }

  .battery-section {
    background-color: #fff;
    border-radius: 20rpx;
    padding: 30rpx;
    margin-bottom: 30rpx;

    .section-title {
      font-size: 28rpx;
      color: #999;
      margin-bottom: 20rpx;
      display: block;
    }

    .battery-bar-wrapper {
      display: flex;
      align-items: center;
      gap: 20rpx;

      .battery-bar {
        flex: 1;
        height: 24rpx;
        background-color: #f0f0f0;
        border-radius: 12rpx;
        overflow: hidden;

        .battery-fill {
          height: 100%;
          background-color: #30BAA1;
          border-radius: 12rpx;
          transition: width 0.5s;

          &.low {
            background-color: #ff4444;
          }
        }
      }

      .battery-text {
        font-size: 28rpx;
        font-weight: bold;
        color: #333;
        min-width: 80rpx;
      }
    }
  }

  .offline-tip {
    text-align: center;
    padding: 40rpx;
    color: #ccc;
    font-size: 28rpx;
  }

  .btn {
    border-radius: 20rpx;
    padding: 10rpx;
    margin-bottom: 20rpx;
  }

  .call-btn {
    background-color: $theme-color-light;
    color: $theme-color;
  }

  .import-btn {
    background-color: #2A82E4;
    color: #fff;
  }

  .import-btn-active {
    background-color: darken(#2A82E4, 10%);
  }

  .del-btn {
    background-color: #F6D6D6;
    color: #DD5959;
  }

  .btn-active {
    background-color: darken($theme-color-light, 10%);
  }

  .del-btn-active {
    background-color: darken(#F6D6D6, 10%);
  }
}

/* ============ 导入设备信息底部面板 ============ */
.sheet-mask {
  position: fixed;
  left: 0;
  top: 0;
  right: 0;
  bottom: 0;
  background: rgba(28, 43, 54, 0.45);
  z-index: 60;
  display: flex;
  align-items: flex-end;
}

.sheet {
  width: 100%;
  box-sizing: border-box;
  background: #fff;
  border-radius: 28rpx 28rpx 0 0;
  padding: 36rpx 36rpx 60rpx;

  .sheet-head {
    display: flex;
    align-items: center;
    margin-bottom: 16rpx;

    .sheet-title {
      font-size: 34rpx;
      font-weight: bold;
      color: #333;
    }

    .sheet-close {
      margin-left: auto;
      font-size: 32rpx;
      color: #999;
      padding: 0 10rpx;
    }
  }

  .sheet-tip {
    display: block;
    font-size: 24rpx;
    color: #999;
    line-height: 1.6;
    margin-bottom: 24rpx;
  }

  .sheet-btn {
    width: 100%;
    box-sizing: border-box;
    padding: 20rpx 0;
    border-radius: 16rpx;
    color: #fff;
    font-size: 30rpx;
    margin-bottom: 20rpx;

    &.file { background-color: #30BAA1; }
    &.paste { background-color: #2A82E4; }
  }

  .sheet-btn-active {
    opacity: 0.85;
    color: #eee;
  }

  .sheet-text {
    width: 100%;
    box-sizing: border-box;
    min-height: 160rpx;
    background-color: #f7f9fa;
    border-radius: 12rpx;
    padding: 20rpx;
    font-size: 26rpx;
    color: #333;
    margin-bottom: 20rpx;
  }
}
</style>
