# KUBAY'S 宠物除臭护理独立站 + LangGraph 多智能体客服（毕业论文系统）

本科毕业论文《基于LangGraph的跨境电商多智能体客服系统设计与实现》的可运行系统：
一个完整的跨境 DTC 独立站（**KUBAY'S — Air Science Laboratory**），多智能体客服不是独立聊天页，而是**嵌入商城的
功能**——全站悬浮 AI 助手能感知当前页面（商品/订单/购物车），商城与客服智能体
**共享同一 SQLite 业务库与服务层**：商城刚下的订单，AI 立刻能查物流；AI 创建的
退货工单，立刻出现在后台与顾客售后页。

单服务模块化单体（FastAPI + 原生 JS SPA，无 CDN 依赖），适配 Railway 免费档
（0.5GB）。**无需任何 API Key 即可完整运行**（确定性规则路由 + RAG + 模板回答）；
配置免费 LLM API 后模型仅润色已生成的有据回答，路由、工具调用、退款审核等
业务决策始终由确定性代码控制。

> 品牌：KUBAY'S — Air Science Laboratory，主产品 PET ODOR RESET 宠物除臭
> 护理浓缩液 200ml + 连续细雾喷雾瓶（店主自有产品，亚马逊 B0HBCSCGLM；
> 产品图为店主自有图片，压缩后置于 app/static/assets/）。首页按 MANA
> yerba mate 独立站的版式结构复刻（全屏粉彩口味轮播 Hero、悬浮 pill
> 导航+mega 菜单、海军蓝功效卡、产品瓷砖、动感大标题、推荐跑马灯、
> 订阅分栏、波浪社交区、插画页脚），汽水罐换成 Tripo 生成的白色扳机
> 喷雾瓶 3D 模型（GLB 原始 5.0MB，贴图降至 1024 + gltfpack meshopt
> 压缩至 496KB）：瓶子从 Hero 开始钉住全程跟随滚动旅行（旋转/移动/
> 缩小、途中两次按压喷雾粒子、落入功效区底部、产品线区淡出），
> Three.js 自托管于 app/static/vendor/（MIT），加载失败降级为原创 SVG
> 瓶子。展示字体 Fredoka（OFL 开源）自托管于 app/static/vendor/fonts/。
> v3 按 MANA 官网实测比例校准（大标题 16.2vw、圆钮 4.96vw、gutter
> 2.7vw、粉彩配色、767px 手机断点），删除中间空白旅程区，瓶子居中
> 约 63vh（手机约 55vh）完整可见、轨迹收窄不裁切。未复制 MANA 的
> HTML/CSS/JS 代码、商标、插画原图、文案、字体与包装图。

## 功能一览

**商城前台**（`/`，中英双语 + USD/CNY/EUR 固定汇率切换）

- 首页：海军蓝公告条、左上品牌字标 + 右上悬浮 pill 导航（Shop mega
  菜单）、全屏粉彩产品线轮播 Hero（箭头/圆点切换整屏换色）、3D 喷雾瓶
  全程跟随滚动旅行 + 按压喷雾、海军蓝功效卡、照片带、产品瓷砖轮播、
  动感大标题、推荐跑马灯、补充装订阅分栏、波浪社交区、FAQ、插画页脚
- 商品列表：品类筛选、关键词搜索、排序、分页；商品详情：变体（容量/颜色/
  数量装或规格）、库存、数量、加入购物车、「问 AI 这款产品」
- 购物车抽屉 + 购物车页：增删改量、小计、免邮进度条
- 结算：收货地址、配送方式（标准/含税专线 DDP/加急）与运费明细、优惠券
  （`WELCOME10` 满 $50 享 9 折、`FREESHIP` 满 $50 免运费、`STUDENT5` 95 折）、
  模拟支付（成功/失败/取消）、订单确认页
- 账户：注册/登录/退出（邮箱+密码，pbkdf2 哈希，服务端会话 Cookie）；
  游客可浏览与加购，**结算需登录**，游客购物车登录后自动合并
- 我的订单列表/详情、物流时间线（事件 + ETA）、售后申请与进度
- 商品 6 个（套装/补充装/组合/配件），双语名称/描述、变体库存、
  评分、徽章、划线价；商品图为内联 SVG 生成图，无外链图片

**AI 客服嵌入（论文核心）**

