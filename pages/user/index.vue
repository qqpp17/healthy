<script setup>
import { ref, watch, onMounted } from 'vue';
import { useStore } from '@/utils/store.js';
import gender from "/common/icon/gender.png";
import shield from "/common/icon/shield.png";
import users from "/common/icon/users.png";
import { authState, isGuest, logout } from '@/utils/auth.js';
import { bindDevice, unbindDevice } from '@/utils/device-api.js';

const store = useStore();

const guest = ref(false);
const nickname = ref('用户');
const username = ref('');
const userGender = ref('未设置');
const guardians = ref(1);
const deviceCount = ref(1);
const deviceList = ref([]);

function syncFromStore() {
  const user = store.state.user;
  guest.value = isGuest();
  nickname.value = user.nickname;
  username.value = user.username || '';
  userGender.value = user.gender;
  guardians.value = user.guardians;
  deviceCount.value = store.state.devices.length;
  deviceList.value = store.state.devices.map(d => ({ id: d.id, name: d.name, online: d.online }));
}

watch(() => store.state.user, () => {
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

function addDevice() {
  uni.showModal({
    title: '添加设备',
    editable: true,
    placeholderText: '请输入设备 ID，如 hearttest',
    confirmText: '绑定',
    success: async (res) => {
      if (!res.confirm) return;
      const deviceId = (res.content || '').trim() || 'hearttest';
      try {
        await bindDevice(deviceId, deviceId === 'hearttest' ? 'Heart Test' : deviceId);
        await store.fetchDevices();
        uni.showToast({ title: '绑定成功', icon: 'success' });
      } catch (e) {
        uni.showToast({ title: e.message || '绑定失败', icon: 'none' });
      }
    },
  });
}

function removeDevice() {
  if (!deviceList.value.length) {
    uni.showToast({ title: '当前没有已绑定的设备', icon: 'none' });
    return;
  }
  uni.showActionSheet({
    itemList: deviceList.value.map(d => d.name),
    success: async (res) => {
      const device = deviceList.value[res.tapIndex];
      if (!device) return;
      try {
        await unbindDevice(device.deviceId || device.id);
        await store.fetchDevices();
        uni.showToast({ title: '已删除', icon: 'success' });
      } catch (e) {
        uni.showToast({ title: e.message || '删除失败', icon: 'none' });
      }
    },
  });
}

function confirmLogout() {
  uni.showModal({
    title: guest.value ? '退出游客模式' : '退出登录',
    content: guest.value ? '退出后可以注册正式账号，保存你的健康数据。' : '退出后需要重新登录才能查看健康数据。',
    confirmText: '退出',
    confirmColor: '#c63f38',
    success: async (res) => {
      if (!res.confirm) return;
      await logout();
      uni.reLaunch({ url: '/pages/login/index' });
    },
  });
}
</script>

<template>
  <view class="user-page">
    <!-- 用户信息 -->
    <view class="user-info">
      <view class="user-image">
        <view class="image">
          <image class="image" src="/common/icon/user.png"></image>
        </view>
        <view class="edit-wrapper">
          <image class="edit" src="/common/icon/camera.png"></image>
        </view>
      </view>
      <text class="user-name">{{ nickname }}</text>
      <view class="user-identity">
        <text class="identity-badge" :class="{ guest: guest }">{{ guest ? '游客' : '注册用户' }}</text>
        <text v-if="!guest && username" class="user-account">账号：{{ username }}</text>
      </view>
    </view>

    <!-- 用户属性列表 -->
    <view class="info-list">
      <view class="info-item">
        <view class="icon-wrapper">
          <image class="icon" :src="gender"></image>
        </view>
        <view class="content">
          <text class="label">性别</text>
          <text class="value">{{ userGender }}</text>
        </view>
      </view>

      <view class="info-item">
        <view class="icon-wrapper">
          <image class="icon" :src="shield"></image>
        </view>
        <view class="content">
          <text class="label">主要守护人</text>
          <text class="value">{{ guardians }} 人</text>
        </view>
      </view>

      <view class="info-item">
        <view class="icon-wrapper">
          <image class="icon" :src="users"></image>
        </view>
        <view class="content">
          <text class="label">设备数</text>
          <text class="value">{{ deviceCount }} 台设备</text>
        </view>
      </view>
    </view>

    <!-- 绑定设备 -->
    <view class="device-section">
      <main-title title="绑定的设备" subTitle="全部" />
      <view class="device-list">
        <view class="device-item" v-for="device in deviceList" :key="device.id">
          <view class="device-left">
            <view :class="['dot', device.online ? 'online' : 'offline']"></view>
            <text class="device-name">{{ device.name }}</text>
          </view>
          <text class="device-status">{{ device.online ? '在线' : '离线' }}</text>
        </view>
      </view>
    </view>

    <!-- 底部按钮 -->
    <view class="btn-group">
      <template v-if="guest">
        <button class="register-btn btn" hover-class="register-btn-active" @click="goLogin">
          登录 / 注册正式账号
        </button>
        <button class="logout-btn btn" hover-class="logout-btn-active" @click="confirmLogout">
          退出游客模式
        </button>
      </template>
      <template v-else>
        <button class="add-device btn" hover-class="add-device-active" @click="addDevice">
          添加设备
        </button>
        <button class="del-device btn" hover-class="del-device-active" @click="removeDevice">
          删除设备
        </button>
        <button class="logout-btn btn" hover-class="logout-btn-active" @click="confirmLogout">
          退出登录
        </button>
      </template>
    </view>

    <xiaohua-agent />
  </view>
</template>

<style lang="scss" scoped>
@import "../../common/style/base-mixin.scss";

.user-page {
  margin: 0 30rpx;
}

.user-info {
  padding: 60rpx 0;
  @include center;
  flex-direction: column;

  .user-image {
    width: 200rpx;
    height: 200rpx;
    position: relative;

    .image {
      width: 100%;
      height: 100%;
      border-radius: 50%;
      overflow: hidden;
      background-color: #2A82E4;
    }

    .edit-wrapper {
      width: 80rpx;
      height: 80rpx;
      border-radius: 50%;
      background-color: #30BAA1;
      position: absolute;
      right: 0;
      bottom: 0;
      @include center;

      .edit {
        width: 46rpx;
        height: 46rpx;
      }
    }
  }

  .user-name {
    margin-top: 40rpx;
    font-size: 48rpx;
    font-weight: bold;
  }

  .user-identity {
    margin-top: 16rpx;
    display: flex;
    align-items: center;

    .identity-badge {
      padding: 6rpx 22rpx;
      border-radius: 999rpx;
      background: #d8f2ed;
      color: #30baa1;
      font-size: 22rpx;
      font-weight: 600;

      &.guest {
        background: #fff3e2;
        color: #ff8a3d;
      }
    }
  }

  .user-account {
    margin-left: 16rpx;
    font-size: 26rpx;
    color: #7b8f8f;
  }
}

.info-list {
  margin-bottom: 40rpx;

  .info-item {
    height: 120rpx;
    display: flex;
    align-items: center;
    background-color: #fff;
    border-radius: 20rpx;
    margin-bottom: 16rpx;
    padding: 0 30rpx;

    .icon-wrapper {
      width: 80rpx;
      height: 80rpx;
      display: flex;
      align-items: center;
      justify-content: center;
      margin-right: 30rpx;

      .icon {
        width: 60rpx;
        height: 60rpx;
      }
    }

    .content {
      flex: 1;
      display: flex;
      justify-content: space-between;
      align-items: center;

      .label {
        font-size: 32rpx;
        color: #333;
      }

      .value {
        font-size: 28rpx;
        color: #999;
      }
    }
  }
}

.device-section {
  margin-bottom: 40rpx;

  .device-list {
    margin-top: 20rpx;

    .device-item {
      display: flex;
      justify-content: space-between;
      align-items: center;
      background-color: #fff;
      border-radius: 16rpx;
      padding: 30rpx;
      margin-bottom: 16rpx;

      .device-left {
        display: flex;
        align-items: center;

        .dot {
          width: 16rpx;
          height: 16rpx;
          border-radius: 50%;
          margin-right: 16rpx;

          &.online { background-color: #30BAA1; }
          &.offline { background-color: #ccc; }
        }

        .device-name {
          font-size: 30rpx;
        }
      }

      .device-status {
        font-size: 26rpx;
        color: #999;
      }
    }
  }
}

.btn-group {
  width: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  box-sizing: border-box;
  padding: 10rpx 0 40rpx;

  .btn {
    width: 100%;
    box-sizing: border-box;
    padding: 20rpx 0;
    border-radius: 20rpx;
    color: #fff;
    font-size: 32rpx;
    margin-bottom: 16rpx;
  }

  .add-device {
    background-color: #FF7443;
  }

  .add-device-active {
    background-color: darken(#FF7443, 10%);
    color: #eee;
  }

  .register-btn {
    background-color: #30BAA1;
  }

  .register-btn-active {
    background-color: darken(#30BAA1, 10%);
    color: #eee;
  }

  .del-device {
    background-color: #DD5959;
  }

  .del-device-active {
    background-color: darken(#DD5959, 10%);
    color: #eee;
  }

  .logout-btn {
    background-color: #586d73;
  }

  .logout-btn-active {
    background-color: darken(#586d73, 8%);
    color: #eee;
  }
}
</style>
