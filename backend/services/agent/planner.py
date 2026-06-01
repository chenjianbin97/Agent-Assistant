"""
Planner - 轻量级任务规划器

职责：根据用户目标生成步骤计划，指导 Executor 的执行顺序。
不替代 ReAct，而是给 ReAct 提供"路线图"。
"""
import json
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from services.llm import LLMService
from services.tools import PromptService
from schemas.llm import AgentMessage, LLMResponse, MessageRole
from core.logging import log


@dataclass
class PlanStep:
    """计划中的单个步骤"""
    id: str
    purpose: str       # 做这个步骤的思考过程（为什么做）
    content: str       # 这一步要执行什么行动
    condition: Optional[str] = None   # 触发条件
    depends_on: Optional[str] = None  # 依赖的上一步 id


@dataclass
class Plan:
    """任务执行计划"""
    goal: str
    steps: List[PlanStep] = field(default_factory=list)
    current_step: int = 0
    reasoning: Optional[str] = None

    @property
    def current(self) -> Optional[PlanStep]:
        if 0 <= self.current_step < len(self.steps):
            return self.steps[self.current_step]
        return None

    @property
    def is_complete(self) -> bool:
        return self.current_step >= len(self.steps)

    def advance(self) -> Optional[PlanStep]:
        """前进到下一步，返回新步骤"""
        self.current_step += 1
        return self.current

    def to_prompt(self) -> str:
        """将计划格式化为给 LLM 的提示文本"""
        lines = [f"目标：{self.goal}", "执行计划："]
        for i, step in enumerate(self.steps):
            marker = "▶" if i == self.current_step else " "
            lines.append(f"  {marker} 步骤{i+1} [{step.id}]: {step.content}")
            if step.condition:
                lines.append(f"      条件：{step.condition}")
        return "\n".join(lines)


class Planner:
    """任务规划器"""

    def __init__(self):
        self.llm = LLMService()

    async def plan(
        self,
        goal: str,
        history: Optional[List[AgentMessage]] = None,
    ) -> Plan:
        """根据目标和可用工具生成执行计划

        Args:
            goal: 用户目标（原始问题）
            history: 历史对话（可选，AgentMessage 列表）

        Returns:
            Plan 对象
        """
        history_text = self._format_history(history) if history else "无历史对话"

        from datetime import datetime, timezone
        current_time = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S %Z")
        prompt = PromptService.get_prompt("planner", goal=goal, history=history_text, current_time=current_time)
        messages = [AgentMessage.system(prompt), AgentMessage.user(goal)]

        try:
            response: LLMResponse = await self.llm.chat_completion(
                messages=messages,
                temperature=0.1,
                max_tokens=500,
            )
            content = response.content
            content = response.content
            plan_data = self._extract_json(content)
            steps = [
                PlanStep(
                    id=s.get("id", f"step{i}"),
                    purpose=s.get("purpose", ""),
                    content=s.get("content", ""),
                    condition=s.get("condition"),
                )
                for i, s in enumerate(plan_data.get("steps", []))
            ]
            # 后处理：合并冗余的"搜索→整理"拆分
            steps = self._dedup_steps(steps)
            log.info(f"[Planner] 生成计划: {len(steps)} 步, goal='{goal[:40]}...'")
            return Plan(goal=goal, steps=steps, reasoning=response.reasoning)
        except Exception as e:
            log.error(f"[Planner] 规划失败: {e}，回退到默认计划")
            return Plan(
                goal=goal,
                steps=[PlanStep(id="step1", purpose="用户目标明确，直接回复即可", content="直接回复用户")],
            )

    @staticmethod
    def _format_history(history: List[AgentMessage]) -> str:
        """将历史消息列表格式化为文本字符串，嵌入到 prompt 中"""
        lines = []
        for msg in history:
            if msg.role == MessageRole.ASSISTANT and msg.tool_calls:
                continue
            content = msg.content or ""
            if msg.role == MessageRole.TOOL:
                content = content[:200] + "..." if len(content) > 200 else content
            lines.append(f"{msg.role.value}: {content}")
        return "\n".join(lines)

    async def replan(
        self,
        plan: Plan,
        reason: str,
        tools: List[Dict[str, Any]],
        messages: List[AgentMessage],
    ) -> Plan:
        """当计划执行受阻时重新规划

        Args:
            plan: 当前计划
            reason: 需要 replan 的原因
            tools: 可用工具
            messages: 当前对话上下文（AgentMessage 列表）
        """
        prompt = (
            f"原计划执行受阻，原因：{reason}\n\n"
            f"原计划：{plan.to_prompt()}\n\n"
            f"请基于当前情况调整计划，输出新的 JSON 步骤列表。"
        )
        try:
            response: LLMResponse = await self.llm.chat_completion(
                messages=messages + [AgentMessage.user(prompt)],
                temperature=0.1,
                max_tokens=500,
            )
            content = response.content
            plan_data = self._extract_json(content)
            steps = [
                PlanStep(
                    id=s.get("id", f"step{i}"),
                    purpose=s.get("purpose", ""),
                    content=s.get("content", ""),
                    condition=s.get("condition"),
                )
                for i, s in enumerate(plan_data.get("steps", []))
            ]
            log.info(f"[Planner] Replan: {len(steps)} 步, reason='{reason[:40]}...'")
            return Plan(goal=plan.goal, steps=steps)
        except Exception as e:
            log.error(f"[Planner] Replan 失败: {e}，继续自由执行")
            return Plan(goal=plan.goal, steps=[PlanStep(id="step1", purpose="已有足够信息，直接回复用户", content="直接回复用户")])

    @staticmethod
    def _dedup_steps(steps: List[PlanStep]) -> List[PlanStep]:
        """后处理：移除冗余的"搜索→整理"拆分。

        如果 step[i] 是搜索/检索，step[i+1] 只是整理/呈现/回复，
        且 plan 总步数很少，则删除 step[i+1]。
        """
        if len(steps) < 2:
            return steps

        search_keywords = ("搜索", "检索", "查找", "查询", "获取")
        present_keywords = ("整理", "呈现", "回复", "回答", "总结", "汇总", "告诉")

        result = []
        skip_next = False
        for i, step in enumerate(steps):
            if skip_next:
                skip_next = False
                continue
            # 检查当前步是否是搜索，下一步是否是纯整理/回复
            if (
                i + 1 < len(steps)
                and any(k in step.content for k in search_keywords)
                and any(k in steps[i + 1].content for k in present_keywords)
                and not any(k in steps[i + 1].content for k in search_keywords)
                and len(steps) <= 3
            ):
                # 合并 purpose，content 保留搜索那步的描述
                step.purpose = f"{step.purpose}；{steps[i + 1].purpose}"
                result.append(step)
                skip_next = True
            else:
                result.append(step)
        return result

    @staticmethod
    def _extract_json(content: str) -> Dict[str, Any]:
        """从 LLM 响应中提取 JSON"""
        content = content.strip()
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            pass
        import re
        match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', content, re.DOTALL)
        if match:
            return json.loads(match.group(1))
        start = content.find('{')
        end = content.rfind('}')
        if start != -1 and end != -1:
            return json.loads(content[start:end+1])
        raise ValueError("无法从响应中提取 JSON")
