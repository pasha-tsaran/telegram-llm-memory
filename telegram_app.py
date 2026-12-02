"""Адаптер Telegram. Преобразует Update в команду или текст и доставляет ответ."""

import logging
import sqlite3

import httpx
from telegram import Update
from telegram.ext import Application, ContextTypes, MessageHandler, filters

from conversation import Conversation
from settings import MODES

LOG = logging.getLogger(__name__)
ERROR_REPLY = "Не удалось обработать запрос. Попробуйте ещё раз."


def build_app(mode, token, model, memory=None, request=None):
    if mode not in MODES or (mode == "memory") != (memory is not None):
        raise ValueError("Режим должен соответствовать выбранному хранилищу")
    conversation = Conversation(model, memory)

    async def on_message(update: Update, bot_context: ContextTypes.DEFAULT_TYPE):
        message = update.effective_message
        user_id = update.effective_user.id
        text = message.text.strip()
        try:
            if not text:
                reply = "Отправьте текстовый вопрос."
            elif text.startswith("/"):
                name, _, target = text.split(maxsplit=1)[0].partition("@")
                if target and target.casefold() != bot_context.bot.username.casefold():
                    return
                reply = conversation.command(user_id, name)
            else:
                reply = await conversation.answer(user_id, text)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, sqlite3.Error) as exc:
            LOG.warning("Не удалось обработать сообщение (%s)", type(exc).__name__)
            reply = ERROR_REPLY
        # 2000 символов Python занимают максимум 4000 единиц UTF-16 в Telegram.
        for start in range(0, len(reply), 2000):
            await message.reply_text(reply[start:start + 2000])

    builder = Application.builder().token(token).concurrent_updates(False)
    if request is not None:
        builder.request(request)
    app = builder.build()
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.TEXT, on_message))
    return app
