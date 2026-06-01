# Simplify Plan-Execute to Single-Layer ReAct — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove Planner from the conversation flow, replacing Plan-and-Execute with a single ReAct loop that saves one LLM call per request.

**Architecture:** Executor already implements a ReAct loop. When plan=None, it currently wraps the loop in a default single-step Plan with plan-oriented prompt language. We add a clean "assistant" prompt template and make plan=None use it. Orchestrator drops Planner, always calls Executor with plan=None, and pre-injects retrieval context into the user message.

**Tech Stack:** Python 3.11+, pytest, existing Executor/Orchestrator/AgentSession infrastructure

---

### Task 1: Create `prompts/assistant.txt`

**Files:**
- Create: `backend/prompts/assistant.txt`

- [ ] **Step 1: Create the simplified ReAct prompt**

Create `backend/prompts/assistant.txt`:

```
当前时间：{current_time}

你是智能助手，可以调用工具来查找信息、搜索网页、抓取文档，帮助用户解决问题。

【工具使用规则】
- 需要查资料或执行操作时，直接输出 function call，不要在文字中说"我来搜索一下"或"让我查一下"
- 工具返回结果后，基于结果直接回答；不要在回答中重复"根据工具返回的结果"
- 如果当前信息足够回答，直接输出文本回复，不需要强行调用工具
- 不要输出步骤编号、行动描述等元信息

【检索策略】
- 用户问攻略、规则、知识类问题：先调 rag_retrieve 查知识库
- rag_retrieve 返回空结果或找不到：立刻调 web_search 去网上搜
- 网上找到的高价值文章：调 crawl_url 存入知识库，方便以后查

【回答规则】
- 简洁准确，不要编造信息
- 不知道就诚实说不知道
- 不要在回答中提及你用了什么工具、什么步骤
```

- [ ] **Step 2: Verify template file can be loaded**

```bash
cd backend && python -c "
from services.tools import PromptService
from datetime import datetime, timezone
current_time = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S %Z')
prompt = PromptService.get_prompt('assistant', current_time=current_time)
assert '当前时间' in prompt
assert 'function call' in prompt
assert current_time in prompt
print('assistant.txt loaded OK')
"
```

Expected: `assistant.txt loaded OK`

- [ ] **Step 3: Commit**

```bash
git add backend/prompts/assistant.txt
git commit -m "feat: add simplified ReAct prompt template (assistant.txt)"
```

---

### Task 2: Executor — use assistant prompt when plan=None

**Files:**
- Modify: `backend/services/agent/executor.py`

- [ ] **Step 1: Write test for prompt selection logic**

Create `backend/tests/test_executor.py`:

```python
"""Tests for Executor prompt selection and ReAct loop."""
import pytest
from unittest.mock import Mock, AsyncMock, patch
from services.agent.executor import Executor


class TestExecutorPromptSelection:
    def test_plan_none_uses_assistant_template(self):
        """When plan=None and system_prompt=None, executor uses 'assistant' template."""
        executor = Executor()
        # We test _build_base_template logic directly
        with patch("services.agent.executor.PromptService") as mock_ps:
            mock_ps.get_prompt.return_value = "assistant prompt content"
            result = executor._get_base_template(plan=None, system_prompt=None)
            mock_ps.get_prompt.assert_called_once()
            call_args = mock_ps.get_prompt.call_args
            assert call_args[0][0] == "assistant"
            assert result == "assistant prompt content"

    def test_plan_provided_uses_executor_template(self):
        """When plan is provided, executor uses 'executor' template."""
        executor = Executor()
        from services.agent.planner import Plan, PlanStep
        plan = Plan(goal="test", steps=[PlanStep(id="s1", purpose="p", content="c")])
        with patch("services.agent.executor.PromptService") as mock_ps:
            mock_ps.get_prompt.return_value = "executor prompt content"
            result = executor._get_base_template(plan=plan, system_prompt=None)
            mock_ps.get_prompt.assert_called_once()
            call_args = mock_ps.get_prompt.call_args
            assert call_args[0][0] == "executor"
            assert result == "executor prompt content"

    def test_system_prompt_overrides_all(self):
        """system_prompt parameter always wins."""
        executor = Executor()
        result = executor._get_base_template(
            plan=None, system_prompt="custom prompt"
        )
        assert result == "custom prompt"

        result = executor._get_base_template(
            plan=Mock(), system_prompt="override"
        )
        assert result == "override"
```

