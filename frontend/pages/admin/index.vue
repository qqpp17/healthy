<template>
	<!-- ==================== 登录 ==================== -->
	<view v-if="!token" class="auth">
		<view class="auth-panel">
			<view class="auth-brand">
				<text class="brand-pre">福禄寿</text>
				<text class="brand-suf">管理后台</text>
			</view>
			<text class="auth-sub">健康助手运营控制台</text>
			<view class="fld">
				<input class="fld-input" v-model="form.username" placeholder="管理员账号" placeholder-class="ph" />
			</view>
			<view class="fld">
				<input class="fld-input" v-model="form.password" password placeholder="密码" placeholder-class="ph" />
			</view>
			<view class="btn btn-primary btn-block" :class="{ disabled: loading }" @click="doLogin">
				{{ loading ? '登录中…' : '登录' }}
			</view>
			<text v-if="err" class="auth-err">{{ err }}</text>
		</view>
	</view>

	<!-- ==================== 无后台权限（普通用户角色） ==================== -->
	<view v-else-if="!me.menus.length" class="noperm">
		<view class="noperm-card">
			<text class="noperm-title">当前账号无后台权限</text>
			<text class="noperm-line">账号：{{ me.username }}（{{ me.role_label }}）</text>
			<text class="noperm-line">后台只保留「超级管理员」与「普通用户」两种角色，普通用户不开放任何后台数据。</text>
			<text class="noperm-line">如需查看数据，请联系超级管理员调整该账号角色。</text>
			<view class="btn btn-primary btn-block noperm-btn" @click="doLogout">退出登录</view>
		</view>
	</view>

	<!-- ==================== 控制台 ==================== -->
	<view v-else class="console">
		<!-- 顶栏 -->
		<view class="topbar" :class="{ scrolled: scrolled }">
			<view class="brand" @click="collapsed = !collapsed">
				<text class="brand-pre">福禄寿</text>
				<text class="brand-suf">管理后台</text>
			</view>
			<view class="hamburger" @click="collapsed = !collapsed">
				<text class="ham-line"></text>
				<text class="ham-line"></text>
				<text class="ham-line"></text>
			</view>
			<view class="search">
				<view class="search-icon" :style="{ backgroundImage: lineIcon('search', '#ffffff') }"></view>
				<input class="search-input" v-model="keyword" placeholder="搜索用户 / 昵称" placeholder-class="ph" />
			</view>
			<view class="top-right">
				<view class="top-btn" @click="toggleNotif">
					<view class="top-ic" :style="{ backgroundImage: lineIcon('bell', '#ffffff') }"></view>
					<text v-if="notif.unread" class="badge">{{ notif.unread }}</text>
				</view>
				<!-- 消息气泡：最近的边界命中，可关闭、可标记已读 -->
				<view v-if="notifOpen" class="notif-mask" @click="closeNotif"></view>
				<view v-if="notifOpen" class="notif-panel">
					<view class="notif-head">
						<text class="notif-title">边界提醒</text>
						<view class="notif-ops">
							<text class="link" @click="markNotifRead">全部已读</text>
							<text class="notif-close" @click="closeNotif">✕</text>
						</view>
					</view>
					<view class="notif-list">
						<view v-for="n in notif.items" :key="n.id" class="notif-item" :class="{ unread: n.ts > notif.read_at }">
							<view class="notif-row">
								<text class="notif-user">{{ n.user_name }}</text>
								<text class="notif-field" :class="n.field">{{ fieldLabel(n.field) }}</text>
								<text class="notif-ts">{{ (n.ts || '').slice(5, 16) }}</text>
							</view>
							<text class="notif-word">命中：{{ (n.hits || []).join('、') }}</text>
						</view>
						<text v-if="!notif.items.length" class="empty">暂无新的边界提醒</text>
					</view>
					<view class="notif-foot">
						<text class="link" @click="goModeration(); closeNotif()">去违禁词边界处理</text>
					</view>
				</view>
				<view class="avatar">{{ (me.username || 'A').slice(0, 1) }}</view>
				<view class="who">
					<text class="who-name">{{ me.username }}</text>
					<text class="who-role">{{ me.role_label }}</text>
				</view>
				<view class="btn btn-ghost btn-mini" @click="doLogout">退出</view>
			</view>
		</view>

		<!-- 侧栏 -->
		<view class="sidebar" :class="{ collapsed }">
			<view class="menu-list" @mouseleave="inkOn = false">
				<!-- 墨水高亮块：跟随鼠标在菜单项之间平滑移动 -->
				<view class="menu-ink" :class="{ on: inkOn }" :style="inkStyle"></view>
				<view class="ink-drop" :class="{ on: inkOn }" :style="inkDropStyle"></view>
				<view
					v-for="(m, i) in me.menus"
					:key="m.key"
					class="menu"
					:class="{ active: active === m.key }"
					@mouseenter="onMenuEnter(i)"
					@click="active = m.key; onMenuEnter(i)"
				>
					<view class="menu-ic" :style="{ backgroundImage: lineIcon(m.icon, '#ffffff') }"></view>
					<text class="menu-tx">{{ m.label }}</text>
				</view>
			</view>
			<view class="side-foot">
				<text class="side-role">{{ me.role_label }}</text>
				<text class="side-perm">{{ me.permissions.length }} 项权限</text>
			</view>
		</view>

		<!-- 主内容 -->
		<view class="page" :class="{ 'page-collapsed': collapsed }">
			<view class="page-head">
				<text class="page-title">{{ currentLabel }}</text>
				<view class="crumb">
					<text class="crumb-home">首页</text>
					<text class="crumb-sep">/</text>
					<text class="crumb-cur">{{ currentLabel }}</text>
				</view>
			</view>

			<view class="content">
				<!-- ============ 概览 ============ -->
				<block v-if="active === 'dashboard'">
					<view class="grid">
						<view class="col col-3">
							<view class="panel stat-card teal">
								<view class="stat-head">
									<view class="stat-dot"></view>
									<text class="stat-cap">用户总数</text>
								</view>
								<text class="stat-num">{{ totals.user_count || 0 }}</text>
								<text class="stat-sub">小程序注册账号</text>
							</view>
						</view>
						<view class="col col-3">
							<view class="panel stat-card blue">
								<view class="stat-head">
									<view class="stat-dot"></view>
									<text class="stat-cap">绑定设备</text>
								</view>
								<text class="stat-num">{{ totals.device_count || 0 }}</text>
								<text class="stat-sub">{{ totals.binding_count || 0 }} 条绑定关系</text>
							</view>
						</view>
						<view class="col col-3">
							<view class="panel stat-card orange">
								<view class="stat-head">
									<view class="stat-dot"></view>
									<text class="stat-cap">模型记忆</text>
								</view>
								<text class="stat-num">{{ totals.memory_count || 0 }}</text>
								<text class="stat-sub">{{ totals.model_count || 0 }} 个模型参与</text>
							</view>
						</view>
						<view class="col col-3">
							<view class="panel stat-card red">
								<view class="stat-head">
									<view class="stat-dot"></view>
									<text class="stat-cap">边界命中</text>
								</view>
								<text class="stat-num">{{ totals.moderation_hits || 0 }}</text>
								<text class="stat-sub">违禁词拦截次数</text>
							</view>
						</view>
					</view>

					<view class="grid">
						<view class="col col-6">
							<view class="panel">
								<view class="panel-head">
									<text class="panel-title">我的角色与权限</text>
								</view>
								<view class="panel-body">
									<view class="kv-row"><text class="kv-k">角色</text><text class="kv-v">{{ me.role_label }}（{{ me.role }}）</text></view>
									<view class="kv-row"><text class="kv-k">可见菜单</text><text class="kv-v">{{ menuLabels }}</text></view>
									<view class="kv-row"><text class="kv-k">权限</text><text class="kv-v">{{ me.permissions.join('、') || '无' }}</text></view>
								</view>
							</view>
						</view>
						<view class="col col-6">
							<view class="panel">
								<view class="panel-head">
									<text class="panel-title">年龄段分布</text>
									<text class="panel-act" @click="goMemAnalysis">查看分析</text>
								</view>
								<view class="panel-body">
									<view v-for="(v, k) in stat.age_bands" :key="k" class="bar-row">
										<text class="bar-k">{{ k }}</text>
										<view class="bar"><view class="bar-fill" :class="ageBandClass(k)" :style="{ width: barWidth(v, maxAge) }"></view></view>
										<text class="bar-v">{{ v }}</text>
									</view>
									<text v-if="!Object.keys(stat.age_bands || {}).length" class="empty">暂无数据</text>
								</view>
							</view>
						</view>
					</view>

					<view class="panel">
						<view class="panel-head">
							<text class="panel-title">用户活跃概览</text>
							<text class="panel-act" @click="active = 'users'">进入用户管理</text>
						</view>
						<view class="panel-body">
							<view class="table">
								<view class="tr th">
									<text class="td w1">用户</text>
									<text class="td w2">设备</text>
									<text class="td w3">模型</text>
									<text class="td w4">记忆</text>
									<text class="td w5">最近记忆</text>
								</view>
								<view v-for="u in overview.users" :key="u.id" class="tr">
									<text class="td w1">{{ u.nickname }}（{{ u.username }}）</text>
									<text class="td w2" :class="{ 'has-val': u.device_count > 0 }">{{ u.device_count }} 台</text>
									<text class="td w3">{{ u.model_names.join('、') || '—' }}</text>
									<text class="td w4" :class="{ 'has-val': u.memory_count > 0 }">{{ u.memory_count }} 条</text>
									<text class="td w5">{{ u.last_memory_at || '—' }}</text>
								</view>
								<text v-if="!overview.users.length" class="empty">暂无用户数据</text>
							</view>
						</view>
					</view>
				</block>

				<!-- ============ 用户管理 ============ -->
				<block v-else-if="active === 'users'">
					<view class="grid">
						<view class="col col-4">
							<view class="panel">
								<view class="panel-head">
									<text class="panel-title">注册用户（{{ overview.users.length }}）</text>
									<text class="panel-act" @click="loadOverview">刷新</text>
								</view>
								<view class="panel-body">
									<view class="toolbar">
										<input class="fld-input sm" v-model="keyword" placeholder="搜索昵称 / 账号" placeholder-class="ph" />
										<view v-if="hasPerm('user:manage')" class="btn btn-primary btn-mini" @click="showCreateUser = !showCreateUser">
											{{ showCreateUser ? '收起' : '新建用户' }}
										</view>
									</view>
									<view v-if="showCreateUser" class="toolbar">
										<view class="fld flex1"><input class="fld-input sm" v-model="newAppUser.username" placeholder="用户名" placeholder-class="ph" /></view>
										<view class="fld flex1"><input class="fld-input sm" v-model="newAppUser.password" placeholder="密码（至少 6 位）" placeholder-class="ph" /></view>
										<view class="btn btn-primary btn-mini" @click="createAppUser">创建</view>
									</view>
									<view
										v-for="u in filteredUsers"
										:key="u.id"
										class="user-item"
										:class="{ on: selectedId === u.id }"
										@click="selectUser(u)"
									>
										<view class="avatar sm">{{ (u.nickname || u.username).slice(0, 1) }}</view>
										<view class="ui-main">
											<text class="ui-name">{{ u.nickname || u.username }}</text>
											<text class="ui-sub">{{ u.username }} · {{ u.device_count }} 台设备 · {{ u.memory_count }} 条记忆</text>
											<text class="ui-sub models">{{ u.model_names.join('、') || '暂无模型记忆' }}</text>
										</view>
										<text v-if="u.moderation_hits" class="pill danger">{{ u.moderation_hits }} 次边界</text>
									</view>
									<text v-if="!filteredUsers.length" class="empty">暂无用户</text>
								</view>
							</view>
						</view>

						<view class="col col-8">
							<view class="panel">
								<view class="panel-head">
									<text class="panel-title">{{ detail ? (detail.user.nickname + ' · 用户详情') : '用户详情' }}</text>
									<view v-if="detail" class="tabs">
										<view
											v-for="t in detailTabs"
											:key="t.key"
											class="tab"
											:class="{ on: detailTab === t.key }"
											@click="detailTab = t.key"
										>{{ t.label }}</view>
									</view>
								</view>

								<view v-if="!detail" class="panel-body">
									<text class="empty">请在左侧选择一个用户</text>
								</view>

								<!-- 概览 -->
								<view v-else-if="detailTab === 'overview'" class="panel-body">
									<view class="kv-grid">
										<view class="kv-item"><text class="kv-k">账号</text><text class="kv-v">{{ detail.user.username }}</text></view>
										<view class="kv-item"><text class="kv-k">昵称</text><text class="kv-v">{{ detail.user.nickname }}</text></view>
										<view class="kv-item"><text class="kv-k">注册时间</text><text class="kv-v">{{ detail.user.created_at || '—' }}</text></view>
										<view class="kv-item"><text class="kv-k">累计提问</text><text class="kv-v">{{ detail.profile.ask_count || 0 }} 次</text></view>
										<view class="kv-item"><text class="kv-k">绑定设备</text><text class="kv-v">{{ detail.devices.length }} 台</text></view>
										<view class="kv-item"><text class="kv-k">记忆条数</text><text class="kv-v">{{ detail.memories.length }} 条</text></view>
										<view class="kv-item"><text class="kv-k">边界命中</text><text class="kv-v">{{ detail.moderation.total }} 次</text></view>
										<view class="kv-item"><text class="kv-k">画像摘要</text><text class="kv-v">{{ detail.profile.summary }}</text></view>
									</view>

									<text class="sec-title">模型分布（该用户用过的模型与记忆条数）</text>
									<view v-for="m in detail.models" :key="m.model" class="bar-row">
										<text class="bar-k wide">{{ m.model }}</text>
										<view class="bar"><view class="bar-fill" :style="{ width: barWidth(m.count, maxDetailModel) }"></view></view>
										<text class="bar-v">{{ m.count }}</text>
									</view>
									<text v-if="!detail.models.length" class="empty">该用户暂无模型记忆</text>

									<view v-if="hasPerm('user:manage')" class="actions">
										<view class="btn btn-danger btn-mini" @click="deleteAppUser(detail.user)">注销该用户</view>
									</view>
								</view>

								<!-- 设备 -->
								<view v-else-if="detailTab === 'devices'" class="panel-body">
									<view v-for="d in detail.devices" :key="d.device_id" class="dev-card">
										<view class="dev-head">
											<text class="dev-name">{{ d.name || d.device_id }}</text>
											<text class="pill" :class="d.source === 'import' ? 'info' : ''">{{ d.source === 'import' ? 'txt 导入' : '手动绑定' }}</text>
											<text v-if="hasPerm('user:manage')" class="link danger" @click="unbindDevice(d)">解绑</text>
										</view>
										<view class="kv-row"><text class="kv-k">设备 ID</text><text class="kv-v mono">{{ d.device_id }}</text></view>
										<view class="kv-row"><text class="kv-k">产品 ID</text><text class="kv-v mono">{{ d.product_id || '—' }}</text></view>
										<view class="kv-row"><text class="kv-k">绑定时间</text><text class="kv-v">{{ d.bound_at || '—' }}</text></view>
										<view class="kv-row"><text class="kv-k">凭据</text><text class="kv-v mono">{{ d.has_credentials ? '已配置（脱敏）' : '未配置' }}</text></view>
										<view v-if="d.has_credentials" class="cred-box">
											<text v-for="(v, k) in d.credentials" :key="k" class="cred-line">{{ k }}：{{ v }}</text>
										</view>
									</view>
									<text v-if="!detail.devices.length" class="empty">该用户还没有绑定设备</text>
								</view>

								<!-- 记忆拆解 -->
								<view v-else-if="detailTab === 'memories'" class="panel-body">
									<view class="toolbar">
										<view class="fld flex1">
											<input class="fld-input sm" v-model="noteText" placeholder="给该用户补一条后台备注" placeholder-class="ph" />
										</view>
										<view v-if="hasPerm('memory:write')" class="btn btn-primary btn-mini" @click="addNote">补记备注</view>
									</view>
									<view v-for="m in detail.memories" :key="m.id" class="mem-card">
										<view class="mem-head">
											<text class="tag">{{ m.kind_label }}</text>
											<text class="tag model">{{ m.model }}</text>
											<text v-if="m.intent" class="tag ghost">{{ intentLabel(m.intent) }}</text>
											<text class="mem-ts">{{ m.ts }}</text>
											<text class="link" @click="toggleMem(m.id)">{{ expanded[m.id] ? '收起' : '拆解记录' }}</text>
											<text v-if="hasPerm('memory:write')" class="link danger" @click="deleteMemory(m)">删除</text>
										</view>
										<text class="mem-text">{{ m.text }}</text>
										<view v-if="expanded[m.id]" class="decompose">
											<decompose-block :data="m" />
										</view>
									</view>
									<text v-if="!detail.memories.length" class="empty">该用户暂无记忆</text>
								</view>

								<!-- 画像 -->
								<view v-else-if="detailTab === 'profile'" class="panel-body">
									<view class="kv-grid">
										<view class="kv-item"><text class="kv-k">称呼</text><text class="kv-v">{{ detail.profile.name || '未记录' }}</text></view>
										<view class="kv-item"><text class="kv-k">年龄</text><text class="kv-v">{{ detail.profile.age ? detail.profile.age + ' 岁' : '未知' }}</text></view>
										<view class="kv-item"><text class="kv-k">性别</text><text class="kv-v">{{ detail.profile.gender || '未记录' }}</text></view>
										<view class="kv-item"><text class="kv-k">地区</text><text class="kv-v">{{ detail.profile.region || '未记录' }}</text></view>
										<view class="kv-item"><text class="kv-k">方言</text><text class="kv-v">{{ detail.profile.dialect || '未记录' }}</text></view>
										<view class="kv-item"><text class="kv-k">慢病</text><text class="kv-v">{{ (detail.profile.conditions || []).join('、') || '无' }}</text></view>
										<view class="kv-item"><text class="kv-k">过敏源</text><text class="kv-v">{{ (detail.profile.allergies || []).join('、') || '无' }}</text></view>
										<view class="kv-item"><text class="kv-k">忌口</text><text class="kv-v">{{ (detail.profile.taboos || []).join('、') || '无' }}</text></view>
										<view class="kv-item"><text class="kv-k">关注话题</text><text class="kv-v">{{ (detail.profile.interests || []).join('、') || '无' }}</text></view>
									</view>
									<view class="toolbar top-gap">
										<view class="fld flex1">
											<input class="fld-input sm" v-model="profileForm.conditions" placeholder="慢病，逗号分隔" placeholder-class="ph" />
										</view>
										<view class="fld flex1">
											<input class="fld-input sm" v-model="profileForm.allergies" placeholder="过敏源，逗号分隔" placeholder-class="ph" />
										</view>
									</view>
									<view class="toolbar">
										<view class="fld flex1">
											<input class="fld-input sm" v-model="profileForm.taboos" placeholder="忌口，逗号分隔" placeholder-class="ph" />
										</view>
										<view class="fld flex1">
											<input class="fld-input sm" v-model="profileForm.interests" placeholder="关注话题，逗号分隔" placeholder-class="ph" />
										</view>
									</view>
									<view class="fld top-gap">
										<textarea class="fld-area" v-model="profileForm.notes" placeholder="备注" placeholder-class="ph" />
									</view>
									<view v-if="hasPerm('profile:write')" class="actions">
										<view class="btn btn-primary btn-mini" @click="saveProfile">保存画像</view>
									</view>
								</view>
							</view>
						</view>
					</view>
				</block>

				<!-- ============ 记忆与画像 ============ -->
				<block v-else-if="active === 'memories'">
					<view class="tabs sub-tabs">
						<view
							v-for="t in memTabs"
							:key="t.key"
							class="tab"
							:class="{ on: memTab === t.key }"
							@click="memTab = t.key"
						>{{ t.label }}</view>
					</view>

					<!-- 记忆浏览：跨用户 + 按模型/类型筛选，含拆解记录 -->
					<view v-if="memTab === 'browse'" class="grid">
						<view class="col col-8">
							<view class="panel">
								<view class="panel-head">
									<text class="panel-title">模型记忆与拆解记录（{{ memBrowser.count || 0 }}）</text>
									<text class="panel-act" @click="loadMemories">刷新</text>
								</view>
								<view class="panel-body">
									<view class="toolbar">
										<picker class="picker flex1" mode="selector" :range="userOptions" :value="userIndex" @change="onPickUser">
											<view class="fld-input sm picker-in">{{ userOptions[userIndex] }}</view>
										</picker>
										<picker class="picker flex1" mode="selector" :range="modelOptions" :value="modelIndex" @change="onPickModel">
											<view class="fld-input sm picker-in">{{ modelOptions[modelIndex] }}</view>
										</picker>
										<picker class="picker flex1" mode="selector" :range="kindOptions" :value="kindIndex" @change="onPickKind">
											<view class="fld-input sm picker-in">{{ kindOptions[kindIndex] }}</view>
										</picker>
									</view>

									<view v-for="m in memBrowser.memories" :key="m.id" class="mem-card">
										<view class="mem-head">
											<text class="tag">{{ m.kind_label }}</text>
											<text class="tag model">{{ m.model }}</text>
											<text v-if="m.intent" class="tag ghost">{{ intentLabel(m.intent) }}</text>
											<text class="tag owner">{{ m.owner }}</text>
											<text class="mem-ts">{{ m.ts }}</text>
											<text class="link" @click="toggleMem(m.id)">{{ expanded[m.id] ? '收起' : '拆解记录' }}</text>
										</view>
										<text class="mem-text">{{ m.text }}</text>
										<view v-if="expanded[m.id]" class="decompose">
											<decompose-block :data="m" />
										</view>
									</view>
									<text v-if="!memBrowser.memories.length" class="empty">暂无记忆记录</text>

									<!-- 分页 -->
									<view v-if="memTotal" class="pager">
										<text class="pager-info">共 {{ memTotal }} 条 · 当前显示 {{ memRange }}</text>
										<view class="pager-ops">
											<view class="pg-btn" :class="{ off: memPage <= 1 }" @click="goMemPage(memPage - 1)">上一页</view>
											<view
												v-for="p in memPageList"
												:key="p"
												class="pg-btn"
												:class="{ on: p === memPage }"
												@click="goMemPage(p)"
											>{{ p }}</view>
											<view class="pg-btn" :class="{ off: memPages && memPage >= memPages }" @click="goMemPage(memPage + 1)">下一页</view>
										</view>
										<picker class="picker size-picker" mode="selector" :range="memPageSizeOptions" :value="memPageSizeIndex" @change="onPickMemSize">
											<view class="fld-input sm picker-in">{{ memPageSizeOptions[memPageSizeIndex] }}</view>
										</picker>
									</view>
								</view>
							</view>
						</view>
						<view class="col col-4">
							<view class="panel">
								<view class="panel-head">
									<text class="panel-title">模型使用概览</text>
								</view>
								<view class="panel-body">
									<view v-for="m in modelPageRows" :key="m.model" class="model-card">
										<view class="mc-head">
											<text class="mc-name">{{ m.model }}</text>
											<text class="mc-count">{{ m.count }} 条</text>
										</view>
										<text class="mc-sub">{{ m.user_count }} 位用户使用</text>
										<view v-for="u in m.users" :key="u.name" class="mc-user">
											<text class="mc-un">{{ u.name }}</text>
											<text class="mc-uc">{{ u.count }}</text>
										</view>
									</view>
									<text v-if="!modelRows.length" class="empty">暂无模型数据</text>
									<view v-if="modelPages > 1" class="pager mini">
										<text class="pager-info">{{ modelPage }} / {{ modelPages }} 页</text>
										<view class="pager-ops">
											<view class="pg-btn" :class="{ off: modelPage <= 1 }" @click="goModelPage(modelPage - 1)">上一页</view>
											<view class="pg-btn" :class="{ off: modelPage >= modelPages }" @click="goModelPage(modelPage + 1)">下一页</view>
										</view>
									</view>
								</view>
							</view>
						</view>
					</view>

					<!-- 画像分析：慢病 / 话题 / 提问量分布（年龄段分布见概览） -->
					<view v-else class="grid">
						<view class="col col-6">
							<view class="panel">
								<view class="panel-head"><text class="panel-title">慢病分布</text></view>
								<view class="panel-body">
									<view v-for="(v, k) in stat.conditions" :key="k" class="bar-row">
										<text class="bar-k wide">{{ k }}</text>
										<view class="bar"><view class="bar-fill" :style="{ width: barWidth(v, maxCond) }"></view></view>
										<text class="bar-v">{{ v }}</text>
									</view>
									<text v-if="!Object.keys(stat.conditions || {}).length" class="empty">暂无数据</text>
								</view>
							</view>
						</view>
						<view class="col col-6">
							<view class="panel">
								<view class="panel-head"><text class="panel-title">话题分布</text></view>
								<view class="panel-body">
									<view v-for="(v, k) in stat.top_topics" :key="k" class="bar-row">
										<text class="bar-k wide">{{ k }}</text>
										<view class="bar"><view class="bar-fill alt" :style="{ width: barWidth(v, maxTopic) }"></view></view>
										<text class="bar-v">{{ v }}</text>
									</view>
									<text v-if="!Object.keys(stat.top_topics || {}).length" class="empty">暂无数据</text>
								</view>
							</view>
						</view>
						<view class="col col-12">
							<view class="panel">
								<view class="panel-head"><text class="panel-title">累计提问</text></view>
								<view class="panel-body">
									<view class="big-metric">
										<text class="big-num">{{ stat.total_asks || 0 }}</text>
										<text class="big-cap">次提问，覆盖 {{ stat.user_count || 0 }} 位用户</text>
									</view>
								</view>
							</view>
						</view>
					</view>
				</block>

				<!-- ============ 违禁词边界 ============ -->
				<block v-else-if="active === 'moderation'">
					<view class="grid">
						<view class="col col-6">
							<view class="panel">
								<view class="panel-head">
									<text class="panel-title">边界总开关</text>
									<switch :checked="policy.enabled" color="#30BAA1" @change="toggleEnabled" />
								</view>
								<view class="panel-body">
									<text class="hint-line">当前状态：{{ policy.enabled ? '已开启（命中即拦截）' : '已关闭（仅记录不拦截）' }}</text>
									<text class="sec-title">命中统计</text>
									<view class="kv-grid">
										<view class="kv-item"><text class="kv-k">累计命中</text><text class="kv-v">{{ modStats.total || 0 }} 次</text></view>
										<view class="kv-item"><text class="kv-k">输入拦截</text><text class="kv-v">{{ modStats.input_total || 0 }} 次</text></view>
										<view class="kv-item"><text class="kv-k">输出脱敏</text><text class="kv-v">{{ modStats.output_total || 0 }} 次</text></view>
										<view class="kv-item"><text class="kv-k">涉及用户</text><text class="kv-v">{{ Object.keys(modStats.by_user || {}).length }} 位</text></view>
									</view>
									<text class="sec-title">命中最多的词</text>
									<view v-for="w in modStats.top_words || []" :key="w.word" class="bar-row">
										<text class="bar-k wide">{{ w.word }}</text>
										<view class="bar"><view class="bar-fill danger-fill" :style="{ width: barWidth(w.count, maxWord) }"></view></view>
										<text class="bar-v">{{ w.count }}</text>
									</view>
									<text v-if="!(modStats.top_words || []).length" class="empty">暂无命中记录</text>
									<view class="actions">
										<view v-if="hasPerm('moderation:write')" class="btn btn-ghost btn-mini" @click="resetModStats">清空统计</view>
									</view>
								</view>
							</view>
						</view>

						<view class="col col-6">
							<view class="panel">
								<view class="panel-head"><text class="panel-title">边界回复文案</text></view>
								<view class="panel-body">
									<textarea class="fld-area" v-model="replyText" placeholder="命中边界时给老人的回复" placeholder-class="ph" />
									<view v-if="hasPerm('moderation:write')" class="actions">
										<view class="btn btn-primary btn-mini" @click="saveReply">保存文案</view>
									</view>
								</view>
							</view>
						</view>
					</view>

					<view class="grid">
						<view class="col col-4">
							<view class="panel">
								<view class="panel-head">
									<text class="panel-title">输入拦截词（{{ (policy.input_block || []).length }}）</text>
								</view>
								<view class="panel-body">
									<view class="chips">
										<view v-for="w in policy.input_block" :key="w" class="chip" @click="removeWord('input_block', w)">{{ w }} ✕</view>
									</view>
									<textarea class="fld-area sm" v-model="batch.input_block" placeholder="批量新增，每行一个" placeholder-class="ph" />
									<view v-if="hasPerm('moderation:write')" class="actions">
										<view class="btn btn-primary btn-mini" @click="addWords('input_block')">批量添加</view>
									</view>
								</view>
							</view>
						</view>
						<view class="col col-4">
							<view class="panel">
								<view class="panel-head">
									<text class="panel-title">输出脱敏词（{{ (policy.output_block || []).length }}）</text>
								</view>
								<view class="panel-body">
									<view class="chips">
										<view v-for="w in policy.output_block" :key="w" class="chip" @click="removeWord('output_block', w)">{{ w }} ✕</view>
									</view>
									<textarea class="fld-area sm" v-model="batch.output_block" placeholder="批量新增，每行一个" placeholder-class="ph" />
									<view v-if="hasPerm('moderation:write')" class="actions">
										<view class="btn btn-primary btn-mini" @click="addWords('output_block')">批量添加</view>
									</view>
								</view>
							</view>
						</view>
						<view class="col col-4">
							<view class="panel">
								<view class="panel-head">
									<text class="panel-title">敏感正则规则（{{ (policy.sensitive_patterns || []).length }}）</text>
								</view>
								<view class="panel-body">
									<view class="chips">
										<view v-for="w in policy.sensitive_patterns" :key="w" class="chip mono" @click="removeWord('sensitive_patterns', w)">{{ w }} ✕</view>
									</view>
									<textarea class="fld-area sm" v-model="batch.sensitive_patterns" placeholder="批量新增正则，每行一条" placeholder-class="ph" />
									<view v-if="hasPerm('moderation:write')" class="actions">
										<view class="btn btn-primary btn-mini" @click="addWords('sensitive_patterns')">批量添加</view>
									</view>
								</view>
							</view>
						</view>
					</view>
				</block>

				<!-- ============ 账号管理 ============ -->
				<block v-else-if="active === 'accounts'">
					<view class="grid">
						<view class="col col-6">
							<view class="panel">
								<view class="panel-head">
									<text class="panel-title">后台账号</text>
									<text class="panel-act" @click="loadAccounts">刷新</text>
								</view>
								<view class="panel-body">
									<view class="toolbar">
										<view class="fld flex1"><input class="fld-input sm" v-model="newUser.username" placeholder="用户名" placeholder-class="ph" /></view>
										<view class="fld flex1"><input class="fld-input sm" v-model="newUser.password" placeholder="密码" placeholder-class="ph" /></view>
									</view>
									<view class="toolbar">
										<picker class="picker flex1" mode="selector" :range="roleLabels" :value="roleIndex" @change="onPickRole">
											<view class="fld-input sm picker-in">{{ roleLabels[roleIndex] }}</view>
										</picker>
										<view class="btn btn-primary btn-mini" @click="createAdminUser">创建</view>
									</view>
									<view v-for="u in adminUsers" :key="u.username" class="row-item">
										<view class="avatar sm">{{ u.username.slice(0, 1) }}</view>
										<view class="ui-main">
											<text class="ui-name">{{ u.username }}</text>
											<text class="ui-sub">{{ u.role_label }}（{{ u.role }}）</text>
										</view>
										<picker class="picker role-picker" mode="selector" :range="roleLabels" @change="(e) => changeRole(u, e)">
											<view class="fld-input xs picker-in">{{ u.role_label }}</view>
										</picker>
										<view v-if="u.username !== 'admin'" class="link danger" @click="deleteAdminUser(u)">删除</view>
									</view>
								</view>
							</view>
						</view>

						<view class="col col-6">
							<view class="panel">
								<view class="panel-head">
									<text class="panel-title">小程序注册用户（{{ appUsers.length }}）</text>
									<text class="panel-act" @click="loadAccounts">刷新</text>
								</view>
								<view class="panel-body">
									<view class="toolbar">
										<view class="fld flex1"><input class="fld-input sm" v-model="newAppUser.username" placeholder="用户名" placeholder-class="ph" /></view>
										<view class="fld flex1"><input class="fld-input sm" v-model="newAppUser.password" placeholder="密码（至少 6 位）" placeholder-class="ph" /></view>
									</view>
									<view class="toolbar">
										<view class="fld flex1"><input class="fld-input sm" v-model="newAppUser.nickname" placeholder="昵称（选填）" placeholder-class="ph" /></view>
										<view class="btn btn-primary btn-mini" @click="createAppUser">创建用户</view>
									</view>
									<view v-for="u in appUsers" :key="u.id" class="row-item">
										<view class="avatar sm">{{ (u.nickname || u.username).slice(0, 1) }}</view>
										<view class="ui-main">
											<text class="ui-name">{{ u.nickname || u.username }}</text>
											<text class="ui-sub">账号 {{ u.username }} · {{ u.created_at || '注册时间未知' }}</text>
										</view>
										<view class="link danger" @click="deleteAppUser(u)">注销</view>
									</view>
									<text v-if="!appUsers.length" class="empty">暂无注册用户</text>
								</view>
							</view>
						</view>
					</view>
				</block>
			</view>
		</view>

		<!-- 页脚 -->
		<view class="footbar" :class="{ 'page-collapsed': collapsed }">
			<text class="foot-l">福禄寿管理后台 · 数据来自本机 Agent 服务</text>
		</view>
	</view>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue';
