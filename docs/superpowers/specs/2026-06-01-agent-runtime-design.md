# Agent Runtime 设计文档

**日期:** 2026-06-01
**状态:** Draft

## 1. 概述

将当前分散在 `ChatOrchestrator`、`Executor`、`MCPManager` 中的 agent 职责收敛到一个运行时类 `AgentRuntime`，每个会话一个实例。同时引入 `ConversationManager` 作为会话路由器，统一管理 Runtime 的创建、恢复、销毁。

### 动机

- 当前 `max_tool_rounds`、system_prompt、工具执行等配置分散在各处，无法按会话差异化
- 无 hook 机制，无法插入审计日志、权限审批等自定义逻辑
- 无权限控制，所有会话可用全部工具
- `ChatOrchestrator` 持有过多职责（检索、LLM、Executor 三者都挂它身上）

### 目标

- 每个会话拥有独立的运行时配置（system_prompt、工具权限、迭代上限、hooks）
- 支持会话从 JSONL 文件透明恢复
- 8 个 hook 节点覆盖 agent 完整生命周期
- ChatOrchestrator 精简为纯入口，只持有 ConversationManager

## 2. 架构

```
ChatOrchestrator
  └─ ConversationManager                    # 会话路由器
       └─ dict[str, AgentRuntime]           # conversation_id → 运行时实例
            ├─ AgentSession                 # 对话历史 (JSONL)
            ├─ ToolExecutor                 # 工具分发执行
            │    ├─ SystemToolBackend       # rag_retrieve, web_search, crawl_url
            │    └─ MCPToolBackend          # MCP Server 工具
            ├─ PermissionPolicy             # 工具级白名单/黑名单
            ├─ system_prompt_template: str  # PromptService 模板名
            ├─ system_prompt_vars: dict     # 模板运行时变量
            ├─ max_iterations: int          # ReAct 循环上限
            ├─ llm: LLMService              # 从 Orchestrator 下沉
            ├─ retrieval: RetrievalService  # 从 Orchestrator 下沉
            └─ hooks: dict[str, list[Callable]]
```

### 数据流

```
请求到达
  → ChatOrchestrator.chat() / chat_stream()
    → ConversationManager.get_or_create(conversation_id)
      → [内存中有] 直接返回 AgentRuntime
      → [内存中无] AgentRuntime(conv_id)
          → AgentSession(conv_id)._load()   # 从 JSONL 恢复或空新建
          → fire_hooks("on_create")
    → runtime.run() / run_stream()          # ReAct 循环
      → fire_hooks("before_loop")
      → for round in 1..max_iterations:
          → fire_hooks("before_llm")
          → llm.chat_completion(messages, tools)
          → fire_hooks("after_llm")
          → if no tool_calls: break
          → for each tool_call:
              → permission_policy.is_allowed(tool_name)
              → fire_hooks("before_tool_call")
              → tool_executor.execute(tool_name, args)
              → fire_hooks("after_tool_call")
      → fire_hooks("after_loop")
```

## 3. 组件设计

### 3.1 AgentRuntime

每个会话一个实例，拥有 ReAct 循环和所有相关配置。

```python
class AgentRuntime:
    def __init__(
        self,
        conversation_id: str,
        *,
        system_prompt_template: str = "assistant",
        system_prompt_vars: dict | None = None,
        max_iterations: int = 10,
        permission_policy: PermissionPolicy | None = None,
        hooks: dict[str, list[Callable]] | None = None,
    ):
        self.conversation_id = conversation_id
        self.session = AgentSession(conversation_id)       # 自动 JSONL 恢复
        self.llm = LLMService()
        self.retrieval = RetrievalService()
        self.tool_executor = ToolExecutor()
        self.permission_policy = permission_policy or PermissionPolicy.allow_all()
        self.system_prompt_template = system_prompt_template
        self.system_prompt_vars = system_prompt_vars or {}
        self.max_iterations = max_iterations
        self.hooks = hooks or _default_hooks()

    # ── Public API ──
    async def run(self) -> tuple[str, dict]:
        """ReAct 循环，返回 (final_answer, metadata)"""

    async def run_stream(self) -> AsyncGenerator:
        """ReAct 循环（流式），yield SSE 事件"""

    # ── Internal ──
    async def _fire_hooks(self, point: str, **kwargs):
        """遍历回调链，hook 异常不中断主流程"""

    def _build_system_prompt(self) -> str:
        """动态渲染 system prompt 模板"""
```

- `system_prompt_vars` 中的静态变量 + 自动注入的 `current_time` 合并后传给 `PromptService.get_prompt()`
- `max_iterations` 默认 10，替换当前 Executor 中的硬编码
- 默认 permission 为 `allow_all()`，不改变现有行为

### 3.2 ConversationManager

会话路由器，负责 Runtime 的惰性创建和路由。

```python
class ConversationManager:
    def __init__(self, default_runtime_config: dict | None = None):
        self._runtimes: dict[str, AgentRuntime] = {}
        self._default_config = default_runtime_config or {}

    async def get_or_create(self, conversation_id: str, **overrides) -> AgentRuntime:
        """获取或创建 Runtime。
        
        内存中已有 → 直接返回。
        内存中无 → AgentRuntime(conv_id) → AgentSession 内部尝试 JSONL 恢复
        """

    async def destroy(self, conversation_id: str):
        """销毁 Runtime，触发 on_destroy hooks"""

    def get(self, conversation_id: str) -> AgentRuntime | None:
        """查看 Runtime 是否在内存中，不创建"""
```

