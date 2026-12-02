"""Запуск Telegram-бота с памятью или без неё."""

import argparse
import logging
import os
import sqlite3
from pathlib import Path

import httpx
from dotenv import load_dotenv
from telegram.ext import Application, MessageHandler, filters

from llm import Ollama
from memory import Memory

ROOT = Path(__file__).resolve().parent
MODES = ("memory", "stateless")
LOG = logging.getLogger(__name__)


def build_app(mode, token, model, memory=None, request=None):
    if mode not in MODES or (mode == "memory") != (memory is not None):
        raise ValueError("Режим должен соответствовать выбранному хранилищу")

    async def on_message(update, bot_context):
        message = update.effective_message
        user_id = update.effective_user.id
        text = message.text.strip()
        if not text:
            await message.reply_text("Отправьте текстовый вопрос.")
            return
        command, _, target = text.split(maxsplit=1)[0].partition("@")
        if command.startswith("/") and target and target.casefold() != bot_context.bot.username.casefold():
            return

        try:
            if command in ("/start", "/help"):
                if memory is None:
                    reply = "Каждый вопрос я читаю отдельно. Отправьте текст, чтобы начать."
                else:
                    reply = ("Я запоминаю нашу беседу. /memory покажет сохранённые факты, "
                             "/reset очистит факты и последние реплики.")
            elif command == "/reset":
                if memory is None:
                    reply = "В этом режиме история не сохраняется. Очищать нечего."
                else:
                    memory.reset(user_id)
                    reply = "Память очищена. Начнём заново."
            elif command == "/memory":
                if memory is None:
                    reply = "В этом режиме история не сохраняется."
                else:
                    facts = memory.get(user_id).facts
                    reply = "\n".join(f"• {value}" for value in facts)
                    reply = reply or "Сохранённых фактов пока нет."
            elif command.startswith("/"):
                reply = "Такой команды нет. Список команд — /help."
            else:
                context = memory.get(user_id) if memory is not None else None
                reply, facts = await model.answer(text, context)
                if memory is not None:
                    memory.save(user_id, context.updated(text, reply, facts))
        except (httpx.HTTPError, ValueError, KeyError, TypeError, sqlite3.Error) as exc:
            LOG.warning("Не удалось обработать сообщение (%s)", type(exc).__name__)
            reply = "Не удалось обработать запрос. Попробуйте ещё раз."
        # 2000 символов Python занимают максимум 4000 единиц UTF-16 в Telegram.
        for start in range(0, len(reply), 2000):
            await message.reply_text(reply[start:start + 2000])

    builder = Application.builder().token(token).concurrent_updates(False)
    if request is not None:
        builder.request(request)
    app = builder.build()
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.TEXT, on_message))
    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=MODES)
    mode = parser.parse_args().mode
    load_dotenv(ROOT / ".env")
    key = "MEMORY_BOT_TOKEN" if mode == "memory" else "STATELESS_BOT_TOKEN"
    token = os.environ.get(key, "").strip()
    if not token:
        parser.exit(2, f"Укажите {key} в .env или переменных окружения.\n")
    if token == os.getenv("MEMORY_BOT_TOKEN") == os.getenv("STATELESS_BOT_TOKEN"):
        parser.exit(2, "Для двух ботов нужны разные токены Telegram.\n")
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
