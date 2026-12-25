# 基于 LangGraph 的跨境电商多智能体客服系统（毕业论文 MVP）

本科毕业论文《基于LangGraph的跨境电商多智能体客服系统设计与实现》的可运行系统实现：
主管（Supervisor）智能体按意图路由到商品咨询、订单查询、物流跟踪、售后处理、
人工审核等专业子智能体；混合检索 RAG 提供带引用的政策知识回答；工具调用打通
模拟订单/物流/售后业务；退款、退货等写操作必须经人工审核（LangGraph
`interrupt()`）批准后才执行。

**无需任何 API Key 即可完整运行**（确定性规则路由 + RAG + 模板回答）。
配置免费 LLM API 后，模型仅用于润色已生成的有据回答，路由、工具调用、
退款审核等业务决策始终由确定性代码控制。

## 架构

```mermaid
flowchart TD
    UI[Web 聊天界面 zh/en] --> API[FastAPI /chat /chat/resume]
    API --> SUP[Supervisor 主管智能体<br/>意图识别 + 槽位抽取 + 条件边路由]
    SUP --> P[商品咨询 Agent]
    SUP --> O[订单查询 Agent]
    SUP --> L[物流跟踪 Agent]
    SUP --> A[售后处理 Agent]
    SUP --> C[澄清 Clarify<br/>有界重试]
    SUP --> E[转人工 Escalate]
    A -->|写操作: 退款/退货工单| H[人工审核 Human Review<br/>interrupt 暂停]
    H -->|批准 resume| T[创建售后工单<br/>幂等 + 归属校验]
    H -->|拒绝| X[取消, 不写库]
    P --> RAG[混合检索 RAG<br/>BM25 + TF-IDF, RRF 融合, 重排序, 引用]
    A --> RAG
    O --> DB[(SQLite 模拟业务库<br/>商品/订单/物流/工单)]
    L --> DB
    T --> DB
    SUP -.-> CK[Checkpointer<br/>MemorySaver, 按 thread_id 持久化状态]
    H -.-> CK
```

核心设计：

- **共享类型状态** `app/state.py`：意图、槽位、引用、置信度、待审批动作、
  轨迹（trace）等字段贯穿各节点，检查点按 `thread_id` 保存，支持多轮补槽、
  澄清重试（上限 2 次后转人工）和中断恢复。
- **确定性路由** `app/intent.py`：中英文关键词意图识别 + 订单号/运单号槽位
  抽取；政策类问题走 RAG，具体查询缺订单号时先澄清追问。
- **混合检索 RAG** `app/rag.py`：自实现 BM25 + TF-IDF 余弦（中文二元分词 +
  英文分词），RRF 融合，语言匹配 + 标题重叠重排序；回答附 `[KB-xxx]`
  引用，低置信度时澄清/建议转人工，不编造政策。
- **业务工具层** `app/db.py`：SQLite 种子数据（虚构），读/写工具分离；
  订单查询做归属校验（查不到他人订单详情），工单创建幂等。
- **人工审核**：售后写请求先生成 `pending_action` 并 `interrupt()` 暂停，
  前端或 `/chat/resume` 批准后才真正写库；拒绝则不产生任何工单。

## 快速开始（本地）

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
# 打开 http://127.0.0.1:8000/
```

演示账号 `user-1001`（前端默认），种子订单 `ORD-1001`（已发货）、
`ORD-1002`（已签收）、`ORD-1003`（处理中）、`ORD-1004`（已签收）。
试试：`查一下订单 ORD-1001 的物流`、`无线耳机多少钱`、`退货期限是多久`、
`我要申请订单 ORD-1002 退款`（会出现人工审核批准/拒绝按钮）。

## API 示例

```bash
curl http://127.0.0.1:8000/health
curl -X POST http://127.0.0.1:8000/chat -H 'Content-Type: application/json' \
  -d '{"message":"track my package for order ORD-1001","user_id":"user-1001","thread_id":"demo-1"}'
# 售后写操作返回 status=pending_approval 后:
curl -X POST http://127.0.0.1:8000/chat/resume -H 'Content-Type: application/json' \
  -d '{"thread_id":"demo-1","approved":true}'
curl 'http://127.0.0.1:8000/knowledge/search?q=退款多久到账&lang=zh'
curl http://127.0.0.1:8000/admin/tickets
curl http://127.0.0.1:8000/admin/sessions
```

接口：`GET /` 聊天页、`GET /health` 与 `GET /api/status` 健康/LLM 状态、
`POST /chat`、`POST /chat/resume`、`GET /knowledge/search`、
`GET /admin/tickets|sessions|products`。

## LLM 多供应商配置（可选，全部走环境变量）

代码中不写死任何 Key。按顺序尝试，任一供应商 429/超时/报错自动降级到
下一个，全部不可用或未配置时走确定性规则+RAG 回答，演示永远可打开。

| 顺序 | 供应商 | 环境变量 | Base URL | 模型 |
|---|---|---|---|---|
| 0 | 通用覆盖 | `LLM_API_KEY`（+`LLM_BASE_URL`/`LLM_MODEL`） | 自定义 | 自定义 |
| 1 | OpenRouter | `OPENROUTER_API_KEY` | `https://openrouter.ai/api/v1` | `z-ai/glm-5.3:free` |
| 2 | Z.ai | `ZAI_API_KEY` | `https://api.z.ai/api/paas/v4` | `glm-4.7-flash` |
| 3 | Google Gemini | `GEMINI_API_KEY` | `https://generativelanguage.googleapis.com/v1beta/openai/` | `gemini-4-hydrogen` |

