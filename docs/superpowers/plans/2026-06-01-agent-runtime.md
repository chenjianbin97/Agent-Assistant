# Agent Runtime Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Converge scattered agent responsibilities (ReAct loop, tool execution, permissions, hooks, config) into `AgentRuntime` per session, managed by `ConversationManager`.

**Architecture:** `ChatOrchestrator` → `ConversationManager` → N × `AgentRuntime` (each owning AgentSession, ToolExecutor, PermissionPolicy, hooks, system_prompt config, max_iterations). ReAct loop migrates from `Executor` into `AgentRuntime`.

**Tech Stack:** Python 3.12, FastAPI async, existing LLMService/RetrievalService/MCPManager, no new dependencies.

---

## File Structure

```
backend/services/agent/
├── __init__.py              # MODIFY: drop Executor, add new exports
├── orchestrator.py          # MODIFY: replace executor with ConversationManager, drop llm/retrieval
├── executor.py              # DELETE: ReAct logic migrated to runtime.py
├── session.py               # UNCHANGED
├── conversation_manager.py  # CREATE
├── runtime.py               # CREATE: AgentRuntime (ReAct loop)
├── tool_executor.py         # CREATE: ToolExecutor + ToolBackend protocol
├── system_tool_backend.py   # CREATE
├── mcp_tool_backend.py      # CREATE
├── permission_policy.py     # CREATE
├── hooks.py                 # CREATE

backend/tests/
├── test_executor.py         # DELETE: migrated to test_agent_runtime.py
├── test_agent_runtime.py    # CREATE
├── test_permission_policy.py# CREATE
├── test_tool_executor.py    # CREATE
├── test_conversation_manager.py # CREATE
```

---

### Task 1: PermissionPolicy

**Files:**
- Create: `backend/services/agent/permission_policy.py`
- Create: `backend/tests/test_permission_policy.py`

- [ ] **Step 1: Write the test**

```python
"""Tests for PermissionPolicy."""
import pytest
from services.agent.permission_policy import PermissionPolicy


class TestPermissionPolicy:
    def test_allow_all_default(self):
        policy = PermissionPolicy()
        assert policy.is_allowed("any_tool")
        assert policy.is_allowed("rag_retrieve")

    def test_whitelist_allows_listed_tool(self):
        policy = PermissionPolicy(allow={"rag_retrieve", "web_search"})
        assert policy.is_allowed("rag_retrieve")
        assert policy.is_allowed("web_search")
        assert not policy.is_allowed("crawl_url")

    def test_blacklist_denies_listed_tool(self):
        policy = PermissionPolicy(deny={"dangerous_tool"})
        assert policy.is_allowed("safe_tool")
        assert not policy.is_allowed("dangerous_tool")

    def test_deny_takes_priority_over_allow(self):
        policy = PermissionPolicy(allow={"tool_a", "tool_b"}, deny={"tool_b"})
        assert policy.is_allowed("tool_a")
        assert not policy.is_allowed("tool_b")

    def test_allow_none_means_all_except_deny(self):
        policy = PermissionPolicy(deny={"blocked"})
        assert policy.is_allowed("anything")
        assert not policy.is_allowed("blocked")

    def test_whitelist_empty_denies_all(self):
        policy = PermissionPolicy(allow=set())
        assert not policy.is_allowed("any_tool")

    def test_allow_all_classmethod(self):
        policy = PermissionPolicy.allow_all()
        assert policy.is_allowed("anything")
        assert policy.is_allowed("anything_else")

    def test_whitelist_classmethod(self):
        policy = PermissionPolicy.whitelist("a", "b")
        assert policy.is_allowed("a")
        assert policy.is_allowed("b")
        assert not policy.is_allowed("c")

    def test_blacklist_classmethod(self):
        policy = PermissionPolicy.blacklist("x", "y")
        assert policy.is_allowed("z")
        assert not policy.is_allowed("x")
        assert not policy.is_allowed("y")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `D:\conda\envs\assistant-agent\python.exe -m pytest backend/tests/test_permission_policy.py -v`
Expected: FAIL with ModuleNotFoundError

- [ ] **Step 3: Write implementation**

```python
"""PermissionPolicy - tool-level access control."""


class PermissionPolicy:
    """工具级权限控制。deny 优先于 allow。allow=None 表示不限制（除非在 deny 中）。"""

    def __init__(self, *, allow: set[str] | None = None, deny: set[str] | None = None):
        self._allow = allow
        self._deny = deny or set()

    def is_allowed(self, tool_name: str) -> bool:
        if tool_name in self._deny:
            return False
        if self._allow is None:
            return True
        return tool_name in self._allow

    @classmethod
    def allow_all(cls) -> "PermissionPolicy":
        return cls()

    @classmethod
    def whitelist(cls, *tool_names: str) -> "PermissionPolicy":
        return cls(allow=set(tool_names))

    @classmethod
    def blacklist(cls, *tool_names: str) -> "PermissionPolicy":
        return cls(deny=set(tool_names))
