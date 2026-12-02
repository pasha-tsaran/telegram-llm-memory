import json

from telegram import Update
from telegram.request import BaseRequest

from memory import Memory
from telegram_app import ERROR_REPLY, build_app


class TelegramFixture(BaseRequest):
    """Локальный транспорт: принимает отправляемый SDK ответ, не меняет текст."""

    identity = {"id": 9, "first_name": "Test", "is_bot": True, "username": "local_memory_bot"}

    def __init__(self):
        self.sent = []

    @property
    def read_timeout(self):
        return None

    async def initialize(self):
        pass

    async def shutdown(self):
        pass

    async def do_request(self, url, method, request_data=None, **kwargs):
        endpoint = url.rsplit("/", 1)[-1]
        if endpoint == "getMe":
            result = self.identity
        elif endpoint == "sendMessage":
            params = request_data.parameters
            self.sent.append(params["text"])
            result = {"message_id": 1, "date": 1, "from": self.identity, "text": params["text"],
                      "chat": {"id": params["chat_id"], "type": "private"}}
        else:
            raise AssertionError(f"Неожиданный вызов Bot API: {endpoint}")
        return 200, json.dumps({"ok": True, "result": result}).encode()


async def phase(mode, steps, db_path, model):
    transport = TelegramFixture()
    memory = Memory(db_path) if mode == "memory" else None
    app = build_app(mode, "9:local-test", model, memory, transport)
    rows = []
    try:
        async with app:
            for index, (user_id, text) in enumerate(steps, 1):
                transport.sent.clear()
                update = Update.de_json({
                    "update_id": index,
                    "message": {"message_id": index, "date": 1, "text": text,
                                "from": {"id": user_id, "is_bot": False, "first_name": "User"},
                                "chat": {"id": user_id, "type": "private"}},
                }, app.bot)
                await app.process_update(update)
                if not transport.sent or transport.sent == [ERROR_REPLY]:
                    raise RuntimeError(f"Нет ответа на шаге {index} ({mode}). Проверьте Ollama.")
                rows.append([user_id, text, "".join(transport.sent)])
    finally:
        if memory is not None:
            memory.close()
    return rows