- 全站右下角悬浮助手：展开/收起、按页面推荐问题、人工审核批准/拒绝按钮、
  语言跟随站点切换、会话 thread 持久化在 localStorage
- 页面上下文 `page_context{page_type, product_id, variant_id, order_id,
  cart, locale, currency, country}`：后端校验（商品公开；订单查归属；
  购物车服务端重新计价，**不信任前端价格/状态**），`/chat` 向后兼容旧客户端
- 上下文感知：商品页问配送/退货/规格 → 针对该商品回答（RAG + 商品数据）；
  订单页说「track my order / 请帮我退货」→ 直接作用于该订单，无需输订单号；
  购物车/结算页问运费/优惠券 → 按购物车小计计算回答；trace 显示上下文使用
- 主管 + 商品/订单/物流/售后/人工审核子智能体，共享状态、条件边、有界重试、
  检查点、`interrupt()` 人工批准后才写库（退款/退货工单，幂等 + 归属校验）
- 混合 RAG：BM25 + TF-IDF、RRF 融合、重排序，回答附 `[KB-xxx]` 引用，
  低置信澄清/转人工；转人工进入后台人工转接队列

**运营后台**（`#/admin`，管理员角色门禁）

- 概览：商品/订单/已支付销售额/待处理工单与转接计数
- 商品：新建、改价、改库存、上下架
- 订单与物流：订单列表、状态变更（自动生成运单号）、物流事件追加
- 售后工单：批准（模拟退款并记退款流水）/拒绝 + 备注
- 人工转接队列：查看 AI 转人工摘要并标记处理

## 演示账户与动线

| 角色 | 邮箱 | 密码 |
|---|---|---|
| 顾客 | `demo@kubays.example` | `demo1234` |
| 管理员 | `admin@kubays.example` | `admin1234` |

演示订单 `ORD-1001`（运输中）/`ORD-1002`（已签收）/`ORD-1003`（备货中）/
`ORD-1004`（已签收）归属演示顾客。

**验收动线**：首页滚动看按压喷雾动画 → 进套装详情点「问 AI 这款产品」→
加购 → 购物车抽屉 → 登录 demo 账户结算（试优惠码 `WELCOME10`）→ 模拟支付成功 →
确认页点「让 AI 查物流」→ 我的订单 → 对 AI 说「请帮我退货」→ 批准执行 →
退出登录 admin → 后台售后工单批准退款 → 回 demo 账户看售后进度变「已退款」。

## 架构

```mermaid
flowchart TD
    SPA[KUBAY'S 商城 SPA<br/>首页/列表/详情/购物车/结算/订单/后台<br/>+ 全站悬浮 AI 助手 page_context]
    SPA --> API[FastAPI 单服务]
    API --> STORE[商城服务层 app/store.py<br/>目录/购物车/结算/支付/订单/后台]
    API --> SUP[Supervisor 主管智能体<br/>意图+槽位+上下文校验+条件边]
    SUP --> P[商品 Agent] & O[订单 Agent] & L[物流 Agent] & A[售后 Agent]
    SUP --> C[澄清 有界重试] & E[转人工→后台队列]
    A -->|写操作| H[人工审核 interrupt]
    H -->|批准| T[创建售后工单]
    P --> RAG[混合 RAG BM25+TF-IDF<br/>RRF+重排序+引用]
    STORE --> DB[(共享 SQLite<br/>商品/变体/用户/购物车/订单/订单明细<br/>支付/物流/物流事件/优惠券/工单/转接)]
    O --> DB
    L --> DB
    T --> DB
    SUP -.-> CK[Checkpointer MemorySaver<br/>按 thread_id]
```

- **共享数据闭环**：`app/db.py` 为唯一数据层（迁移安全：CREATE IF NOT EXISTS
  + 补列 + 空库种子），`app/store.py` 商城服务与 `app/graph.py` 智能体工具
  读写同一批表。
- **金额**：USD 为基准币，CNY/EUR 固定演示汇率换算展示；订单快照交易币种、
  汇率与换算总额，订单明细快照名称/SKU/单价/数量。
- **确定性优先**：意图、路由、工具、审核由代码控制；LLM 仅润色（见下）。

