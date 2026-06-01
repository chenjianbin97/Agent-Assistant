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
