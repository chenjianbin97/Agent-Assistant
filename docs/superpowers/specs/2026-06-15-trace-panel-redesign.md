# 右侧 Trace 面板视觉重设计

**Date:** 2026-06-15
**Status:** approved

## 概述

将右侧 trace 面板从深色侧边栏风格重设计为轻量卡片风格，与 KIMI 风格主页协调统一。

## 设计方向

轻量卡片风格：浅灰底板 + 白色圆角卡片，角色用 emoji + 颜色区分，多步推理用左侧竖线串联。

## 改动范围

| 文件 | 操作 | 说明 |
|------|------|------|
| `src/components/RightPanel.vue` | 重写 | 浅色面板，新布局结构 |
| `src/views/trace/StatsCards.vue` | 重写 | 迷你白卡并排，数值颜色区分 |
| `src/views/trace/TurnList.vue` | 不改 | 保留 |
| `src/views/trace/TurnPanel.vue` | 重写 | 可折叠 Turn 卡片，内部交互时间线 |
| `src/views/trace/InteractionItem.vue` | 重写 | 单条交互：emoji 图标 + 颜色标签 + 内容 |

## 设计细节

### RightPanel

- 背景：`#f8fafc`
- Header：白色底 + 下边框，标题"会话追踪" + 刷新按钮 + 进行中指示器
- 折叠态：48px 竖排"调试" + 绿点
- 展开态：360px

### StatsCards

- 4 个白色迷你卡片并排（`flex: 1; min-width: 70px`）
- 数值：`font-size: 18px; font-weight: 700`
- 颜色：Turns=#0f172a, LLM=#4f46e5, Tools=#16a34a, Tokens=#b45309
- 标签：`font-size: 10px; color: #94a3b8`
- 模型行：蓝色小标签 `#eef2ff` 背景 + `#4f46e5` 文字

### TurnPanel

- 白色圆角卡片，`border: 1px solid #e2e8f0; border-radius: 10px`
- 标题栏：Turn 标签（蓝底=简单 QA，黄底=多步推理）+ 用户消息 + LLM/Tool 计数
- 展开后显示交互列表
- 折叠/展开带过渡动画

### InteractionItem

每种交互类型用 emoji + 颜色区分：
- **用户消息**：👤，灰色文字
- **思考**：💭，棕色文字 `#78716c`，浅黄背景
- **工具调用**：🔧，蓝色文字，白底代码块显示参数/结果
- **最终回复**：🤖，深灰文字 `#334155`
- 多步推理：左侧 2px 竖线（`#e2e8f0`）串联