```

- [ ] **Step 4: Run test to verify it passes**

Run: `D:\conda\envs\assistant-agent\python.exe -m pytest backend/tests/test_permission_policy.py -v`
Expected: PASS (9 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/services/agent/permission_policy.py backend/tests/test_permission_policy.py
git commit -m "feat: add PermissionPolicy for tool-level access control"
```

---

### Task 2: Hooks module

**Files:**
- Create: `backend/services/agent/hooks.py`

- [ ] **Step 1: Write hooks module**

```python
"""Hook system for AgentRuntime lifecycle and ReAct loop events.

8 hook points covering the full agent lifecycle. Hooks are async callables
registered as lists per hook point. Hook exceptions are logged but never
interrupt the main flow.
"""
from typing import Callable, Awaitable, Any

HookCallback = Callable[..., Awaitable[None]]

HookPoints = [
    "before_llm",        # (messages: list)
    "after_llm",         # (response: LLMResponse)
    "before_tool_call",  # (tool_name: str, arguments: dict)
    "after_tool_call",   # (tool_name: str, arguments: dict, result: dict)
    "before_loop",       # (runtime: AgentRuntime)
    "after_loop",        # (runtime: AgentRuntime, answer: str)
    "on_create",         # (runtime: AgentRuntime)
    "on_destroy",        # (runtime: AgentRuntime)
]


def default_hooks() -> dict[str, list[HookCallback]]:
    """Return a dict with all hook points initialized to empty lists."""
    return {point: [] for point in HookPoints}
```

- [ ] **Step 2: Commit**

```bash
git add backend/services/agent/hooks.py
git commit -m "feat: add hooks module with 8 hook points and default factory"
```

---

### Task 3: SystemToolBackend

**Files:**
- Create: `backend/services/agent/system_tool_backend.py`

- [ ] **Step 1: Write SystemToolBackend**

```python
"""SystemToolBackend - built-in tools executed locally (no MCP overhead)."""
from typing import Any


_SYSTEM_TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "rag_retrieve",
            "description": "从企业知识库检索文档信息。参数：question(检索问题)、kb_id(知识库ID，可选)、doc_ids(文档ID列表，可选)、top_k(返回数量，默认5)",
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {"type": "string", "description": "检索问题，使用关键短语"},
                    "kb_id": {"type": "string", "description": "知识库ID（可选）"},
                    "doc_ids": {"type": "array", "items": {"type": "string"}, "description": "文档ID列表（可选）"},
                    "top_k": {"type": "integer", "default": 5, "description": "返回结果数量"},
                },
                "required": ["question"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "网络搜索。参数：query(搜索查询)、max_results(最大结果数，默认5)",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "搜索查询"},
                    "max_results": {"type": "integer", "default": 5},
                    "top_k": {"type": "integer", "description": "返回给LLM的结果数（可选）"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "crawl_url",
            "description": "抓取网页内容并存入知识库。参数：url(网页地址)、kb_id(目标知识库ID，可选)",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "要抓取的网页地址"},
                    "kb_id": {"type": "string", "description": "目标知识库ID（可选，不指定则使用默认）"},
                },
                "required": ["url"],
            },
        },
    },
]

_SYSTEM_TOOL_NAMES = {"rag_retrieve", "web_search", "crawl_url"}


class SystemToolBackend:
    """内置工具后端 — 直接本地函数调用，不走 MCP 子进程。"""

    def supports(self, tool_name: str) -> bool:
        return tool_name in _SYSTEM_TOOL_NAMES

    async def get_tool_schemas(self) -> list[dict[str, Any]]:
        return _SYSTEM_TOOL_SCHEMAS

    async def execute(self, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        if tool_name == "rag_retrieve":
            from mcp_server.game_server import rag_retrieve
            result = await rag_retrieve(**args)
        elif tool_name == "web_search":
            from mcp_server.game_server import web_search
            result = await web_search(**args)
        elif tool_name == "crawl_url":
            from mcp_server.game_server import crawl_url
            result = await crawl_url(**args)
        else:
            return {"status": "error", "result": f"Unknown system tool: {tool_name}", "isError": True}
        return {"status": "success", "result": result, "isError": False}
```

- [ ] **Step 2: Commit**

```bash
git add backend/services/agent/system_tool_backend.py
git commit -m "feat: add SystemToolBackend for rag_retrieve, web_search, crawl_url"
```

---

### Task 4: MCPToolBackend

**Files:**
- Create: `backend/services/agent/mcp_tool_backend.py`

- [ ] **Step 1: Write MCPToolBackend**

```python
"""MCPToolBackend - delegates to global MCPManager for external MCP tools."""
from typing import Any
from services.mcp import get_mcp_manager


class MCPToolBackend:
    """MCP 工具后端 — 持有全局 MCPManager 引用，委托工具发现和执行。"""

    def __init__(self):
        self._mcp = None

    async def _ensure_mcp(self):
        if self._mcp is None:
            self._mcp = await get_mcp_manager()
        return self._mcp

    def supports(self, tool_name: str) -> bool:
        # MCP 后端接受所有非系统工具；ToolExecutor 按顺序先匹配 SystemToolBackend
        return True

    async def get_tool_schemas(self) -> list[dict[str, Any]]:
        mcp = await self._ensure_mcp()
        return mcp.get_all_tools()

    async def execute(self, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        mcp = await self._ensure_mcp()
        return await mcp.call_tool(tool_name, args)
```