`LLM_PROVIDER=openrouter|zai|gemini|generic` 可指定优先供应商，其余仍作
降级备选。Z.ai 免费层并发为 1，代码中已串行化调用并对 429 退避重试。
`GET /health` 返回当前生效供应商与模型及整条链（不泄露 Key）。

## 部署到 Railway

项目已 Railway-ready：`railway.json`（Nixpacks 构建）指定启动命令
`uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}` 与健康检查
`/health`；应用监听 `0.0.0.0:$PORT`（本地默认 8000）。

1. 将本仓库推到 GitHub，在 Railway 新建 Project → Deploy from GitHub repo，
   选择本仓库（根目录即本项目目录；若仓库含多个项目，在服务 Settings 里把
   Root Directory 设为本目录）。
2. 在服务 Variables 中按需添加 `OPENROUTER_API_KEY`、`ZAI_API_KEY`、
   `GEMINI_API_KEY`（不加也能部署，自动走确定性回答）。`PORT` 由 Railway
   自动注入，不要手动设置。
3. 部署完成后在 Settings → Networking → Generate Domain 生成公网域名，
   打开域名即聊天页，`/health` 可验证状态。
4. SQLite 数据文件默认 `data/app.db`，首次启动自动建表并写入种子数据；
   Railway 文件系统为临时的，重启/重新部署后演示数据（工单等）会重置，
   这是预期行为。需要持久化时可挂载 Volume 并设置 `DB_PATH` 指向挂载路径。

## 测试与评估（实测）

```bash
python -m pytest tests -q     # 29 passed
python -m eval.run_eval       # 离线评估
```

评估集 `eval/dataset.json` 共 52 条中英文标注用例（商品/订单/物流/售后
各 12 条 + 转人工/未知 4 条），实测结果：

| 指标 | 实测值 |
|---|---|
| 意图识别准确率 | 1.000（52/52） |
| 检索 Recall@5 | 1.000（24/24 有标注知识条目的用例） |
| 任务完成率（状态与预期一致，含审批恢复） | 1.000（52/52） |

注意：评估集与规则/知识库为同一作者同期编写，属于样本内验证，
只能证明流程闭环与回归正确性，不能代表对真实用户表达的泛化能力；
论文中应如实说明，并计划用独立构造的测试对话集做进一步验证。

## 范围与局限（诚实说明）

- 知识库为 64 条中英文种子条目（32 个主题 × 2 语言），**未达到**开题报告
  拟定的 ≥1000 条目标；测试对话集 52 条，未达到拟定的 ≥200 组。两者均为
  后续扩充目标，不得表述为已达成。
- 业务数据为虚构种子数据（6 个商品、5 个订单），未接入真实电商平台。
- 意图识别为规则法，覆盖常见表达；复杂多意图、口语化长句的识别能力有限，
  后续可接入 LLM 意图分类并与规则法做对比实验。
- 检索为 BM25+TF-IDF 轻量混合检索，无向量模型下载；多语言靠双语条目 +
  共享关键词，未做真正的跨语言向量对齐。
- 检查点为内存实现（MemorySaver），服务重启后会话状态丢失；生产可换
  SqliteSaver/PostgresSaver。
- LLM 仅润色回答，不参与路由与业务决策；未配置 Key 时回答为模板文本。

## 与开题报告的对应关系

| 开题报告内容 | 本实现 |
|---|---|
| 主管 + 商品/订单/物流/售后/审核子智能体 | `app/graph.py` StateGraph 节点与条件边 |
| 共享状态、检查点、中断人工审核、循环重试 | `app/state.py`、MemorySaver、`interrupt()`、澄清上限 2 次 |
| 混合检索 + 重排序多语言 RAG、回答附来源、低置信转人工 | `app/rag.py`、`app/knowledge.py`（64 条种子） |
| 意图识别、槽位抽取、工具调用业务闭环 | `app/intent.py`、`app/db.py` 工具层 |
| Web 对话前端 + 管理后台 | `app/static/index.html`、`/admin/*` 接口 |
| 对比实验与指标（意图准确率、Recall@5、任务完成率等） | `eval/`（52 条，样本内验证，见上） |

## 参考项目（仅借鉴架构模式，未复制代码）

本项目为原创实现，调研阶段参考了以下开源项目的架构思路
（主管/专家分工、检查点与中断恢复、混合检索、工具轨迹等模式），
未复制其代码：

- XuXueW/ecommerce-support-agent（MIT）— 电商客服、混合 RAG、人工确认、评估
- JaJum/agentic-rag-ecommerce（MIT）— FastAPI+Vue3、业务工具、引用溯源
- Amankhan1009/customer-support-agent（无许可证）— 仅作设计参考，未使用其代码
- handsomestWei/customer-service-ai-agent（Apache-2.0）— 模块化专家智能体
- ANI-IN/Multi-Agent-Customer-Support（MIT）— 主管路由、结构化输出、工具校验
- JoshuaC215/agent-service-toolkit（MIT）— LangGraph+FastAPI 服务化脚手架

## 目录结构

```
app/
  main.py        FastAPI 接口与静态页服务
  graph.py       LangGraph 多智能体工作流（主管/专家/审核/澄清/转人工）
  state.py       共享类型状态
  intent.py      中英文意图识别与槽位抽取（确定性）
  rag.py         BM25 + TF-IDF 混合检索、RRF 融合、重排序
  knowledge.py   64 条中英文种子知识条目
  db.py          SQLite 模拟业务层与工具（归属校验、幂等工单）
  llm.py         多供应商 LLM 降级链（可选）
  static/index.html  聊天界面（中英文切换、审核按钮）
eval/            52 条标注评估集与评估脚本
tests/           pytest 测试（路由/RAG/工具/中断恢复/API/LLM 链）
railway.json     Railway 部署配置（启动命令 + 健康检查）
```
