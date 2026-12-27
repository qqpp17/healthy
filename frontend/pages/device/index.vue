<script setup>
import { ref, watch, onMounted } from 'vue';
import { useStore } from '@/utils/store.js';
import { isGuest, logout } from '@/utils/auth.js';
import { unbindDevice } from '@/utils/device-api.js';

const store = useStore();
const current = ref(0);
const guest = ref(isGuest());

function onClickItem(e) {
  current.value = e.currentIndex;
}

// 设备数据（从 store 同步）
const devices = ref(store.state.devices.map(d => ({ ...d, heartRate: 0, bloodOxygen: 0 })));

// 默认设备数据，用于空值保护
const defaultDevice = { name: '未知设备', online: false, heartRate: 0, bloodOxygen: 0, battery: 0 };

// 安全获取设备数据
function getDevice(index) {
  return devices.value[index] || defaultDevice;
}

function syncFromStore() {
  const data = store.state.deviceData;
  const storeDevices = store.state.devices;
  // 同步设备列表
  devices.value = storeDevices.map(sd => {
    const existing = devices.value.find(d => d.id === sd.id) || {};
    return { ...existing, ...sd };
  });
  // 第一个设备同步实时数据
  if (devices.value.length > 0) {
    devices.value[0] = {
      ...devices.value[0],
      battery: data.battery,
      online: data.online,
      heartRate: data.heartRate,
      bloodOxygen: data.bloodOxygen,
      name: data.deviceName,
    };
  }
}

// 响应式监听 store 变化
watch(() => store.state.deviceData, () => {
  syncFromStore();
}, { deep: true });

watch(() => store.state.devices, () => {
  syncFromStore();
}, { deep: true });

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
</script>

<template>
  <view class="device-page">
    <top />

    <!-- 未绑定任何设备（游客/新账号）：不展示其他用户的设备信息 -->
    <view v-if="!devices.length" class="empty-box">
      <text class="empty-title">暂未绑定设备</text>
      <text class="empty-sub">{{ guest ? '游客模式没有设备数据，登录账号并绑定设备后才能查看' : '当前账号下没有设备，绑定设备后即可查看心率和血氧数据' }}</text>
      <button v-if="guest" class="login-btn btn" hover-class="login-btn-active" @click="goLogin">去登录</button>
    </view>

    <template v-else>
    <view class="margin-wrapper">
      <uni-segmented-control
        :current="current"
        :values="['设备一', '设备二', '更多设备']"
        style-type="text"
        active-color="#30BAA1"
        @clickItem="onClickItem"
      />
    </view>

    <!-- 设备一 -->
    <view v-show="current === 0" class="device-detail">
      <view class="device-header">
        <text class="device-name">{{ getDevice(0).name }}</text>
        <view :class="['status-dot', getDevice(0).online ? 'online' : 'offline']"></view>
        <text class="status-text">{{ getDevice(0).online ? '在线' : '离线' }}</text>
      </view>

      <view class="info-grid">
        <view class="info-card">
          <view class="card-icon" style="background: #ffe5dc;">
            <image class="icon" src="@/common/icon/heart.png"></image>
          </view>
          <text class="card-label">心率</text>
          <text class="card-value">{{ getDevice(0).heartRate }}</text>
          <text class="card-unit">BPM</text>
        </view>
        <view class="info-card">
          <view class="card-icon" style="background: #d8f2ed;">
            <image class="icon" src="@/common/icon/temperature.png"></image>
          </view>
          <text class="card-label">血氧</text>
          <text class="card-value">{{ getDevice(0).bloodOxygen }}</text>
          <text class="card-unit">%</text>
        </view>
      </view>

      <view class="battery-section">
        <text class="section-title">电量</text>
        <view class="battery-bar-wrapper">
          <view class="battery-bar">
            <view
              class="battery-fill"
              :style="{ width: getDevice(0).battery + '%' }"
              :class="{ low: getDevice(0).battery < 20 }"
            ></view>
          </view>
          <text class="battery-text">{{ getDevice(0).battery }}%</text>
        </view>
      </view>

      <button class="call-btn btn" hover-class="btn-active" @click="emergencyCall">
        📞 紧急呼叫
      </button>
      <button class="del-btn btn" hover-class="del-btn-active" @click="removeDevice(0)">
        删除设备
      </button>
    </view>

    <!-- 设备二 -->
    <view v-show="current === 1" class="device-detail">
      <view v-if="devices.length < 2" class="empty-box">
        <text class="empty-title">暂无设备二</text>
        <text class="empty-sub">绑定第二台设备后会显示在这里</text>
      </view>
      <template v-else>
      <view class="device-header">
        <text class="device-name">{{ getDevice(1).name }}</text>
        <view :class="['status-dot', getDevice(1).online ? 'online' : 'offline']"></view>
        <text class="status-text">{{ getDevice(1).online ? '在线' : '离线' }}</text>
      </view>

      <view class="info-grid">
        <view class="info-card disabled">
          <view class="card-icon" style="background: #f0f0f0;">
            <image class="icon" src="@/common/icon/heart.png"></image>
          </view>
          <text class="card-label">心率</text>
          <text class="card-value">{{ getDevice(1).heartRate }}</text>
          <text class="card-unit">BPM</text>
        </view>
        <view class="info-card disabled">
          <view class="card-icon" style="background: #f0f0f0;">
            <image class="icon" src="@/common/icon/temperature.png"></image>
          </view>
          <text class="card-label">血氧</text>
          <text class="card-value">{{ getDevice(1).bloodOxygen }}</text>
          <text class="card-unit">%</text>
        </view>
      </view>

      <view class="battery-section">
        <text class="section-title">电量</text>
        <view class="battery-bar-wrapper">
          <view class="battery-bar">
            <view class="battery-fill" :style="{ width: getDevice(1).battery + '%' }"></view>
          </view>
          <text class="battery-text">{{ getDevice(1).battery }}%</text>
        </view>
      </view>

      <view class="offline-tip">
        <text>设备离线，暂无数据</text>
      </view>

      <button class="del-btn btn" hover-class="del-btn-active" @click="removeDevice(1)">
        删除设备
      </button>
      </template>
    </view>

    <!-- 更多设备 -->
    <view v-show="current === 2" class="device-list">
      <view v-if="devices.length <= 2" class="empty-box">
        <text class="empty-title">没有其他设备</text>
        <text class="empty-sub">设备一、设备二之外的设备会显示在这里</text>
      </view>
      <view class="device-list-item" v-for="device in devices.slice(2)" :key="device.id">
        <view class="item-left">
          <view :class="['status-dot', device.online ? 'online' : 'offline']"></view>
          <text class="item-name">{{ device.name }}</text>
        </view>
        <view class="item-right">
          <text class="item-battery">{{ device.battery }}%</text>
        </view>
      </view>
    </view>
    </template>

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

      &.disabled {
        opacity: 0.5;
      }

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

.device-list {
  .device-list-item {
    display: flex;
    justify-content: space-between;
    align-items: center;
    background-color: #fff;
    border-radius: 20rpx;
    padding: 30rpx;
    margin-bottom: 20rpx;

    .item-left {
      display: flex;
      align-items: center;

      .status-dot {
        width: 16rpx;
        height: 16rpx;
        border-radius: 50%;
        margin-right: 16rpx;

        &.online { background-color: #30BAA1; }
        &.offline { background-color: #ccc; }
      }

      .item-name {
        font-size: 32rpx;
      }
    }

    .item-right {
      .item-battery {
        font-size: 28rpx;
        color: #999;
      }
    }
  }
}
</style>
