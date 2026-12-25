# NOTICE — 借鉴来源与许可证归属

本项目为学习/毕业论文演示项目。在许可证允许范围内借鉴、改编了下列开源
项目的设计与模式；未复制无许可证或限制性许可证仓库的代码。

## 借鉴改编（MIT / Apache-2.0）

### thefrontkit/nextjs-ecommerce-starter — MIT
Copyright (c) 2026 thefrontkit.
https://github.com/thefrontkit/nextjs-ecommerce-starter

借鉴内容：视觉设计系统（暖色米白底色、烧橙主色 oklch(0.45 0.23 30)、
1rem 圆角、uppercase eyebrow 标签、max-w-7xl 布局、Hero 遮罩构图）与
商品卡片、购物车抽屉、结算页的布局模式。React/Next.js 组件未直接使用，
设计语言移植为 `app/static/index.html` 中的原生 CSS（变量集中于 `:root`）。

MIT License 全文见该仓库 LICENSE 文件；本项目保留上述版权与许可声明。

### spree/storefront — MIT
https://github.com/spree/storefront
参考：多地区/多币种与结算页信息结构（设计思路）。

### medusajs/dtc-starter — MIT
https://github.com/medusajs/dtc-starter
参考：商品变体、购物车、订单状态流转的流程设计（设计思路）。

### fastapi/full-stack-fastapi-template — MIT
https://github.com/fastapi/full-stack-fastapi-template
参考：FastAPI 工程结构与鉴权组织思路。

### 客服架构参考（MIT / Apache-2.0）
- XuXueW/ecommerce-support-agent（MIT）— 电商客服、混合 RAG、人工确认、评估
- JaJum/agentic-rag-ecommerce（MIT）— 业务工具、引用溯源、轨迹
- handsomestWei/customer-service-ai-agent（Apache-2.0）— 模块化专家智能体
- ANI-IN/Multi-Agent-Customer-Support（MIT）— 主管路由、工具校验
- JoshuaC215/agent-service-toolkit（MIT）— LangGraph+FastAPI 服务化

以上为架构模式参考，客服代码为本项目原创实现。

## 仅看思路、未复制代码

- Amankhan1009/customer-support-agent（无许可证）
- ro-anderson/multi-agent-rag-customer-support（无许可证）
- m-peker/ecommerce-ai-agent（无许可证）
- saleor/storefront（FSL-1.1-ALv2 限制性许可证）— 仅参考结算/详情页思路
- MANA yerba mate 独立站（https://en.manayerbamate.com/）— 复刻其版式
  结构/色彩系统/字体层级/动效手法（粉彩口味轮播、悬浮 pill 导航、
  scrollytelling 产品旅行、功效卡、产品瓷砖等），素材全部替换为
  KUBAY'S 自有产品图、Tripo 生成的喷雾瓶 3D 模型与原创 SVG 插画，
  未复制其商标、插画原图、文案与包装图
- Three.js（MIT，Copyright © 2010-2023 three.js authors）— 自托管于
  app/static/vendor/（three.module.js / GLTFLoader / MeshoptDecoder /
  BufferGeometryUtils），许可证见 app/static/vendor/LICENSE-three.txt
- Fredoka 字体（SIL OFL 1.1，Copyright 2016 The Fredoka Project
  Authors）— 自托管于 app/static/vendor/fonts/fredoka.woff2，
  许可证见同目录 OFL.txt
- YouTube 设计参考视频 https://www.youtube.com/watch?v=ipvuIOaN5wA

## 原创部分

LangGraph 多智能体客服工作流、混合 RAG 检索、共享业务服务层与数据模型、
商城全部业务逻辑（目录/购物车/结算/模拟支付/订单/售后/后台）、
按压喷雾瓶 SVG 插画与滚动驱动按压喷雾动画、双语种子数据与评估集。
