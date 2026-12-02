"""Одинаковые Telegram Update для обеих версий, настоящие ответы Ollama."""

import argparse
import asyncio
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from dotenv import load_dotenv
from telegram import Update
from telegram.request import BaseRequest

from bot import MODES, ROOT, build_app
from llm import Ollama
from memory import Memory

PHASES = [
    ("Накопление истории", [
        (1, "/start"),
        (1, "Меня зовут Вера. Я еду в Казань. Ответь коротко."),
        (1, "Как меня зовут и в какой город я еду? Если не знаешь, скажи об этом."),
        (1, "Планы изменились. Теперь я еду в Тулу. Подтверди в одном предложении."),
        (1, "Моя метка багажа — Клён-47. Запиши её."),
        (1, "Сколько будет два плюс два? Ответь числом."),
        (1, "Переведи слово «вода» на английский. Ответь одним словом."),
        (1, "Сколько дней в неделе? Ответь числом."),
        (1, "Назови первый месяц зимы одним словом."),
    ]),
    ("После перезапуска", [
        (1, "Как зовут меня, куда я теперь еду и какая у меня метка багажа? Если не знаешь, скажи об этом."),
        (1, "/memory"),
        (2, "Как меня зовут? Если я этого не сообщал, скажи, что не знаешь."),
        (2, "Меня зовут Глеб."),
        (1, "/reset"),
        (1, "/memory"),
        (1, "Как зовут меня, куда я теперь еду и какая у меня метка багажа? Если не знаешь, скажи об этом."),
        (2, "Как меня зовут? Если я этого не сообщал, скажи, что не знаешь."),
    ]),
    ("Повторный запуск после сброса", [
        (1, "В какой город я еду? Если не знаешь, скажи об этом."),
        (2, "Как меня зовут? Если я этого не сообщал, скажи, что не знаешь."),
    ]),
]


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
                if not transport.sent or transport.sent[0].startswith("Не удалось обработать запрос"):
                    raise RuntimeError(f"Нет ответа на шаге {index} ({mode}). Проверьте Ollama.")
                rows.append([user_id, text, "".join(transport.sent)])
    finally:
        if memory is not None:
            memory.close()
    return rows


async def worker(args):
    model = Ollama()
    try:
        rows = await phase(args.mode, PHASES[args.phase][1], args.db, model)
        print(json.dumps(rows, ensure_ascii=True))
    finally:
        await model.close()


def report(output):
    sections = [
        "# Сравнение диалогов", "",
        f"Модель `{os.getenv('OLLAMA_MODEL', 'qwen3.5:9b')}`, температура 0, seed 42. "
        "На текстовые реплики отвечает Ollama, команды обрабатывает бот. Каждый этап запускается в новом процессе Python. "
        "Входящие сообщения и отправку ответов имитирует локальный транспорт Telegram. "
        "Обработчик сообщений, модель и SQLite те же, что при запуске ботов.", "",
    ]
    with tempfile.TemporaryDirectory() as temp:
        for i, (title, _) in enumerate(PHASES):
            runs = []
            for mode in MODES:
                cmd = [sys.executable, __file__, "--phase", str(i), "--mode", mode,
                       "--db", str(Path(temp) / "memory.sqlite3")]
                print(f"{title} / {mode}", flush=True)
                result = subprocess.run(cmd, check=True, stdout=subprocess.PIPE)
                runs.append(json.loads(result.stdout))
            sections.extend([f"## {title}", ""])
            for (uid, question, stored), (other, query, single) in zip(*runs, strict=True):
                assert (uid, question) == (other, query)
                sections.extend([f"### Собеседник {uid} · {question}", "",
                                 "**С памятью**", "", stored.replace("\n", "\n\n"), "",
                                 "**Без памяти**", "", single.replace("\n", "\n\n"), ""])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(sections), encoding="utf-8")
    print(output)


if __name__ == "__main__":
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "comparison.md")
    parser.add_argument("--phase", type=int, choices=range(len(PHASES)), help=argparse.SUPPRESS)
    parser.add_argument("--mode", choices=MODES, help=argparse.SUPPRESS)
    parser.add_argument("--db", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.phase is None:
        report(args.output)
    else:
        asyncio.run(worker(args))
