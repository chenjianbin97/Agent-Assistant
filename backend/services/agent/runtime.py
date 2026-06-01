"""AgentRuntime - per-session ReAct loop with hooks, permissions, config."""
import json
from datetime import datetime, timezone
from typing import Any, AsyncGenerator, Optional, List

from services.llm import LLMService
from services.conversation import RetrievalService
from services.tools import PromptService
from core.logging import log
from schemas.llm import AgentMessage, LLMResponse, MessageRole, ImageContent
from schemas.rag import ToolCallEvent, ToolResultEvent, ContentEvent, ThinkingEvent, DoneEvent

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

    async def run(
        self,
        question: str,
        images: Optional[List[ImageContent]] = None,
        image_id: Optional[str] = None,
    ) -> tuple[str, dict[str, Any]]:
        """ReAct 循环（非流式），返回 (final_answer, metadata)。"""
        # 压缩 + 保存用户消息
        if self.conversation_id:
            compressed = await self.session.maybe_compress(self.llm)
            if compressed:
                log.info(f"[AgentRuntime] Session 已压缩，当前消息数: {self.session.message_count}")
            self.session.add_user(question, images=images, image_id=image_id)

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

    async def run_stream(
        self,
        question: str,
        images: Optional[List[ImageContent]] = None,
        image_id: Optional[str] = None,
    ) -> AsyncGenerator:
        """ReAct 循环（流式），yield SSE 事件。"""
        import time

        # 压缩 + 保存用户消息
        if self.conversation_id:
            compressed = await self.session.maybe_compress(self.llm)
            if compressed:
                log.info(f"[AgentRuntime] Session 已压缩，当前消息数: {self.session.message_count}")
            self.session.add_user(question, images=images, image_id=image_id)

        start_time = time.time()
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
                yield self._make_done_event(response.model, response.usage, start_time)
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
        yield self._make_done_event(self.llm.primary_model, {}, start_time)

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
    def _make_done_event(model: str, usage: dict, start_time: float) -> DoneEvent:
        import time
        duration = int((time.time() - start_time) * 1000)
        return DoneEvent(
            model_used=model,
            token_usage=usage or {},
            duration_ms=duration,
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