import adminApi, { setToken } from '../../utils/admin-api.js';
import { lineIcon } from '../../utils/line-icons.js';

const token = ref('');
const me = ref({ menus: [], permissions: [], role_label: '', username: '', role: '' });
const active = ref('');
const collapsed = ref(false);
const scrolled = ref(false);
// 墨水高亮块：记录当前指向的菜单序号
const inkIndex = ref(0);
const inkOn = ref(false);
const loading = ref(false);
const err = ref('');
const form = ref({ username: '', password: '' });
const keyword = ref('');

const overview = ref({ users: [], totals: {} });
const selectedId = ref('');
const detail = ref(null);
const detailTab = ref('overview');
const detailTabs = [
	{ key: 'overview', label: '概览' },
	{ key: 'devices', label: '设备' },
	{ key: 'memories', label: '记忆' },
	{ key: 'profile', label: '画像' },
];

const memBrowser = ref({ memories: [], stats: {}, models: [] });
const expanded = ref({});
const modelRows = ref([]);
const noteText = ref('');
const profileForm = ref({ conditions: '', allergies: '', taboos: '', interests: '', notes: '' });

const memFilter = ref({ user_id: '', model: '', kind: '' });
const userIndex = ref(0);
const modelIndex = ref(0);
const kindIndex = ref(0);

