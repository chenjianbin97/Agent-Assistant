"""
Prompt template loader service.
Loads and renders prompt templates from files.
"""
import os
from typing import Dict, Any
from pathlib import Path
from core.logging import log

# Get the prompts directory (backend/prompts)
PROMPTS_DIR = Path(__file__).parent.parent.parent / "prompts"


class PromptService:
    """Prompt template service."""

    _cache: Dict[str, str] = {}

    @classmethod
    def get_prompt(cls, template_name: str, **kwargs) -> str:
        """
        Load and render a prompt template.

        Args:
            template_name: Name of the template file (without .txt extension)
            **kwargs: Variables to replace in the template

        Returns:
            Rendered prompt string
        """
        # Check cache first
        cache_key = f"{template_name}:{str(kwargs)}"
        if cache_key in cls._cache:
            return cls._cache[cache_key]

        template_path = PROMPTS_DIR / f"{template_name}.txt"

        if not template_path.exists():
            log.error(f"Prompt template not found: {template_path}")
            raise FileNotFoundError(f"Prompt template not found: {template_name}")

        try:
            with open(template_path, "r", encoding="utf-8") as f:
                template = f.read()

            # Render template with variables
            if kwargs:
                rendered = template.format(**kwargs)
            else:
                rendered = template

            # Cache the result
            cls._cache[cache_key] = rendered

            return rendered

        except Exception as e:
            log.error(f"Failed to load prompt template {template_name}: {e}")
            raise

    @classmethod
    def reload_prompt(cls, template_name: str) -> None:
        """
        Reload a specific prompt template from disk (clears cache for that template).
        """
        # Clear cache for this template
        keys_to_remove = [k for k in cls._cache.keys() if k.startswith(f"{template_name}:")]
        for key in keys_to_remove:
            del cls._cache[key]
        log.info(f"Cleared cache for prompt template: {template_name}")

    @classmethod
    def clear_cache(cls) -> None:
        """Clear all cached prompts."""
        cls._cache.clear()
        log.info("Cleared all prompt cache")

    @classmethod
    def list_templates(cls) -> list:
        """List all available prompt templates."""
        if not PROMPTS_DIR.exists():
            return []
        return [f.stem for f in PROMPTS_DIR.glob("*.txt")]