- [ ] **Step 2: Run tests — verify they fail**

```bash
cd backend && python -m pytest tests/test_executor.py -v
```

Expected: FAIL — `_get_base_template` not defined.

- [ ] **Step 3: Add `_get_base_template` method to Executor**

In `backend/services/agent/executor.py`, add this new method after `__init__`:

```python
    @staticmethod
    def _get_base_template(
        plan: Optional["Plan"] = None,
        system_prompt: Optional[str] = None,
    ) -> str:
        """Select the base prompt template.

        - system_prompt given → use it directly
        - plan is None → simplified "assistant" template (ReAct, no plan framing)
        - plan provided → "executor" template (plan-step execution)
        """
        if system_prompt is not None:
            return system_prompt

        from datetime import datetime, timezone
        current_time = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S %Z")

        if plan is None:
            return PromptService.get_prompt("assistant", current_time=current_time)
        else:
            return PromptService.get_prompt("executor")
```

**Step 4: Modify `run()` to use `_get_base_template`**

In `backend/services/agent/executor.py`, in the `run()` method, replace lines 53-60:

Old:
```python
        mcp_manager = await self._ensure_mcp_manager()
        base_template = system_prompt or PromptService.get_prompt("executor")

        # 无 plan 时构造默认单步 plan
        if not plan:
            plan = Plan(
                goal="自由执行",
                steps=[PlanStep(id="step1", purpose="根据对话上下文自由回复", content="分析用户意图并回复")],
            )
```

New:
```python
        mcp_manager = await self._ensure_mcp_manager()
        base_template = self._get_base_template(plan=plan, system_prompt=system_prompt)

        # 无 plan 时构造默认单步 plan（保持 while-plan-loop 兼容）
        if not plan:
            plan = Plan(
                goal="自由执行",
                steps=[PlanStep(id="step1", purpose="", content="")],
            )
```

**Step 5: Modify `run_stream()` similarly**

In `backend/services/agent/executor.py`, in the `run_stream()` method, replace lines 202-210:

Old:
```python
        mcp_manager = await self._ensure_mcp_manager()
        base_template = system_prompt or PromptService.get_prompt("executor")

        # 无 plan 时构造默认单步 plan
        if not plan:
            plan = Plan(
                goal="自由执行",
                steps=[PlanStep(id="step1", purpose="根据对话上下文自由回复", content="分析用户意图并回复")],
            )
```

New:
```python
        mcp_manager = await self._ensure_mcp_manager()
        base_template = self._get_base_template(plan=plan, system_prompt=system_prompt)

        # 无 plan 时构造默认单步 plan（保持 while-plan-loop 兼容）
        if not plan:
            plan = Plan(
                goal="自由执行",
                steps=[PlanStep(id="step1", purpose="", content="")],
            )
```

**Step 6: Modify `_render_step_prompt` to handle both templates**

In `backend/services/agent/executor.py`, replace the `_render_step_prompt` method (lines 364-383):

Old:
```python
    def _render_step_prompt(
        self,
        base_template: str,
        plan: Plan,
        current_step: PlanStep,
        conducted_results: List[Dict[str, Any]],
    ) -> str:
        """渲染当前 step 的 system prompt"""
        from datetime import datetime, timezone
        plan_overview = plan.to_prompt()
        conducted_text = self._format_conducted_results(conducted_results)
        current_time = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S %Z")

        return base_template.format(
            plan_overview=plan_overview,
            conducted_results=conducted_text,
            current_step_id=current_step.id,
            current_step_content=current_step.content,
            current_time=current_time,
        )
```

New:
```python
    def _render_step_prompt(
        self,
        base_template: str,
        plan: Plan,
        current_step: PlanStep,
        conducted_results: List[Dict[str, Any]],
    ) -> str:
        """渲染当前 step 的 system prompt。

        自动检测模板类型：
        - 包含 {plan_overview} → plan-based executor 模板
        - 否则 → simplified assistant 模板
        """
        from datetime import datetime, timezone
        current_time = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S %Z")

        if "{plan_overview}" in base_template:
            # Plan-based executor template
            plan_overview = plan.to_prompt()
            conducted_text = self._format_conducted_results(conducted_results)
            return base_template.format(
                plan_overview=plan_overview,
                conducted_results=conducted_text,
                current_step_id=current_step.id,
                current_step_content=current_step.content,
                current_time=current_time,
            )
        else:
            # Simplified assistant template — only {current_time} substitution
            return base_template.format(current_time=current_time)
```

