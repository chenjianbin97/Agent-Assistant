"""
LLM service — thin facade over provider chain.

Business code uses AgentMessage / LLMResponse.
All provider-specific conversion happens inside each provider class.
"""
from typing import Optional, List, Dict, Any, AsyncGenerator
from core.config import get_settings
from core.logging import log
from core.exceptions import LLMError
from schemas.llm import AgentMessage, LLMResponse
from .providers import build_chain, build_providers

settings = get_settings()


class LLMService:
    """LLM service — composes provider registry + chain runner.

    Usage:
        llm = LLMService()
        response = await llm.chat_completion(messages=[...])

    The chain is defined by LLM_CHAIN env var. On failure,
    each step falls through to the next. Pass model="..." to
    bypass the chain and call a specific model directly.
    """

    def __init__(self):
        self._providers = build_providers()
        self._chain_runner = build_chain(settings)
        self.primary_model = self._chain_runner.steps[0].model

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def chat_completion(
        self,
        messages: List[AgentMessage],
        temperature: float = 0.1,
        max_tokens: Optional[int] = None,
        stream: bool = False,
        tools: Optional[List[Dict[str, Any]]] = None,
        model: Optional[str] = None,
    ) -> LLMResponse:
        """Get chat completion with automatic chain fallback."""
        if model:
            return await self._direct_call(
                model=model, messages=messages, temperature=temperature,
                max_tokens=max_tokens, tools=tools,
            )

        if stream:
            return await self._stream_completion(
                messages=messages, model=self.primary_model,
                temperature=temperature, max_tokens=max_tokens,
            )

        return await self._chain_runner.run(
            messages=messages, temperature=temperature,
            max_tokens=max_tokens, tools=tools,
        )

    # ------------------------------------------------------------------
    # Direct call (bypass chain)
    # ------------------------------------------------------------------

    async def _direct_call(
        self,
        model: str,
        messages: List[AgentMessage],
        temperature: float,
        max_tokens: Optional[int],
        tools: Optional[List[Dict[str, Any]]],
    ) -> LLMResponse:
        """Call a specific model directly, bypassing the chain."""
        if model.lower().startswith("claude-"):
            provider = self._providers.get("anthropic")
            step = next(
                (s for s in self._chain_runner.steps if s.provider_name == "anthropic"),
                self._chain_runner.steps[0],
            )
        elif model.lower().startswith("deepseek"):
            provider = self._providers.get("deepseek")
            step = next(
                (s for s in self._chain_runner.steps if s.provider_name == "deepseek"),
                self._chain_runner.steps[0],
            )
        elif model.lower().startswith("minimax"):
            provider = self._providers.get("minimax")
            step = next(
                (s for s in self._chain_runner.steps if s.provider_name == "minimax"),
                self._chain_runner.steps[0],
            )
        else:
            provider = self._providers.get("openai_compat")
            step = next(
                (s for s in self._chain_runner.steps if s.provider_name == "openai_compat"),
                self._chain_runner.steps[0],
            )

        if not provider:
            raise LLMError(f"No provider available for model '{model}'")

        return await provider.chat_completion(
            model=model, messages=messages, temperature=temperature,
            max_tokens=max_tokens, tools=tools,
            timeout_ms=60000, config=step.config,
        )

    # ------------------------------------------------------------------
    # Streaming (OpenAI-compat only, no chain fallback)
    # ------------------------------------------------------------------

    async def _stream_completion(
        self,
        messages: List[AgentMessage],
        model: str,
        temperature: float,
        max_tokens: Optional[int],
    ) -> AsyncGenerator[str, None]:
        """Stream tokens from the primary OpenAI-compat provider."""
        provider = self._providers.get("openai_compat")
        if not provider:
            raise LLMError("No OpenAI-compat provider available for streaming")

        step = next(
            (s for s in self._chain_runner.steps if s.provider_name == "openai_compat"),
            None,
        )
        if not step:
            raise LLMError("No OpenAI-compat chain step configured")

        openai_messages = provider._agent_messages_to_openai(messages)
        client = provider._get_client(
            api_key=step.config.get("api_key", ""),
            base_url=step.config.get("base_url", ""),
            timeout_ms=step.timeout_ms,
        )
        try:
            stream = await client.chat.completions.create(
                model=model,
                messages=openai_messages,
                temperature=temperature,
                max_tokens=max_tokens,
                stream=True,
            )
            async for chunk in stream:
                if chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
        except Exception as e:
            log.error(f"LLM streaming error: {e}")
            raise LLMError(f"Failed to stream completion: {str(e)}")

    # ------------------------------------------------------------------
    # Helper methods — now use chat_completion() internally
    # ------------------------------------------------------------------

    async def rewrite_question(
        self, question: str, history: Optional[List[Dict[str, str]]] = None
    ) -> Dict[str, Any]:
        """Rewrite question using conversation history."""
        from ..tools import PromptService

        history_block = "\n".join(
            [f"{msg['role']}: {msg['content']}" for msg in history]
        ) if history else "无"

        prompt_template = PromptService.get_prompt("rewrite_question")
        user_prompt = prompt_template.format(history=history_block, query=question)

        try:
            response = await self.chat_completion(
                messages=[AgentMessage.user(user_prompt)],
                temperature=0.3,
                max_tokens=500,
            )
            content = response.content
            rewritten = question
            rewrite_type = "none"
            for line in content.split("\n"):
                if line.startswith("REWRITTEN:"):
                    rewritten = line.replace("REWRITTEN:", "").strip()
                elif line.startswith("TYPE:"):
                    rewrite_type = line.replace("TYPE:", "").strip().lower()
            return {
                "original_question": question,
                "rewritten_question": rewritten,
                "rewrite_type": rewrite_type,
                "model_used": response.model,
            }
        except Exception as e:
            log.error(f"Question rewrite error: {e}")
            return {
                "original_question": question,
                "rewritten_question": question,
                "rewrite_type": "none",
                "model_used": self.primary_model,
            }

    async def identify_intent(self, question: str) -> Dict[str, Any]:
        """Identify user intent."""
        from ..tools import PromptService

        user_prompt = PromptService.get_prompt("intent_classification", question=question)
        try:
            response = await self.chat_completion(
                messages=[AgentMessage.user(user_prompt)],
                temperature=0.3,
                max_tokens=200,
            )
            content = response.content
            intent = "fact_query"
            confidence = 0.9
            entities = []
            for line in content.split("\n"):
                if line.startswith("INTENT:"):
                    intent = line.replace("INTENT:", "").strip()
                elif line.startswith("CONFIDENCE:"):
                    try:
                        confidence = float(line.replace("CONFIDENCE:", "").strip())
                    except Exception:
                        confidence = 0.9
                elif line.startswith("ENTITIES:"):
                    entities_str = line.replace("ENTITIES:", "").strip()
                    if entities_str and entities_str.lower() != "none":
                        entities = [e.strip() for e in entities_str.split(",")]
            return {
                "question": question,
                "intent": intent,
                "confidence": confidence,
                "entities": entities,
                "model_used": response.model,
            }
        except Exception as e:
            log.error(f"Intent identification error: {e}")
            return {
                "question": question,
                "intent": "fact_query",
                "confidence": 0.9,
                "entities": [],
                "model_used": self.primary_model,
            }

    async def summarize_conversation(
        self, messages: List[Dict[str, str]]
    ) -> Dict[str, Any]:
        """Generate conversation summary."""
        from ..tools import PromptService

        history_block = "\n".join(
            [f"{msg['role']}: {msg['content']}" for msg in messages]
        )
        prompt_template = PromptService.get_prompt("summarize_conversation")
        user_prompt = (
            f"{prompt_template}\n\n"
            f"【对话历史】\n{history_block}\n\n"
            f"【输出格式】\n请按上述格式输出。"
        )

        try:
            response = await self.chat_completion(
                messages=[AgentMessage.user(user_prompt)],
                temperature=0.3,
                max_tokens=800,
            )
            content = response.content
            summary = ""
            key_points = []
            entities = []
            current_section = None
            for line in content.split("\n"):
                line = line.strip()
                if line.startswith("SUMMARY:"):
                    current_section = "summary"
                    summary = line.replace("SUMMARY:", "").strip()
                elif line.startswith("KEY_POINTS:"):
                    current_section = "key_points"
                elif line.startswith("ENTITIES:"):
                    current_section = "entities"
                elif line.startswith("- ") and current_section == "key_points":
                    key_points.append(line.replace("- ", ""))
                elif line.startswith("- ") and current_section == "entities":
                    entities.append(line.replace("- ", ""))
            return {"summary": summary, "key_points": key_points, "entities": entities}
        except Exception as e:
            log.error(f"Conversation summarization error: {e}")
            return {"summary": "", "key_points": [], "entities": []}
