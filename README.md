# 福禄寿 - 健康监测应用

实时监测心率、体温等健康数据的跨平台应用。

## 项目结构

```
healthy/
├── frontend/             # 前端（uni-app Vue 3）
│   ├── pages/            # 页面（index / data / detail / device / user / login / admin）
│   │                     # device=设备页（右上角导入入口），user=个人资料页
│   │                     # admin=管理后台（用户管理 / 记忆拆解 / 画像 / 违禁词）
│   ├── utils/            # config.js 服务地址、store.js 全局状态、auth.js 登录态等
│   │                     # device-api.js 设备绑定接口、txt-file.js 设备 txt 选文件
│   │                     # admin-api.js 后台接口、line-icons.js 线性 SVG 图标
│   │                     # user-api.js 个人资料与头像、image-file.js 图片选择
│   ├── components/       # 公共组件（含小花 AI 面板、decompose-block 记忆拆解可视化）
│   ├── common/           # 公共资源（图标、样式）
│   ├── static/           # 静态资源
│   ├── package.json      # 前端依赖与脚本（dev:h5 / build:h5）
│   ├── test_device_import.mjs  # 设备 txt 导入的前端模块验收脚本
│   └── vite.config.js    # H5 开发端口 8080
├── backend/              # 后端服务（Node.js / Express）
│   ├── config.js         # 后端配置（OneNET / MQTT 等，已 git 忽略）
│   ├── config.example.js # 配置示例
│   ├── index.js          # 后端主程序（API + WebSocket，端口 3000）
│   ├── device-registry.js# 设备登记表：多台设备各自用自己的 token 轮询 OneNET
│   └── package.json
├── agent/                # AI 助手 Agent（Python / FastAPI，端口 8001）
│   ├── server.py         # FastAPI 入口
│   ├── .env              # 密钥与运行参数，已排除入库
│   ├── onenet_profile.py # OneNET 设备信息 txt 解析器
│   ├── test_onenet_profile.py  # txt 解析器自测脚本
│   ├── memory.py         # 长期记忆（模型标注 + 拆解记录 + 用户画像）
│   ├── user_insight.py   # 后台按用户聚合设备 / 记忆 / 画像 / 违禁词
│   ├── admin.py          # 后台账号、角色权限与菜单目录
│   ├── moderation.py     # 违禁词边界与命中统计
│   ├── user_auth.py      # 小程序账号、登录态、个人资料与头像
│   ├── device_binding.py # 设备绑定关系（按账号隔离）
│   ├── knowledge/        # 知识库 JSONL
│   ├── models/           # 本地语音识别模型
│   ├── prompts/          # 提示词与验收标准
│   └── requirements.txt
├── README.md
└── .gitignore
```

## 快速启动

本项目由三个服务组成，前端、后端与 Agent 各自独立成文件夹，需要在**三个终端**分别启动：

| 服务 | 目录 | 端口 | 说明 |
|------|------|------|------|
| AI 助手 Agent | `agent/` | 8001 | Python / FastAPI，「小花」助手 |
| 后端 API / WebSocket | `backend/` | 3000 | Node.js / Express，设备数据与接口 |
| 前端 | `frontend/` | 8080 | uni-app（Vue 3），H5 或微信小程序 |

### 环境要求

- Node.js >= 18 与 npm
- Python >= 3.10 与 pip

### 1. 安装依赖（首次运行，或拉取新代码后）

```bash
# 在项目根目录执行
cd frontend && npm install && cd ..        # 前端依赖
cd backend && npm install && cd ..         # 后端依赖
pip install -r agent/requirements.txt      # Agent 依赖（含离线语音识别）
```

> 只需要跑通对话、不需要离线语音识别时，Agent 依赖可简化为：
> `pip install fastapi "uvicorn[standard]" python-dotenv python-multipart`

### 2. 启动服务

```bash
# 终端 1：AI 助手 Agent
cd agent
python server.py

# 终端 2：后端（启动日志会打印本机自动检测到的局域网 IP）
cd backend
npm start

# 终端 3：前端 H5
cd frontend
npm run dev:h5
# 需要跑微信小程序时改为：npm run dev:mp-weixin
```

启动顺序无硬性要求，建议先起 Agent 和后端再起前端。

### 3. 访问与验证

- 前端 H5：`http://localhost:8080/`（若 8080 被占用，Vite 会自动顺延，以终端输出的 `Local` / `Network` 地址为准，例如 `http://localhost:8081/`）
  管理员后台地址 `http://localhost:8080/#/pages/admin/index` 默认超级管理员：admin / admin123