**Step 7: Run executor tests**

```bash
cd backend && python -m pytest tests/test_executor.py -v
```

Expected: 3 tests pass.

**Step 8: Run all existing tests**

```bash
cd backend && python -m pytest tests/test_providers.py -v
```

Expected: 25 tests pass (no regression).

**Step 9: Commit**

```bash
git add backend/services/agent/executor.py backend/tests/test_executor.py
git commit -m "feat: executor uses simplified assistant prompt when plan=None"
```

---

### Task 3: Orchestrator — remove Planner, add retrieval to chat_stream

**Files:**
- Modify: `backend/services/agent/orchestrator.py`

- [ ] **Step 1: Remove Planner import and instantiation**

In `backend/services/agent/orchestrator.py`:

Remove import (line 23):
```python
from .planner import Planner
```

Remove `self.planner = Planner()` from `__init__` (line 33):
```python
    def __init__(self):
        self.llm = LLMService()
        self.retrieval = RetrievalService()
        self.executor = Executor()
        self._mcp_manager = None
```

Also remove the `PlanEvent` import since it won't be yielded anymore. In the import block (line 18):
```python
# Old:
from schemas import (
    QueryRequest, QueryResponse, RetrievalResult, SpanInfoSchema,
    PlanEvent, PlanStep, ThinkingEvent, ContentEvent, DoneEvent, ErrorEvent,
)

# New — remove PlanEvent, PlanStep:
from schemas import (
    QueryRequest, QueryResponse, RetrievalResult, SpanInfoSchema,
    ThinkingEvent, ContentEvent, DoneEvent, ErrorEvent,
)
```

**Step 2: Simplify `chat_stream()` — remove Planner, add retrieval**

Replace the chat_stream method body from lines 125-175. Here's what to change:

Old (lines 139-157):
```python
            # 获取可用工具
            mcp_manager = await self._ensure_mcp_manager()
            tools = mcp_manager.get_all_tools()

            # 生成执行计划（如有上传文档，注入上下文）
            goal = original_question
            if request.doc_ids:
                goal += f"\n\n【用户上传了 {len(request.doc_ids)} 个文档，请优先基于这些文档内容回答。文档IDs: {', '.join(request.doc_ids[:5])}】"

            plan = await self.planner.plan(
                goal=goal,
                history=session.get_for_llm()[:-1] if len(session.messages) > 1 else None,
            )
            if plan.reasoning:
                yield ThinkingEvent(content=plan.reasoning, category="plan")
            yield PlanEvent(steps=[
                PlanStep(id=s.id, purpose=s.purpose, content=s.content, condition=s.condition)
                for s in plan.steps
            ])

            # 执行工具调用循环（流式）
            async for event in self.executor.run_stream(session, tools, plan=plan):
                yield event
```

New — restructure so retrieval happens BEFORE session.add_user, then executor runs with plan=None:

```python
            # 检索增强（前置 — 在 add_user 之前）
            enhanced_question = original_question
            try:
                references = await self.retrieval.retrieve(
                    db=db,
                    question=original_question,
                    kb_ids=request.kb_ids,
                    doc_ids=request.doc_ids,
                    top_k=request.top_k,
                    score_threshold=request.score_threshold,
                )
                context = self.retrieval._build_context(references)
                if context:
                    enhanced_question = f"上下文信息：\n{context}\n\n用户问题：{original_question}"
            except Exception as e:
                log.warning(f"[Orchestrator] 检索失败: {e}")

            # 保存用户消息到 session（含检索上下文）
            if request.conversation_id:
                session.add_user(enhanced_question)

            # 获取可用工具
            mcp_manager = await self._ensure_mcp_manager()
            tools = mcp_manager.get_all_tools()

            # 执行 ReAct 循环（plan=None → 自由执行模式）
            async for event in self.executor.run_stream(session, tools):
                yield event
```

Also remove the earlier `session.add_user(original_question)` block — the lines that add user before the plan section. Move the `add_user` call to this new location (after retrieval, before executor).

