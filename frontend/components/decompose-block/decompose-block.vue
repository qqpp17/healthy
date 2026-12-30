<template>
	<view class="decompose">
		<view v-if="d.plan" class="kv-row">
			<text class="kv-k">规划</text>
			<text class="kv-v">{{ d.plan }}</text>
		</view>
		<view v-if="(d.tools || []).length" class="kv-row">
			<text class="kv-k">工具序列</text>
			<text class="kv-v">{{ d.tools.join(' → ') }}</text>
		</view>
		<view v-if="(d.steps || []).length" class="kv-row">
			<text class="kv-k">执行步骤</text>
			<text class="kv-v">
				<view v-for="(s, i) in d.steps" :key="i" class="step-line">
					<text class="stage" :class="s.status">{{ s.stage || '—' }}</text>
					<text class="step-name">{{ s.name }}</text>
					<text class="step-detail">{{ s.detail }}</text>
					<text class="step-ms">{{ s.elapsed_ms ? s.elapsed_ms + 'ms' : '' }}</text>
					<text v-for="(e, ei) in (s.evidence || [])" :key="ei" class="ev">· {{ e }}</text>
				</view>
			</text>
		</view>
		<view v-if="(d.sources || []).length" class="kv-row">
			<text class="kv-k">知识库出处</text>
			<text class="kv-v">{{ d.sources.join('、') }}</text>
		</view>
		<view v-if="(d.gaps || []).length" class="kv-row">
			<text class="kv-k">证据缺口</text>
			<text class="kv-v">{{ d.gaps.join('；') }}</text>
		</view>
		<view v-if="(d.recalled || []).length" class="kv-row">
			<text class="kv-k">召回记忆</text>
			<text class="kv-v">
				<text v-for="(r, i) in d.recalled" :key="i" class="recall-line">· {{ r.text }}</text>
			</text>
		</view>
		<view v-if="d.profile" class="kv-row">
			<text class="kv-k">当时画像</text>
			<text class="kv-v">{{ d.profile }}</text>
		</view>
		<text v-if="!hasContent" class="dc-empty">这条记忆没有拆解记录</text>
	</view>
</template>

<script setup>
import { computed } from 'vue';

const props = defineProps({
	data: { type: Object, default: () => ({}) },
});

const d = computed(() => props.data?.decompose || props.data || {});
const hasContent = computed(() => {
	const v = d.value || {};
	return Boolean(
		v.plan ||
			(v.tools || []).length ||
			(v.steps || []).length ||
			(v.sources || []).length ||
			(v.gaps || []).length ||
			(v.recalled || []).length ||
			v.profile
	);
});
</script>

<style lang="scss" scoped>
.decompose { font-size: 12px; }
.kv-row { display: flex; padding: 5px 0; align-items: flex-start; }
.kv-k { width: 74px; color: #949494; flex-shrink: 0; }
.kv-v { flex: 1; color: #586d73; word-break: break-all; }
.step-line { display: flex; align-items: center; gap: 6px; padding: 3px 0; flex-wrap: wrap; }
.stage {
	font-size: 11px; padding: 1px 6px; border-radius: 3px;
	background: #eaf4ff; color: #2A82E4; flex-shrink: 0;
}
.stage.done { background: #d8f2ed; color: #30BAA1; }
.stage.degraded { background: #fff4e0; color: #c98a10; }
.stage.blocked { background: #fdeaea; color: #DD5959; }
.step-name { color: #1C2B36; flex-shrink: 0; }
.step-detail { color: #949494; }
.step-ms { color: #b5b5b5; font-size: 11px; }
.ev { font-size: 11px; color: #2A82E4; width: 100%; padding-left: 24px; }
.recall-line { display: block; font-size: 11px; color: #949494; padding: 2px 0; }
.dc-empty { display: block; color: #b5b5b5; padding: 4px 0; }
</style>