- 后端 API：`http://localhost:3000/api/data`
- WebSocket：`ws://localhost:3000/ws`
- Agent 健康检查：`http://localhost:8001/api/health`（返回 `"status": "ok"` 即正常）

### 换电脑 / 局域网联调（无需改代码里的 IP）

- `frontend/utils/config.js` 会按**浏览器当前访问的主机名**自动拼接后端（3000）与 Agent（8001）地址；`backend/config.js` 自动检测本机局域网 IPv4，后端与 Agent 均监听 `0.0.0.0`。
- 本机开发用 `http://localhost:8080/`（麦克风等浏览器安全能力要求 localhost 或 https）。
- 同一局域网内的其他电脑/手机访问：`http://<启动项目那台电脑的局域网IP>:8080/`（端口以终端输出为准），服务地址会自动指向那台电脑。
- 微信小程序真机联调没有浏览器主机名，默认走 `localhost`（开发者工具可用）；真机需复制 `frontend/.env.example` 为 `frontend/.env.local`，填写 `VITE_SERVER_HOST=<电脑局域网IP>`（`frontend/.env.local` 已 git 忽略）。

### 常见问题

- **端口被占用**：Vite 自动换端口（如 8081）；后端 3000 或 Agent 8001 被占用时需先关闭占用进程，或分别通过 `backend/config.js` 的 `port`、`agent/.env` 的 `AGENT_PORT` 修改，并同步 `frontend/utils/config.js` 的 `SERVER_PORT` / `AGENT_PORT`。
- **Agent 显示离线模式**：`agent/.env` 中 `DASHSCOPE_API_KEY` 留空时进入离线验收模式，知识库、方言、识物、记忆等本地能力仍可用；填入密钥并重启 `python server.py` 即可启用在线大模型。

---

## 设备 txt 导入

设备页（我的 → 设备页右上角「＋」）支持直接导入 OneNET 设备信息 txt：点「**选择 txt 文件导入**」选择文件，或把设备信息文本粘贴进输入框点「**识别并导入（粘贴内容）**」。

流程：

```
选择 txt / 粘贴文本 → 识别（产品 ID、设备 ID、token、MQTT 信息）
   → 确认弹窗 → 绑定到当前账号 → 后端登记该设备，优先按凭据 MQTT 订阅，
     订阅不可用时按它的 token 轮询 OneNET
   → 心率 / 血氧经 WebSocket 推给前端（设备列表里带「txt 导入」标记）
```

可识别的 txt 字段（OneNET 控制台导出的设备信息，兼容全角冒号、引号、空格）：

| 字段 | 用途 |
|------|------|
| `产品ID` | OneNET 产品 ID |
| `设备ID` | 设备名称（MQTT client id） |
| `设备密钥` | 设备级密钥，仅保存不外传，接口返回时脱敏 |
| `res格式` / `时间戳` | token 的资源路径与过期时间 |
| `version=...&res=...&et=...&method=md5&sign=...` | 设备 token，原样透传给 OneNET 查询接口 |
| `AT+MQTTUSERCFG / CONN / SUB / PUBRAW` | MQTT 服务器、端口、主题与账号 |

说明：

- token 缺失或已过期时，识别结果会给出提示（过期需在 OneNET 控制台重新生成后再导入）。
- 后端用「产品 ID + 设备 ID」作为设备标识，多台设备各自用自己的 token 轮询，互不影响；后端每 15 秒重读 `agent/data/device_bindings.json`，导入后**不用重启后端**即可开始上报。
- 后端配置文件 `backend/config.js` → `deviceBindingFile` 决定绑定文件路径。
- 若 OneNET 返回 `10403 device not belong the product`，说明这份凭据里的设备不在该产品下（换账号或重新在控制台生成设备信息），与导入流程本身无关。

验收脚本：

```bash
python Agent/test_onenet_profile.py    # txt 解析器自测（27 项）
python Agent/test_device_import_e2e.py  # 导入到上报的端到端冒烟（22 项，需要 Agent + 后端运行）
cd frontend && node test_device_import.mjs   # 前端选文件→识别→导入链路（17 项，需要 Agent 在 8001 运行）
```

---

## 管理后台

入口：`http://localhost:8080/#/pages/admin/index`，默认账号 `admin` / `admin123`（在 `agent/data/admin.json` 中以加盐 SHA-256 保存，不存明文）。