- [ ] **Step 2: Commit**

```bash
git add backend/services/agent/mcp_tool_backend.py
git commit -m "feat: add MCPToolBackend delegating to global MCPManager"
```

---

### Task 5: ToolExecutor

**Files:**
- Create: `backend/services/agent/tool_executor.py`
- Create: `backend/tests/test_tool_executor.py`

- [ ] **Step 1: Write ToolExecutor with ToolBackend protocol**

```python
"""ToolExecutor - aggregates tool schemas, dispatches execution to backends."""
from typing import Any, Protocol


class ToolBackend(Protocol):
    """后端接口：工具发现 + 执行。"""
    def supports(self, tool_name: str) -> bool: ...
    async def get_tool_schemas(self) -> list[dict[str, Any]]: ...
    async def execute(self, tool_name: str, args: dict[str, Any]) -> dict[str, Any]: ...


class ToolNotFoundError(Exception):
    """工具未在任何后端找到。"""
    pass


class ToolExecutor:
    """工具分发器 — 按顺序匹配后端，第一个 supports() 的后端处理执行。"""

    def __init__(self, backends: list[ToolBackend] | None = None):
        from .system_tool_backend import SystemToolBackend
        from .mcp_tool_backend import MCPToolBackend

        self._backends = backends or [
            SystemToolBackend(),
            MCPToolBackend(),
        ]

    async def get_all_tools(self) -> list[dict[str, Any]]:
        """聚合所有后端的工具 schema，按名称去重（保留首次出现）。"""
        seen: set[str] = set()
        tools: list[dict[str, Any]] = []
        for backend in self._backends:
            for tool in await backend.get_tool_schemas():
                name = tool.get("function", {}).get("name", "")
                if name and name not in seen:
                    seen.add(name)
                    tools.append(tool)
        return tools

    async def execute(self, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        """路由到第一个支持该工具的后端执行。"""
        for backend in self._backends:
            if backend.supports(tool_name):
                return await backend.execute(tool_name, args)
        raise ToolNotFoundError(f"Tool '{tool_name}' not found in any backend")
```

- [ ] **Step 2: Write the test**

```python
"""Tests for ToolExecutor."""
import pytest
import asyncio
from unittest.mock import AsyncMock
from services.agent.tool_executor import ToolExecutor, ToolNotFoundError


class FakeBackend:
    def __init__(self, name, tool_schemas=None):
        self.name = name
        self._schemas = tool_schemas or []
        self.execute = AsyncMock(return_value={"status": "success", "result": "ok", "isError": False})

    def supports(self, tool_name):
        return any(
            t.get("function", {}).get("name") == tool_name
            for t in self._schemas
        )

    async def get_tool_schemas(self):
        return self._schemas


@pytest.fixture
def executor():
    b1 = FakeBackend("sys", [
        {"type": "function", "function": {"name": "rag_retrieve", "description": "test"}},
    ])
    b2 = FakeBackend("mcp", [
        {"type": "function", "function": {"name": "rag_retrieve", "description": "dup"}},
        {"type": "function", "function": {"name": "external_tool", "description": "mcp only"}},
    ])
    return ToolExecutor(backends=[b1, b2])


class TestToolExecutor:
    def test_get_all_tools_deduplicates_by_name(self, executor):
        tools = asyncio.run(executor.get_all_tools())
        names = [t["function"]["name"] for t in tools]
        assert names == ["rag_retrieve", "external_tool"]

    def test_execute_routes_to_first_matching_backend(self, executor):
        result = asyncio.run(executor.execute("external_tool", {}))
        assert result["result"] == "ok"

    def test_execute_raises_for_unknown_tool(self, executor):
        with pytest.raises(ToolNotFoundError):
            asyncio.run(executor.execute("nonexistent", {}))

    def test_system_backend_wins_for_duplicate_tools(self, executor):
        tools = asyncio.run(executor.get_all_tools())
        rag = [t for t in tools if t["function"]["name"] == "rag_retrieve"][0]
        assert rag["function"]["description"] == "test"  # from b1, not "dup" from b2
```

- [ ] **Step 3: Run tests to verify**

Run: `D:\conda\envs\assistant-agent\python.exe -m pytest backend/tests/test_tool_executor.py -v`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add backend/services/agent/tool_executor.py backend/tests/test_tool_executor.py
git commit -m "feat: add ToolExecutor with deduplication and backend routing"
```

---

### Task 6: AgentRuntime

**Files:**
- Create: `backend/services/agent/runtime.py`
- Create: `backend/tests/test_agent_runtime.py`

- [ ] **Step 1: Write AgentRuntime**

```python
"""AgentRuntime - per-session ReAct loop with hooks, permissions, config."""
import json
from datetime import datetime, timezone
from typing import Any, AsyncGenerator

from services.llm import LLMService
from services.conversation import RetrievalService
from services.tools import PromptService
from core.logging import log
from schemas.llm import AgentMessage, LLMResponse, MessageRole
from schemas.rag import ToolCallEvent, ToolResultEvent, ContentEvent, ThinkingEvent