生命周期策略：
- **惰性创建**：首次请求时才创建 Runtime
- **JSONL 恢复**：`AgentSession._load()` 在创建时自动尝试从 `sessions/{id}.jsonl` 恢复历史
- **常驻内存**：创建后不主动销毁（与当前 `ChatOrchestrator` 生命周期一致）
- **手动销毁**：提供 `destroy()` 供管理接口调用

### 3.3 ToolExecutor

工具分发器，根据工具名路由到对应的后端执行器。

```python
class ToolExecutor:
    def __init__(self):
        self._backends: list[ToolBackend] = [
            SystemToolBackend(),    # rag_retrieve, web_search, crawl_url
            MCPToolBackend(),       # MCP Server 工具
        ]

    def get_all_tools(self) -> list[dict]:
        """聚合所有后端的工具 schema"""

    async def execute(self, tool_name: str, args: dict) -> dict:
        """路由到对应后端执行"""
```

**ToolBackend 协议：**
```python
class ToolBackend(Protocol):
    def supports(self, tool_name: str) -> bool: ...
    def get_tool_schemas(self) -> list[dict]: ...
    async def execute(self, tool_name: str, args: dict) -> dict: ...
```

**SystemToolBackend**：承接当前 `mcp_manager.py:214-224` 的三个内置工具（rag_retrieve, web_search, crawl_url），直接本地函数调用。

**MCPToolBackend**：持有全局 `MCPManager` 单例引用，通过 `MCPManager.call_tool()` 执行外部 MCP 工具。MCP 连接管理保持全局不变。

### 3.4 PermissionPolicy

工具级权限控制。

```python
class PermissionPolicy:
    def __init__(self, *, allow: set[str] | None = None, deny: set[str] | None = None):
        self._allow = allow   # None = 允许所有（除非在 deny 里）
        self._deny = deny or set()

    def is_allowed(self, tool_name: str) -> bool:
        if tool_name in self._deny:
            return False
        if self._allow is None:
            return True
        return tool_name in self._allow

    @classmethod
    def allow_all(cls) -> "PermissionPolicy": ...    # 默认
    @classmethod
    def whitelist(cls, *tool_names) -> "PermissionPolicy": ...
    @classmethod
    def blacklist(cls, *tool_names) -> "PermissionPolicy": ...
```

规则：deny 优先于 allow。`allow=None` 表示不限制（除非在 deny 中）。

### 3.5 Hooks

8 个 hook 点，回调链模型（Async Callback Chain）。

```python
HookPoints = Literal[
    "before_llm",       # (messages: list[AgentMessage])
    "after_llm",        # (response: LLMResponse)
    "before_tool_call", # (tool_name: str, arguments: dict)
    "after_tool_call",  # (tool_name: str, arguments: dict, result: dict)
    "before_loop",      # (session: AgentSession)
    "after_loop",       # (session: AgentSession, answer: str)
    "on_create",        # (runtime: AgentRuntime)
    "on_destroy",       # (runtime: AgentRuntime)
]
```

- Hook 签名：`async def hook(**kwargs) -> None`
- 按注册顺序依次调用，异常只记日志不中断主流程
- 默认所有 hook 点初始化为空列表 `[]`

### 3.6 ChatOrchestrator（变更后）

精简为纯入口，只持有 `ConversationManager`。

```python
class ChatOrchestrator:
    def __init__(self):
        self.manager = ConversationManager()

    async def chat(self, db, request, user_id, trace_id=None) -> QueryResponse:
        runtime = await self.manager.get_or_create(request.conversation_id)
        ...

    async def chat_stream(self, db, request, user_id, trace_id=None, images=None):
        runtime = await self.manager.get_or_create(request.conversation_id)
        ...
```

`LLMService` 和 `RetrievalService` 下沉到 `AgentRuntime`。

## 4. 文件结构

```
backend/services/agent/
├── __init__.py
├── orchestrator.py            # ChatOrchestrator (精简)
├── conversation_manager.py    # 新增：ConversationManager
├── runtime.py                 # 新增：AgentRuntime (ReAct 循环主体)
├── session.py                 # 保留：AgentSession (不变)
├── tool_executor.py           # 新增：ToolExecutor + ToolBackend 协议
├── system_tool_backend.py     # 新增：系统内置工具后端
├── mcp_tool_backend.py        # 新增：MCP 工具后端
├── permission_policy.py       # 新增：PermissionPolicy
├── hooks.py                   # 新增：HookPoints 类型 + 默认空 hook 字典
```

**删除/大幅削减：**
- `executor.py` — ReAct 逻辑迁入 `runtime.py`

**不变：**
- `session.py`
- `backend/services/mcp/mcp_manager.py` — MCP 连接管理保持全局单例
- `backend/prompts/*.txt` — 模板文件不变
- `backend/api/v1/rag.py` — API 路由接口不变（只改内部实现）

## 5. 兼容性

- API 接口不变，`ChatOrchestrator` 外部签名不变
- `AgentSession` 不变，JSONL 格式不变
- `PromptService` 不变，模板文件不变
- `MCPManager` 全局单例不变
- 默认 `PermissionPolicy.allow_all()` + 空 hooks = 与当前行为完全一致

## 6. 未来扩展

以下不在本次范围内，但设计留有空间：
- ConversationManager 的 TTL 淘汰策略
- ConversationManager 的显式 create/destroy API 端点
- PermissionPolicy 的参数级校验
- Runtime 的 `to_dict()` / `from_dict()` 序列化（用于跨进程迁移）