界面为自研后台骨架，配色沿用前台主色（青绿 `#30BAA1`、橙 `#FF7443`、蓝 `#2A82E4`）：顶栏 66px、侧栏 180px（可折叠 50px）、菜单行 42px、内容区 12 列栅格、页脚 34px。侧栏图标统一为**白色线性 SVG**（`frontend/utils/line-icons.js`，描边色直接写进 SVG，不依赖 `currentColor`，否则在 H5 的 background-image 场景会渲染成近黑色）。侧栏高亮是「墨水移动」效果：主墨块 0.42s 缓动滑向鼠标所在菜单项，拖尾墨滴 0.62s 模糊跟随。

菜单按职责收敛，不重复开入口：

| 菜单 | 能做什么 |
|------|----------|
| 概览 | 用户总数 / 绑定设备 / 模型记忆 / 边界命中统计，年龄段分布，用户活跃概览 |
| 用户管理 | 按账号列出小程序用户，点开分「概览 / 设备 / 记忆 / 画像」四个子页；画像在该子页直接查看与编辑 |
| 记忆与画像 | 两个子页：「记忆浏览」跨用户 + 按模型/类型筛选长期记忆，含规划、工具序列、S1–S6 步骤、证据与知识库出处；「画像分析」慢病 / 话题 / 提问量分布 |
| 违禁词边界 | 输入 / 输出拦截词与正则边界维护、命中统计、边界回复文案 |
| 账号管理 | 后台账号与角色（超级管理员 / 普通用户）、小程序账号管理 |

「记忆浏览」的列表是服务端分页：接口按 `limit` / `offset` 切片并返回 `count`（过滤后总数）、`page`、`pages`，页面底部是分页条（上一页 / 页码 / 下一页 + 每页 10 / 20 / 50 条可切换），切换筛选条件自动回到第 1 页；右侧「模型使用概览」按模型分页，每页 5 个。

后台只保留两种角色，权限由 `agent/admin.py` 的 `ROLE_PERMS` 控制（9 项权限），菜单由 `MENU_CATALOG` 控制：

| 角色 | 权限 | 说明 |
|------|------|------|
| 超级管理员 `super_admin` | 9 项全有 | 概览 / 用户管理 / 记忆与画像 / 违禁词边界 / 账号管理 五个菜单全部可见 |
| 普通用户 `user` | 无 | 可以登录拿到令牌，但菜单为空、任何后台数据接口都返回 **403**（未授权，而不是未登录的 401），前端显示「当前账号无后台权限」提示页 |

旧版本遗留的 `analyst` / `moderator` 角色在账号文件加载时自动降级为普通用户（不会自动提权）。

设备凭据（设备密钥、token、sign）在后台一律脱敏展示（如 `vers****%3D`），完整凭据只落在本机 `agent/data/device_bindings.json`。

### 右上角消息气泡

- 每次边界命中（输入拦截 / 输出脱敏）都会写一条流水到 `agent/data/moderation_stats.json` 的 `recent_hits`，最多保留 50 条。
- 铃铛角标显示**未读**数量；登录后台时若有未读会直接弹出气泡，未读条目浅绿底标出。
- 气泡内可看命中时间、用户、环节（输入拦截 / 输出拦截）、命中词，底部「去违禁词边界处理」跳转对应菜单。
- 点「全部已读」或关闭气泡（✕ / 点击空白）即写入 `read_at`，角标清零。

验收脚本：

```bash
python Agent/test_admin_insight.py       # 后台聚合单测（47 项，用临时目录，不污染真实数据）
python Agent/test_admin_insight_e2e.py  # 后台接口端到端（53 项，需要 Agent 在 8001 运行）
python agent/selfcheck_deepagent.py      # DeepAgent 端到端自检（17 项）
```

---

## 前台个人资料与设备页

- **「我的」页**（`frontend/pages/user/index.vue`）只做个人资料：头像（点相机徽标上传，H5 与小程序都支持）、昵称、身份徽章、性别、年龄、主要守护人、绑定设备数、退出登录。点「编辑资料」可改昵称 / 性别 / 年龄，保存后立即同步本地会话。
- **设备页**（`frontend/pages/device/index.vue`）右上角「＋」是设备导入入口（选 txt 文件或粘贴设备信息文本）；没有实际功能的「手动输入设备 ID」入口已移除。
- **设备页签按实际绑定数量动态生成**：只绑定一台设备时直接展示该设备、**不出现页签**；绑定多台时按设备名逐个生成页签（`Heart Test`、`手表B` …），设备增删后页签下标自动收敛，不会越界。

---

## 数据流