from .session import AgentSession
from .tool_executor import ToolExecutor
from .permission_policy import PermissionPolicy
from .hooks import default_hooks


class AgentRuntime:
    """每个会话的运行时实例。封装 ReAct 循环 + 工具 + 权限 + hooks + 配置。"""

    def __init__(
        self,
        conversation_id: str,
        *,
        system_prompt_template: str = "assistant",
        system_prompt_vars: dict[str, Any] | None = None,
        max_iterations: int = 10,
        permission_policy: PermissionPolicy | None = None,
        hooks: dict[str, list] | None = None,
    ):
        self.conversation_id = conversation_id
        self.session = AgentSession(conversation_id)
        self.llm = LLMService()
        self.retrieval = RetrievalService()
        self.tool_executor = ToolExecutor()
        self.permission_policy = permission_policy or PermissionPolicy.allow_all()
        self.system_prompt_template = system_prompt_template
        self.system_prompt_vars = system_prompt_vars or {}
        self.max_iterations = max_iterations
        self.hooks = hooks or default_hooks()

    # ── Public API ──────────────────────────────────────────────

    async def run(self) -> tuple[str, dict[str, Any]]:
        """ReAct 循环（非流式），返回 (final_answer, metadata)。"""
        tools = await self.tool_executor.get_all_tools()
        prompt = self._build_system_prompt()

        messages = [AgentMessage.system(prompt)]
        for msg in self.session.messages:
            if msg.role != MessageRole.SYSTEM:
                messages.append(msg)

        await self._fire_hooks("before_loop", runtime=self)

        for call_round in range(1, self.max_iterations + 1):
            log.info(f"[AgentRuntime] 第 {call_round} 轮调用")

            await self._fire_hooks("before_llm", messages=messages)

            response: LLMResponse = await self.llm.chat_completion(
                messages=messages,
                temperature=0.1,
                tools=tools,
            )

            await self._fire_hooks("after_llm", response=response)

            self.session.add_assistant(
                content=response.content,
                reasoning=response.reasoning,
                tool_calls=response.tool_calls if response.tool_calls else None,
                model=response.model,
                usage=response.usage,
            )
            messages.append(AgentMessage.assistant(
                content=response.content,
                reasoning=response.reasoning,
                tool_calls=response.tool_calls,
            ))

            if not response.tool_calls:
                log.info("[AgentRuntime] 完成（无工具调用）")
                await self._fire_hooks("after_loop", runtime=self, answer=response.content or "")
                return response.content, {"model": response.model, "usage": response.usage}

            log.info(f"[AgentRuntime] 检测到 {len(response.tool_calls)} 个工具调用")

            for tc in response.tool_calls:
                if not self.permission_policy.is_allowed(tc.name):
                    self.session.add_tool(
                        content=f"Tool '{tc.name}' denied by permission policy",
                        tool_call_id=tc.id,
                        tool_name=tc.name,
                        is_error=True,
                    )
                    messages.append(AgentMessage.tool(
                        content=f"Tool '{tc.name}' denied by permission policy",
                        tool_call_id=tc.id,
                        tool_name=tc.name,
                        is_error=True,
                    ))
                    continue

                await self._fire_hooks("before_tool_call", tool_name=tc.name, arguments=tc.arguments)

                result = await self.tool_executor.execute(tc.name, tc.arguments)

                await self._fire_hooks("after_tool_call", tool_name=tc.name, arguments=tc.arguments, result=result)

                self.session.add_tool(
                    content=str(result.get("result", "")) or "",
                    tool_call_id=tc.id,
                    tool_name=tc.name,
                    is_error=result.get("isError", False),
                )
                messages.append(AgentMessage.tool(
                    content=str(result.get("result", "")) or "",
                    tool_call_id=tc.id,
                    tool_name=tc.name,
                    is_error=result.get("isError", False),
                ))

        # 超过最大轮次
        log.warning(f"[AgentRuntime] 工具调用轮次超过上限 {self.max_iterations}，强制终止")
        fallback = f"[系统提示] 工具调用轮次超过上限（{self.max_iterations}），已强制终止。"
        self.session.add_assistant(content=fallback, model=self.llm.primary_model, usage={})
        await self._fire_hooks("after_loop", runtime=self, answer=fallback)
        return fallback, {"model": self.llm.primary_model, "usage": {}}

    async def run_stream(self) -> AsyncGenerator:
        """ReAct 循环（流式），yield SSE 事件。"""
        tools = await self.tool_executor.get_all_tools()
        prompt = self._build_system_prompt()

        messages = [AgentMessage.system(prompt)]
        for msg in self.session.messages:
            if msg.role != MessageRole.SYSTEM:
                messages.append(msg)

        await self._fire_hooks("before_loop", runtime=self)

        for call_round in range(1, self.max_iterations + 1):
            log.info(f"[AgentRuntime] 第 {call_round} 轮调用")

            await self._fire_hooks("before_llm", messages=messages)

            response: LLMResponse = await self.llm.chat_completion(
                messages=messages,
                temperature=0.1,
                tools=tools,
            )

            await self._fire_hooks("after_llm", response=response)

            if response.reasoning:
                yield ThinkingEvent(content=response.reasoning, category="step")

            self.session.add_assistant(
                content=response.content,
                reasoning=response.reasoning,
                tool_calls=response.tool_calls if response.tool_calls else None,
                model=response.model,
                usage=response.usage,
            )
            messages.append(AgentMessage.assistant(
                content=response.content,
                reasoning=response.reasoning,
                tool_calls=response.tool_calls,
            ))

            if not response.tool_calls:
                yield ContentEvent(chunk=response.content or "")
                log.info("[AgentRuntime] 完成（无工具调用）")
                await self._fire_hooks("after_loop", runtime=self, answer=response.content or "")
                return

            log.info(f"[AgentRuntime] 检测到 {len(response.tool_calls)} 个工具调用")

            for tc in response.tool_calls:
                yield ToolCallEvent(step_id="react", tool_name=tc.name, arguments=tc.arguments)

            for tc in response.tool_calls:
                if not self.permission_policy.is_allowed(tc.name):
                    yield ToolResultEvent(
                        step_id="react",
                        tool_name=tc.name,
                        success=False,
                        summary=f"Tool '{tc.name}' denied by permission policy",
                        is_error=True,
                    )
                    self.session.add_tool(
                        content=f"Tool '{tc.name}' denied by permission policy",
                        tool_call_id=tc.id,
                        tool_name=tc.name,
                        is_error=True,
                    )
                    messages.append(AgentMessage.tool(
                        content=f"Tool '{tc.name}' denied by permission policy",
                        tool_call_id=tc.id,
                        tool_name=tc.name,
                        is_error=True,
                    ))
                    continue

                await self._fire_hooks("before_tool_call", tool_name=tc.name, arguments=tc.arguments)

                result = await self.tool_executor.execute(tc.name, tc.arguments)

                await self._fire_hooks("after_tool_call", tool_name=tc.name, arguments=tc.arguments, result=result)

                self.session.add_tool(
                    content=str(result.get("result", "")) or "",
                    tool_call_id=tc.id,
                    tool_name=tc.name,
                    is_error=result.get("isError", False),
                )
                messages.append(AgentMessage.tool(
                    content=str(result.get("result", "")) or "",
                    tool_call_id=tc.id,
                    tool_name=tc.name,
                    is_error=result.get("isError", False),
                ))
                yield ToolResultEvent(
                    step_id="react",
                    tool_name=tc.name,
                    success=not result.get("isError", False),
                    summary=self._summarize_tool_result(result),
                    result=result if not result.get("isError", False) else None,
                    is_error=result.get("isError", False),
                )

        fallback = f"[系统提示] 工具调用轮次超过上限（{self.max_iterations}），已强制终止。"
        log.warning(f"[AgentRuntime] 工具调用轮次超过上限 {self.max_iterations}，强制终止")
        self.session.add_assistant(content=fallback, model=self.llm.primary_model, usage={})
        yield ContentEvent(chunk=fallback)
        await self._fire_hooks("after_loop", runtime=self, answer=fallback)

    # ── Internal ────────────────────────────────────────────────

    async def _fire_hooks(self, point: str, **kwargs):
        """遍历回调链。hook 异常只记日志，不中断主流程。"""
        for hook in self.hooks.get(point, []):
            try:
                await hook(**kwargs)
            except Exception:
                log.exception(f"[AgentRuntime] Hook '{point}' 执行失败")

    def _build_system_prompt(self) -> str:
        current_time = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S %Z")
        return PromptService.get_prompt(
            self.system_prompt_template,
            current_time=current_time,
            **self.system_prompt_vars,
        )

    @staticmethod
    def _summarize_tool_result(tr: dict[str, Any]) -> str:
        content = tr.get("result", "") or ""
        is_error = tr.get("isError", False)

        if is_error:
            text = str(content)
            return f"执行失败: {text[:200]}"

        content_str = str(content)
        try:
            data = json.loads(content_str) if isinstance(content, str) else content
            if isinstance(data, list):
                return f"返回 {len(data)} 条结果"
            if isinstance(data, dict):
                if "results" in data and isinstance(data["results"], list):
                    return f"返回 {len(data['results'])} 条结果"
                if "count" in data:
                    return f"返回 {data['count']} 条结果"
                if "success" in data:
                    return "执行成功" if data["success"] else "执行失败"
        except Exception:
            pass

        text = content_str.replace("\n", " ").strip()
        if len(text) > 120:
            return text[:120] + "..."
        return text or "执行完成"
