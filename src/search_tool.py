"""Обгортка Tavily-пошуку та допоміжні функції для витягування значень."""

from __future__ import annotations

import json
import re
import time
from functools import lru_cache
from typing import Any

import requests
from langchain_core.tools import tool

from src.config import get_config


class SearchError(RuntimeError):
    """Помилка під час виконання Tavily-пошуку."""


def tavily_search(query: str, max_results: int | None = None) -> list[dict[str, Any]]:
    """Шукає інформацію в інтернеті через Tavily і повертає стислі результати."""
    config = get_config(require_keys=True)
    result_count = max_results or config.tavily_max_results
    payload = {
        "api_key": config.tavily_api_key,
        "query": query,
        "search_depth": "basic",
        "max_results": result_count,
        "include_answer": True,
        "include_raw_content": False,
    }

    last_error: Exception | None = None
    for attempt in range(config.max_retries + 1):
        try:
            response = requests.post(config.tavily_search_url, json=payload, timeout=25)
            response.raise_for_status()
            data = response.json()
            break
        except Exception as exc:
            last_error = exc
            if attempt < config.max_retries:
                delay = config.retry_backoff_seconds * (attempt + 1)
                print(
                    "Попередження: повторна спроба Tavily-пошуку "
                    f"через {delay:.1f} с для запиту '{query}': {exc}"
                )
                if delay:
                    time.sleep(delay)
                continue
            raise SearchError(f"Помилка Tavily-пошуку для запиту '{query}': {exc}") from exc

    results = []
    if data.get("answer"):
        results.append(
            {
                "title": "Tavily answer",
                "url": "",
                "content": str(data["answer"]),
            }
        )

    for item in data.get("results", [])[:result_count]:
        results.append(
            {
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "content": item.get("content", ""),
            }
        )

    return results


@lru_cache(maxsize=128)
def cached_tavily_search(query: str) -> str:
    """Повертає кешовані результати Tavily-пошуку як JSON-текст."""
    results = tavily_search(query)
    return json.dumps(results, ensure_ascii=False)


def extract_first_integer(text: str) -> int | None:
    """Витягує перше схоже на потрібне ціле число з тексту."""
    normalized = text.replace(",", "").replace("\u202f", "").replace(" ", "")
    match = re.search(r"(?<!\d)(\d{2,5})(?!\d)", normalized)
    if not match:
        return None
    return int(match.group(1))


@tool
def tavily_search_tool(query: str) -> str:
    """Шукає інформацію в інтернеті через Tavily та повертає короткі результати."""
    return cached_tavily_search(query)