// 记忆浏览分页：服务端 limit/offset 分页，前端只渲染当前页
const MEM_PAGE_SIZES = [10, 20, 50];
const memPage = ref(1);
const memPageSize = ref(10);
const memPageSizeOptions = MEM_PAGE_SIZES.map((n) => n + ' 条/页');
const memPageSizeIndex = computed(() => Math.max(0, MEM_PAGE_SIZES.indexOf(memPageSize.value)));
const memTotal = computed(() => memBrowser.value.count || 0);
const memPages = computed(() => memBrowser.value.pages || 0);
/** 当前页显示的区间，如 “21-30” */
const memRange = computed(() => {
	const total = memTotal.value;
	if (!total) return '0';
	const start = (memPage.value - 1) * memPageSize.value + 1;
	const end = Math.min(memPage.value * memPageSize.value, total);
	return start + '-' + end;
});
/** 页码按钮：当前页附近最多 5 个 */
const memPageList = computed(() => {
	const pages = memPages.value;
	if (pages <= 1) return pages ? [1] : [];
	const cur = memPage.value;
	let end = Math.min(pages, cur + 2);
	const start = Math.max(1, end - 4);
	end = Math.min(pages, start + 4);
	const list = [];
	for (let i = start; i <= end; i++) list.push(i);
	return list;
});

