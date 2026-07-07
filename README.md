# Інтелектуальне збагачення Excel-даних

Цей проєкт реалізує одного AI-агента, який читає Excel-файл, аналізує опис задачі, шукає потрібні факти через Tavily, використовує LLM через OpenRouter і зберігає збагачений `.xlsx` файл.

## Структура проєкту

```text
goit-gaai-hw-ft/
├── resources/
│   ├── data/
│   │   ├── capitals.xlsx
│   │   └── mountains.xlsx
│   ├── expected/
│   │   ├── capitals_enriched.xlsx
│   │   └── mountains_enriched.xlsx
│   └── result/
│       ├── capitals_enriched.xlsx
│       └── mountains_enriched.xlsx
├── src/
│   ├── config.py
│   ├── excel_tool.py
│   ├── search_tool.py
│   ├── agent.py
│   └── pipeline.py
├── final_project_demo.ipynb
├── README.md
└── requirements.txt
```

## Налаштування

1. Встановіть залежності:

```bash
pip install -r requirements.txt
```

2. Створіть файл `.env` у корені проєкту:

```env
LLM_PROVIDER=openrouter
OPENROUTER_API_KEY=
TAVILY_API_KEY=
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
LLM_MODEL=openai/gpt-oss-120b:free
FALLBACK_LLM_MODEL_1=openai/gpt-oss-20b:free
FALLBACK_LLM_MODEL_2=qwen/qwen3-235b-a22b:free
FALLBACK_LLM_MODEL_3=deepseek/deepseek-chat-v3-0324:free

LOCAL_LLM_MODEL=gpt-oss:20b
LOCAL_LLM_BASE_URL=http://localhost:11434/v1
LOCAL_LLM_API_KEY=ollama

MAX_WORKERS=2
```

Не комітьте й не здавайте `.env` з реальними API-ключами.

Якщо `LLM_PROVIDER=openrouter`, агент використовує `OPENROUTER_API_KEY`, `OPENROUTER_BASE_URL`, `LLM_MODEL` і fallback-моделі `FALLBACK_LLM_MODEL_1`, `FALLBACK_LLM_MODEL_2` далі за порядком.

Якщо `LLM_PROVIDER=ollama`, агент використовує локальний OpenAI-compatible endpoint: `LOCAL_LLM_MODEL`, `LOCAL_LLM_BASE_URL`, `LOCAL_LLM_API_KEY`. Для Ollama `LOCAL_LLM_API_KEY` може бути `ollama`.

`MAX_WORKERS` керує паралельною обробкою рядків. Значення `1` означає послідовний режим. Значення `2` або більше вмикає `ThreadPoolExecutor`; кожен worker thread створює власного агента і перевикористовує його для своїх рядків.

## Запуск ноутбука

Відкрийте `final_project_demo.ipynb` у Jupyter або VS Code та виконайте клітинки зверху вниз. Ноутбук демонструє:

- імпорт інструментів;
- ініціалізацію OpenRouter-моделі;
- створення одного Excel enrichment агента;
- запуск `process_excel(...)` для двох Excel-файлів;
- перегляд результатів як DataFrame.

## Запуск з Python

`process_excel(...)` потребує явного передавання `file_path` і `task_description`. `output_path` можна не передавати: тоді файл буде збережено в `resources/result/` з назвою вхідного файлу та суфіксом `_enriched.xlsx`.

```python
from src.pipeline import process_excel

process_excel(
    file_path="resources/data/capitals.xlsx",
    task_description="знайди географічну відстань між столицями по поверхні Землі в км для колонки distance",
)

process_excel(
    file_path="resources/data/mountains.xlsx",
    task_description="додай висоту гір у метрах до колонки height",
)
```

## Запуск з CLI

```bash
python -m src.pipeline resources/data/capitals.xlsx "знайди географічну відстань між столицями по поверхні Землі в км для колонки distance"
```

За потреби можна явно передати шлях результату:

```bash
python -m src.pipeline resources/data/mountains.xlsx "додай висоту гір у метрах до колонки height" --output-path resources/result/mountains_enriched.xlsx
```

## Очікувані результати

Після запуску мають бути створені файли:

- `resources/result/capitals_enriched.xlsx`;
- `resources/result/mountains_enriched.xlsx`.

Оригінальні рядки й колонки зберігаються, а цільові колонки `distance` та `height` заповнюються знайденими числовими значеннями.
