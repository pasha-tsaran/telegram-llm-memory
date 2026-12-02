"""Настройки запуска. Значения из окружения имеют приоритет над .env."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODES = ("memory", "stateless")


def model_name() -> str:
    return os.getenv("OLLAMA_MODEL", "qwen3.5:9b")


def bot_token(mode: str) -> str:
    key = "MEMORY_BOT_TOKEN" if mode == "memory" else "STATELESS_BOT_TOKEN"
    token = os.getenv(key, "").strip()
    if not token:
        raise ValueError(f"Укажите {key} в .env или переменных окружения.")
    if token == os.getenv("MEMORY_BOT_TOKEN", "").strip() == os.getenv("STATELESS_BOT_TOKEN", "").strip():
        raise ValueError("Для двух ботов нужны разные токены Telegram.")
    return token


if __name__ == "__main__":
    # Compose проверяет пару до запуска polling. Рабочим сервисам достаётся по одному токену.
    try:
        for mode in MODES:
            bot_token(mode)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