## 快速开始（本地）

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
# 打开 http://127.0.0.1:8000/
```

## API 示例

```bash
curl http://127.0.0.1:8000/health
curl 'http://127.0.0.1:8000/api/products?category=spray'
# 页面上下文对话（订单页无需输订单号；需先登录拿会话 Cookie）
curl -X POST http://127.0.0.1:8000/chat -H 'Content-Type: application/json' \
  -d '{"message":"track my order","thread_id":"demo-1",
       "page_context":{"page_type":"order","order_id":"ORD-1001","locale":"en"}}'
curl -X POST http://127.0.0.1:8000/chat/resume \
  -H 'Content-Type: application/json' -d '{"thread_id":"demo-1","approved":true}'
```

主要接口：`GET /` 商城、`GET /health`、`/api/store/meta`、`/api/products[/{sku}]`、
`/api/auth/register|login|logout|me`、`/api/cart[/items]`、
`/api/checkout[/quote]`、`/api/orders[/{id}[/pay|/aftersales]]`、`/api/aftersales`、
`/api/admin/dashboard|products|orders|tickets|handoffs`（管理员）、
`POST /chat`、`POST /chat/resume`、`GET /knowledge/search`。
旧版 `/admin/tickets|sessions|products` 保留兼容（演示用，正式后台走
`/api/admin/*` 角色门禁）。

## LLM 多供应商配置（可选，全部走环境变量）

代码中不写死任何 Key。按顺序尝试，任一供应商 429/超时/报错自动降级，
全部不可用或未配置时走确定性规则+RAG 回答。

| 顺序 | 供应商 | 环境变量 | 模型 |
|---|---|---|---|
| 0 | 通用覆盖 | `LLM_API_KEY`（+`LLM_BASE_URL`/`LLM_MODEL`） | 自定义 |
| 1 | OpenRouter | `OPENROUTER_API_KEY` | `z-ai/glm-5.3:free` |
| 2 | Z.ai | `ZAI_API_KEY` | `glm-4.7-flash`（并发 1，已串行化+退避） |
| 3 | Google Gemini | `GEMINI_API_KEY` | `gemini-4-hydrogen` |

`LLM_PROVIDER` 可指定优先供应商。`GET /health` 返回生效供应商/模型（不泄露 Key）。

## 部署到 Railway

`railway.json`（Nixpacks）指定启动命令
`uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}` 与健康检查 `/health`。

1. Railway 新建 Project → Deploy from GitHub repo 选择本仓库。
2. Variables 按需添加 `OPENROUTER_API_KEY` 等（不加也能部署）；
   `PORT` 由 Railway 注入，不要手动设置。
3. Settings → Networking → Generate Domain 生成域名。
4. SQLite 默认 `data/app.db` 自动建表种子；Railway 文件系统临时，
   重启/重部署后演示数据重置（预期行为）。持久化可挂 Volume 并设 `DB_PATH`。

## 测试与评估（实测）

```bash
python -m pytest tests -q     # 42 passed（原 29 + 商城/上下文 13）
python -m eval.run_eval       # 离线评估
```

新增测试覆盖：注册/登录、目录搜索筛选排序、币种换算、优惠券金额计算、
游客购物车合并→结算→模拟支付→新订单被 AI 立即查询、商品/订单/购物车
页面上下文对话、上下文订单归属拒绝（不泄露运单）、后台工单批准退款与
角色门禁、后台商品/订单物流、人工转接队列。

评估集 `eval/dataset.json` 52 条中英文标注用例，实测：意图准确率 1.000
（52/52）、Recall@5 1.000（24/24）、任务完成率 1.000（52/52，含审批恢复）。
注意：评估集与规则/知识库同期编写，属样本内验证，只证明流程闭环与回归
正确性，不代表真实表达泛化能力，论文须如实说明。

## 范围与局限（诚实说明）

- 模拟支付（成功/失败/取消均为演示）、固定演示汇率、虚构种子数据；
  产品事实（稀释/成分/用途）来自店主产品图与文案；种子价格为可配置演示占位价，待店主确认，未声称是亚马逊售价；覆盖/一瓶用三个月等为品牌宣传口径，站内已标注。
- 知识库 80 条中英文种子条目（32 通用主题 + 8 产品主题）、测试对话 52 条，**未达到**开题拟定的
  ≥1000 条 / ≥200 组目标，均为后续扩充目标。
- 意图识别为规则法；检索为 BM25+TF-IDF 轻量混合检索，无向量模型；
  多语言靠双语条目 + 共享关键词。
- 检查点与会话为内存/本地 SQLite 实现，Railway 重启后演示数据与会话重置；
  生产需持久卷 + SqliteSaver/PostgresSaver。
- 未登录的旧版 `/chat` 仍接受请求体 `user_id`（向后兼容演示客户端）；
  商城内登录后以会话用户为准。旧版 `/admin/*` 只读接口未加门禁（兼容旧测试），
  正式后台 `/api/admin/*` 已做角色门禁。
- LLM 仅润色回答，不参与路由与业务决策。

## 与开题报告的对应关系

| 开题报告内容 | 本实现 |
|---|---|
| 主管 + 商品/订单/物流/售后/审核子智能体 | `app/graph.py` StateGraph + 条件边 |
| 共享状态、检查点、中断人工审核、循环重试 | `app/state.py`、MemorySaver、`interrupt()`、澄清上限 2 |
| 混合检索 + 重排序多语言 RAG、附来源、低置信转人工 | `app/rag.py`、`app/knowledge.py` |
| 意图识别、槽位抽取、工具调用业务闭环 | `app/intent.py`、`app/db.py` 工具层 |
| 客服嵌入真实业务系统（咨询—查询—办理—反馈） | KUBAY'S 商城 + 悬浮助手 + page_context + 共享 DB |
| Web 前端 + 管理后台 | `app/static/index.html`、`#/admin` + `/api/admin/*` |
| 对比实验指标 | `eval/`（52 条样本内验证）+ 商城闭环测试 |

## 参考与借鉴（许可证合规）

学习项目，允许在许可证范围内借鉴融合；归属明细见 [NOTICE.md](NOTICE.md)。

- **视觉/版式借鉴改编**：thefrontkit/nextjs-ecommerce-starter（MIT）——暖色
  底色、烧橙主色、圆角、eyebrow 标签、Hero 构图、商品卡片/购物车抽屉模式，
  移植为原生 CSS（变量集中在 `:root` 便于切换主题）；MANA yerba mate 独立站
  仅借鉴设计语言（版式节奏、产品主视觉），未复制商标/图片/文案。
- **结构/流程参考**：spree/storefront（MIT，多币种/结算结构）、
  medusajs/dtc-starter（MIT，变体/购物车/订单状态流）、
  fastapi/full-stack-fastapi-template（MIT，工程结构/鉴权思路）。
- **客服架构参考**：XuXueW/ecommerce-support-agent（MIT）、
  JaJum/agentic-rag-ecommerce（MIT）、handsomestWei/customer-service-ai-agent
  （Apache-2.0）、ANI-IN/Multi-Agent-Customer-Support（MIT）、
  JoshuaC215/agent-service-toolkit（MIT）。
- **仅看思路、未复制代码**：Amankhan1009/customer-support-agent、
  ro-anderson/multi-agent-rag-customer-support、m-peker/ecommerce-ai-agent
  （均无许可证）；saleor/storefront（FSL-1.1-ALv2，限制性许可证）。
- **原创部分**：LangGraph 多智能体客服、混合 RAG、共享业务服务层、商城全部
  业务逻辑、喷雾瓶 SVG 与滚动动画、双语种子数据。

## 目录结构

```
app/
  main.py        FastAPI：商城/鉴权/订单/后台 API + /chat + 静态 SPA
  store.py       商城服务层（目录/购物车/结算/支付/订单/售后/后台）
  catalog.py     种子目录（KUBAY'S 套装/补充装/配件，双语，变体，产品图）
  db.py          共享 SQLite 数据层（迁移安全 + 种子 + 智能体工具）
  graph.py       LangGraph 多智能体工作流（含 page_context 校验）
  state.py       共享类型状态
  intent.py      中英文意图识别与槽位抽取
  rag.py         BM25 + TF-IDF 混合检索、RRF、重排序
  knowledge.py   80 条中英文种子知识条目
  llm.py         多供应商 LLM 降级链（可选）
  static/index.html  KUBAY'S 商城 SPA + 悬浮 AI 助手（原生 JS，无 CDN）
eval/            52 条标注评估集与脚本
tests/           pytest（原客服 29 + 商城/上下文 13）
NOTICE.md        借鉴来源与许可证归属
railway.json     Railway 部署配置
```
