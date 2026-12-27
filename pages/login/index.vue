<script setup>
import { ref, reactive, computed, onMounted } from 'vue';
import { hasSession, isGuest, login, loginGuest, register, restoreSession } from '@/utils/auth.js';

const mode = ref('login');
const loading = ref(false);
const guestLoading = ref(false);
const errorText = ref('');
const form = reactive({
  username: '',
  password: '',
  confirmPassword: '',
  nickname: '',
});

const isRegister = computed(() => mode.value === 'register');
const submitText = computed(() => loading.value ? '请稍候…' : (isRegister.value ? '注册并进入' : '登录'));

function switchMode(next) {
  if (loading.value || mode.value === next) return;
  mode.value = next;
  errorText.value = '';
  form.password = '';
  form.confirmPassword = '';
}

function validate() {
  const username = form.username.trim();
  if (!username) return '请输入用户名';
  if (isRegister.value && !/^[\w\-\u4e00-\u9fff]{3,24}$/.test(username)) {
    return '用户名需为 3-24 位中文、字母、数字、下划线或短横线';
  }
  if (!form.password) return '请输入密码';
  if (form.password.length < 6) return '密码至少需要 6 位';
  if (isRegister.value && form.password !== form.confirmPassword) return '两次输入的密码不一致';
  if (isRegister.value && form.nickname.trim().length > 24) return '昵称不能超过 24 个字符';
  return '';
}

function enterApp() {
  uni.switchTab({ url: '/pages/index/index' });
}

async function submit() {
  if (loading.value) return;
  errorText.value = validate();
  if (errorText.value) return;

  loading.value = true;
  try {
    if (isRegister.value) {
      await register(form.username.trim(), form.password, form.nickname.trim());
      uni.showToast({ title: '注册成功', icon: 'success' });
    } else {
      await login(form.username.trim(), form.password);
      uni.showToast({ title: '登录成功', icon: 'success' });
    }
    setTimeout(enterApp, 250);
  } catch (error) {
    errorText.value = error.message || '操作失败，请稍后重试';
  } finally {
    loading.value = false;
  }
}

async function enterAsGuest() {
  if (loading.value || guestLoading.value) return;
  errorText.value = '';
  guestLoading.value = true;
  try {
    await loginGuest();
    uni.showToast({ title: '已进入游客模式', icon: 'none' });
    setTimeout(enterApp, 250);
  } catch (error) {
    errorText.value = error.message || '游客进入失败，请稍后重试';
  } finally {
    guestLoading.value = false;
  }
}

onMounted(async () => {
  // 游客会话不自动进入：游客点「去登录」应停留在登录页，而不是被弹回首页
  if (hasSession() && !isGuest() && await restoreSession()) enterApp();
});
</script>

<template>
  <view class="login-view">
    <view class="login-shell">
      <view class="brand">
        <view class="brand-mark">福</view>
        <text class="brand-name">福禄寿健康监测</text>
        <text class="brand-sub">关爱健康，也守护每一次陪伴</text>
      </view>

      <view class="login-card">
        <view class="mode-tabs">
          <view class="mode-tab" :class="{ active: mode === 'login' }" @click="switchMode('login')">账号登录</view>
          <view class="mode-tab" :class="{ active: mode === 'register' }" @click="switchMode('register')">注册账号</view>
        </view>

        <view class="field">
          <text class="field-label">用户名</text>
          <input
            v-model="form.username"
            class="field-input"
            type="text"
            maxlength="24"
            placeholder="请输入用户名"
            confirm-type="next"
          />
        </view>

        <view v-if="isRegister" class="field">
          <text class="field-label">昵称（选填）</text>
          <input
            v-model="form.nickname"
            class="field-input"
            type="text"
            maxlength="24"
            placeholder="家人平时怎么称呼您"
            confirm-type="next"
          />
        </view>

        <view class="field">
          <text class="field-label">密码</text>
          <input
            v-model="form.password"
            class="field-input"
            :password="true"
            maxlength="72"
            :placeholder="isRegister ? '至少 6 位' : '请输入密码'"
            confirm-type="next"
          />
        </view>

        <view v-if="isRegister" class="field">
          <text class="field-label">确认密码</text>
          <input
            v-model="form.confirmPassword"
            class="field-input"
            :password="true"
            maxlength="72"
            placeholder="请再输入一次密码"
            confirm-type="done"
            @confirm="submit"
          />
        </view>

        <view v-if="errorText" class="error-box">{{ errorText }}</view>

        <button class="submit-btn" :loading="loading" :disabled="loading" hover-class="submit-active" @click="submit">
          {{ submitText }}
        </button>

        <view class="switch-line">
          <text>{{ isRegister ? '已经有账号了？' : '第一次使用？' }}</text>
          <text class="switch-link" @click="switchMode(isRegister ? 'login' : 'register')">
            {{ isRegister ? '返回登录' : '立即注册' }}
          </text>
        </view>
      </view>

      <view class="guest-card">
        <view class="guest-info">
          <view class="guest-badge">游</view>
          <view class="guest-text">
            <text class="guest-title">游客模式</text>
            <text class="guest-sub">不用注册，先进去看看；聊天记录不会长期保存</text>
          </view>
        </view>
        <button class="guest-btn" :loading="guestLoading" :disabled="guestLoading" hover-class="guest-active" @click="enterAsGuest">
          先逛逛
        </button>
      </view>

      <text class="security-note">密码经过加密保存，仅用于登录福禄寿小程序</text>
    </view>
  </view>