```
硬件设备 ──MQTT──▶ OneNET / MQTT Broker
                        │
        ┌───────────────┼────────────────────────┐
        │ 导入设备优先按自身凭据 MQTT 订阅        │ 订阅失败/静默/无凭据
        │ (backend/device-mqtt.js)               ▼
        │                           OneNET HTTP 轮询 (device-registry.js, 5s)
        └───────────────┬────────────────────────┘
                        │  /api/weart/data HTTP 推送（规则引擎）
                        ▼
                  后端（3000）─WebSocket(/ws，可按设备订阅)─▶ 前端展示
```

传输优化要点（对旧接口与旧前端完全兼容）：

- **导入设备优先 MQTT 实时订阅**：`backend/device-mqtt.js` 用导入凭据为每台设备建立独立订阅（clientId 带随机后缀，不踢掉硬件），订阅成功时暂停该设备的 5s HTTP 轮询；订阅被拒、断连或 15s 无数据时自动回退轮询（OneNET 设备级 token 通常要求 `clientId=设备名`，此时会自动走轮询；在 `backend/config.js` → `mqtt.deviceSubscriptions.username/password` 配置产品级订阅凭据后即可启用实时 MQTT）。用 `MQTT_DEVICE_SUBSCRIPTIONS=false` 可完全关闭此特性。
- **WebSocket 按设备推送**：前端连接 `/ws` 后发送 `{ type:'subscribe', deviceIds:[...] }`，后端只推绑定设备的数据并在订阅时补发最新快照；未发送 subscribe 的旧客户端保持全量推送。
- **状态与轮询优化**：凭据热更新无需重启后端、按设备抑制重复云端错误、OneNET 请求 8s 超时、解绑清理定时器与状态、`/api/health` 与 `/api/devices` 增加 `transport` 字段。
- 验收：`cd backend && npm test`（20+ 项，覆盖传输切换、降级、按设备 WS 推送与接口兼容）。

### 接入真实硬件

后端已移除全部设备模拟数据，只接收真实设备上报（导入设备 MQTT 订阅 / OneNET 轮询 / MQTT 订阅 / `/api/weart/data` HTTP 推送）；设备未上报时接口返回默认 0 值并标记未在线。

接入真实硬件时，请按以下步骤操作：

#### 需要你提供的信息：

| 配置项 | 说明 | 示例 | 文件位置 |
|--------|------|------|----------|
| **MQTT Broker 地址** | 你的 MQTT 服务器地址 | `mqtt://broker.emqx.io:1883` | `backend/config.js` → `mqtt.brokerUrl` |
| **MQTT 用户名** | MQTT 认证用户名（如不需要可留空） | `admin` | `backend/config.js` → `mqtt.username` |
| **MQTT 密码** | MQTT 认证密码 | `password123` | `backend/config.js` → `mqtt.password` |
| **MQTT Topic** | 硬件发布数据的话题 | `device/sensor/data` | `backend/config.js` → `mqtt.topic` |
| **数据格式** | 硬件发送的 JSON 格式 | 见下方说明 | - |

#### 硬件数据格式要求

硬件通过 MQTT 发送的数据应为 JSON 格式，包含以下字段：

```json
{
  "heartRate": 72,
  "temperature": 36.5,
  "status": "正常",
  "battery": 85
}
```

#### 启用真实硬件数据

1. 修改 `backend/config.js`：
   ```js
   mqtt: {
     brokerUrl: 'mqtt://你的MQTT地址:端口',
     username: '你的用户名',
     password: '你的密码',
     topic: '你的Topic',
     enabled: true,
   }
   ```
2. 前端地址默认跟随当前页面主机名自动推导；需要指向别的主机时，在 `frontend/.env.local` 中设置 `VITE_SERVER_HOST`。
3. 重启后端服务即可。

---

