# KIMI 风格主页改造

**Date:** 2026-06-15
**Status:** approved

## 概述

将 ChatView 的空状态（welcome）页面改造为 KIMI 风格的极简居中布局：大字品牌名 + 大输入框 + 功能标签胶囊。保留现有折叠侧边栏。

## 改动范围

| 文件 | 改动程度 | 说明 |
|------|----------|------|
| `frontend/src/views/chat/ChatView.vue` | 重写 welcome 模板 + 样式 | 核心改动 |
| `frontend/src/components/ChatInput.vue` | 新增 hero 模式 | 支持大输入框 + 功能标签 |
| `frontend/src/styles/variables.css` | 轻微新增 | 新增输入框相关变量 |
| `frontend/src/layouts/MainLayout.vue` | 不改 | - |
| `frontend/src/components/Sidebar.vue` | 不改 | - |

## 详细设计

### 1. Welcome 区域（空消息状态）

当前：小 Trophy 图标 + "今天想聊点什么？" + 副标题 + 2x2 快捷问题按钮

改造为垂直居中布局，从上到下：
- **品牌名** — "智能助手"，32px 深色粗体，居中
- **大输入框** — 宽 ~700px（max-width），min-height ~120px，大圆角（16px），柔和阴影，placeholder "输入你的问题..."
- **功能标签行** — 输入框下方一排小胶囊：
  - "📎 上传文件" — 触发文件选择
  - "🖼 上传图片" — 触发图片选择
  - 每个标签：灰色背景、圆角胶囊、hover 变蓝色
- **底部提示** — "按 Enter 发送，Shift+Enter 换行"，灰色小字

### 2. ChatInput hero 模式

新增 `mode` prop：
- `'compact'`（默认）— 当前底部浮动胶囊样式
- `'hero'` — 首页大输入框：更大的 min-height、更大圆角、无外框胶囊改用柔和阴影、更大的字体

新增 `featureTags` slot 或 prop，用于在输入框下方渲染功能标签行。

hero 模式下：
- textarea min-height: 120px（compact: 32px）
- 圆角: var(--radius-lg) 即 16px（compact: var(--radius-full)）
- 字体: 16px（compact: 15px）
- 背景: white，阴影: 0 4px 24px rgba(0,0,0,0.06)
- 去掉整个 input-capsule 的胶囊外框，换成更柔和的卡片风格

### 3. 发送消息后的过渡

第一条消息发送后，welcome 消失 → 显示 messages + 底部 compact 输入框。
逻辑与当前一致，无需额外改动。

### 4. 功能标签交互

- "上传文件" 标签点击 → 触发 ChatInput 的 file input
- "上传图片" 标签点击 → 触发 ChatInput 的 image input
- 标签通过 expose 或 emit 与父组件通信

## 不变的部分

- 侧边栏折叠/展开逻辑
- 路由、store、API 调用
- 消息列表渲染（ChatMessage）
- SSE 流式处理
- 文件上传逻辑
- 整体布局结构（MainLayout）
