# Agent Trace — Interaction Tracing API & Debug View

日期: 2026-05-22
状态: 待评审

---

## 目标

提供会话级 Agent-LLM 交互追溯能力。后端按轮次（turn）分组返回完整的交互数据（思考、工具调用、工具结果、token 消耗、延迟）；前端提供独立调试/审计页面，面向开发者和运维/PM。

## 需求摘要

| 维度 | 决定 |
|------|------|
| 使用者 | 开发者 + 运维/PM |
| 数据粒度 | 按轮次分组（user question → assistant + tool → final answer） |
| 受众复杂度 | 统计卡片 + 折叠面板，信息密度中等 |
| 入口 | 独立页面，从会话列表进入 |

---

## 后端设计

### API

```
GET /api/v1/conversations/{conversation_id}/turns
```

**Response (200):**

```json
{
  "conversation_id": "uuid",
  "title": "会话标题",
  "turns": [
    {
      "turn_id": 1,
      "user_message": "搜索 Python 文章",
      "interactions": [
        {
          "type": "assistant",
          "round": 1,
          "model": "deepseek-chat",
          "content": "我来搜索一下",
          "reasoning": null,
          "tool_calls": [
            {
              "id": "call_1",
              "name": "web_search",
              "arguments": {"query": "Python"}
            }
          ],
          "usage": {"prompt_tokens": 120, "completion_tokens": 80, "total_tokens": 200},
          "duration_ms": 2100
        },
        {
          "type": "tool_result",
          "tool_name": "web_search",
          "tool_call_id": "call_1",
          "content": "搜索结果...",
          "is_error": false,
          "summary": "返回 5 条结果"
        },
        {
          "type": "assistant",
          "round": 2,
          "model": "deepseek-chat",
          "content": "找到了3篇关于Python的文章...",
          "reasoning": null,
          "tool_calls": [],
          "usage": {"prompt_tokens": 350, "completion_tokens": 200, "total_tokens": 550},
          "duration_ms": 3200
        }
      ],
      "stats": {
        "llm_calls": 2,
        "tool_calls": 1,
        "tokens": 750,
        "duration_ms": 5300
      }
    }
  ],
  "summary": {
    "total_turns": 3,
    "total_llm_calls": 5,
    "total_tool_calls": 2,
    "total_tokens": 2500,
    "total_duration_ms": 12000,
    "models_used": ["deepseek-chat", "Qwen/Qwen3-32B"]
  }
}
```

**Response (404):** conversation 不存在或 JSONL 文件无数据。

### 分组逻辑 — `AgentSession.get_turns()`

```python
def get_turns(self) -> List[Dict[str, Any]]:
    """将消息列表按 USER 消息分界，组织为轮次列表。

    一个 turn = 一条 USER 消息 + 随后所有非 USER 消息（直到下一条 USER 或末尾）。
    """
    turns = []
    current_turn = None

    for msg in self.messages:
        if msg.role == MessageRole.USER:
            if current_turn:
                turns.append(current_turn)
            current_turn = {"user_message": msg.content, "interactions": []}
            continue

        if current_turn is None:
            # 文件以非 USER 消息开头（compressed facts 等），跳过
            continue

        if msg.role == MessageRole.ASSISTANT:
            interaction = {
                "type": "assistant",
                "round": 0,  # 在 finalize 阶段填充
                "model": msg.model,
                "content": msg.content or "",
                "reasoning": msg.reasoning,
                "tool_calls": [
                    {"id": tc.id, "name": tc.name, "arguments": tc.arguments}
                    for tc in (msg.tool_calls or [])
                ],
                "usage": msg.usage or {},
                "duration_ms": msg.extra.get("duration_ms", 0),
            }
            current_turn["interactions"].append(interaction)

        elif msg.role == MessageRole.TOOL:
            content = msg.content or ""
            summary = _summarize_for_trace(content, msg.is_error)
            current_turn["interactions"].append({
                "type": "tool_result",
                "tool_name": msg.tool_name or "",
                "tool_call_id": msg.tool_call_id or "",
                "content": content[:2000] if len(content) > 2000 else content,
                "content_truncated": len(content) > 2000,
                "is_error": msg.is_error,
                "summary": summary,
            })

    if current_turn:
        turns.append(current_turn)

    # Finalize: number rounds, compute turn stats, aggregate summary
    return self._finalize_turns(turns)
```

### 统计计算

- **per-turn:** llm_calls = assistant 消息数，tool_calls = tool 消息数，tokens = sum(total_tokens)，duration_ms = sum(duration_ms)
- **summary:** 所有 turn 的聚合 + models_used 去重列表
- assistant round 编号：每个 turn 内重新从 1 开始

### 文件改动

| 文件 | 改动 |
|------|------|
| `backend/services/agent/session.py` | 新增 `get_turns()` 方法 + `_finalize_turns()`, `_summarize_for_trace()` 协助 |
| `backend/api/v1/conversation.py` | 新增 `GET /{conversation_id}/turns` 路由 |
| `backend/schemas/trace.py` | **新建** — TurnSchema, InteractionSchema, TurnStats, TraceSummary Pydantic models |