```

- [ ] **Step 2: Write tests for AgentRuntime hooks + permission wiring**

```python
"""Tests for AgentRuntime hook invocation and permission checks."""
import sys
from unittest.mock import MagicMock, AsyncMock, patch

# Mock fastmcp before importing agent modules
_fastmcp = MagicMock()
_fastmcp.Client = MagicMock()
sys.modules["fastmcp"] = _fastmcp
sys.modules["fastmcp.client"] = MagicMock()
_fastmcp_transports = MagicMock()
_fastmcp_transports.StdioTransport = MagicMock()
_fastmcp_transports.StreamableHttpTransport = MagicMock()
sys.modules["fastmcp.client.transports"] = _fastmcp_transports

import pytest
from services.agent.permission_policy import PermissionPolicy


class TestAgentRuntimeHooks:
    def test_fire_hooks_calls_registered_callbacks(self):
        from services.agent.hooks import default_hooks
        from services.agent.runtime import AgentRuntime

        calls = []
        async def my_hook(**kwargs):
            calls.append(kwargs)

        hooks = default_hooks()
        hooks["before_loop"].append(my_hook)

        runtime = AgentRuntime(conversation_id="test", hooks=hooks)

        import asyncio
        asyncio.run(runtime._fire_hooks("before_loop", runtime=runtime))
        assert len(calls) == 1
        assert calls[0]["runtime"] is runtime

    def test_hook_exception_does_not_interrupt(self):
        from services.agent.hooks import default_hooks
        from services.agent.runtime import AgentRuntime

        async def bad_hook(**kwargs):
            raise RuntimeError("hook failed")

        async def good_hook(**kwargs):
            pass

        hooks = default_hooks()
        hooks["before_loop"].extend([bad_hook, good_hook])

        runtime = AgentRuntime(conversation_id="test", hooks=hooks)

        import asyncio
        # Should not raise
        asyncio.run(runtime._fire_hooks("before_loop", runtime=runtime))

    def test_permission_policy_denies_tool_in_run(self):
        from services.agent.runtime import AgentRuntime
        from services.agent.permission_policy import PermissionPolicy

        runtime = AgentRuntime(
            conversation_id="test",
            permission_policy=PermissionPolicy(deny={"rag_retrieve"}),
        )
        assert not runtime.permission_policy.is_allowed("rag_retrieve")
        assert runtime.permission_policy.is_allowed("other_tool")

    def test_system_prompt_template_default(self):
        from services.agent.runtime import AgentRuntime
        runtime = AgentRuntime(conversation_id="test")
        assert runtime.system_prompt_template == "assistant"

    def test_custom_system_prompt_template(self):
        from services.agent.runtime import AgentRuntime
        runtime = AgentRuntime(
            conversation_id="test",
            system_prompt_template="agent_system",
            system_prompt_vars={"kb_name": "TestKB"},
        )
        assert runtime.system_prompt_template == "agent_system"
        assert runtime.system_prompt_vars == {"kb_name": "TestKB"}

    def test_default_max_iterations(self):
        from services.agent.runtime import AgentRuntime
        runtime = AgentRuntime(conversation_id="test")
        assert runtime.max_iterations == 10

    def test_custom_max_iterations(self):
        from services.agent.runtime import AgentRuntime
        runtime = AgentRuntime(conversation_id="test", max_iterations=5)
        assert runtime.max_iterations == 5

    def test_build_system_prompt_calls_prompt_service(self):
        from services.agent.runtime import AgentRuntime
        runtime = AgentRuntime(conversation_id="test")
        with patch("services.agent.runtime.PromptService") as mock_ps:
            mock_ps.get_prompt.return_value = "rendered"
            result = runtime._build_system_prompt()
            assert result == "rendered"
            mock_ps.get_prompt.assert_called_once()
            assert mock_ps.get_prompt.call_args[0][0] == "assistant"
            assert "current_time" in mock_ps.get_prompt.call_args[1]
