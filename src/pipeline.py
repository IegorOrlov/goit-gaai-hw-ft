"""Публічний pipeline для збагачення Excel-даних."""

from __future__ import annotations

import argparse
import json
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
from langchain_core.messages import HumanMessage

if __package__ is None or __package__ == "":
    sys.path.append(str(Path(__file__).resolve().parents[1]))

from src.agent import create_excel_enrichment_agent
from src.config import get_config
from src.excel_tool import read_excel_file, save_excel_file
from src.search_tool import extract_first_integer


@dataclass(frozen=True)
class EnrichmentPlan:
    target_column: str
    task_type: str


def _latest_message_text(response: Any) -> str:
    messages = response.get("messages", []) if isinstance(response, dict) else []
    if not messages:
        return ""
    return str(messages[-1].content)


def _extract_json_object(text: str) -> dict[str, Any] | None:
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


def _ask_agent_for_plan(agent: Any, file_path: str, task_description: str) -> dict[str, Any]:
    """Запитує в агента стислий план збагачення."""
    try:
        response = agent.invoke(
            {
                "messages": [
                    HumanMessage(
                        content=(
                            "Проаналізуй Excel-файл і задачу. "
                            "Поверни тільки JSON з ключами target_column, task_type, search_hint. "
                            "Якщо задача про відстані між столицями або містами, task_type має бути "
                            "\"capital_distance_km\", а search_hint має пояснювати, що потрібна "
                            "географічна відстань по поверхні Землі через координати. "
                            f"Файл: {file_path}. Задача: {task_description}"
                        )
                    )
                ]
            }
        )
    except Exception as exc:
        raise RuntimeError(f"Агент не зміг побудувати план через API: {exc}") from exc

    plan = _extract_json_object(_latest_message_text(response))
    if not plan:
        raise ValueError("Агент не повернув коректний JSON-план збагачення.")
    return plan


def _build_plan(
    agent: Any,
    df: pd.DataFrame,
    file_path: str,
    task_description: str,
) -> EnrichmentPlan:
    agent_plan = _ask_agent_for_plan(agent, file_path, task_description)
    target_column = agent_plan.get("target_column")
    task_type = agent_plan.get("task_type")

    if target_column not in df.columns:
        raise ValueError(
            "Агент повернув цільову колонку, якої немає у файлі: "
            f"{target_column}. Доступні колонки: {', '.join(map(str, df.columns))}"
        )
    if not task_type:
        raise ValueError("Агент не повернув тип задачі у полі task_type.")

    return EnrichmentPlan(target_column=target_column, task_type=task_type)


def _query_for_row(row: pd.Series, task_type: str) -> str:
    if task_type == "capital_distance_km" or {
        "Capital_From",
        "Country_From",
        "Capital_To",
        "Country_To",
    }.issubset(row.index):
        return (
            f"coordinates latitude longitude of {row.get('Capital_From')} "
            f"{row.get('Country_From')} and {row.get('Capital_To')} {row.get('Country_To')} "
            "for great-circle geodesic distance in kilometers"
        )
    if task_type == "mountain_height_m":
        return f"{row.get('Mountain')} {row.get('Country')} height meters"
    values = ", ".join(f"{column}: {row[column]}" for column in row.index if pd.notna(row[column]))
    return f"{values}. {task_type}"


def _find_value_for_row(
    agent: Any,
    row: pd.Series,
    task_description: str,
    target_column: str,
    task_type: str,
) -> int | None:
    query = _query_for_row(row, task_type)
    try:
        response = agent.invoke(
            {
                "messages": [
                    HumanMessage(
                        content=(
                            "Знайди значення для одного рядка Excel. "
                            "Обов'язково використай інструмент Tavily-пошуку, якщо значення не очевидне з рядка. "
                            "Якщо це відстань між столицями або містами, не шукай готову travel distance. "
                            "Знайди широту й довготу обох точок через Tavily та порахуй географічну "
                            "відстань по поверхні Землі через geodesic_distance_km_tool. "
                            "Поверни тільки JSON у форматі {\"value\": 123} або {\"value\": null}. "
                            "Без пояснень і без Markdown.\n"
                            f"Задача: {task_description}\n"
                            f"Цільова колонка: {target_column}\n"
                            f"Тип задачі: {task_type}\n"
                            f"Пошукова підказка: {query}\n"
                            f"Рядок: {row.where(pd.notna(row), None).to_dict()}"
                        )
                    )
                ]
            }
        )
    except Exception as exc:
        print(f"Попередження: агент не зміг отримати значення для '{query}': {exc}")
        return None

    result = _extract_json_object(_latest_message_text(response))
    if result and result.get("value") is not None:
        try:
            return int(float(str(result["value"]).replace(",", ".")))
        except ValueError:
            pass

    return extract_first_integer(_latest_message_text(response))


