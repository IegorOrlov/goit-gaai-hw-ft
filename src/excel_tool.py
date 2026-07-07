"""Допоміжні функції для роботи агента з Excel-файлами."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
from langchain_core.tools import tool


def read_excel_file(file_path: str | Path) -> pd.DataFrame:
    """Читає Excel-файл і повертає DataFrame."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Excel-файл не знайдено: {path}")
    if path.suffix.lower() not in {".xlsx", ".xls"}:
        raise ValueError(f"Очікувався Excel-файл .xlsx або .xls: {path}")

    try:
        return pd.read_excel(path)
    except Exception as exc:
        raise ValueError(f"Не вдалося прочитати Excel-файл {path}: {exc}") from exc


def save_excel_file(df: pd.DataFrame, output_path: str | Path) -> str:
    """Зберігає DataFrame в Excel-файл і повертає шлях до файлу."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    try:
        df.to_excel(path, index=False)
    except Exception as exc:
        raise ValueError(f"Не вдалося зберегти Excel-файл {path}: {exc}") from exc

    return str(path)


def analyze_excel_structure(file_path: str | Path) -> dict[str, Any]:
    """Повертає стислу інформацію про структуру Excel-файлу."""
    df = read_excel_file(file_path)
    return {
        "file_path": str(file_path),
        "rows": int(len(df)),
        "columns": list(df.columns),
        "dtypes": {column: str(dtype) for column, dtype in df.dtypes.items()},
        "sample_rows": df.head(5).where(pd.notna(df.head(5)), None).to_dict("records"),
        "empty_counts": df.isna().sum().astype(int).to_dict(),
    }


@tool
def inspect_excel_tool(file_path: str) -> str:
    """Аналізує структуру Excel-файлу: колонки, типи даних, приклади рядків."""
    return json.dumps(analyze_excel_structure(file_path), ensure_ascii=False, indent=2)
