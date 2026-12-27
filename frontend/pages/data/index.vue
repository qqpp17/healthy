<script setup>
import { ref, watch, onMounted, computed, getCurrentInstance } from 'vue';
import { useStore } from '@/utils/store.js';
import { getHeartRateClass, getBloodOxygenClass } from '@/utils/tool.js';

const store = useStore();
const week = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'];

const activeIndex = ref(3);

const heartRate = ref(0);
const bloodOxygen = ref(0);
const status = ref('等待数据');
const battery = ref(100);

const history = ref([]);

// 趋势图没有数据时用 0 基线占位，避免空白卡片让人误以为还在加载
const displayHistory = computed(() => {
  if (history.value.length > 0) return history.value.slice(-8);
  return Array.from({ length: 8 }, () => ({ heartRate: 0 }));
});

function barHeight(item) {
  const v = Math.max(0, Math.min(100, ((item.heartRate - 40) / 80) * 100));
  return v + '%';
}

// ---------------- 姿态检测（加速度 X 轴动态坐标图） ----------------
const instance = getCurrentInstance();
const accX = ref(0);
const accY = ref(0);
const accZ = ref(0);
const accSamples = ref([]);
const chartWidth = ref(300);
const chartHeight = ref(120);
let accCtx = null;
const ACC_RANGE = 1.5; // 纵轴 ±1.5g

function measureChart() {
  const sys = uni.getSystemInfoSync();
  const rpx2px = sys.windowWidth / 750;
  chartWidth.value = Math.floor(630 * rpx2px);
  chartHeight.value = Math.floor(240 * rpx2px);
}