### 工具结果摘要

对 JSON 结果智能摘要：数组 → "返回 N 条结果"，dict 含 results/count/ success → 对应摘要文本，纯文本 → 截断 120 字符。复用 `Executor._summarize_tool_result` 逻辑。

---

## 前端设计

### 路由与入口

```
/conversations/:id/trace   →   TraceView.vue
```

从 `ConversationDetail` 页面顶部加一个「调试」按钮，点击跳转。

### 页面布局

```
┌──────────────────────────────────────────────────┐
│  ← 返回   会话标题                            [刷新] │
├──────────┬──────────┬──────────┬─────────────────┤
│  总轮次   │  LLM调用  │  工具调用  │  Token 消耗      │  ← StatsCards
│     3     │    5     │    2     │    2500          │
├──────────┴──────────┴──────────┴─────────────────┤
│  模型使用: deepseek-chat, Qwen/Qwen3-32B           │
├──────────────────────────────────────────────────┤
│  ▼ Turn 1: "搜索 Python 文章"       5300ms 750tk  │  ← TurnList / TurnPanel
│  │  ┌──────────────────────────────────────────┐  │
│  │  │ Round 1 · deepseek-chat · 200tk · 2.1s  │  │  ← InteractionItem
│  │  │ ├─ 💭 思考: (无)                         │  │
│  │  │ ├─ 🔧 调用工具: web_search               │  │
│  │  │ │   {"query": "Python"}                 │  │
│  │  │ └─ 📝 内容: "我来搜索一下"               │  │
│  │  ├──────────────────────────────────────────┤  │
│  │  │ 结果 · web_search · 0.3s                │  │  ← InteractionItem
│  │  │ └─ 返回 5 条结果 (展开查看详情)          │  │
│  │  ├──────────────────────────────────────────┤  │
│  │  │ Round 2 · deepseek-chat · 550tk · 3.2s  │  │
│  │  │ └─ 📝 最终回复: "找到了3篇..."           │  │
│  │  └──────────────────────────────────────────┘  │
│  ▶ Turn 2: "你好"                    200tk 1.2s   │
└──────────────────────────────────────────────────┘
```

### 组件树

```
TraceView.vue                    — 页面容器：API 调用、loading/error 状态、布局
├── StatsCards.vue               — 4 个统计卡片 + el-tag 模型使用列表
└── TurnList.vue                 — el-collapse
    └── TurnPanel.vue (v-for)    — el-collapse-item，问题摘要 + 轮统计
        └── InteractionItem.vue  — 按 type 渲染：
                                    assistant → 思考/工具调用/内容
                                    tool_result → 摘要/展开详情/错误标记
```

### 组件职责

| 组件 | 职责 | props |
|------|------|-------|
| `TraceView` | 路由参数获取、API 调用、loading/error、布局骨架 | — |
| `StatsCards` | 纯展示 summary 数据 | `summary: TraceSummary` |
| `TurnList` | 遍历 turns，包裹 el-collapse | `turns: Turn[]` |
| `TurnPanel` | 单轮：问题摘要 + interactions 列表 + 轮级统计 | `turn: Turn` |
| `InteractionItem` | 按 type 条件渲染不同样式 | `interaction: Interaction` |

### 前端文件改动

| 文件 | 改动 |
|------|------|
| `frontend/src/router/index.ts` | 新增 `/conversations/:id/trace` 路由 |
| `frontend/src/views/trace/TraceView.vue` | **新建** — 页面容器 |
| `frontend/src/views/trace/StatsCards.vue` | **新建** — 统计卡片 |
| `frontend/src/views/trace/TurnList.vue` | **新建** — 轮次列表 |
| `frontend/src/views/trace/TurnPanel.vue` | **新建** — 单轮面板 |
| `frontend/src/views/trace/InteractionItem.vue` | **新建** — 交互条目 |
| `frontend/src/api/trace.ts` | **新建** — `getConversationTurns(id)` |
| `frontend/src/views/chat/ConversationDetail.vue` | 加「调试」按钮 |

### 状态处理

- **Loading:** el-skeleton 占位
- **404/空数据:** el-empty + 提示 "该会话暂无交互记录"
- **API 错误:** el-result error + 错误信息 + 重试按钮

---

## 后续扩展（不在本次范围）

- 实时 SSE 推送 trace 数据（当前为历史查询）
- 按模型/tool 筛选
- 导出 JSON/CSV
- Full-content 展开（当前 tool_result content 截断至 2000 字符）

## 测试策略

- `AgentSession.get_turns()` 单元测试：空文件、单轮、多轮含工具调用、compressed facts 开头的消息
- API 测试：404 conversation、正常数据、空 session
- 前端：el-collapse 展开/折叠、统计数据正确渲染、loading/error 状态
