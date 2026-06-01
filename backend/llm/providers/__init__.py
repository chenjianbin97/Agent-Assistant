"""LLM provider registry and factory functions."""
import os
import logging
from typing import Dict, List
from core.config import Settings
from .base import BaseLLMProvider
from .openai_compat import OpenAICompatProvider
from .anthropic import AnthropicProvider
from .deepseek import DeepSeekProvider
from .minimax import MiniMaxProvider
from llm.chain import ChainStep, ChainRunner

log = logging.getLogger(__name__)


def build_providers() -> Dict[str, BaseLLMProvider]:
    """Create the provider registry."""
    providers: Dict[str, BaseLLMProvider] = {}
    providers["anthropic"] = AnthropicProvider()
    providers["openai_compat"] = OpenAICompatProvider()
    providers["deepseek"] = DeepSeekProvider()
    providers["minimax"] = MiniMaxProvider()
    return providers


def _get_provider_config(provider_name: str) -> dict:
    """Read LLM_PROVIDER_<NAME>_* env vars into a config dict."""
    prefix = f"LLM_PROVIDER_{provider_name.upper()}_"
    config: dict = {}
    for key, value in os.environ.items():
        if key.upper().startswith(prefix):
            field = key[len(prefix):].lower()
            config[field] = value
    return config


def _build_legacy_chain(settings: Settings) -> List[ChainStep]:
    """Build chain from legacy flat config fields (deprecated)."""
    import warnings
    warnings.warn(
        "Using deprecated flat LLM config. Set LLM_CHAIN instead.",
        DeprecationWarning,
        stacklevel=2,
    )
    steps = []
    if settings.siliconflow_api_key and settings.siliconflow_model:
        steps.append(ChainStep(
            provider_name="openai_compat",
            model=settings.siliconflow_model,
            timeout_ms=settings.siliconflow_timeout * 1000,
            config={
                "api_key": settings.siliconflow_api_key,
                "base_url": settings.siliconflow_base_url,
            },
        ))
    if settings.siliconflow_fallback_model and settings.siliconflow_api_key:
        base_url = (
            settings.siliconflow_fallback_base_url
            or settings.siliconflow_base_url
        )
        steps.append(ChainStep(
            provider_name="openai_compat",
            model=settings.siliconflow_fallback_model,
            timeout_ms=settings.siliconflow_timeout * 1000,
            config={
                "api_key": settings.siliconflow_api_key,
                "base_url": base_url,
            },
        ))
    if settings.anthropic_api_key and settings.anthropic_model:
        steps.append(ChainStep(
            provider_name="anthropic",
            model=settings.anthropic_model,
            timeout_ms=settings.anthropic_timeout * 1000,
            config={
                "api_key": settings.anthropic_api_key,
                "base_url": settings.anthropic_base_url or "https://api.anthropic.com",
                "max_tokens": settings.anthropic_max_tokens,
            },
        ))
    return steps


def build_chain(settings: Settings) -> ChainRunner:
    """Build ChainRunner from settings.

    Parses LLM_CHAIN env var: "provider:model:timeout,provider:model:timeout,..."
    Falls back to legacy config if LLM_CHAIN is empty.
    """
    providers = build_providers()
    chain_str = settings.llm_chain.strip()

    if not chain_str:
        steps = _build_legacy_chain(settings)
        if not steps:
            raise ValueError(
                "No LLM chain configured. Set LLM_CHAIN or legacy provider config."
            )
        log.warning("Using legacy LLM config — set LLM_CHAIN for chain fallback")
        return ChainRunner(steps, providers)

    steps: List[ChainStep] = []
    for item in chain_str.split(","):
        item = item.strip()
        if not item:
            continue
        parts = item.split(":")
        if len(parts) < 3:
            log.warning(f"Skipping invalid chain entry: {item}")
            continue

        provider_alias = parts[0].strip()
        model = parts[1].strip()
        try:
            timeout_s = float(parts[2].strip())
        except ValueError:
            log.warning(f"Invalid timeout in chain entry: {item}")
            continue

        config = _get_provider_config(provider_alias)
        # Allow LLM_PROVIDER_<NAME>_TYPE to override provider type:
        #   "anthropic" → AnthropicProvider, anything else → OpenAICompatProvider
        provider_type = config.pop("type", None)
        if not provider_type:
            if provider_alias == "anthropic":
                provider_type = "anthropic"
            elif provider_alias == "deepseek":
                provider_type = "deepseek"
            elif provider_alias == "minimax":
                provider_type = "minimax"
            else:
                provider_type = "openai_compat"

        if not config.get("api_key"):
            if provider_type in ("anthropic", "deepseek", "minimax"):
                log.warning(
                    f"Skipping chain entry '{provider_alias}:{model}' — "
                    f"no LLM_PROVIDER_{provider_alias.upper()}_API_KEY set"
                )
                continue

        steps.append(ChainStep(
            provider_name=provider_type,
            model=model,
            timeout_ms=int(timeout_s * 1000),
            config=config,
        ))

    if not steps:
        raise ValueError(f"No valid chain steps parsed from LLM_CHAIN: {chain_str}")

    return ChainRunner(steps, providers)