function drawAccChart() {
  const w = chartWidth.value;
  const h = chartHeight.value;
  if (!accCtx) accCtx = uni.createCanvasContext('accChart', instance.proxy);
  const ctx = accCtx;
  ctx.clearRect(0, 0, w, h);

  // 网格与坐标轴
  const zeroY = h / 2;
  ctx.setStrokeStyle('#eef1f5');
  ctx.setLineWidth(1);
  [0.25, 0.75].forEach((ratio) => {
    ctx.beginPath();
    ctx.moveTo(0, h * ratio);
    ctx.lineTo(w, h * ratio);
    ctx.stroke();
  });
  ctx.setStrokeStyle('#c9d2dd');
  ctx.setLineDash([4, 4], 0);
  ctx.beginPath();
  ctx.moveTo(0, zeroY);
  ctx.lineTo(w, zeroY);
  ctx.stroke();
  ctx.setLineDash([], 0);

  // X 轴加速度折线（无数据时画 0 直线）
  const samples = accSamples.value.length ? accSamples.value : new Array(40).fill(0);
  const step = samples.length > 1 ? w / (samples.length - 1) : w;
  ctx.setStrokeStyle('#30BAA1');
  ctx.setLineWidth(2);
  ctx.beginPath();
  samples.forEach((v, i) => {
    const clamped = Math.max(-ACC_RANGE, Math.min(ACC_RANGE, v));
    const x = i * step;
    const y = zeroY - (clamped / ACC_RANGE) * (h / 2 - 6);
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.stroke();

  // 最新值圆点
  const last = samples[samples.length - 1];
  const lastY = zeroY - (Math.max(-ACC_RANGE, Math.min(ACC_RANGE, last)) / ACC_RANGE) * (h / 2 - 6);
  ctx.setFillStyle('#30BAA1');
  ctx.beginPath();
  ctx.arc(w - 2, lastY, 3.5, 0, Math.PI * 2);
  ctx.fill();

  ctx.draw();
}

function getDayNum(offset) {
  const d = new Date();
  d.setDate(d.getDate() - (3 - offset));
  return d.getDate();
}

const avgHeartRate = computed(() => {
  if (history.value.length === 0) return heartRate.value;
  const sum = history.value.reduce((a, b) => a + b.heartRate, 0);
  return Math.round(sum / history.value.length);
});

const avgBloodOxygen = computed(() => {
  if (history.value.length === 0) return bloodOxygen.value;
  const sum = history.value.reduce((a, b) => a + b.bloodOxygen, 0);
  return Math.round(sum / history.value.length);
});

function syncFromStore() {
  const data = store.state.deviceData;
  heartRate.value = data.heartRate;
  bloodOxygen.value = data.bloodOxygen;
  status.value = data.status;
  battery.value = data.battery;
  accX.value = data.accX || 0;
  accY.value = data.accY || 0;
  accZ.value = data.accZ || 0;
  history.value = [...store.state.history];
  accSamples.value = history.value.slice(-40).map(h => h.accX || 0);
  drawAccChart();
}

watch(() => store.state.deviceData, () => {
  syncFromStore();
}, { deep: true });

watch(() => store.state.history, () => {
  syncFromStore();
}, { deep: true });

onMounted(() => {
  measureChart();
  syncFromStore();
});
</script>

<template>
  <view class="data-page">
    <top showDate />

    <view class="date-bar">
      <view
        v-for="i in 7"
        :key="i"
        :class="['date-bar-item', { active: i - 1 === activeIndex }]"
        @click="activeIndex = i - 1"
      >
        <text class="week">{{ week[(i - 1) % 7] }}</text>
        <text class="num">{{ getDayNum(i - 1) }}</text>
      </view>
    </view>

    <view class="data-overall">
      <view class="list">
        <view class="list-item">
          <image class="icon" src="@/common/icon/heart.png"></image>
          <view class="info">
            <text class="txt">心率</text>
            <text class="val" :class="getHeartRateClass(heartRate)">{{ heartRate }} BPM</text>
          </view>
        </view>
        <view class="list-item">
          <image class="icon" src="@/common/icon/temperature.png"></image>
          <view class="info">
            <text class="txt">血氧</text>
            <text class="val" :class="getBloodOxygenClass(bloodOxygen)">{{ bloodOxygen }}%</text>
          </view>
        </view>
        <view class="list-item">
          <image class="icon" src="@/common/icon/status.png"></image>
          <view class="info">
            <text class="txt">状态</text>
            <text class="val">{{ status }}</text>
          </view>
        </view>
      </view>

      <view class="mini-chart">
        <view class="chart-title">心率趋势</view>
        <view class="chart-bars">
          <view
            v-for="(item, idx) in displayHistory"
            :key="idx"
            class="bar-item"
          >
            <view
              class="bar"
              :style="{ height: barHeight(item) }"
              :class="getHeartRateClass(item.heartRate)"
            ></view>
          </view>
        </view>
      </view>
    </view>

    <!-- 姿态检测：加速度 X 轴动态坐标图 -->
    <view class="posture-card">
      <view class="posture-head">
        <text class="posture-title">姿态检测</text>
        <text class="posture-cur">X {{ accX.toFixed(2) }}g · Y {{ accY.toFixed(2) }}g · Z {{ accZ.toFixed(2) }}g</text>
      </view>
      <view class="posture-body">
        <view class="axis-labels">
          <text>+1.5g</text>
          <text>0</text>
          <text>-1.5g</text>
        </view>
        <canvas
          canvas-id="accChart"
          id="accChart"
          class="acc-chart"
          :style="{ width: chartWidth + 'px', height: chartHeight + 'px' }"
        ></canvas>
      </view>
    </view>

    <view class="detail-data">
      <view class="detail-item">
        <image class="icon" src="@/common/icon/heart.png"></image>
        <view class="data">
          <text class="value" :class="getHeartRateClass(heartRate)">{{ heartRate }}</text>
          <text class="unit">BPM</text>
        </view>
        <view class="extra">
          <text class="avg">平均 {{ avgHeartRate }} BPM</text>
        </view>
      </view>
      <view class="detail-item">
        <image class="icon" src="@/common/icon/temperature.png"></image>
        <view class="data">
          <text class="value" :class="getBloodOxygenClass(bloodOxygen)">{{ bloodOxygen }}</text>
          <text class="unit">%</text>
        </view>
        <view class="extra">
          <text class="avg">平均 {{ avgBloodOxygen }}%</text>
        </view>
      </view>
      <view class="detail-item">
        <image class="icon" src="@/common/icon/status.png"></image>
        <view class="data">
          <text class="value">{{ status }}</text>
          <text class="unit">{{ battery }}%</text>
        </view>
        <view class="extra">
          <text class="avg">电量</text>
        </view>
      </view>
    </view>

    <xiaohua-agent />
  </view>
</template>

<style lang="scss" scoped>
.data-page {
  padding: 0 30rpx;
  background-color: #f3f4f4;
  &::before {
    display: table;
    content: '';
  }
}

.date-bar {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  grid-template-rows: 1fr;
  justify-items: center;
  align-items: center;
  padding: 40rpx 0 60rpx 0;

  .date-bar-item {
    width: 80rpx;
    height: 120rpx;
    display: flex;
    flex-direction: column;
    justify-content: space-around;
    align-items: center;
    border-radius: 25%;
    transition: all 0.3s;

    .week {
      color: #c0c0c0;
      font-size: 24rpx;
      z-index: 1;
    }

    .num {
      font-size: 32rpx;
      font-weight: bold;
      transition: transform 0.5s;
      z-index: 1;
    }

    &.active {
      position: relative;
      background-color: #ff7443;
      border-radius: 50%;

      .num {
        color: #fff;
        transform: translateY(0);
      }

      .week {
        color: rgba(255, 255, 255, 0.8);
      }
    }
  }
}

.data-overall {
  display: flex;
  justify-content: space-between;
  align-items: stretch;
  background-color: #fff;
  border-radius: 20rpx;
  padding: 30rpx;

  .list {
    display: flex;
    flex-direction: column;
    justify-content: space-evenly;
    flex: 1;

    .list-item {
      height: 100rpx;
      display: flex;
      align-items: center;

      .icon {
        width: 60rpx;
        height: 60rpx;
        margin-right: 30rpx;
      }

      .info {
        display: flex;
        flex-direction: column;

        .txt {
          font-size: 24rpx;
          color: #999;
        }

        .val {
          font-size: 32rpx;
          font-weight: bold;

          &.normal { color: #30BAA1; }
          &.high { color: #ff4444; }
          &.low { color: #4488ff; }
        }
      }
    }
  }

  .mini-chart {
    width: 240rpx;
    display: flex;
    flex-direction: column;
    align-items: center;

    .chart-title {
      font-size: 24rpx;
      color: #999;
      margin-bottom: 16rpx;
    }

    .chart-bars {
      flex: 1;
      display: flex;
      align-items: flex-end;
      gap: 8rpx;
      width: 100%;

      .bar-item {
        flex: 1;
        height: 180rpx;
        display: flex;
        align-items: flex-end;

        .bar {
          width: 100%;
          border-radius: 8rpx 8rpx 0 0;
          transition: height 0.5s;
          min-height: 20rpx;

          &.normal { background-color: #30BAA1; }
          &.high { background-color: #ff4444; }
          &.low { background-color: #4488ff; }
        }
      }
    }
  }
}

.posture-card {
  margin-top: 30rpx;
  background-color: #fff;
  border-radius: 20rpx;
  padding: 30rpx;

  .posture-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 20rpx;

    .posture-title {
      font-size: 30rpx;
      font-weight: 700;
      color: #233a58;
    }

    .posture-cur {
      font-size: 22rpx;
      color: #999;
    }
  }

  .posture-body {
    display: flex;
    align-items: stretch;

    .axis-labels {
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      padding: 2px 8rpx 2px 0;

      text {
        font-size: 20rpx;
        color: #c0c6cd;
      }
    }

    .acc-chart {
      flex: 1;
    }
  }
}

.detail-data {
  margin-top: 40rpx;
  padding-bottom: 40rpx;

  .detail-item {
    height: 160rpx;
    background-color: #fff;
    border-radius: 30rpx;
    margin-top: 24rpx;
    display: flex;
    align-items: center;
    padding: 0 30rpx;

    .icon {
      width: 70rpx;
      height: 70rpx;
    }

    .data {
      flex: 1;
      padding-left: 30rpx;

      .value {
        font-size: 48rpx;
        font-weight: bold;
        margin-right: 16rpx;

        &.normal { color: #30BAA1; }
        &.high { color: #ff4444; }
        &.low { color: #4488ff; }
      }

      .unit {
        font-size: 28rpx;
        color: #999;
      }
    }

    .extra {
      .avg {
        font-size: 24rpx;
        color: #bbb;
      }
    }
  }
}
</style>
