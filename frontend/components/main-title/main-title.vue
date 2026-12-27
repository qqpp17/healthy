<script setup>
const props = defineProps({
	title: {
		type: String,
		required: true
	},
	subTitle: {
		type: String,
		default: "更多"
	},
	// 点击右侧文字时跳转到哪个页面（tabBar 页面用 switchTab）
	moreUrl: {
		type: String,
		default: ""
	}
});

const emit = defineEmits(['more']);

function onMore() {
	emit('more');
	if (!props.moreUrl) return;
	uni.switchTab({
		url: props.moreUrl,
		fail: () => uni.navigateTo({ url: props.moreUrl }),
	});
}
</script>

<template>
	<view class="main-title">
		<text class="title">{{ title }}</text>
		<text v-if="subTitle" class="sub-title" :class="{ clickable: props.moreUrl }" @click="onMore">{{ subTitle }}</text>
	</view>
</template>

<style lang="scss" scoped>
.main-title {
	display: flex;
	align-items: flex-end;
	justify-content: space-between;
	.title{
		font-weight: bold;
		font-size: 36rpx;
	}
	.sub-title {
		color: #b7bbc1;
		font-size: 28rpx;
	}
	.clickable:active {
		color: #30BAA1;
	}
}
</style>
