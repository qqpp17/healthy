<script setup>
import { ref, computed, watch, onMounted } from 'vue';
import { useStore } from '@/utils/store.js';
import genderIcon from '/common/icon/gender.png';
import shield from '/common/icon/shield.png';
import users from '/common/icon/users.png';
import { authState, isGuest, logout, saveUser } from '@/utils/auth.js';
import { updateProfile, uploadAvatar, removeAvatar, avatarUrl } from '@/utils/user-api.js';
import { pickImageFile, isCancelError } from '@/utils/image-file.js';

const store = useStore();

const guest = ref(false);
const nickname = ref('用户');
const username = ref('');
const userGender = ref('未设置');
const userAge = ref('');
const guardians = ref(1);
const deviceCount = ref(0);
const userId = ref('');

// 资料编辑面板
const editOpen = ref(false);
const form = ref({ nickname: '', gender: '未设置', age: '' });
const saving = ref(false);
const GENDERS = ['男', '女', '未设置'];

function syncFromStore() {
  const user = store.state.user || authState.user || {};
  guest.value = isGuest();
  nickname.value = user.nickname || '用户';
  username.value = user.username || '';
  userGender.value = user.gender || '未设置';
  userAge.value = user.age === null || user.age === undefined ? '' : user.age;
  guardians.value = user.guardians || 1;
  deviceCount.value = store.state.devices.length;
  userId.value = user.id || '';
}

watch(() => store.state.user, () => {
  syncFromStore();
}, { deep: true });

watch(() => authState.user, () => {
  syncFromStore();
}, { deep: true });

watch(() => store.state.devices, () => {
  syncFromStore();
}, { deep: true });

onMounted(() => {
  syncFromStore();
});

/** 头像地址：有自定义头像就用后端的，否则用默认图 */
const avatarSrc = computed(() => {
  const user = store.state.user || authState.user || {};
  if (user.avatar && userId.value) return avatarUrl(userId.value, user.avatar_ts || 0);
  return '/common/icon/user.png';
});

const hasCustomAvatar = computed(() => {
  const user = store.state.user || authState.user || {};
  return Boolean(user.avatar);
});

/* ------------------------------------------------------------------ 头像 */
async function changeAvatar() {
  if (guest.value) {
    uni.showToast({ title: '游客模式不支持上传头像', icon: 'none' });
    return;
  }
  let picked;
  try {
    picked = await pickImageFile();
  } catch (e) {
    if (isCancelError(e)) return;
    uni.showToast({ title: e.message || '选择图片失败', icon: 'none' });
    return;
  }
  uni.showLoading({ title: '上传中…', mask: true });
  try {
    const body = await uploadAvatar(picked.dataUrl);
    uni.hideLoading();
    // 头像地址带时间戳，避免浏览器缓存旧图
    saveUser({ avatar: body.avatar, avatar_ts: Date.now() });
    uni.showToast({ title: '头像已更新', icon: 'success' });
  } catch (e) {
    uni.hideLoading();
    uni.showToast({ title: e.message || '上传失败', icon: 'none' });
  }
}

async function resetAvatar() {
  uni.showModal({
    title: '恢复默认头像',
    content: '确定删除自定义头像吗？',
    confirmText: '恢复',
    success: async (res) => {
      if (!res.confirm) return;
      try {
        await removeAvatar();
        saveUser({ avatar: '', avatar_ts: Date.now() });
        uni.showToast({ title: '已恢复默认', icon: 'success' });
      } catch (e) {
        uni.showToast({ title: e.message || '操作失败', icon: 'none' });
      }
    },
  });
}

/* ------------------------------------------------------------------ 资料编辑 */
function openEdit() {
  if (guest.value) {
    uni.showToast({ title: '游客模式不支持修改资料', icon: 'none' });
    return;
  }
  form.value = {
    nickname: nickname.value,
    gender: userGender.value || '未设置',
    age: userAge.value === '' ? '' : String(userAge.value),
  };
  editOpen.value = true;
}

function pickGender(value) {
  form.value.gender = value;
}

async function saveProfile() {
  const name = (form.value.nickname || '').trim();
  if (!name) {
    uni.showToast({ title: '昵称不能为空', icon: 'none' });
    return;
  }
  saving.value = true;
  try {
    const updated = await updateProfile({
      nickname: name,
      gender: form.value.gender,
      age: form.value.age === '' ? null : form.value.age,
    });
    saveUser(updated);
    editOpen.value = false;
    uni.showToast({ title: '资料已保存', icon: 'success' });
  } catch (e) {
    uni.showToast({ title: e.message || '保存失败', icon: 'none' });
  } finally {
    saving.value = false;
  }
}

/* ------------------------------------------------------------------ 其它 */
function goDevice() {
  uni.switchTab({ url: '/pages/device/index' });
}