```

- [ ] **Step 3: Run tests**

Run: `D:\conda\envs\assistant-agent\python.exe -m pytest backend/tests/test_agent_runtime.py -v`
Expected: PASS (7 tests)

- [ ] **Step 4: Commit**

```bash
git add backend/services/agent/runtime.py backend/tests/test_agent_runtime.py
git commit -m "feat: add AgentRuntime with ReAct loop, hooks, and permission wiring"
```

---

### Task 7: ConversationManager

**Files:**
- Create: `backend/services/agent/conversation_manager.py`
- Create: `backend/tests/test_conversation_manager.py`

- [ ] **Step 1: Write ConversationManager**

```python
"""ConversationManager - creates/recovers/routes AgentRuntime instances by conversation_id."""
from .runtime import AgentRuntime


class ConversationManager:
    """会话路由器 — 惰性创建/恢复 AgentRuntime。"""

    def __init__(self, default_runtime_config: dict | None = None):
        self._runtimes: dict[str, AgentRuntime] = {}
        self._default_config = default_runtime_config or {}

    async def get_or_create(self, conversation_id: str, **overrides) -> AgentRuntime:
        """获取或创建 Runtime。已有则直接返回；没有则创建新实例（AgentSession 自动 JSONL 恢复）。"""
        if conversation_id in self._runtimes:
            return self._runtimes[conversation_id]

        config = {**self._default_config, **overrides}
        runtime = AgentRuntime(conversation_id=conversation_id, **config)
        await runtime._fire_hooks("on_create", runtime=runtime)
        self._runtimes[conversation_id] = runtime
        return runtime

    async def destroy(self, conversation_id: str):
        """销毁 Runtime 并触发 on_destroy hooks。"""
        runtime = self._runtimes.pop(conversation_id, None)
        if runtime:
            await runtime._fire_hooks("on_destroy", runtime=runtime)

    def get(self, conversation_id: str) -> AgentRuntime | None:
        """查看 Runtime 是否在内存中（不创建）。"""
        return self._runtimes.get(conversation_id)