## API 接口

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/data` | GET | 获取最新设备数据 |
| `/api/data/history` | GET | 获取历史数据 |
| `/api/device` | GET | 获取设备信息 |
| `/api/devices` | GET | 获取设备列表 |
| `/api/user` | GET | 获取用户信息 |
| `/api/data` | POST | 手动推送数据（测试用） |
| `/api/user/devices/import/parse` | POST | 解析设备信息 txt（只识别，不绑定，Agent 8001） |
| `/api/user/devices/import` | POST | 导入设备 txt 并绑定到当前账号（Agent 8001） |
| `/api/devices/register` | POST | 后端登记设备并开始轮询 |
| `/api/devices/unregister` | POST | 后端注销设备、停止轮询 |
| `/api/user/profile` | POST | 修改昵称 / 性别 / 年龄（Agent 8001，需登录） |
| `/api/user/avatar` | POST | 上传头像（base64 data URL，≤ 3MB，png/jpg/webp/gif） |
| `/api/user/avatar` | DELETE | 恢复默认头像 |
| `/api/user/avatar/{user_id}` | GET | 读取头像（未设置返回 404） |
| `/api/admin/login` | POST | 后台登录，返回 token 与该角色可见菜单 |
| `/api/admin/insight/users` | GET | 按用户聚合设备 / 记忆 / 模型 / 画像 / 违禁词命中 |
| `/api/admin/insight/users/{user_id}` | GET | 用户详情（设备 + 画像 + 记忆拆解） |
| `/api/admin/insight/users/{user_id}/profile` | POST | 编辑用户画像（profile:write） |
| `/api/admin/insight/users/{user_id}/notes` | POST | 给用户补一条后台备注记忆（memory:write） |
| `/api/admin/insight/users/{user_id}/memories/{mem_id}` | DELETE | 删除该用户的某条记忆（memory:write） |
| `/api/admin/insight/users/{user_id}/devices/{device_id}` | DELETE | 解绑该用户的一台设备（user:manage） |
| `/api/admin/insight/memories` | GET | 跨用户浏览记忆（可按 `user_id` / `model` / `kind` 过滤，`limit` + `offset` 分页） |
| `/api/admin/insight/models` | GET | 模型使用概览（每个模型被哪些用户用了多少次） |
| `/api/admin/moderation/stats` | GET | 违禁词命中统计（总量、字段分布、高频词、按用户） |
| `/api/admin/moderation/stats/reset` | POST | 清零命中统计 |
| `/api/admin/moderation/notifications` | GET | 右上角消息气泡：最近命中流水 + 未读数量 |
| `/api/admin/moderation/notifications/read` | POST | 把当前命中标记为已读（气泡角标清零） |
| `/api/admin/app-users/{user_id}` | DELETE | 注销小程序账号（加 `?purge=1` 同时清理记忆与画像） |

## AI 助手

应用内六个页面都叠了一个悬浮 AI 入口，点开后是「小花」助手面板。面板只有一条对话流，底部一条输入栏同时承载文字提问、语音识别和拍照上传，界面不设模式切换。

输入框里写普通话句子走对话链路，写方言句子会自动走方言识别链路。点麦克风说话，录音结束后识别结果作为一条消息进入对话。点相机拍照或从相册选图，图片与物品识别结果同样进入对话。输入栏上方的今日推荐条点击后把当天推荐发成一条消息。每条助手消息自带思考过程折叠区，服务按 CTO 六阶段决策链逐条推送目标澄清、约束盘点、路径设计、执行取证、交叉校验、结论交付，用户可展开任意一条回答查看依据。

后端代码与提示词治理层放在 `agent/` 目录，端口 8001。

```
agent/
├── .env                 密钥与运行参数，已排除入库
├── prompts/             规则边界、CTO 思维链、四条业务链路、验收标准
├── knowledge/           方言词库、物品养生库、每日养生知识，均为 JSONL
├── rag.py               BM25 检索
├── tools.py             工具注册表
├── mcp_client.py        外部 MCP 客户端
├── cto_chain.py         六阶段决策链
├── server.py            FastAPI 入口
├── selfcheck.py         验收自检
└── README.md            启动与配置说明
```

启动顺序：先在 `agent/` 下执行 `python server.py`，再启动前端。`frontend/utils/config.js` 里的 `AGENT_PORT` 取 8001。H5 下后端与 Agent 地址都按浏览器当前访问的主机名自动拼接，换电脑/换网络不用改配置，小程序端可用 `frontend/.env.local` 的 `VITE_SERVER_HOST` 指定。密钥写在 `agent/.env` 的 `DASHSCOPE_API_KEY`，源码里不出现密钥。密钥留空时服务进入离线验收模式，RAG、工具、思维链与四条业务链路仍可运行。

外部 MCP 在 `.env` 里配 `MCP_SERVER_URL` 或 `MCP_SERVER_COMMAND`。未配置时方言与拍照链路在 S4 阶段记录降级步骤，主链路改走本地知识库。详细规则边界、接口表和验收编号见 `agent/README.md` 与 `agent/prompts/90_验收标准.md`。

执行 `python agent/selfcheck.py` 可逐条检查验收标准，脚本不依赖 FastAPI，也不需要启动服务。

早期 `ai-server/`、`agent-server/` 已清理删除。

## 技术栈

- **前端**: uni-app (Vue 3)
- **后端**: Node.js + Express
- **AI 服务**: Python + FastAPI + BM25 知识库 + 外部 MCP
- **通信**: MQTT + WebSocket + SSE
- **样式**: SCSS
