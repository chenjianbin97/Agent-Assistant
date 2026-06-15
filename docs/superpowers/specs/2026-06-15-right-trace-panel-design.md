# 右侧 Trace 调试面板

**Date:** 2026-06-15
**Status:** approved

## 概述

将 trace/debug 功能从独立路由页面改为常驻右侧可展开面板，支持历史回溯和实时更新。

## 改动范围

| 文件 | 操作 | 说明 |
|------|------|------|
| `src/components/RightPanel.vue` | 新建 | 右侧面板主组件 |
| `src/stores/trace.ts` | 新建 | Trace 状态管理 Pinia store |
| `src/layouts/MainLayout.vue` | 修改 | 加入右侧面板，三栏布局 |
| `src/components/Sidebar.vue` | 修改 | "调"按钮改为展开右侧面板 |
| `src/router/index.ts` | 修改 | 移除 trace 路由 |
| `src/views/trace/TraceView.vue` | 不改（废弃） | 独立页面不再使用 |
| `src/views/trace/StatsCards.vue` | 不改 | 复用 |
| `src/views/trace/TurnList.vue` | 不改 | 复用 |
| `src/views/trace/TurnPanel.vue` | 不改 | 复用 |
| `src/views/trace/InteractionItem.vue` | 不改 | 复用 |

## 详细设计

### 1. 布局结构

三栏布局（左 sidebar + 中 content + 右 panel），与左侧边栏风格一致：

- 默认折叠：48px 宽，竖排显示 "调 试" 文字
- 悬停展开：360px 宽
- 数据指示器：折叠态下有新交互时显示绿色小圆点

### 2. RightPanel 组件

展开态从上到下：
- **面板头部** — "会话追踪" + 刷新按钮
- **StatsCards** — 4 统计卡片（复用）+ 模型标签行
- **TurnList** — el-collapse 轮次列表（复用 TurnPanel + InteractionItem）
- **实时指示器** — 当前 turn 进行中，绿色脉冲动画

数据来源：traceStore

### 3. traceStore (Pinia)

```
state:
  conversationId: string | null
  turns: Turn[]
  summary: TraceSummary | null
  loading: boolean
  activeTurn: Turn | null          # 当前 SSE 进行中的 turn

actions:
  fetchTurns(conversationId)        # API 加载历史
  startTurn(userMessage: string)    # SSE 开始新 turn
  appendInteraction(ix: Interaction) # 实时追加交互
  finishTurn(stats: TurnStats)       # SSE done
  reset()                           # 清空
```

### 4. 实时更新流程

1. 用户发送消息 → chatStore.sendMessage() 发起 SSE
2. traceStore.startTurn() 创建空 Turn
3. SSE tool_call → appendInteraction({type:'tool_call', ...})
4. SSE tool_result → appendInteraction({type:'tool_result', ...})
5. SSE content → 记录到 assistant interaction
6. SSE done → finishTurn(stats)，可选 API 完整刷新

### 5. Sidebar 改动

- "调"按钮不再跳转路由，改为：
  1. traceStore.fetchTurns(conversationId)
  2. 展开右侧面板

### 6. 路由改动

- 移除 `/conversations/:id/trace` 路由
