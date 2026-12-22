# Scrollwork

个人真实记录应用：日记 / 收藏 / 文件 / 账本 / agent 初步聊天。数据原样留存，不自动润色。
前后端都在本目录，参考 `F:\frontend-lab` 的布局与风格体系。

## 目录

```
voice-assistant/
├── backend/        FastAPI + SQLite
│   ├── app/
│   │   ├── api/        各功能路由（records/favorites/files/ledger/sessions/settings/uploads）
│   │   ├── core/       配置、统一错误体
│   │   ├── db.py       引擎/会话/建表/默认数据
│   │   ├── models.py   全部 ORM 模型（V1 一次建全）
│   │   ├── providers/  ASR/TTS/Agent 抽象 + mock + dsh + http_stub
│   │   └── services/   agent_service（唯一入口）、prompt_composer（提示词组装）、文本抽取
│   ├── .env            配置（改这里，不改代码）
│   ├── run.bat         一键启动
│   └── smoke_test.py   端到端冒烟测试
└── frontend/       Vue 3 + Vite
    └── src/
        ├── api/client.js   统一请求层（全应用唯一出口）
        ├── views/          7 个页面
        ├── styles/skins/   8 套皮肤 + 主题状态
        ├── styles/extra.css  本项目增量样式（toast/账本/图片/布局）
        ├── stores/ui.js    UI 偏好（本地）
        └── composables/    toast / utils
```

## 启动

1. 后端：双击 `backend\run.bat`（或在该目录运行 `python -m uvicorn app.main:app --port 8000`）
   - 接口文档：http://127.0.0.1:8000/docs
   - 首次启动自动建 `backend\data\app.db` 并种入 4 段提示词 + 5 个通用工具；旧库会自动补 `sessions.role_prompt` 列（幂等迁移）
2. 前端：`cd frontend && npm install && npm run dev`
   - 打开 http://127.0.0.1:5173
   - `/api` 由 Vite 代理到后端 8000

## 可配置项（全在前端「设置」页）

- 提示词 4 段：内容、注入开关、拖动排序（段身份靠类型，不靠顺序）；「查看最终拼接」实时预览最终 system prompt 及各段注入/跳过状态
- 配置视角：选「通用」或某个会话 → 为该会话单独配角色提示词（换会话=换人设，非空时覆盖全局角色段）与专属工具
- 工具：逐项注入开关、可编辑描述（会写进 system prompt）、归属通用或某会话（分角色）；可新增/删除
- Agent provider：mock / dsh；ASR/TTS：mock / 兼容端点；输出长度上限
- 外观：8 套皮肤、舒适/紧凑密度
- 账本：账户（含初始余额）、分类在账本页顶部「账户」「分类」里增删改；记账直接选类型（支出/收入/转账）、账户、分类
- 收藏标签：在收藏页「管理标签」里增删改
- 助理身份：点侧栏顶部名字/头像 → 编辑名字、副标题、头像（刷新保留）
- 会话名：聊天页头部点会话名即可重命名
- 文件：文件卡片点编辑图标可重命名
- 后端基础设施配置（DB 路径、provider 端点、密钥、dsh_home）在 `backend\.env`

## 实现变更

本轮相对任务书的实现级增量（新增字段/接口、账本收支判定改为显式 kind、收藏 URL 修复、日记插图、多图收藏、会话/文件改名、搜索砍掉、布局与 toast 修复）见 `docs/实现变更-2026-12-17.md`。

## 设计约束（来自 V1 任务书）

- 数据结构一次到位：V1 表在阶段 1 全部建好，不建 Todo/Inventory/Device/世界状态
- 金额：存储 decimal，JSON 一律定点字符串（如 `"12.30"`）
- 文件：现转现用、用完不留、不进记忆；点名读取显式 `file_ids` 优先 + 文件名兜底
- agent：唯一入口 `agent_service`；锁版本、升级前回归；V1 不带记忆、不依赖 prism
- 语音：ASR→Agent→TTS，默认 mock 离线跑通，真实端点填 .env 即接
- 请求统一：前端全走 `src/api/client.js`，无散落 fetch

## 已知后置 / 待验证

- **D166 哨兵实验**：真实 dsh 下"文件临时上下文是否进 JSONL/摘要/resume"尚未实测。当前用 mock + 当轮注入（不落库）跑通；上真实 dsh 前须按 `18-V1任务书.md` 阶段 4 的前置验证跑一次，不过则改一次性隔离会话。
- **D169 patches 实测**：原生 TS 插件能否用 SDK `patches` 加载，锁定 dsh 版本后确认；未过前只用自研 MCP 工具（本项目当前只用 mock/自研，不依赖插件市场）。
- dsh 真实接入：填 `.env` 的 `AGENT_PROVIDER=dsh`、dsh_home、密钥，并安装 `deepseek-harness-sdk==0.2.3a3`（锁版本）。
- 语音真实 provider：填 ASR/TTS 兼容端点；图片/PDF 正文抽取可接 pypdf。
- 部署：本地开发用 HTTP；公网暴露前须加鉴权 + HTTPS/WSS（V1 范围外）。
- 桌面端 / WebView 套壳、管理 App、设备侧：后续版本。

## 冒烟测试

```
cd backend
python smoke_test.py
```
覆盖：日记 CRUD、收藏+标签多对多、账本维度/值/账目/余额/统计、会话聊天、文件上传与点名读取用完不留、配置读取。全部通过即 V1 核心链路可用。
