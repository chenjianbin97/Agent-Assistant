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