// 模型使用概览：数据一次性取回，这里在前端按模型分页
const MODEL_PAGE_SIZE = 5;
const modelPage = ref(1);
const modelPages = computed(() => Math.ceil(modelRows.value.length / MODEL_PAGE_SIZE));
const modelPageRows = computed(() =>
	modelRows.value.slice((modelPage.value - 1) * MODEL_PAGE_SIZE, modelPage.value * MODEL_PAGE_SIZE)
);
function goModelPage(page) {
	const target = Number(page) || 1;
	if (target < 1 || target > modelPages.value) return;
	if (target === modelPage.value) return;
	modelPage.value = target;
}

// 「记忆与画像」视图内部子页：跨用户记忆浏览 / 画像分布分析
const memTab = ref('browse');
const memTabs = [
	{ key: 'browse', label: '记忆浏览' },
	{ key: 'analysis', label: '画像分析' },
];

const stat = ref({ user_count: 0, total_asks: 0, conditions: {}, top_topics: {}, age_bands: {} });

const policy = ref({ enabled: true, input_block: [], output_block: [], sensitive_patterns: [], boundary_reply: '' });
const modStats = ref({});
const replyText = ref('');
const batch = ref({ input_block: '', output_block: '', sensitive_patterns: '' });

const adminUsers = ref([]);
const appUsers = ref([]);
const newUser = ref({ username: '', password: '', role: 'user' });
const newAppUser = ref({ username: '', password: '', nickname: '' });
const roleIndex = ref(1);
// 后台只保留两种角色：超级管理员（全部权限）/ 普通用户（无后台权限）
const roleOptions = [
	{ value: 'super_admin', label: '超级管理员' },
	{ value: 'user', label: '普通用户' },
];
const showCreateUser = ref(false);

const INTENTS = {
	chat: '健康咨询',
	dialect: '方言对话',
	vision: '拍照识物',
	daily: '每日养生',
	blocked: '边界拒答',
};

const totals = computed(() => overview.value.totals || {});
const currentLabel = computed(() => {
	const m = me.value.menus.find((x) => x.key === active.value);
	return m ? m.label : '概览';
});
const menuLabels = computed(() => me.value.menus.map((m) => m.label).join('、'));
const filteredUsers = computed(() => {
	const kw = (keyword.value || '').trim().toLowerCase();
	if (!kw) return overview.value.users;
	return overview.value.users.filter(
		(u) =>
			(u.nickname || '').toLowerCase().includes(kw) ||
			(u.username || '').toLowerCase().includes(kw)
	);
});
const userOptions = computed(() => ['全部用户'].concat(overview.value.users.map((u) => u.nickname || u.username)));
const modelOptions = computed(() => ['全部模型'].concat((memBrowser.value.models || []).map((m) => m.model)));
const kindOptions = computed(() => ['全部类型'].concat(Object.keys(memBrowser.value.stats?.by_kind_label || {})));
const roleLabels = roleOptions.map((r) => r.label);

const maxAge = computed(() => Math.max(1, ...Object.values(stat.value.age_bands || {})));
const maxCond = computed(() => Math.max(1, ...Object.values(stat.value.conditions || {})));
const maxTopic = computed(() => Math.max(1, ...Object.values(stat.value.top_topics || {})));
const maxWord = computed(() => Math.max(1, ...(modStats.value.top_words || []).map((w) => w.count)));
const maxDetailModel = computed(() =>
	Math.max(1, ...(detail.value?.models || []).map((m) => m.count))
);