def _validate_required_text(value: str | None, name: str) -> str:
    if value is None or not str(value).strip():
        raise ValueError(f"Параметр {name} є обов'язковим.")
    return str(value).strip()


def _build_default_output_path(file_path: str) -> str:
    input_path = Path(file_path)
    return str(Path("resources/result") / f"{input_path.stem}_enriched.xlsx")


def _get_thread_agent(thread_state: threading.local) -> Any:
    if not hasattr(thread_state, "agent"):
        thread_state.agent = create_excel_enrichment_agent(require_keys=True, verbose=False)
    return thread_state.agent


def _find_values_for_rows(
    rows: list[tuple[int, pd.Series]],
    plan_agent: Any,
    task_description: str,
    target_column: str,
    task_type: str,
    max_workers: int,
) -> list[tuple[int, int | None]]:
    if max_workers <= 1 or len(rows) <= 1:
        return [
            (
                index,
                _find_value_for_row(
                    agent=plan_agent,
                    row=row,
                    task_description=task_description,
                    target_column=target_column,
                    task_type=task_type,
                ),
            )
            for index, row in rows
        ]

    worker_count = min(max_workers, len(rows))
    thread_state = threading.local()
    print(f"Паралельна обробка рядків: {worker_count} worker(ів).")

    def worker(index: int, row: pd.Series) -> tuple[int, int | None]:
        try:
            agent = _get_thread_agent(thread_state)
            value = _find_value_for_row(
                agent=agent,
                row=row,
                task_description=task_description,
                target_column=target_column,
                task_type=task_type,
            )
            return index, value
        except Exception as exc:
            print(f"Попередження: рядок {index + 1} не оброблено: {exc}")
            return index, None

    results: list[tuple[int, int | None]] = []
    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        futures = [executor.submit(worker, index, row) for index, row in rows]
        for future in as_completed(futures):
            results.append(future.result())

    return results


def process_excel(
    file_path: str,
    task_description: str,
    output_path: str | None = None,
) -> str:
    """Збагачує Excel-файл відповідно до опису задачі природною мовою."""
    file_path = _validate_required_text(file_path, "file_path")
    task_description = _validate_required_text(task_description, "task_description")
    output_path = (
        _validate_required_text(output_path, "output_path")
        if output_path is not None
        else _build_default_output_path(file_path)
    )

    print(f"Запускаємо збагачення файлу {file_path}...")
    df = read_excel_file(file_path)
    config = get_config(require_keys=True)
    agent = create_excel_enrichment_agent(require_keys=True)
    plan = _build_plan(agent, df, file_path, task_description)

    if plan.target_column not in df.columns:
        raise ValueError(f"Цільову колонку не знайдено: {plan.target_column}")

    rows_to_process = [
        (index, row.copy())
        for index, row in df.iterrows()
        if pd.isna(row[plan.target_column])
    ]
    results = _find_values_for_rows(
        rows=rows_to_process,
        plan_agent=agent,
        task_description=task_description,
        target_column=plan.target_column,
        task_type=plan.task_type,
        max_workers=config.max_workers,
    )

    for index, value in results:
        if value is None:
            print(f"Значення для рядка {index + 1} не знайдено, залишаємо порожнім.")
            continue
        df.at[index, plan.target_column] = value

    saved_path = save_excel_file(df, output_path)
    print(f"Файл успішно збережено: {saved_path}")
    return saved_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Збагачує Excel-файл за допомогою AI-агента."
    )
    parser.add_argument("file_path", help="Шлях до вхідного Excel-файлу.")
    parser.add_argument("task_description", help="Опис задачі природною мовою.")
    parser.add_argument(
        "--output-path",
        help=(
            "Необов'язковий шлях для збереження результату. "
            "Якщо не передати, файл буде створено в resources/result/."
        ),
    )
    args = parser.parse_args()

    process_excel(
        file_path=args.file_path,
        task_description=args.task_description,
        output_path=args.output_path,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