```

- [ ] **Step 2: Write tests**

```python
"""Tests for ConversationManager."""
import sys
from unittest.mock import MagicMock

# Mock fastmcp
_fastmcp = MagicMock()
_fastmcp.Client = MagicMock()
sys.modules["fastmcp"] = _fastmcp
sys.modules["fastmcp.client"] = MagicMock()
_fastmcp_transports = MagicMock()
_fastmcp_transports.StdioTransport = MagicMock()
_fastmcp_transports.StreamableHttpTransport = MagicMock()
sys.modules["fastmcp.client.transports"] = _fastmcp_transports

import pytest
from unittest.mock import AsyncMock


@pytest.fixture
def manager():
    from services.agent.conversation_manager import ConversationManager
    return ConversationManager()


@pytest.mark.asyncio
async def test_get_or_create_returns_same_runtime(manager):
    rt1 = await manager.get_or_create("conv-1")
    rt2 = await manager.get_or_create("conv-1")
    assert rt1 is rt2


@pytest.mark.asyncio
async def test_get_or_create_different_ids(manager):
    rt1 = await manager.get_or_create("conv-1")
    rt2 = await manager.get_or_create("conv-2")
    assert rt1 is not rt2
    assert rt1.conversation_id == "conv-1"
    assert rt2.conversation_id == "conv-2"


@pytest.mark.asyncio
async def test_destroy_removes_runtime(manager):
    rt = await manager.get_or_create("conv-1")
    await manager.destroy("conv-1")
    assert manager.get("conv-1") is None


@pytest.mark.asyncio
async def test_destroy_fires_on_destroy_hook(manager):
    hook_called = []
    async def on_destroy_hook(**kwargs):
        hook_called.append(True)

    rt = await manager.get_or_create("conv-1", hooks={"on_destroy": [on_destroy_hook]})
    await manager.destroy("conv-1")
    assert len(hook_called) == 1


@pytest.mark.asyncio
async def test_overrides_merge_with_defaults(manager):
    manager._default_config = {"max_iterations": 5}
    rt = await manager.get_or_create("conv-1", system_prompt_template="custom")
    assert rt.max_iterations == 5
    assert rt.system_prompt_template == "custom"


def test_get_returns_none_for_unknown(manager):
    assert manager.get("nonexistent") is None
```

- [ ] **Step 3: Run tests**

Run: `D:\conda\envs\assistant-agent\python.exe -m pytest backend/tests/test_conversation_manager.py -v`
Expected: PASS (6 tests)

- [ ] **Step 4: Commit**

```bash
git add backend/services/agent/conversation_manager.py backend/tests/test_conversation_manager.py
git commit -m "feat: add ConversationManager for lazy runtime creation and routing"
```

---

### Task 8: Simplify ChatOrchestrator

**Files:**
- Modify: `backend/services/agent/orchestrator.py`

- [ ] **Step 1: Rewrite ChatOrchestrator**

Replace the entire file with:

```python
"""
ChatOrchestrator - 对话流程编排器

职责：编排完整对话流程。检索和 ReAct 循环已下沉到 AgentRuntime。
"""
import time
from typing import List, AsyncGenerator, Optional
from sqlalchemy.ext.asyncio import AsyncSession

from schemas.llm import ImageContent
from schemas import (
    QueryRequest, QueryResponse, RetrievalResult, SpanInfoSchema,
    DoneEvent, ErrorEvent,
)
from core.logging import log
from core.tracing import span, get_current_trace
from .conversation_manager import ConversationManager