async function goLogin() {
  // 先退出游客会话，再进入登录页，避免带着游客身份被送回首页
  await logout();
  uni.reLaunch({ url: '/pages/login/index' });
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
          <image class="image" :src="avatarSrc" mode="aspectFill"></image>
        </view>
        <view class="edit-wrapper" @click="changeAvatar">
          <image class="edit" src="/common/icon/camera.png"></image>
        </view>
      </view>
      <text class="user-name">{{ nickname }}</text>
      <view class="user-identity">
        <text class="identity-badge" :class="{ guest: guest }">{{ guest ? '游客' : '注册用户' }}</text>
        <text v-if="!guest && username" class="user-account">账号：{{ username }}</text>
      </view>
      <view v-if="!guest" class="profile-actions">
        <button class="edit-profile btn" hover-class="edit-profile-active" @click="openEdit">编辑资料</button>
        <button v-if="hasCustomAvatar" class="reset-avatar btn" hover-class="reset-avatar-active" @click="resetAvatar">
          恢复默认头像
        </button>
      </view>
    </view>

    <!-- 用户属性列表 -->
    <view class="info-list">
      <view class="info-item" @click="openEdit">
        <view class="icon-wrapper">
          <image class="icon" :src="genderIcon"></image>
        </view>
        <view class="content">
          <text class="label">性别</text>
          <text class="value">{{ userGender }}</text>
        </view>
        <text class="arrow">›</text>
      </view>

      <view class="info-item" @click="openEdit">
        <view class="icon-wrapper">
          <image class="icon" :src="users"></image>
        </view>
        <view class="content">
          <text class="label">年龄</text>
          <text class="value">{{ userAge === '' ? '未设置' : userAge + ' 岁' }}</text>
        </view>
        <text class="arrow">›</text>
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

      <view class="info-item" @click="goDevice">
        <view class="icon-wrapper">
          <image class="icon" :src="users"></image>
        </view>
        <view class="content">
          <text class="label">设备数</text>
          <text class="value">{{ deviceCount }} 台设备</text>
        </view>
        <text class="arrow">›</text>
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
        <button class="logout-btn btn" hover-class="logout-btn-active" @click="confirmLogout">
          退出登录
        </button>
      </template>
    </view>

    <!-- ============ 资料编辑面板 ============ -->
    <view v-if="editOpen" class="sheet-mask" @click="editOpen = false">
      <view class="sheet" @click.stop>
        <view class="sheet-head">
          <text class="sheet-title">编辑个人资料</text>
          <text class="sheet-close" @click="editOpen = false">✕</text>
        </view>

        <text class="field-label">昵称</text>
        <input class="field-input" v-model="form.nickname" placeholder="请输入昵称" placeholder-class="ph" maxlength="24" />

        <text class="field-label">性别</text>
        <view class="gender-tabs">
          <view
            v-for="g in GENDERS"
            :key="g"
            class="gender-tab"
            :class="{ on: form.gender === g }"
            @click="pickGender(g)"
          >{{ g }}</view>
        </view>

        <text class="field-label">年龄</text>
        <input class="field-input" v-model="form.age" type="number" placeholder="请输入年龄（选填）" placeholder-class="ph" />

        <view class="sheet-actions">
          <button class="cancel-btn btn" hover-class="cancel-btn-active" @click="editOpen = false">取消</button>
          <button class="save-btn btn" hover-class="save-btn-active" @click="saveProfile">
            {{ saving ? '保存中…' : '保存' }}
          </button>
        </view>
      </view>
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
  padding: 60rpx 0 40rpx;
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

  .profile-actions {
    margin-top: 28rpx;
    display: flex;
    gap: 20rpx;

    .btn {
      margin: 0;
      padding: 14rpx 36rpx;
      border-radius: 999rpx;
      font-size: 26rpx;
    }

    .edit-profile {
      background-color: #30BAA1;
      color: #fff;
    }

    .edit-profile-active {
      background-color: darken(#30BAA1, 10%);
      color: #eee;
    }

    .reset-avatar {
      background-color: #fff;
      color: #586d73;
      border: 1rpx solid #d6d6d6;
    }

    .reset-avatar-active {
      background-color: #f2f2f2;
    }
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

    .arrow {
      font-size: 36rpx;
      color: #ccc;
      margin-left: 10rpx;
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

  .register-btn {
    background-color: #30BAA1;
  }

  .register-btn-active {
    background-color: darken(#30BAA1, 10%);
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

/* ============ 资料编辑面板 ============ */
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
    margin-bottom: 20rpx;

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

  .field-label {
    display: block;
    font-size: 26rpx;
    color: #586d73;
    margin-bottom: 12rpx;
  }

  .field-input {
    height: 84rpx;
    box-sizing: border-box;
    background-color: #f7f9fa;
    border-radius: 12rpx;
    padding: 0 20rpx;
    font-size: 28rpx;
    color: #333;
    margin-bottom: 24rpx;
  }

  .gender-tabs {
    display: flex;
    gap: 16rpx;
    margin-bottom: 24rpx;

    .gender-tab {
      flex: 1;
      height: 72rpx;
      line-height: 72rpx;
      text-align: center;
      border-radius: 12rpx;
      background-color: #f2f2f2;
      color: #586d73;
      font-size: 28rpx;

      &.on {
        background-color: #30BAA1;
        color: #fff;
      }
    }
  }

  .sheet-actions {
    display: flex;
    gap: 20rpx;
    margin-top: 10rpx;

    .btn {
      flex: 1;
      margin: 0;
      padding: 18rpx 0;
      border-radius: 16rpx;
      font-size: 30rpx;
    }

    .cancel-btn {
      background-color: #f2f2f2;
      color: #586d73;
    }

    .cancel-btn-active {
      background-color: #e6e6e6;
    }

    .save-btn {
      background-color: #30BAA1;
      color: #fff;
    }

    .save-btn-active {
      background-color: darken(#30BAA1, 10%);
      color: #eee;
    }
  }
}
</style>