function barWidth(v, max) {
	return Math.round((v / (max || 1)) * 100) + '%';
}

/** 年龄段配色：<60 青绿 / 60-69 蓝 / 70-79 橙 / 80+ 红 / 未知 灰 */
const AGE_BAND_CLASS = { '<60': 'b1', '60-69': 'b2', '70-79': 'b3', '80+': 'b4', '未知': 'b5' };
function ageBandClass(key) {
	return AGE_BAND_CLASS[key] || 'b5';
}

/* ------------------------------------------------------------------ 墨水导航 */
const MENU_ITEM_HEIGHT = 42;
const MENU_LIST_PADDING = 10;

/** 墨水高亮块位置：菜单项序号 → 像素偏移 */
const inkStyle = computed(() => ({
	transform: `translateY(${MENU_LIST_PADDING + inkIndex.value * MENU_ITEM_HEIGHT}px)`,
}));
/** 拖尾墨点：位移略高、过渡更慢，形成墨水拖尾 */
const inkDropStyle = computed(() => ({
	transform: `translateY(${MENU_LIST_PADDING + inkIndex.value * MENU_ITEM_HEIGHT - 4}px)`,
}));

function onMenuEnter(index) {
	inkIndex.value = index;
	inkOn.value = true;
}

function intentLabel(intent) {
	return INTENTS[intent] || intent;
}

function hasPerm(p) {
	return me.value.permissions.includes(p);
}

/* ------------------------------------------------------------------ 消息气泡 */
const notif = ref({ items: [], unread: 0, total: 0, read_at: '' });
const notifOpen = ref(false);

const FIELD_LABEL = {
	input_block: '输入拦截',
	output_block: '输出拦截',
	sensitive_patterns: '敏感表达',
};

function fieldLabel(field) {
	return FIELD_LABEL[field] || field || '命中';
}

/** 拉取最近命中流水与未读数量 */
async function loadNotif() {
	if (!hasPerm('moderation:read')) return;
	const r = await adminApi.notifications();
	if (r.status === 200 && r.data.code === 0) {
		notif.value = r.data.notifications || { items: [], unread: 0, total: 0, read_at: '' };
	}
}

/** 点击铃铛：展开/收起气泡；关闭时才算「已读」，未读项在列表里高亮 */
async function toggleNotif() {
	if (notifOpen.value) {
		await closeNotif();
		return;
	}
	notifOpen.value = true;
	await loadNotif();
}

/** 关闭气泡：同时把当前命中标记为已读，角标清零 */
async function closeNotif() {
	notifOpen.value = false;
	await markNotifRead();
}

/** 全部已读：角标清零 */
async function markNotifRead() {
	if (!hasPerm('moderation:read')) return;
	const r = await adminApi.readNotifications();
	if (r.status === 200 && r.data.code === 0) {
		notif.value = r.data.notifications || notif.value;
	}
}

let notifTimer = null;

/** 轮询未读提醒：出现新的边界命中就自动弹出气泡 */
function startNotifWatch() {
	stopNotifWatch();
	if (!hasPerm('moderation:read')) return;
	notifTimer = setInterval(async () => {
		if (notifOpen.value) return; // 气泡已打开，不用重复弹
		const r = await adminApi.notifications();
		if (r.status === 200 && r.data.code === 0) {
			notif.value = r.data.notifications || notif.value;
			if ((notif.value.unread || 0) > 0) notifOpen.value = true;
		}
	}, 10000);
}

function stopNotifWatch() {
	if (notifTimer) {
		clearInterval(notifTimer);
		notifTimer = null;
	}
}

function toast(title, icon) {
	uni.showToast({ title: title || '', icon: icon || 'none' });
}

/* ------------------------------------------------------------------ 登录 */
async function doLogin() {
	err.value = '';
	if (!form.value.username || !form.value.password) {
		err.value = '请输入账号和密码';
		return;
	}
	loading.value = true;
	const r = await adminApi.login(form.value.username.trim(), form.value.password);
	loading.value = false;
	if (r.status === 200 && r.data.code === 0) {
		setToken(r.data.token);
		token.value = r.data.token;
		me.value = {
			menus: r.data.menus || [],
			permissions: r.data.permissions || [],
			role_label: r.data.role_label || '',
			role: r.data.role || '',
			username: r.data.username || '',
		};
		active.value = me.value.menus.length ? me.value.menus[0].key : '';
		loadAll();
		// 登录后如果有未读的边界命中，直接弹出消息气泡提示
		await loadNotif();
		if (notif.value.unread > 0) notifOpen.value = true;
		// 常驻轮询：后续出现新的边界命中会自动弹气泡
		startNotifWatch();
	} else {
		err.value = r.data.detail || '登录失败';
	}
}

async function doLogout() {
	await adminApi.logout();
	stopNotifWatch();
	setToken('');
	token.value = '';
	active.value = '';
	notif.value = { items: [], unread: 0, total: 0, read_at: '' };
	notifOpen.value = false;
	me.value = { menus: [], permissions: [], role_label: '', username: '', role: '' };
}

/* ------------------------------------------------------------------ 加载 */
async function loadAll() {
	if (!token.value) return;
	if (hasPerm('user:read')) await loadOverview();
	if (hasPerm('memory:read')) {
		await loadMemories();
		await loadModels();
	}
	if (hasPerm('analytics:read')) await loadAnalytics();
	if (hasPerm('moderation:read')) {
		await loadModeration();
		await loadModStats();
		await loadNotif();
	}
	if (hasPerm('user:manage')) await loadAccounts();
}

async function loadOverview() {
	const r = await adminApi.overview();
	if (r.status === 200) overview.value = r.data;
}

async function loadUserDetail(id) {
	const r = await adminApi.userDetail(id);
	if (r.status === 200) {
		detail.value = r.data;
		const p = r.data.profile || {};
		profileForm.value = {
			conditions: (p.conditions || []).join('、'),
			allergies: (p.allergies || []).join('、'),
			taboos: (p.taboos || []).join('、'),
			interests: (p.interests || []).join('、'),
			notes: p.notes || '',
		};
	}
}

async function loadMemories() {
	const r = await adminApi.memories({
		user_id: memFilter.value.user_id,
		model: memFilter.value.model,
		kind: memFilter.value.kind,
		limit: memPageSize.value,
		offset: (memPage.value - 1) * memPageSize.value,
	});
	if (r.status === 200) {
		memBrowser.value = r.data;
		// 后端做了越界兜底，这里同步前端页码，避免停在空页
		const pages = memBrowser.value.pages || 0;
		if (pages && memPage.value > pages) memPage.value = pages;
	}
}

async function loadModels() {
	const r = await adminApi.models();
	if (r.status === 200) modelRows.value = r.data.models || [];
}

async function loadAnalytics() {
	const r = await adminApi.analytics();
	if (r.status === 200) stat.value = r.data;
}

async function loadModeration() {
	const r = await adminApi.moderation();
	if (r.status === 200) {
		policy.value = r.data.policy;
		replyText.value = r.data.policy.boundary_reply || '';
	}
}

async function loadModStats() {
	const r = await adminApi.moderationStats();
	if (r.status === 200) modStats.value = r.data.stats || {};
}

async function loadAccounts() {
	const a = await adminApi.adminUsers();
	if (a.status === 200) adminUsers.value = a.data.users || [];
	const b = await adminApi.appUsers();
	if (b.status === 200) appUsers.value = b.data.users || [];
}

/* ------------------------------------------------------------------ 用户 */
async function selectUser(u) {
	selectedId.value = u.id;
	detailTab.value = 'overview';
	detail.value = null;
	await loadUserDetail(u.id);
}

async function deleteAppUser(u) {
	uni.showModal({
		title: '注销用户',
		content: `确定注销「${u.nickname || u.username}」吗？将同时删除其长期记忆与画像。`,
		confirmText: '注销',
		confirmColor: '#DD5959',
		success: async (res) => {
			if (!res.confirm) return;
			const r = await adminApi.deleteAppUser(u.id, true);
			if (r.status === 200) {
				toast('已注销', 'success');
				if (selectedId.value === u.id) {
					selectedId.value = '';
					detail.value = null;
				}
				await loadOverview();
				await loadAccounts();
			} else {
				toast(r.data.detail || '注销失败');
			}
		},
	});
}

async function unbindDevice(d) {
	uni.showModal({
		title: '解绑设备',
		content: `确定解绑「${d.name || d.device_id}」吗？`,
		confirmText: '解绑',
		confirmColor: '#DD5959',
		success: async (res) => {
			if (!res.confirm) return;
			const r = await adminApi.unbindDevice(selectedId.value, d.device_id);
			if (r.status === 200) {
				toast('已解绑', 'success');
				await loadUserDetail(selectedId.value);
				await loadOverview();
			} else {
				toast(r.data.detail || '解绑失败');
			}
		},
	});
}

async function saveProfile() {
	if (!detail.value) return;
	const split = (s) =>
		String(s || '')
			.split(/[、,，\s]+/)
			.map((x) => x.trim())
			.filter(Boolean);
	const patch = {
		conditions: split(profileForm.value.conditions),
		allergies: split(profileForm.value.allergies),
		taboos: split(profileForm.value.taboos),
		interests: split(profileForm.value.interests),
		notes: profileForm.value.notes,
	};
	const r = await adminApi.updateProfile(selectedId.value, patch);
	if (r.status === 200) {
		toast('画像已保存', 'success');
		await loadUserDetail(selectedId.value);
		await loadOverview();
	} else {
		toast(r.data.detail || '保存失败');
	}
}

async function addNote() {
	const text = (noteText.value || '').trim();
	if (!text) {
		toast('请输入备注内容');
		return;
	}
	const r = await adminApi.addNote(selectedId.value, text);
	if (r.status === 200) {
		toast('备注已添加', 'success');
		noteText.value = '';
		await loadUserDetail(selectedId.value);
		await loadMemories();
	} else {
		toast(r.data.detail || '添加失败');
	}
}

