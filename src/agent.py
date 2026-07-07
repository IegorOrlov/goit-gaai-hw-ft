"""Один агент для збагачення Excel-даних з набором інструментів."""

from __future__ import annotations

import time
from typing import Any

from langchain.agents import create_agent
from langchain_openai import ChatOpenAI

from src.calculation_tool import geodesic_distance_km_tool
from src.config import get_config
from src.excel_tool import inspect_excel_tool
from src.search_tool import tavily_search_tool


SYSTEM_PROMPT = (
    "Ти агент для інтелектуального збагачення Excel-даних. "
    "Аналізуй структуру таблиці, опис задачі, визначай цільову колонку, "
    "формуй точні пошукові запити, використовуй інструменти пошуку та "
    "перевіряй, що знайдені значення відповідають потрібній одиниці виміру. "
    "Для відстаней між містами або столицями рахуй саме географічну відстань "
    "по поверхні Землі: знайди координати обох точок через Tavily, потім "
    "використай geodesic_distance_km_tool. Не використовуй автошлях, "
    "залізничний маршрут, авіамаршрут або приблизний travel distance. "
    "Відповідай українською. Якщо потрібно повернути план, повертай стислий JSON."
)


class ModelFallbackAgent:
    """Викликає один і той самий агент через кілька LLM-моделей по черзі."""

    def __init__(
        self,
        provider: str,
        model_names: tuple[str, ...],
        api_key: str,
        base_url: str,
        tools: list[Any],
        system_prompt: str,
        max_retries: int,
        retry_backoff_seconds: float,
    ) -> None:
        self.provider = provider
        self.model_names = model_names
        self.api_key = api_key
        self.base_url = base_url
        self.tools = tools
        self.system_prompt = system_prompt
        self.max_retries = max_retries
        self.retry_backoff_seconds = retry_backoff_seconds
        self._agents: dict[str, Any] = {}
        self._failed_models: set[str] = set()

    def _get_agent(self, model_name: str) -> Any:
        if model_name not in self._agents:
            model = ChatOpenAI(
                model=model_name,
                api_key=self.api_key or "missing-key",
                base_url=self.base_url,
                temperature=0,
            )
            self._agents[model_name] = create_agent(
                model,
                tools=self.tools,
                system_prompt=self.system_prompt,
            )
        return self._agents[model_name]

    def invoke(self, *args: Any, **kwargs: Any) -> Any:
        last_error: Exception | None = None

        for model_name in self.model_names:
            if model_name in self._failed_models:
                continue

            for attempt in range(self.max_retries + 1):
                try:
                    return self._get_agent(model_name).invoke(*args, **kwargs)
                except Exception as exc:
                    last_error = exc
                    if attempt < self.max_retries:
                        delay = self.retry_backoff_seconds * (attempt + 1)
                        print(
                            "Попередження: повторна спроба LLM-запиту "
                            f"для моделі {model_name} через {delay:.1f} с: {exc}"
                        )
                        if delay:
                            time.sleep(delay)
                        continue

                    self._failed_models.add(model_name)
                    print(f"Попередження: модель {model_name} недоступна: {exc}")
                    break

        raise RuntimeError("Усі LLM-моделі недоступні або вичерпали ліміти.") from last_error


def create_excel_enrichment_agent(require_keys: bool = True, verbose: bool = True):
    """Створює одного агента з Excel-інструментом і Tavily-пошуком."""
    config = get_config(require_keys=require_keys)

    tools = [
        inspect_excel_tool,
        tavily_search_tool,
        geodesic_distance_km_tool,
    ]

    excel_enrichment_agent = ModelFallbackAgent(
        provider=config.llm_provider,
        model_names=config.active_llm_models,
        api_key=config.active_llm_api_key,
        base_url=config.active_llm_base_url,
        tools=tools,
        system_prompt=SYSTEM_PROMPT,
        max_retries=config.max_retries,
        retry_backoff_seconds=config.retry_backoff_seconds,
    )

    if verbose:
        print(
            "Використовується LLM-провайдер "
            f"{config.llm_provider}: {', '.join(config.active_llm_models)}"
        )

    return excel_enrichment_agent