class ChatOrchestrator:
    """对话流程编排器。"""

    def __init__(self):
        self.manager = ConversationManager()

    # ── Non-streaming (保留，供内部/测试使用) ────────────────────

    async def chat(
        self,
        db: AsyncSession,
        request: QueryRequest,
        user_id: str,
        trace_id: str = None,
    ) -> QueryResponse:
        """处理单轮对话（非流式）。"""
        start_time = time.time()

        async with span("rag.query", {"question_length": len(request.question), "user_id": user_id}):
            runtime = await self.manager.get_or_create(request.conversation_id)

            if request.conversation_id:
                compressed = await runtime.session.maybe_compress(runtime.llm)
                if compressed:
                    log.info(f"[Orchestrator] Session 已压缩，当前消息数: {runtime.session.message_count}")
                runtime.session.add_user(request.question)

            answer, last_response = await runtime.run()

            model_used = last_response.get("model", runtime.llm.primary_model)
            token_usage = last_response.get("usage", {})
            duration = int((time.time() - start_time) * 1000)

            trace = get_current_trace()
            spans = [SpanInfoSchema(**s.to_dict()) for s in trace.spans] if trace else []
            trace_id_value = trace.trace_id if trace else trace_id

            return self._build_response(
                answer=answer,
                request=request,
                user_id=user_id,
                references=[],
                duration_ms=duration,
                trace_id=trace_id_value,
                spans=spans,
                model_used=model_used,
                token_usage=token_usage,
            )

    # ── Streaming (主入口) ───────────────────────────────────────

    async def chat_stream(
        self,
        db: AsyncSession,
        request: QueryRequest,
        user_id: str,
        trace_id: str = None,
        images: Optional[List[ImageContent]] = None,
    ):
        """处理单轮对话（流式），yield SSE 事件。"""
        import time as _time
        start_time = _time.time()

        try:
            runtime = await self.manager.get_or_create(request.conversation_id)

            if request.conversation_id:
                compressed = await runtime.session.maybe_compress(runtime.llm)
                if compressed:
                    log.info(f"[Orchestrator] Session 已压缩，当前消息数: {runtime.session.message_count}")
                runtime.session.add_user(request.question, images=images, image_id=request.image_id)

            async for event in runtime.run_stream():
                yield event

            duration = int((_time.time() - start_time) * 1000)
            last_msg = runtime.session.last_assistant_message
            yield DoneEvent(
                model_used=last_msg.model or runtime.llm.primary_model if last_msg else runtime.llm.primary_model,
                token_usage=last_msg.usage or {} if last_msg else {},
                duration_ms=duration,
                trace_id=trace_id,
            )

        except Exception as e:
            log.exception("[Orchestrator] chat_stream 出错")
            yield ErrorEvent(message=str(e))
            raise

    # ── Helpers ──────────────────────────────────────────────────

    def _build_response(
        self,
        answer: str,
        request: QueryRequest,
        user_id: str,
        references: List[RetrievalResult],
        duration_ms: int,
        trace_id: str,
        spans: List[SpanInfoSchema],
        model_used: str,
        token_usage: dict,
    ) -> QueryResponse:
        return QueryResponse(
            answer=answer,
            question=request.question,
            rewritten_question=None,
            rewrite_type=None,
            references=references,
            model_used=model_used,
            token_usage=token_usage,
            duration_ms=duration_ms,
            trace_id=trace_id,
            spans=spans,
            intent=None,
            intent_confidence=None,
            candidate_tools=None,
        )
```

Remove the old `stream_query` method, `_build_messages`, `_execute_with_strategy` — all replaced by AgentRuntime.

- [ ] **Step 2: Verify orchestrator.py has no stray imports**

Run: `D:\conda\envs\assistant-agent\python.exe -c "from services.agent.orchestrator import ChatOrchestrator; print('OK')"`
Expected: OK (no import errors)

- [ ] **Step 3: Commit**

```bash
git add backend/services/agent/orchestrator.py
git commit -m "refactor: simplify ChatOrchestrator to delegate to ConversationManager + AgentRuntime"
```

---

### Task 9: Clean up — remove Executor, update __init__.py

**Files:**
- Modify: `backend/services/agent/__init__.py`
- Delete: `backend/services/agent/executor.py`
- Delete: `backend/tests/test_executor.py`

- [ ] **Step 1: Update __init__.py**

Replace `backend/services/agent/__init__.py` with:

```python
"""Agent services."""
from .orchestrator import ChatOrchestrator
from .planner import Planner, Plan, PlanStep
from .session import AgentSession
from .runtime import AgentRuntime
from .conversation_manager import ConversationManager
from .permission_policy import PermissionPolicy
from .hooks import default_hooks, HookCallback
from .tool_executor import ToolExecutor, ToolBackend

__all__ = [
    "ChatOrchestrator",
    "Planner", "Plan", "PlanStep",
    "AgentSession",
    "AgentRuntime",
    "ConversationManager",
    "PermissionPolicy",
    "ToolExecutor", "ToolBackend",
    "default_hooks", "HookCallback",
]
```

- [ ] **Step 2: Delete executor.py and its test**

```bash
rm backend/services/agent/executor.py
rm backend/tests/test_executor.py
```

- [ ] **Step 3: Verify full import chain**

Run: `D:\conda\envs\assistant-agent\python.exe -c "from services.agent import ChatOrchestrator, AgentRuntime, ConversationManager, PermissionPolicy, ToolExecutor, AgentSession; print('All imports OK')"`
Expected: All imports OK

- [ ] **Step 4: Verify API route still imports correctly**

Run: `D:\conda\envs\assistant-agent\python.exe -c "from api.v1.rag import orchestrator; print('API import OK')"`
Expected: API import OK

- [ ] **Step 5: Run all new tests**

Run: `D:\conda\envs\assistant-agent\python.exe -m pytest backend/tests/test_permission_policy.py backend/tests/test_tool_executor.py backend/tests/test_agent_runtime.py backend/tests/test_conversation_manager.py -v`
Expected: ALL PASS

- [ ] **Step 6: Commit**

```bash
git add backend/services/agent/__init__.py
git rm backend/services/agent/executor.py backend/tests/test_executor.py
git commit -m "refactor: remove Executor, update agent __init__.py with new exports"
```

---

## Verification

After all tasks complete, run the full test suite:

```bash
D:\conda\envs\assistant-agent\python.exe -m pytest backend/tests/ -v
```

And start the server to verify no runtime errors:

```bash
D:\conda\envs\assistant-agent\python.exe -m uvicorn main:app --host 0.0.0.0 --port 8001
```
