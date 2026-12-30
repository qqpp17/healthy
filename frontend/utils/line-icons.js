/**
 * 后台线性图标（stroke 风格，24×24 网格）。
 *
 * 每个图标是一段 SVG 内联路径，用 data URI 做 CSS background-image。
 *
 * 注意：描边色是直接写进 SVG 的（不依赖 currentColor）。
 * 早期版本用 stroke="currentColor"，在 uni-app H5 的 background-image 场景下
 * 没有解析成元素自身的 color，结果图标渲染成近黑色、在深色侧栏上几乎看不见
 * （看起来「图标颜色和背景色一样」）。现在改为生成时就固定颜色，所见即所得。
 *
 * 用法：
 *   <view class="menu-ic" :style="{ backgroundImage: lineIcon(m.icon) }"></view>
 *   <view class="menu-ic" :style="{ backgroundImage: lineIcon(m.icon, '#ffffff') }"></view>
 */

// 深色底上的默认描边色（白色线性）
export const DEFAULT_ICON_COLOR = '#ffffff';

const ICON_ATTRS = "viewBox='0 0 24 24' fill='none' stroke-width='1.7' " +
	"stroke-linecap='round' stroke-linejoin='round'";

/** 图标路径表：名称 → SVG 内部标记 */
export const ICON_PATHS = {
	// 概览：四宫格仪表盘
	grid:
		"<rect x='3' y='3' width='7' height='9' rx='1.5'/>" +
		"<rect x='14' y='3' width='7' height='5' rx='1.5'/>" +
		"<rect x='14' y='12' width='7' height='9' rx='1.5'/>" +
		"<rect x='3' y='16' width='7' height='5' rx='1.5'/>",

	// 用户管理：用户组
	users:
		"<path d='M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2'/>" +
		"<circle cx='9' cy='7' r='4'/>" +
		"<path d='M22 21v-2a4 4 0 0 0-3-3.87'/>" +
		"<path d='M16 3.13a4 4 0 0 1 0 7.75'/>",

	// 记忆拆解：打开的书（记忆册）
	book:
		"<path d='M2 4.5h6a3.5 3.5 0 0 1 3.5 3.5v11a2.8 2.8 0 0 0-2.8-2.8H2z'/>" +
		"<path d='M22 4.5h-6a3.5 3.5 0 0 0-3.5 3.5v11a2.8 2.8 0 0 1 2.8-2.8H22z'/>",

	// 用户画像：单个人像
	user:
		"<path d='M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2'/>" +
		"<circle cx='12' cy='7' r='4'/>",

	// 画像分析：折线图
	chart:
		"<path d='M3 3v16.5A1.5 1.5 0 0 0 4.5 21H21'/>" +
		"<path d='M7 14.5l3.5-4.5 3 3L20 6'/>",

	// 违禁词边界：盾牌 + 对勾
	shield:
		"<path d='M12 21.5s7.5-3.6 7.5-9.4V5.4L12 2.5 4.5 5.4v6.7c0 5.8 7.5 9.4 7.5 9.4z'/>" +
		"<path d='M9 12l2.2 2.2L15.5 10'/>",

	// 账号管理：齿轮
	gear:
		"<circle cx='12' cy='12' r='3.2'/>" +
		"<path d='M12 2.5v2.2M12 19.3v2.2M4.9 4.9l1.6 1.6M17.5 17.5l1.6 1.6M2.5 12h2.2M19.3 12h2.2M4.9 19.1l1.6-1.6M17.5 6.5l1.6-1.6'/>",

	// 搜索：放大镜
	search: "<circle cx='11' cy='11' r='7.5'/><path d='M20.5 20.5l-4.2-4.2'/>",

	// 消息中心：铃铛
	bell:
		"<path d='M18 8.5a6 6 0 1 0-12 0c0 6.5-2.5 8.5-2.5 8.5h17S18 15 18 8.5'/>" +
		"<path d='M13.7 20.5a2 2 0 0 1-3.4 0'/>",

	// 设备：手表
	device:
		"<rect x='6' y='6' width='12' height='12' rx='3'/>" +
		"<path d='M9 6V4.5A1.5 1.5 0 0 1 10.5 3h3A1.5 1.5 0 0 1 15 4.5V6M9 18v1.5A1.5 1.5 0 0 0 10.5 21h3a1.5 1.5 0 0 0 1.5-1.5V18'/>",

	// 记忆：分层
	layers:
		"<path d='M12 3l9 5-9 5-9-5 9-5z'/>" +
		"<path d='M3 13l9 5 9-5'/>" +
		"<path d='M3 17.5l9 5 9-5'/>",

	// 退出：箭头出门
	logout:
		"<path d='M9 21H5.5A2.5 2.5 0 0 1 3 18.5v-13A2.5 2.5 0 0 1 5.5 3H9'/>" +
		"<path d='M16 16l5-4-5-4M21 12H9'/>",

	// 刷新
	refresh:
		"<path d='M20.5 12a8.5 8.5 0 1 1-2.5-6'/>" +
		"<path d='M20.5 4.5V10H15'/>",

	// 编辑
	edit:
		"<path d='M12 20h9'/>" +
		"<path d='M16.5 3.5a2.1 2.1 0 0 1 3 3L8 18l-4 1 1-4z'/>",

	// 删除
	trash:
		"<path d='M3 6h18M8 6V4.5A1.5 1.5 0 0 1 9.5 3h5A1.5 1.5 0 0 1 16 4.5V6'/>" +
		"<path d='M5.5 6l1 13A2 2 0 0 0 8.5 21h7a2 2 0 0 0 2-1.9l1-13'/>",

	// 加号
	plus: "<path d='M12 5v14M5 12h14'/>",
};

function buildSvg(name, color) {
	const body = ICON_PATHS[name] || ICON_PATHS.grid;
	const stroke = color === 'currentColor' ? 'currentColor' : color;
	return (
		"<svg xmlns='http://www.w3.org/2000/svg' " + ICON_ATTRS + " stroke='" + stroke + "'>" +
		body +
		"</svg>"
	);
}

/** 生成 CSS background-image 值（描边色固定，所见即所得） */
export function lineIcon(name, color = DEFAULT_ICON_COLOR) {
	return `url("data:image/svg+xml,${encodeURIComponent(buildSvg(name, color))}")`;
}

/** 直接取 data URI（需要用在 image src 时用这个） */
export function lineIconSrc(name, color = DEFAULT_ICON_COLOR) {
	return `data:image/svg+xml,${encodeURIComponent(buildSvg(name, color))}`;
}

export default { lineIcon, lineIconSrc, ICON_PATHS, DEFAULT_ICON_COLOR };
