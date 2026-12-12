# MedGraphRAG Web 前端

基于 [Geeker Admin](https://github.com/HalseySpicy/Geeker-Admin)（MIT）精简改造的 Vue 3 管理台界面，
提供医学问答、知识图谱浏览、实验对比与健康风险评估四类页面。

## 技术栈

| 类别 | 选型 |
|---|---|
| 框架 | Vue 3.5 + TypeScript + Vite 6 |
| UI 组件库 | Element Plus 2.9 |
| 图表 | ECharts 5（力导向关系图、指标柱状图） |
| 状态管理 | Pinia（含持久化） |
| 路由 | Vue Router 4（hash 模式） |
| 请求 | Axios（统一适配后端 `{success, code, message, data, traceId}` 响应结构） |

## 目录说明

```
src/
├── api/
│   ├── index.ts               # Axios 封装：统一响应处理、加载遮罩、静默请求
│   └── modules/
│       ├── medgraphrag.ts     # 问答/图谱/实验接口与 TS 类型
│       └── healthAssessment.ts # 健康风险评估接口与 TS 类型
├── components/ECharts/        # ECharts 封装（已注册 graph 系列）
├── layouts/                   # 后台布局：侧边菜单、头部、标签页、主题抽屉
├── routers/
│   ├── index.ts               # 路由入口（无登录鉴权，静态路由）
│   └── modules/staticRouter.ts # 业务页面路由，同时作为左侧菜单数据源
├── stores/modules/            # 菜单、全局配置、标签页、用户展示信息
└── views/
    ├── qa/index.vue           # 医学问答页
    ├── graph/index.vue        # 知识图谱页
    ├── evaluation/index.vue   # 实验对比页
    └── health-assessment/     # 健康风险评估页
```

## 开发与构建

```bash
npm install
npm run dev        # 开发服务器，默认 http://localhost:5173
npm run type:check # 类型检查
npm run build:pro  # 生产构建（含类型检查），产物在 dist/
```

开发环境下 `/api` 由 Vite 代理转发到 `http://127.0.0.1:5000`（见 `.env.development` 的
`VITE_PROXY` 与 `build/proxy.ts`），因此需先启动 Flask 后端。

## 页面说明

- **医学问答**：输入问题，选择 `LLM 直答 / 普通 RAG / GraphRAG` 三种方式之一；展示回答、本次实际
  参与生成的图谱事实与文本证据（含相似度）、来源链接，以及证据不足提示与图谱实体识别结果。
- **知识图谱**：展示实体/关系概览与分类统计；支持关键词（中文名/英文名/别名）与类型筛选的实体搜索；
  查看实体详情、邻居实体列表，并以 ECharts 力导向图展示关联子图（点击节点可切换当前实体）。
- **实验对比**：展示实验设置、测试规模与指标定义；对照实验数据生成后自动展示指标对比表与柱状图，
  当前后端接口未返回数据时给出明确说明而非空白页。
- **健康风险评估**：提供偏头痛、失眠、胃食管反流三个方向的问卷作答、规则分级、证据展示、
  九段式报告和历史记录。

## 许可与致谢

界面模板改造自 Geeker Admin，遵循 MIT 许可，原始版权声明见 [LICENSE](./LICENSE)。