</template>

<style lang="scss" scoped>
.login-view {
  min-height: 100vh;
  padding: 64rpx 30rpx 48rpx;
  box-sizing: border-box;
  background: #f3f4f4;
}

.login-shell {
  width: 100%;
  max-width: 760rpx;
  margin: 0 auto;
}

.brand {
  display: flex;
  flex-direction: column;
  align-items: center;
  margin-bottom: 40rpx;
}

.brand-mark {
  width: 128rpx;
  height: 128rpx;
  border-radius: 32rpx;
  background: #30baa1;
  color: #fff;
  font-size: 68rpx;
  font-weight: 800;
  line-height: 128rpx;
  text-align: center;
  box-shadow: 0 12rpx 28rpx rgba(48, 186, 161, 0.25);
}

.brand-name {
  margin-top: 26rpx;
  font-size: 44rpx;
  font-weight: 700;
  color: #233a58;
}

.brand-sub {
  margin-top: 10rpx;
  font-size: 26rpx;
  color: #999;
}

.login-card {
  padding: 32rpx 32rpx 36rpx;
  border-radius: 20rpx;
  background: #fff;
}

.mode-tabs {
  display: flex;
  padding: 6rpx;
  margin-bottom: 32rpx;
  border-radius: 14rpx;
  background: #f3f4f4;
}

.mode-tab {
  flex: 1;
  height: 72rpx;
  line-height: 72rpx;
  text-align: center;
  border-radius: 10rpx;
  font-size: 30rpx;
  color: #999;

  &.active {
    background: #fff;
    color: #233a58;
    font-weight: 700;
    box-shadow: 0 2rpx 10rpx rgba(35, 58, 88, 0.08);
  }
}

.field {
  margin-bottom: 24rpx;
}

.field-label {
  display: block;
  margin-bottom: 12rpx;
  font-size: 28rpx;
  font-weight: 600;
  color: #333;
}

.field-input {
  height: 88rpx;
  padding: 0 26rpx;
  border: 2rpx solid #e6e9ec;
  border-radius: 14rpx;
  background: #fafbfc;
  font-size: 32rpx;
  color: #333;
  box-sizing: border-box;
}

.error-box {
  margin: 2rpx 0 22rpx;
  padding: 16rpx 22rpx;
  border-radius: 12rpx;
  background: #fff1f0;
  color: #c63f38;
  font-size: 27rpx;
  line-height: 1.5;
}

.submit-btn {
  width: 100%;
  height: 92rpx;
  line-height: 92rpx;
  margin-top: 8rpx;
  border: 0;
  border-radius: 14rpx;
  background: #30baa1;
  color: #fff;
  font-size: 34rpx;
  font-weight: 700;
  box-shadow: 0 10rpx 24rpx rgba(48, 186, 161, 0.25);

  &::after {
    border: 0;
  }
}

.submit-active {
  opacity: 0.85;
}

.switch-line {
  margin-top: 28rpx;
  text-align: center;
  font-size: 27rpx;
  color: #999;
}

.switch-link {
  margin-left: 10rpx;
  color: #30baa1;
  font-weight: 700;
}

.guest-card {
  margin-top: 24rpx;
  padding: 26rpx 28rpx;
  border-radius: 20rpx;
  background: #fff;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.guest-info {
  flex: 1;
  display: flex;
  align-items: center;
  margin-right: 24rpx;
}

.guest-badge {
  width: 72rpx;
  height: 72rpx;
  flex-shrink: 0;
  border-radius: 50%;
  background: #d8f2ed;
  color: #30baa1;
  font-size: 34rpx;
  font-weight: 700;
  line-height: 72rpx;
  text-align: center;
  margin-right: 20rpx;
}

.guest-text {
  display: flex;
  flex-direction: column;
}

.guest-title {
  font-size: 30rpx;
  font-weight: 700;
  color: #333;
}

.guest-sub {
  margin-top: 6rpx;
  font-size: 23rpx;
  line-height: 1.5;
  color: #999;
}

.guest-btn {
  flex-shrink: 0;
  width: 168rpx;
  height: 68rpx;
  line-height: 68rpx;
  margin: 0;
  padding: 0;
  border: 2rpx solid #30baa1;
  border-radius: 999rpx;
  background: #fff;
  color: #30baa1;
  font-size: 28rpx;
  font-weight: 600;

  &::after {
    border: 0;
  }
}

.guest-active {
  background: #eef9f6;
}

.security-note {
  display: block;
  margin-top: 28rpx;
  text-align: center;
  font-size: 24rpx;
  line-height: 1.6;
  color: #999;
}
</style>
