/**
 * weart 硬件数据解析器
 * 将 OneNET 物模型格式转换为 fulvshou 前端格式
 *
 * 硬件原始格式（esp8266.c MQTT_Publish_Data）:
 * {"id":"123456","params":{"heartrate":{"value":75},"bloodoxygen":{"value":98}}}
 */

function getHealthStatus(heartRate, bloodOxygen) {
  if (heartRate < 60 || heartRate > 100) return '心率异常';
  if (bloodOxygen < 95) return '血氧偏低';
  return '正常';
}

/**
 * 解析 MQTT 消息，支持 OneNET 物模型格式和标准格式
 * @param {object} raw - 原始 JSON
 * @returns {object|null} 标准化数据
 */
function parseWeartData(raw) {
  if (!raw || typeof raw !== 'object') return null;

  // OneNET 物模型格式（weart 硬件）
  if (raw.params) {
    const hr = raw.params.heartrate?.value ?? raw.params.heartRate?.value;
    const spo2 = raw.params.bloodoxygen?.value ?? raw.params.bloodOxygen?.value;
    const accx = raw.params.accx?.value ?? raw.params.accX?.value;
    const accy = raw.params.accy?.value ?? raw.params.accY?.value;
    const accz = raw.params.accz?.value ?? raw.params.accZ?.value;

    if (hr == null && spo2 == null && accx == null && accy == null && accz == null) return null;

    const heartRate = Number(hr) || 0;
    const bloodOxygen = Number(spo2) || 0;

    return {
      heartRate,
      bloodOxygen,
      accX: accx == null ? undefined : Number(accx) || 0,
      accY: accy == null ? undefined : Number(accy) || 0,
      accZ: accz == null ? undefined : Number(accz) || 0,
      status: getHealthStatus(heartRate, bloodOxygen),
      battery: raw.battery ?? 100,
      deviceName: 'Heart Test',
      reportTime: raw.reportTime ?? Date.now(),
    };
  }

  // 标准 fulvshou 格式（直接透传，补充血氧字段）
  if (raw.heartRate != null || raw.bloodOxygen != null) {
    const heartRate = Number(raw.heartRate) || 0;
    const bloodOxygen = Number(raw.bloodOxygen) || 0;
    return {
      heartRate,
      bloodOxygen,
      accX: raw.accX != null ? Number(raw.accX) : undefined,
      accY: raw.accY != null ? Number(raw.accY) : undefined,
      accZ: raw.accZ != null ? Number(raw.accZ) : undefined,
      status: raw.status ?? getHealthStatus(heartRate, bloodOxygen),
      battery: raw.battery ?? 100,
      deviceName: raw.deviceName ?? 'Heart Test',
      reportTime: raw.reportTime ?? raw.timestamp ?? Date.now(),
      online: raw.online,
    };
  }

  return null;
}

/**
 * 生成模拟 weart 硬件数据（OneNET 格式）
 */
function generateWeartMockRaw() {
  const heartrate = Math.floor(65 + Math.random() * 30);   // 65-95 BPM
  const bloodoxygen = Math.floor(95 + Math.random() * 5);  // 95-99 %
  // 姿态加速度：X 轴在 -1~1 g 之间缓慢摆动，模拟佩戴姿态变化
  const t = Date.now() / 1000;
  const accx = Math.round(Math.sin(t / 3) * 100) / 100;
  const accy = Math.round(Math.cos(t / 5) * 50) / 100;
  const accz = Math.round((1 + Math.sin(t / 7) * 0.1) * 100) / 100;

  return {
    id: String(Date.now()),
    params: {
      heartrate: { value: heartrate },
      bloodoxygen: { value: bloodoxygen },
      accx: { value: accx },
      accy: { value: accy },
      accz: { value: accz },
    },
  };
}

module.exports = {
  parseWeartData,
  generateWeartMockRaw,
  getHealthStatus,
};