async function deleteMemory(m) {
	uni.showModal({
		title: '删除记忆',
		content: '确定删除这条记忆吗？该操作不可撤销。',
		confirmText: '删除',
		confirmColor: '#DD5959',
		success: async (res) => {
			if (!res.confirm) return;
			const r = await adminApi.deleteMemory(selectedId.value, m.id);
			if (r.status === 200) {
				toast('已删除', 'success');
				await loadUserDetail(selectedId.value);
				await loadMemories();
			} else {
				toast(r.data.detail || '删除失败');
			}
		},
	});
}

function toggleMem(id) {
	expanded.value = { ...expanded.value, [id]: !expanded.value[id] };
}

/* ------------------------------------------------------------------ 记忆筛选 */
function onPickUser(e) {
	userIndex.value = Number(e.detail.value);
	memFilter.value.user_id = userIndex.value === 0 ? '' : (overview.value.users[userIndex.value - 1] || {}).id;
	memPage.value = 1;
	loadMemories();
}

function onPickModel(e) {
	modelIndex.value = Number(e.detail.value);
	memFilter.value.model = modelIndex.value === 0 ? '' : (memBrowser.value.models[modelIndex.value - 1] || {}).model;
	memPage.value = 1;
	loadMemories();
}

function onPickKind(e) {
	kindIndex.value = Number(e.detail.value);
	const label = kindOptions.value[kindIndex.value];
	memFilter.value.kind = '';
	if (label && label !== '全部类型') {
		const hit = (memBrowser.value.stats?.by_kind_label || {})[label];
		void hit;
		// 类型用的是中文标签，反查 key
		const keyMap = {
			问答记忆: 'qa',
			画像快照: 'profile_snapshot',
			事实记忆: 'fact',
			后台备注: 'admin_note',
		};
		memFilter.value.kind = keyMap[label] || '';
	}
	memPage.value = 1;
	loadMemories();
}

function goMemAnalysis() {
	active.value = 'memories';
	memTab.value = 'analysis';
}

/* ------------------------------------------------------------------ 记忆分页 */
function goMemPage(page) {
	const pages = memPages.value;
	const target = Number(page) || 1;
	if (target < 1 || (pages && target > pages)) return;
	if (target === memPage.value) return;
	memPage.value = target;
	loadMemories();
}

function onPickMemSize(e) {
	const idx = Number(e.detail.value);
	memPageSize.value = MEM_PAGE_SIZES[idx] || 10;
	memPage.value = 1;
	loadMemories();
}

/* ------------------------------------------------------------------ 违禁词 */
async function toggleEnabled(e) {
	const r = await adminApi.setEnabled(e.detail.value);
	if (r.status === 200) policy.value = r.data.policy;
}

async function addWords(field) {
	const words = String(batch.value[field] || '')
		.split(/[\n,，、\s]+/)
		.map((x) => x.trim())
		.filter(Boolean);
	if (!words.length) {
		toast('请输入要添加的词');
		return;
	}
	const r = await adminApi.addWords(field, words);
	if (r.status === 200) {
		policy.value = r.data.policy;
		batch.value[field] = '';
		toast('已添加 ' + words.length + ' 个', 'success');
	} else {
		toast(r.data.detail || '添加失败');
	}
}

async function removeWord(field, word) {
	const r = await adminApi.removeWords(field, [word]);
	if (r.status === 200) policy.value = r.data.policy;
	else toast(r.data.detail || '删除失败');
}

async function saveReply() {
	const r = await adminApi.setReply(replyText.value);
	if (r.status === 200) {
		policy.value = r.data.policy;
		toast('已保存', 'success');
	}
}

async function resetModStats() {
	uni.showModal({
		title: '清空统计',
		content: '确定清空违禁词命中统计吗？',
		confirmText: '清空',
		success: async (res) => {
			if (!res.confirm) return;
			const r = await adminApi.resetModerationStats();
			if (r.status === 200) {
				modStats.value = r.data.stats;
				await loadNotif();
				toast('已清空', 'success');
			}
		},
	});
}

/* ------------------------------------------------------------------ 账号 */
function onPickRole(e) {
	roleIndex.value = Number(e.detail.value);
	newUser.value.role = roleOptions[roleIndex.value].value;
}

async function createAdminUser() {
	if (!newUser.value.username || !newUser.value.password) {
		toast('请填写账号密码');
		return;
	}
	const r = await adminApi.createAdminUser(newUser.value);
	if (r.status === 200) {
		toast('已创建', 'success');
		newUser.value = { username: '', password: '', role: 'user' };
		await loadAccounts();
	} else toast(r.data.detail || '创建失败');
}

async function changeRole(u, e) {
	const role = roleOptions[Number(e.detail.value)].value;
	const r = await adminApi.setAdminRole(u.username, role);
	if (r.status === 200) {
		toast('角色已更新', 'success');
		await loadAccounts();
	} else toast(r.data.detail || '更新失败');
}

async function deleteAdminUser(u) {
	uni.showModal({
		title: '删除后台账号',
		content: `确定删除「${u.username}」吗？`,
		confirmText: '删除',
		confirmColor: '#DD5959',
		success: async (res) => {
			if (!res.confirm) return;
			const r = await adminApi.deleteAdminUser(u.username);
			if (r.status === 200) {
				toast('已删除', 'success');
				await loadAccounts();
			} else toast(r.data.detail || '删除失败');
		},
	});
}

async function createAppUser() {
	const { username, password } = newAppUser.value;
	if (!username.trim() || !password) {
		toast('请填写用户名和密码');
		return;
	}
	const r = await adminApi.createAppUser(newAppUser.value);
	if (r.status === 200) {
		toast('已创建', 'success');
		newAppUser.value = { username: '', password: '', nickname: '' };
		await loadAccounts();
		await loadOverview();
	} else toast(r.data.detail || '创建失败');
}

/* ------------------------------------------------------------------ 其它 */
function goModeration() {
	if (hasPerm('moderation:read')) active.value = 'moderation';
}

function onPageScroll(e) {
	scrolled.value = e.scrollTop > 50;
}

onMounted(() => {
	uni.onPageScroll(onPageScroll);
});

onUnmounted(() => {
	stopNotifWatch();
	if (uni.offPageScroll) uni.offPageScroll(onPageScroll);
});
</script>

<style lang="scss" scoped>
/* ============ 配色（与前台一致：青绿 #30BAA1 / 橙 #FF7443 / 蓝 #2A82E4 / 红 #DD5959） ============ */
.page, .console {
	--primary: #30BAA1;
	--primary-dark: #26a08a;
	--primary-soft: #d8f2ed;
	--accent: #FF7443;
	--info: #2A82E4;
	--neutral: #586d73;
	--danger: #DD5959;
	--bg: #f3f4f4;
	--panel: #ffffff;
	--text: #586d73;
	--help: #949494;
	--border: #d6d6d6;
	--sidebar: #1C2B36;
}

