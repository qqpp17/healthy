# 福禄寿 - 健康监测应用

实时监测心率、体温等健康数据的跨平台应用。

## 项目结构

```
healthy/
├── frontend/             # 前端（uni-app Vue 3）
│   ├── pages/            # 页面（index / data / detail / device / user / login / admin）
│   ├── utils/            # config.js 服务地址、store.js 全局状态、auth.js 登录态等
│   ├── components/       # 公共组件（含小花 AI 面板）
│   ├── common/           # 公共资源（图标、样式）
│   ├── static/           # 静态资源
│   ├── package.json      # 前端依赖与脚本（dev:h5 / build:h5）
│   └── vite.config.js    # H5 开发端口 8080
├── backend/              # 后端服务（Node.js / Express）
│   ├── config.js         # 后端配置（OneNET / MQTT 等，已 git 忽略）
│   ├── config.example.js # 配置示例
│   ├── index.js          # 后端主程序（API + WebSocket，端口 3000）
│   └── package.json
├── agent/                # AI 助手 Agent（Python / FastAPI，端口 8001）
│   ├── server.py         # FastAPI 入口
│   ├── .env              # 密钥与运行参数，已排除入库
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

## 数据流

```
硬件设备 / OneNET → 后端（OneNET 轮询 + MQTT 订阅 + /api/weart/data）→ WebSocket → 前端展示
```

### 接入真实硬件

后端已移除全部设备模拟数据，只接收真实设备上报（OneNET 轮询、MQTT 订阅或 `/api/weart/data` HTTP 推送）；设备未上报时接口返回默认 0 值并标记未在线。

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
