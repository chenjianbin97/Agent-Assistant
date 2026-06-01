"""Model chain and chain runner for linear fallback."""
import asyncio
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from core.logging import log
from core.exceptions import LLMError
from schemas.llm import AgentMessage, LLMResponse
from .providers.base import BaseLLMProvider, ProviderError, FatalProviderError


@dataclass
class ChainStep:
    """One step in a model chain.

    Attributes:
        provider_name: Registered provider key ("anthropic", "openai_compat").
        model: Provider-specific model ID.
        timeout_ms: Per-step timeout in milliseconds.
        config: Provider-specific config dict (api_key, base_url, etc.).
    """
    provider_name: str
    model: str
    timeout_ms: int
    config: Dict[str, Any] = field(default_factory=dict)


class ChainRunner:
    """Execute a linear model chain with fallback.

    Iterates through chain steps in order. On hard failure (timeout, 5xx,
    429, connection error) moves to the next step. On client error (4xx
    except 429) stops immediately.

    Usage:
        runner = ChainRunner(steps, providers)
        response = await runner.run(messages, temperature, max_tokens, tools)
    """

    def __init__(
        self,
        steps: List[ChainStep],
        providers: Dict[str, BaseLLMProvider],
    ):
        if not steps:
            raise ValueError("Chain must have at least one step")
        self.steps = steps
        self.providers = providers

    async def run(
        self,
        messages: List[AgentMessage],
        temperature: float,
        max_tokens: Optional[int],
        tools: Optional[List[Dict[str, Any]]],
    ) -> LLMResponse:
        errors: List[str] = []
        for i, step in enumerate(self.steps):
            provider = self.providers.get(step.provider_name)
            if not provider:
                errors.append(f"{step.model}: provider '{step.provider_name}' not found")
                continue

            try:
                result = await provider.chat_completion(
                    model=step.model,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    tools=tools,
                    timeout_ms=step.timeout_ms,
                    config=step.config,
                )
                if i > 0:
                    log.warning(
                        f"[LLM Chain] Fallback to step {i}: "
                        f"{step.provider_name}/{step.model} succeeded"
                    )
                log.info(
                    f"[LLM Chain] Step {i}: {step.provider_name}/{step.model} "
                    f"→ OK ({result.duration_ms}ms, "
                    f"{result.usage.get('prompt_tokens', 0)}/"
                    f"{result.usage.get('completion_tokens', 0)} tokens)"
                )
                return result

            except asyncio.TimeoutError:
                msg = f"{step.model}: timeout ({step.timeout_ms}ms)"
                log.warning(f"[LLM Chain] Step {i}: {step.provider_name}/{msg}")
                errors.append(msg)

            except FatalProviderError as e:
                msg = f"{step.model}: fatal - {e}"
                log.error(f"[LLM Chain] Step {i}: {step.provider_name}/{msg}")
                errors.append(msg)
                break  # 4xx → stop chain

            except ProviderError as e:
                msg = f"{step.model}: {e}"
                log.warning(f"[LLM Chain] Step {i}: {step.provider_name}/{msg}")
                errors.append(msg)

            except Exception as e:
                msg = f"{step.model}: {type(e).__name__}: {e}"
                log.warning(f"[LLM Chain] Step {i}: {step.provider_name}/{msg}")
                errors.append(msg)

        raise LLMError(
            f"All {len(self.steps)} model(s) exhausted: {'; '.join(errors)}"
        )