/* ============ 登录 ============ */
.auth {
	min-height: 100vh;
	background: linear-gradient(140deg, #30BAA1 0%, #2A82E4 100%);
	display: flex;
	align-items: center;
	justify-content: center;
	padding: 24px;
	box-sizing: border-box;
}
.auth-panel {
	width: 380px;
	max-width: 100%;
	background: #fff;
	border: 1px solid rgba(48, 186, 161, 0.55);
	border-radius: 8px;
	padding: 32px;
	box-shadow: 0 18px 48px rgba(28, 43, 54, 0.28);
	display: flex;
	flex-direction: column;
}
.auth-brand { display: flex; align-items: baseline; margin-bottom: 6px; }
.brand-pre { color: #30BAA1; font-size: 26px; font-weight: 700; }
.brand-suf { color: #1C2B36; font-size: 26px; font-weight: 700; }
.auth-sub { font-size: 13px; color: #949494; margin-bottom: 22px; }
.auth-err { font-size: 13px; color: #DD5959; margin-top: 12px; text-align: center; }
.auth-hint { font-size: 12px; color: #949494; margin-top: 16px; text-align: center; }

/* ============ 无后台权限 ============ */
.noperm {
	min-height: 100vh;
	background: linear-gradient(140deg, #30BAA1 0%, #2A82E4 100%);
	display: flex;
	align-items: center;
	justify-content: center;
	padding: 24px;
	box-sizing: border-box;
}
.noperm-card {
	width: 420px;
	max-width: 100%;
	background: #fff;
	border: 1px solid rgba(48, 186, 161, 0.55);
	border-radius: 8px;
	padding: 32px;
	box-shadow: 0 18px 48px rgba(28, 43, 54, 0.28);
	display: flex;
	flex-direction: column;
}
.noperm-title { font-size: 19px; font-weight: 700; color: #1C2B36; margin-bottom: 14px; }
.noperm-line { font-size: 13px; color: #586d73; line-height: 1.9; }
.noperm-btn { margin-top: 22px; }

/* ============ 框架 ============ */
.console { min-height: 100vh; background: #f3f4f4; color: #586d73; font-size: 14px; }
.topbar {
	position: fixed;
	top: 0; left: 0; right: 0;
	height: 66px;
	background: #1C2B36;
	display: flex;
	align-items: center;
	padding: 0 32px 0 24px;
	box-sizing: border-box;
	z-index: 30;
	box-shadow: 0 2px 8px rgba(0, 0, 0, 0.12);
}
.brand { display: flex; align-items: baseline; cursor: pointer; }
.topbar .brand-pre { color: #30BAA1; font-size: 20px; font-weight: 700; }
.topbar .brand-suf { color: #fff; font-size: 20px; font-weight: 700; margin-left: 2px; }
.hamburger { width: 30px; display: flex; flex-direction: column; justify-content: center; gap: 4px; margin: 0 14px; }
.ham-line { display: block; width: 18px; height: 2px; background: #fff; border-radius: 2px; }
.search {
	flex: 1;
	max-width: 360px;
	height: 36px;
	background: rgba(255, 255, 255, 0.1);
	border-radius: 18px;
	display: flex;
	align-items: center;
	padding: 0 14px;
}
.search-icon {
	width: 14px;
	height: 14px;
	margin-right: 8px;
	flex-shrink: 0;
	color: #ffffff;
	background-repeat: no-repeat;
	background-position: center;
	background-size: contain;
}
.search-input { flex: 1; font-size: 13px; color: #fff; }
.search-input .ph { color: rgba(255, 255, 255, 0.45); }
.top-right { margin-left: auto; display: flex; align-items: center; gap: 12px; }
.top-btn { position: relative; width: 34px; height: 34px; display: flex; align-items: center; justify-content: center; }
.top-ic {
	width: 18px;
	height: 18px;
	color: #ffffff;
	background-repeat: no-repeat;
	background-position: center;
	background-size: contain;
}
.badge {
	position: absolute; top: 0; right: -2px;
	background: #DD5959; color: #fff;
	font-size: 10px; line-height: 14px; min-width: 15px;
	text-align: center; border-radius: 8px; padding: 0 4px;
}
/* 消息气泡：最近边界命中（打开即标记已读，角标清零） */
.notif-mask { position: fixed; left: 0; top: 66px; right: 0; bottom: 0; z-index: 31; }
.notif-panel {
	position: absolute; top: 58px; right: 20px; width: 340px; max-height: 420px;
	background: #fff; border-radius: 6px; z-index: 32;
	box-shadow: 0 10px 28px rgba(28, 43, 54, 0.22);
	display: flex; flex-direction: column; overflow: hidden;
}
.notif-head { display: flex; align-items: center; padding: 12px 14px; border-bottom: 1px solid #f0f0f0; }
.notif-title { font-size: 14px; font-weight: 700; color: #333; }
.notif-ops { margin-left: auto; display: flex; align-items: center; gap: 12px; }
.notif-close { font-size: 15px; color: #999; padding: 0 4px; }
.notif-list { overflow-y: auto; max-height: 320px; }
.notif-item { padding: 10px 14px; border-bottom: 1px dashed #f2f2f2; }
.notif-item.unread { background: #f4fcfa; }
.notif-row { display: flex; align-items: center; gap: 8px; }
.notif-user { font-size: 13px; font-weight: 600; color: #333; }
.notif-field { font-size: 11px; padding: 1px 6px; border-radius: 8px; background: #eaf4ff; color: #2A82E4; }
.notif-field.input_block { background: #fdeaea; color: #DD5959; }
.notif-field.output_block { background: #fff2e8; color: #FF7443; }
.notif-ts { margin-left: auto; font-size: 11px; color: #aaa; }
.notif-word { display: block; margin-top: 4px; font-size: 12px; color: #586d73; word-break: break-all; }
.notif-foot { padding: 10px 14px; border-top: 1px solid #f0f0f0; text-align: right; }
.avatar {
	width: 36px; height: 36px; border-radius: 50%;
	background: linear-gradient(145deg, #30BAA1, #2A82E4);
	color: #fff; font-size: 14px; font-weight: 700;
	display: flex; align-items: center; justify-content: center;
}
.avatar.sm { width: 32px; height: 32px; font-size: 13px; }
.who { display: flex; flex-direction: column; line-height: 1.2; }
.who-name { color: #fff; font-size: 13px; }
.who-role { color: rgba(255, 255, 255, 0.55); font-size: 11px; }

.sidebar {
	position: fixed;
	top: 66px; left: 0; bottom: 0;
	width: 180px;
	background: #1C2B36;
	display: flex;
	flex-direction: column;
	z-index: 20;
	transition: width 0.25s ease;
	overflow: hidden;
}
.sidebar.collapsed { width: 50px; }
.menu-list { flex: 1; overflow-y: auto; padding: 10px 0; position: relative; }
/* 墨水高亮块：跟随鼠标在菜单项之间平滑移动 */
.menu-ink {
	position: absolute;
	left: 6px;
	right: 6px;
	top: 0;
	height: 42px;
	border-radius: 21px;
	background: linear-gradient(90deg, rgba(48, 186, 161, 0.38), rgba(42, 130, 228, 0.16));
	box-shadow: 0 8px 22px rgba(48, 186, 161, 0.16);
	opacity: 0;
	transform: translateY(0);
	transition: transform 0.42s cubic-bezier(0.22, 1, 0.36, 1), opacity 0.22s ease-out;
	pointer-events: none;
}
.menu-ink.on { opacity: 1; }
/* 墨水拖尾：过渡更慢、带模糊，像墨滴拖着走 */
.ink-drop {
	position: absolute;
	left: 16px;
	top: 0;
	width: 30px;
	height: 30px;
	margin-top: 6px;
	border-radius: 50%;
	background: rgba(48, 186, 161, 0.3);
	filter: blur(7px);
	opacity: 0;
	transform: translateY(0);
	transition: transform 0.62s cubic-bezier(0.34, 1.28, 0.64, 1), opacity 0.3s ease-out;
	pointer-events: none;
}
.ink-drop.on { opacity: 1; }
.menu {
	height: 42px;
	display: flex;
	align-items: center;
	padding-left: 18px;
	color: rgba(255, 255, 255, 0.72);
	font-size: 13px;
	cursor: pointer;
	transition: background 0.2s ease-out, color 0.2s ease-out;
	position: relative;
	z-index: 1;
}
.menu-ic {
	width: 16px;
	height: 16px;
	flex-shrink: 0;
	margin-right: 18px;
	color: #ffffff;
	background-repeat: no-repeat;
	background-position: center;
	background-size: contain;
}
.menu-tx { white-space: nowrap; }
.menu.active { background: #30BAA1; color: #fff; }
.sidebar.collapsed .menu-tx { display: none; }
.sidebar.collapsed .menu { padding-left: 0; justify-content: center; }
.sidebar.collapsed .menu-ic { margin-right: 0; }
.side-foot {
	padding: 12px 18px;
	border-top: 1px solid rgba(255, 255, 255, 0.08);
	display: flex;
	flex-direction: column;
}
.side-role { color: #fff; font-size: 12px; }
.side-perm { color: rgba(255, 255, 255, 0.45); font-size: 11px; }
.sidebar.collapsed .side-foot { display: none; }

.page { margin-left: 180px; padding-top: 66px; padding-bottom: 34px; min-height: 100vh; transition: margin-left 0.25s ease; }
.page.page-collapsed { margin-left: 50px; }
.page-head { padding: 20px 32px 4px 40px; }
.page-title { font-size: 24px; font-weight: 700; color: #1C2B36; }
.crumb { margin-top: 6px; font-size: 12px; color: #949494; }
.crumb-sep { margin: 0 6px; }
.crumb-cur { color: #30BAA1; }
.content { padding: 8px 32px 8px 40px; }

.footbar {
	position: fixed;
	left: 180px; right: 0; bottom: 0;
	height: 34px;
	background: #fff;
	border-top: 1px solid #d6d6d6;
	display: flex;
	align-items: center;
	justify-content: space-between;
	padding: 0 32px 0 40px;
	font-size: 12px;
	color: #949494;
	z-index: 15;
	transition: left 0.25s ease;
}
.footbar.page-collapsed { left: 50px; }

/* ============ 栅格与面板 ============ */
.grid { display: flex; flex-wrap: wrap; margin: 0 -10px 10px; }
.col { padding: 0 10px 10px; box-sizing: border-box; }
.col-3 { width: 25%; }
.col-4 { width: 33.3333%; }
.col-6 { width: 50%; }
.col-8 { width: 66.6666%; }
.col-12 { width: 100%; }
.panel {
	background: #fff;
	border: 1px solid #d6d6d6;
	border-radius: 4px;
	margin-bottom: 0;
	overflow: hidden;
}
.panel-head {
	height: 42px;
	padding: 0 16px;
	display: flex;
	align-items: center;
	border-bottom: 1px solid #eee;
}
.panel-title { font-size: 14px; font-weight: 700; color: #1C2B36; }
.panel-sub { font-size: 12px; color: #949494; margin-left: 12px; }
.panel-act { margin-left: auto; font-size: 12px; color: #30BAA1; }
.panel-body { padding: 16px; }
.sec-title { display: block; font-size: 13px; font-weight: 700; color: #586d73; margin: 16px 0 8px; }
.empty { display: block; font-size: 13px; color: #949494; padding: 12px 0; }
.hint-line { font-size: 13px; color: #586d73; }

/* ============ 指标卡 ============ */
.stat-card { padding: 16px; position: relative; overflow: hidden; }
/* 左侧色条 + 圆点，四个指标各用一种主色做可视化 */
.stat-card::before {
	content: '';
	position: absolute; left: 0; top: 0; bottom: 0; width: 4px;
	background: #30BAA1;
}
.stat-card.teal::before { background: #30BAA1; }
.stat-card.blue::before { background: #2A82E4; }
.stat-card.orange::before { background: #FF7443; }
.stat-card.red::before { background: #DD5959; }
.stat-head { display: flex; align-items: center; gap: 8px; }
.stat-dot { width: 8px; height: 8px; border-radius: 50%; background: #30BAA1; flex-shrink: 0; }
.stat-card.blue .stat-dot { background: #2A82E4; }
.stat-card.orange .stat-dot { background: #FF7443; }
.stat-card.red .stat-dot { background: #DD5959; }
.stat-cap { font-size: 13px; color: #949494; }
.stat-num { font-size: 30px; font-weight: 700; color: #30BAA1; margin: 6px 0 2px; }
.stat-card.blue .stat-num { color: #2A82E4; }
.stat-card.orange .stat-num { color: #FF7443; }
.stat-card.red .stat-num { color: #DD5959; }
.danger-num { color: #DD5959; }
.stat-sub { font-size: 12px; color: #949494; }
.big-metric { display: flex; flex-direction: column; }
.big-num { font-size: 34px; font-weight: 700; color: #30BAA1; }
.big-cap { font-size: 13px; color: #949494; margin-top: 4px; }

/* ============ 通用元素 ============ */
.btn {
	height: 34px;
	line-height: 34px;
	padding: 0 16px;
	border-radius: 4px;
	font-size: 13px;
	text-align: center;
	color: #fff;
	background: #586d73;
}
.btn-primary { background: #30BAA1; }
.btn-danger { background: #DD5959; }
.btn-ghost { background: transparent; color: #fff; border: 1px solid rgba(255, 255, 255, 0.35); }
.panel .btn-ghost { color: #586d73; border-color: #d6d6d6; }
.btn-mini { height: 30px; line-height: 30px; padding: 0 12px; font-size: 12px; }
.btn-block {height: 40px; line-height: 40px; margin-top: 6px; }
.btn.disabled { opacity: 0.6; }
.link { font-size: 12px; color: #30BAA1; margin-left: 10px; }
.link.danger { color: #DD5959; }
.fld { background: #fff; border: 1px solid #d6d6d6; border-radius: 4px; margin-bottom: 10px; }
.fld-input { height: 36px; padding: 0 12px; font-size: 13px; color: #586d73; width: 100%; box-sizing: border-box; }
.fld-input.sm { height: 32px; font-size: 12px; }
.fld-input.xs { height: 26px; font-size: 11px; padding: 0 8px; }
.fld-area {
	width: 100%;
	min-height: 88px;
	border: 1px solid #d6d6d6;
	border-radius: 4px;
	padding: 10px 12px;
	font-size: 13px;
	box-sizing: border-box;
	background: #fff;
}
.fld-area.sm { min-height: 64px; }
.flex1 { flex: 1; }
.top-gap { margin-top: 10px; }
.toolbar { display: flex; gap: 10px; align-items: center; margin-bottom: 12px; }
.toolbar .fld { margin-bottom: 0; flex: 1; }
.actions { display: flex; gap: 10px; margin-top: 14px; }
.ph { color: #b5b5b5; }
.mono { font-family: Consolas, Monaco, monospace; font-size: 12px; }

/* ============ 列表 ============ */
.user-item, .row-item {
	display: flex;
	align-items: center;
	gap: 10px;
	padding: 10px;
	border-radius: 4px;
	margin-bottom: 6px;
	background: #fafbfb;
}
.user-item.on { background: #d8f2ed; }
.ui-main { flex: 1; display: flex; flex-direction: column; overflow: hidden; }
.ui-name { font-size: 13px; font-weight: 600; color: #1C2B36; }
.ui-sub { font-size: 11px; color: #949494; margin-top: 2px; }
.ui-sub.models { color: #2A82E4; }
.pill { font-size: 11px; padding: 2px 8px; border-radius: 10px; background: #d8f2ed; color: #30BAA1; }
.pill.info { background: #eaf4ff; color: #2A82E4; }
.pill.danger { background: #fdeaea; color: #DD5959; }
.role-picker { width: 96px; }

/* ============ 键值 ============ */
.kv-row { display: flex; padding: 6px 0; border-bottom: 1px dashed #f0f0f0; }
.kv-k { width: 88px; font-size: 12px; color: #949494; flex-shrink: 0; }
.kv-v { flex: 1; font-size: 13px; color: #586d73; word-break: break-all; }
.kv-grid { display: flex; flex-wrap: wrap; }
.kv-item { width: 50%; display: flex; padding: 7px 0; box-sizing: border-box; padding-right: 12px; }
.kv-item .kv-k { width: 78px; }
.kv-item .kv-v { font-size: 13px; }

/* ============ 进度条 ============ */
.bar-row { display: flex; align-items: center; gap: 10px; margin: 8px 0; }
.bar-k { width: 90px; font-size: 12px; color: #586d73; flex-shrink: 0; }
.bar-k.wide { width: 140px; }
.bar { flex: 1; height: 8px; background: #f0f0f0; border-radius: 4px; overflow: hidden; }
.bar-fill { height: 100%; background: #30BAA1; border-radius: 4px; }
.bar-fill.alt { background: #2A82E4; }
.bar-fill.danger-fill { background: #DD5959; }
/* 年龄段分色：<60 青绿 / 60-69 蓝 / 70-79 橙 / 80+ 红 / 未知 灰 */
.bar-fill.b1 { background: #30BAA1; }
.bar-fill.b2 { background: #2A82E4; }
.bar-fill.b3 { background: #FF7443; }
.bar-fill.b4 { background: #DD5959; }
.bar-fill.b5 { background: #949494; }
.bar-v { width: 44px; text-align: right; font-size: 12px; color: #586d73; }

/* ============ 表格 ============ */
.table { width: 100%; }
.tr { display: flex; padding: 9px 4px; border-bottom: 1px solid #f2f2f2; align-items: center; }
.tr.th { background: #fafbfb; font-weight: 700; color: #1C2B36; }
.td { font-size: 13px; color: #586d73; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.td.w1 { width: 30%; }
.td.w2 { width: 10%; }
.td.w3 { width: 24%; }
.td.w4 { width: 10%; }
.td.w5 { width: 26%; }
/* 有值的单元格用主色标出，一眼看出哪些用户有设备 / 有记忆 */
.td.has-val { color: #30BAA1; font-weight: 600; }

/* ============ 设备卡 ============ */
.dev-card { border: 1px solid #eee; border-radius: 4px; padding: 12px; margin-bottom: 10px; }
.dev-head { display: flex; align-items: center; margin-bottom: 8px; }
.dev-name { font-size: 14px; font-weight: 700; color: #1C2B36; margin-right: 10px; }
.dev-head .link { margin-left: auto; }
.cred-box { background: #fafbfb; border-radius: 4px; padding: 8px; margin-top: 6px; }
.cred-line { display: block; font-size: 11px; color: #949494; font-family: Consolas, Monaco, monospace; word-break: break-all; }

/* ============ 记忆卡 ============ */
.mem-card { border: 1px solid #eee; border-radius: 4px; padding: 12px; margin-bottom: 10px; }
.mem-head { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin-bottom: 8px; }
.tag { font-size: 11px; padding: 2px 8px; border-radius: 10px; background: #d8f2ed; color: #30BAA1; }
.tag.model { background: #eaf4ff; color: #2A82E4; }
.tag.ghost { background: #f2f2f2; color: #949494; }
.tag.owner { background: #fff2ec; color: #FF7443; }
.mem-ts { font-size: 11px; color: #949494; margin-left: auto; }
.mem-text { font-size: 13px; color: #586d73; line-height: 1.6; display: block; }
.decompose { margin-top: 10px; border-top: 1px dashed #eee; padding-top: 10px; }
.decompose .kv-k { width: 72px; }
.decompose .step-line { display: flex; align-items: center; gap: 8px; padding: 4px 0; font-size: 12px; }
.decompose .stage {
	font-size: 11px; padding: 1px 6px; border-radius: 3px;
	background: #eaf4ff; color: #2A82E4; flex-shrink: 0;
}
.decompose .stage.done { background: #d8f2ed; color: #30BAA1; }
.decompose .stage.degraded { background: #fff4e0; color: #c98a10; }
.decompose .stage.blocked { background: #fdeaea; color: #DD5959; }
.decompose .step-name { color: #1C2B36; flex-shrink: 0; }
.decompose .step-detail { color: #949494; flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.decompose .ev { font-size: 11px; color: #2A82E4; margin: 2px 0 0 24px; display: block; }

/* ============ 模型卡 ============ */
.model-card { border: 1px solid #eee; border-radius: 4px; padding: 10px; margin-bottom: 10px; }
.mc-head { display: flex; align-items: center; }
.mc-name { font-size: 13px; font-weight: 700; color: #1C2B36; }
.mc-count { margin-left: auto; font-size: 12px; color: #30BAA1; }
.mc-sub { display: block; font-size: 11px; color: #949494; margin: 4px 0 6px; }
.mc-user { display: flex; font-size: 12px; color: #586d73; padding: 3px 0; }
.mc-un { flex: 1; }
.mc-uc { color: #949494; }

/* ============ 违禁词 ============ */
.chips { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }
.chip { font-size: 12px; padding: 4px 10px; border-radius: 12px; background: #d8f2ed; color: #30BAA1; }
.chip.mono { font-family: Consolas, Monaco, monospace; font-size: 11px; background: #f2f2f2; color: #586d73; }
.picker { flex: 1; }
.picker-in { display: flex; align-items: center; }
/* 分页条 */
.pager {
	display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
	margin-top: 14px; padding-top: 12px; border-top: 1px solid #f0f0f0;
}
.pager-info { font-size: 12px; color: #949494; }
.pager-ops { margin-left: auto; display: flex; align-items: center; gap: 6px; }
.pg-btn {
	min-width: 28px; height: 26px; line-height: 24px; padding: 0 8px;
	text-align: center; font-size: 12px; color: #586d73; white-space: nowrap;
	border: 1px solid #d6d6d6; border-radius: 3px; background: #fff;
}
.pg-btn.on { background: #30BAA1; border-color: #30BAA1; color: #fff; }
.pg-btn.off { opacity: 0.45; }
.size-picker { flex: none; width: 104px; }
.size-picker .fld-input { white-space: nowrap; }
.pager.mini { margin-top: 10px; padding-top: 10px; }
.tabs { margin-left: auto; display: flex; gap: 4px; }
.tab { font-size: 12px; padding: 4px 12px; border-radius: 3px; color: #586d73; }
.tab.on { background: #30BAA1; color: #fff; }
/* 视图内子页签（记忆浏览 / 画像分析） */
.sub-tabs { margin-left: 0; margin-bottom: 14px; }
.sub-tabs .tab { font-size: 13px; padding: 7px 16px; border-radius: 14px; }

/* ============ 响应式 ============ */
@media (max-width: 1170px) {
	.col-3 { width: 50%; }
	.col-4 { width: 50%; }
}
@media (max-width: 991px) {
	.col-6, .col-8 { width: 100%; }
	.kv-item { width: 100%; }
	.search { max-width: 200px; }
}
@media (max-width: 660px) {
	.content { padding: 8px 20px 8px 20px; }
	.page-head { padding: 16px 20px 4px 20px; }
	.col-3 { width: 100%; }
	.who { display: none; }
}
</style>
