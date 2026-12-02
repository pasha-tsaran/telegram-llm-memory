"""Запуск Telegram-бота с памятью или без неё."""

import argparse
import logging
import os

from dotenv import load_dotenv

from llm import Ollama
from memory import Memory
from settings import MODES, ROOT, bot_token
from telegram_app import build_app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=MODES)
    mode = parser.parse_args().mode
    load_dotenv(ROOT / ".env")
    try:
        token = bot_token(mode)
    except ValueError as exc:
        parser.exit(2, f"{exc}\n")
    logging.basicConfig(level=logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    memory = None
    if mode == "memory":
        memory = Memory(ROOT / os.getenv("MEMORY_DB", "data/memory.sqlite3"))
    model = Ollama()
    app = build_app(mode, token, model, memory)

    async def close_model(application):
        await model.close()

    app.post_shutdown = close_model
    try:
        app.run_polling(allowed_updates=["message"])
    finally:
        if memory is not None:
            memory.close()


if __name__ == "__main__":
    main()
