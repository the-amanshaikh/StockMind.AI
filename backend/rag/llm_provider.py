"""LLM provider abstraction reusing StockMind's existing Groq and Gemini setup."""

from __future__ import annotations

import logging
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Dict, List, Optional

logger = logging.getLogger("stockmind.rag.llm")


class LLMProviderError(Exception):
    """Raised when an LLM provider is missing credentials or fails to generate."""


@dataclass
class LLMGenerationResult:
    """Normalized output from any LLM provider."""

    content: str
    provider: str
    model: str


class LLMProvider(ABC):
    """Abstract interface for text generation providers."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Short identifier (e.g., 'groq', 'gemini')."""

    @abstractmethod
    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 1500,
        messages: Optional[List[Dict[str, str]]] = None,
    ) -> LLMGenerationResult:
        """Generate a completion grounded in the provided system and user prompts."""


class GroqLLMProvider(LLMProvider):
    """Groq LLM provider following the same fallback model list as strategy_parser."""

    DEFAULT_FALLBACK_MODELS = (
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "qwen/qwen3.6-27b",
        "groq/compound",
    )

    def __init__(
        self,
        api_key: Optional[str] = None,
        primary_model: Optional[str] = None,
    ):
        self._api_key = api_key if api_key is not None else os.getenv("GROQ_API_KEY")
        self.primary_model = primary_model or os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

    @property
    def provider_name(self) -> str:
        return "groq"

    def _models_to_try(self) -> List[str]:
        candidates = [self.primary_model, *self.DEFAULT_FALLBACK_MODELS]
        seen = set()
        return [m for m in candidates if m and not (m in seen or seen.add(m))]

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 1500,
        messages: Optional[List[Dict[str, str]]] = None,
    ) -> LLMGenerationResult:
        if not self._api_key:
            raise LLMProviderError("GROQ_API_KEY is not configured.")

        try:
            from groq import Groq
        except ImportError as exc:
            raise LLMProviderError("groq package is not installed.") from exc

        client = Groq(api_key=self._api_key)
        chat_messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
        if messages:
            chat_messages.extend(messages)
        chat_messages.append({"role": "user", "content": user_prompt})

        last_exc: Optional[Exception] = None
        for model_name in self._models_to_try():
            try:
                completion = client.chat.completions.create(
                    model=model_name,
                    messages=chat_messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                content = (completion.choices[0].message.content or "").strip()
                if not content:
                    raise LLMProviderError(f"Groq model '{model_name}' returned an empty response.")
                return LLMGenerationResult(
                    content=content,
                    provider="groq",
                    model=model_name,
                )
            except Exception as exc:
                logger.warning("Groq model '%s' failed: %s", model_name, type(exc).__name__)
                last_exc = exc
                continue

        raise LLMProviderError(f"All Groq models failed: {last_exc}")


class GeminiLLMProvider(LLMProvider):
    """Google Gemini provider using google-generativeai."""

    DEFAULT_FALLBACK_MODELS = ("gemini-2.0-flash", "gemini-1.5-flash")

    def __init__(
        self,
        api_key: Optional[str] = None,
        primary_model: Optional[str] = None,
    ):
        self._api_key = (
            api_key
            if api_key is not None
            else (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))
        )
        self.primary_model = primary_model or os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

    @property
    def provider_name(self) -> str:
        return "gemini"

    def _models_to_try(self) -> List[str]:
        candidates = [self.primary_model, *self.DEFAULT_FALLBACK_MODELS]
        seen = set()
        return [m for m in candidates if m and not (m in seen or seen.add(m))]

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 1500,
        messages: Optional[List[Dict[str, str]]] = None,
    ) -> LLMGenerationResult:
        if not self._api_key:
            raise LLMProviderError("GEMINI_API_KEY (or GOOGLE_API_KEY) is not configured.")

        try:
            import google.generativeai as genai
        except ImportError as exc:
            raise LLMProviderError("google-generativeai package is not installed.") from exc

        genai.configure(api_key=self._api_key)

        history_text = ""
        if messages:
            lines = [f"{m.get('role', 'user').upper()}: {m.get('content', '')}" for m in messages]
            history_text = "Previous conversation:\n" + "\n".join(lines) + "\n\n"
        combined_prompt = f"{history_text}{user_prompt}"

        last_exc: Optional[Exception] = None
        for model_name in self._models_to_try():
            try:
                model = genai.GenerativeModel(
                    model_name=model_name,
                    system_instruction=system_prompt,
                )
                response = model.generate_content(
                    combined_prompt,
                    generation_config={
                        "temperature": temperature,
                        "max_output_tokens": max_tokens,
                    },
                )
                content = (getattr(response, "text", None) or "").strip()
                if not content:
                    raise LLMProviderError(f"Gemini model '{model_name}' returned an empty response.")
                return LLMGenerationResult(
                    content=content,
                    provider="gemini",
                    model=model_name,
                )
            except Exception as exc:
                logger.warning("Gemini model '%s' failed: %s", model_name, type(exc).__name__)
                last_exc = exc
                continue

        raise LLMProviderError(f"All Gemini models failed: {last_exc}")


class CompositeLLMProvider(LLMProvider):
    """Tries an ordered list of configured LLM providers with clean fallback."""

    def __init__(self, providers: List[LLMProvider]):
        self.providers = providers

    @property
    def provider_name(self) -> str:
        return self.providers[0].provider_name if self.providers else "none"

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 1500,
        messages: Optional[List[Dict[str, str]]] = None,
    ) -> LLMGenerationResult:
        if not self.providers:
            raise LLMProviderError(
                "No LLM provider is configured. Set GROQ_API_KEY or GEMINI_API_KEY in backend/.env."
            )
        errors: List[str] = []
        for provider in self.providers:
            try:
                return provider.generate(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    messages=messages,
                )
            except Exception as exc:
                errors.append(f"{provider.provider_name}: {exc}")
                continue
        raise LLMProviderError("All configured LLM providers failed: " + " | ".join(errors))


def is_groq_configured() -> bool:
    val = os.getenv("GROQ_API_KEY", "").strip()
    return bool(val and val != "your_groq_api_key_here")


def is_gemini_configured() -> bool:
    val = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
    return bool(val and val != "your_gemini_api_key_here")


def get_llm_provider(
    preference: str = "auto",
    groq_model: Optional[str] = None,
    gemini_model: Optional[str] = None,
) -> Optional[LLMProvider]:
    """Return the configured LLMProvider according to preference ('auto' | 'groq' | 'gemini')."""
    pref = (preference or "auto").strip().lower()
    providers: List[LLMProvider] = []

    groq_ok = is_groq_configured()
    gemini_ok = is_gemini_configured()

    if pref == "groq":
        if groq_ok:
            providers.append(GroqLLMProvider(primary_model=groq_model))
    elif pref == "gemini":
        if gemini_ok:
            providers.append(GeminiLLMProvider(primary_model=gemini_model))
    else:
        if groq_ok:
            providers.append(GroqLLMProvider(primary_model=groq_model))
        if gemini_ok:
            providers.append(GeminiLLMProvider(primary_model=gemini_model))

    if not providers:
        return None
    if len(providers) == 1:
        return providers[0]
    return CompositeLLMProvider(providers)