**Step 3: Simplify `_execute_with_strategy()` — remove Planner**

Replace the `_execute_with_strategy` method body (lines 193-227).

Old (lines 205-225):
```python
        # 获取可用工具
        mcp_manager = await self._ensure_mcp_manager()
        tools = mcp_manager.get_all_tools()
        log.info(f"[ToolCall] 使用全部工具: {[t['function']['name'] for t in tools]}")

        # 生成执行计划
        user_msg = None
        for msg in reversed(session.messages):
            if msg.role == "user":
                user_msg = msg
                break

        goal = user_msg.content if user_msg else ""
        plan = await self.planner.plan(
            goal=goal,
            history=session.get_for_llm()[:-1] if len(session.messages) > 1 else None,
        )
        log.info(f"[Orchestrator] 计划: {plan.to_prompt()}")

        # 执行工具调用循环（动态注入 system_prompt）
        content, last_response = await self.executor.run(session, tools, plan=plan)

        return content, last_response
```

New:
```python
        # 获取可用工具
        mcp_manager = await self._ensure_mcp_manager()
        tools = mcp_manager.get_all_tools()
        log.info(f"[ToolCall] 使用全部工具: {[t['function']['name'] for t in tools]}")

        # 执行 ReAct 循环（plan=None → 自由执行模式）
        content, last_response = await self.executor.run(session, tools)

        return content, last_response
```

**Step 4: Simplify `chat()` — remove Planner**

In the `chat()` method, replace lines 87-89 (the _execute_with_strategy call). No change needed — `_execute_with_strategy` already handles plan=None after Step 3. But also remove the plan-related comments:

In `chat()`, line 89 — `_execute_with_strategy` call doesn't change (no plan parameter):

The call at line 89:
```python
                answer, last_response = await self._execute_with_strategy(session)
```

This already calls _execute_with_strategy with no plan — no change needed since _execute_with_strategy no longer uses Planner.

**Step 5: Verify imports resolve**

```bash
cd backend && python -c "
from services.agent.orchestrator import ChatOrchestrator
o = ChatOrchestrator()
assert not hasattr(o, 'planner')
print('Orchestrator OK — no planner')
"
```

Expected: `Orchestrator OK — no planner`

**Step 6: Run all tests**

```bash
cd backend && python -m pytest tests/test_providers.py tests/test_executor.py -v
```

Expected: 28 tests pass (25 providers + 3 executor).

**Step 7: Verify existing API tests still pass**

```bash
cd backend && python -m pytest tests/test_auth.py tests/test_rag.py tests/test_knowledge_base.py -v 2>&1 | tail -20
```

Expected: existing tests pass (adjust for pre-existing `fastmcp` import issues if present).

**Step 8: Commit**

```bash
git add backend/services/agent/orchestrator.py
git commit -m "refactor: remove Planner, simplify to single-layer ReAct in orchestrator"
```

---

### Task 4: Integration verification

- [ ] **Step 1: Full test suite**

```bash
cd backend && python -m pytest tests/ -v 2>&1 | tail -30
```

Expected: all tests pass.

- [ ] **Step 2: Verify full import chain**

```bash
cd backend && python -c "
from services.agent.orchestrator import ChatOrchestrator
from services.agent.executor import Executor
from services.agent.session import AgentSession
from services.agent.planner import Planner, Plan, PlanStep
from services.tools import PromptService
print('All imports OK')
"
```

Expected: `All imports OK`

- [ ] **Step 3: Verify template rendering**

```bash
cd backend && python -c "
from services.tools import PromptService
from datetime import datetime, timezone
current_time = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S %Z')
assistant = PromptService.get_prompt('assistant', current_time=current_time)
assert '当前时间' in assistant
assert 'function call' in assistant
assert current_time in assistant
assert 'plan_overview' not in assistant
print('assistant template: OK')

executor_tpl = PromptService.get_prompt('executor')
assert 'plan_overview' in executor_tpl
assert 'current_step_id' in executor_tpl
print('executor template: OK (unchanged)')
"
```

Expected:
```
assistant template: OK
executor template: OK (unchanged)
```

- [ ] **Step 4: Commit**

```bash
git add -A
git commit -m "chore: integration verification after Plan-Execute simplification"
```
