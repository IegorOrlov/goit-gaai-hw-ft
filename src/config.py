
from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


load_dotenv()


@dataclass(frozen=True)
class AppConfig:
    llm_provider: str
    openrouter_api_key: str
    tavily_api_key: str
    openrouter_base_url: str
    llm_model: str
    fallback_llm_models: tuple[str, ...]
    local_llm_model: str
    local_llm_base_url: str
    local_llm_api_key: str
    max_workers: int
    max_retries: int
    retry_backoff_seconds: float
    tavily_search_url: str = "https://api.tavily.com/search"
    tavily_max_results: int = 3

    @property
    def llm_models(self) -> tuple[str, ...]:
        """Повертає основну модель і fallback-моделі у порядку використання."""
        return (self.llm_model, *self.fallback_llm_models)

    @property
    def active_llm_models(self) -> tuple[str, ...]:
        """Повертає моделі для активного LLM-провайдера."""
        if self.llm_provider == "ollama":
            return (self.local_llm_model,)
        return self.llm_models

    @property
    def active_llm_base_url(self) -> str:
        """Повертає base URL для активного LLM-провайдера."""
        if self.llm_provider == "ollama":
            return self.local_llm_base_url
        return self.openrouter_base_url

    @property
    def active_llm_api_key(self) -> str:
        """Повертає API-ключ для активного LLM-провайдера."""
        if self.llm_provider == "ollama":
            return self.local_llm_api_key or "ollama"
        return self.openrouter_api_key


def get_config(require_keys: bool = True) -> AppConfig:
    fallback_llm_models = tuple(
        model
        for index in range(1, 11)
        if (model := os.getenv(f"FALLBACK_LLM_MODEL_{index}", "").strip())
    )

    config = AppConfig(
        llm_provider=os.getenv("LLM_PROVIDER", "openrouter").strip().lower(),
        openrouter_api_key=os.getenv("OPENROUTER_API_KEY", "").strip(),
        tavily_api_key=os.getenv("TAVILY_API_KEY", "").strip(),
        openrouter_base_url=os.getenv(
            "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"
        ).strip(),
        llm_model=os.getenv("LLM_MODEL", "openai/gpt-oss-120b:free").strip(),
        fallback_llm_models=fallback_llm_models,
        local_llm_model=os.getenv("LOCAL_LLM_MODEL", "gpt-oss:20b").strip(),
        local_llm_base_url=os.getenv(
            "LOCAL_LLM_BASE_URL", "http://localhost:11434/v1"
        ).strip(),
        local_llm_api_key=os.getenv("LOCAL_LLM_API_KEY", "ollama").strip(),
        max_workers=int(os.getenv("MAX_WORKERS", "1")),
        max_retries=int(os.getenv("MAX_RETRIES", "2")),
        retry_backoff_seconds=float(os.getenv("RETRY_BACKOFF_SECONDS", "1.5")),
    )

    if config.max_workers < 1:
        raise ValueError("MAX_WORKERS має бути цілим числом 1 або більше.")
    if config.max_retries < 0:
        raise ValueError("MAX_RETRIES має бути цілим числом 0 або більше.")
    if config.retry_backoff_seconds < 0:
        raise ValueError("RETRY_BACKOFF_SECONDS має бути числом 0 або більше.")

    if config.llm_provider not in {"openrouter", "ollama"}:
        raise ValueError(
            "Непідтримуваний LLM_PROVIDER: "
            f"{config.llm_provider}. Використайте 'openrouter' або 'ollama'."
        )

    if require_keys:
        missing = []
        if config.llm_provider == "openrouter" and not config.openrouter_api_key:
            missing.append("OPENROUTER_API_KEY")
        if config.llm_provider == "ollama" and not config.local_llm_model:
            missing.append("LOCAL_LLM_MODEL")
        if config.llm_provider == "ollama" and not config.local_llm_base_url:
            missing.append("LOCAL_LLM_BASE_URL")
        if not config.tavily_api_key:
            missing.append("TAVILY_API_KEY")
        if missing:
            raise RuntimeError(
                "Відсутні обов'язкові змінні середовища: "
                + ", ".join(missing)
                + ". Додайте їх у файл .env."
            )

    return config
