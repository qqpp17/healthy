<script setup>
defineProps({
	showDate: {
		type: Boolean,
		default: false
	}
});

function openUserCenter() {
	uni.navigateTo({ url: '/pages/user/index' });
}
</script>

<template>
	<view class="top">
		<view class="user-image-wrapper" @click="openUserCenter">
			<image class="user-image" src="@/common/icon/user.png"></image>
		</view>
		<view class="date" v-if="showDate">
			<text>Today, June 15</text>
		</view>
		<view class="notice">
			<image class="icon" src="@/common/icon/notification.png" mode=""></image>
		</view>
		<!-- 页面自定义的右上角操作（如设备页的「导入设备」） -->
		<slot name="right"></slot>
	</view>
</template>

<style lang="scss" scoped>
@import "@/common/style/base-mixin.scss";

.top {
	height: 100rpx;
	display: flex;
	justify-content: space-between;
	margin: 10rpx 0;
}
.user-image-wrapper {
	width: 100rpx;
	height: 100%;
	@include center;
	
	.user-image {
		width: 80rpx;
		height: 80rpx;
	}
}

.date {
	display: flex;
	align-items: flex-end;
	font-size: 36rpx;
}

.notice {
	width: 100rpx;
	height: 100%;
	@include center;
	
	.icon {
		width: 50rpx;
		height: 50rpx;
	}
}

</style>
