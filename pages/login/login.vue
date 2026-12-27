<script setup>
import { ref, reactive, computed, onMounted } from 'vue';
import { hasSession, login, register, restoreSession } from '@/utils/auth.js';

const mode = ref('login');
const loading = ref(false);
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

onMounted(async () => {
  if (hasSession() && await restoreSession()) enterApp();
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
          <view class="mode-tab" :class="{ active: mode === 'login' }" @click="switchMode('login')">登录</view>
          <view class="mode-tab" :class="{ active: mode === 'register' }" @click="switchMode('register')">注册</view>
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

      <text class="security-note">密码经过加密保存，仅用于登录福禄寿小程序</text>
    </view>
  </view>
</template>

<style lang="scss" scoped>
.login-view {
  min-height: 100vh;
  padding: 72rpx 36rpx 48rpx;
  box-sizing: border-box;
  background: linear-gradient(160deg, #e3f6f1 0%, #f5faf9 48%, #eef5ff 100%);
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
  margin-bottom: 46rpx;
}

.brand-mark {
  width: 132rpx;
  height: 132rpx;
  border-radius: 36rpx;
  background: linear-gradient(135deg, #30baa1, #238f83);
  color: #fff;
  font-size: 70rpx;
  font-weight: 800;
  line-height: 132rpx;
  text-align: center;
  box-shadow: 0 16rpx 36rpx rgba(48, 186, 161, 0.24);
}

.brand-name {
  margin-top: 28rpx;
  font-size: 44rpx;
  font-weight: 700;
  color: #173a3a;
}

.brand-sub {
  margin-top: 12rpx;
  font-size: 26rpx;
  color: #688182;
}

.login-card {
  padding: 34rpx 34rpx 38rpx;
  border-radius: 32rpx;
  background: #fff;
  box-shadow: 0 18rpx 48rpx rgba(31, 78, 78, 0.1);
}

.mode-tabs {
  display: flex;
  padding: 8rpx;
  margin-bottom: 34rpx;
  border-radius: 18rpx;
  background: #eef5f4;
}

.mode-tab {
  flex: 1;
  height: 70rpx;
  line-height: 70rpx;
  text-align: center;
  border-radius: 14rpx;
  font-size: 30rpx;
  color: #718483;

  &.active {
    background: #fff;
    color: #168c7d;
    font-weight: 700;
    box-shadow: 0 4rpx 14rpx rgba(35, 105, 96, 0.1);
  }
}

.field {
  margin-bottom: 26rpx;
}

.field-label {
  display: block;
  margin-bottom: 12rpx;
  font-size: 28rpx;
  font-weight: 600;
  color: #2d4545;
}

.field-input {
  height: 88rpx;
  padding: 0 26rpx;
  border: 2rpx solid #dbe8e6;
  border-radius: 18rpx;
  background: #fbfdfd;
  font-size: 32rpx;
  color: #1f3333;
  box-sizing: border-box;
}

.error-box {
  margin: 4rpx 0 24rpx;
  padding: 18rpx 22rpx;
  border-radius: 14rpx;
  background: #fff1f0;
  color: #c63f38;
  font-size: 27rpx;
  line-height: 1.5;
}

.submit-btn {
  width: 100%;
  height: 92rpx;
  line-height: 92rpx;
  margin-top: 10rpx;
  border: 0;
  border-radius: 20rpx;
  background: linear-gradient(135deg, #30baa1, #218c96);
  color: #fff;
  font-size: 34rpx;
  font-weight: 700;
  box-shadow: 0 12rpx 28rpx rgba(38, 153, 143, 0.22);

  &::after {
    border: 0;
  }
}

.submit-active {
  opacity: 0.86;
}

.switch-line {
  margin-top: 30rpx;
  text-align: center;
  font-size: 27rpx;
  color: #718483;
}

.switch-link {
  margin-left: 10rpx;
  color: #168f82;
  font-weight: 700;
}

.security-note {
  display: block;
  margin-top: 28rpx;
  text-align: center;
  font-size: 24rpx;
  line-height: 1.6;
  color: #7e9292;
}
</style>
