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
      deviceName: raw.deviceName ?? 'Heart Test',
      deviceId: raw.deviceId,
      productId: raw.productId,
      online: raw.online,
      reportTime: raw.reportTime ?? raw.timestamp ?? Date.now(),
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
      deviceId: raw.deviceId,
      productId: raw.productId,
      reportTime: raw.reportTime ?? raw.timestamp ?? Date.now(),
      online: raw.online,
    };
  }

  return null;
}


module.exports = {
  parseWeartData,
  getHealthStatus,
};
