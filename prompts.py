"""Prompt providers — dependency inversion for prompt fetching.

Graph nodes depend on the PromptProvider protocol, not on Langfuse directly.
Swap implementations freely (e.g. use StaticPromptProvider in tests).
"""

from typing import Protocol, runtime_checkable

from langfuse import Langfuse

import settings


# ---------------------------------------------------------------------------
# Protocol — the only thing graph.py imports
# ---------------------------------------------------------------------------

@runtime_checkable
class PromptProvider(Protocol):
    def get(self, name: str, **variables) -> str:
        """Return a compiled prompt string for the given name."""
        ...


# ---------------------------------------------------------------------------
# Langfuse implementation
# ---------------------------------------------------------------------------

class LangfusePromptProvider:
    """Fetches prompts from Langfuse with client-side caching.

    Prompts are cached locally for `cache_ttl_seconds` (default 5 min).
    After TTL expires, Langfuse refreshes in the background — no blocking.
    Falls back to `settings.FALLBACK_PROMPTS` if Langfuse is unreachable.
    """

    def __init__(self, cache_ttl_seconds: int = 300):
        self._client = Langfuse(
            public_key=settings.LANGFUSE_PUBLIC_KEY,
            secret_key=settings.LANGFUSE_SECRET_KEY,
            host=settings.LANGFUSE_HOST,
        )
        self._cache_ttl = cache_ttl_seconds

    def get(self, name: str, **variables) -> str:
        try:
            prompt_obj = self._client.get_prompt(
                name,
                cache_ttl_seconds=self._cache_ttl,
                fallback=settings.FALLBACK_PROMPTS.get(name),
            )
            return prompt_obj.compile(**variables)
        except Exception:
            # Hard fallback if SDK itself raises (e.g. missing prompt in Langfuse)
            fallback = settings.FALLBACK_PROMPTS.get(name)
            if fallback is None:
                raise
            return fallback


# ---------------------------------------------------------------------------
# Static implementation — for tests or offline use
# ---------------------------------------------------------------------------

class StaticPromptProvider:
    """Uses a plain dict. Useful in tests or when Langfuse is unavailable."""

    def __init__(self, prompts: dict[str, str] | None = None):
        self._prompts = prompts or settings.FALLBACK_PROMPTS

    def get(self, name: str, **variables) -> str:
        template = self._prompts[name]
        return template.format(**variables) if variables else template


# ---------------------------------------------------------------------------
# Default singleton — used by app.py
# ---------------------------------------------------------------------------

default_provider: PromptProvider = LangfusePromptProvider()
