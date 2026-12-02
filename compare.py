"""Одинаковые Telegram Update для обеих версий, настоящие ответы Ollama."""

import argparse
import asyncio
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from dotenv import load_dotenv

from llm import Ollama
from settings import MODES, ROOT, model_name
from tests.telegram_fixture import phase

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
        f"Модель `{model_name()}`, температура 0, seed 42. "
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
                print(f"{title} / {mode}", file=sys.stderr, flush=True)
                result = subprocess.run(cmd, check=True, stdout=subprocess.PIPE)
                runs.append(json.loads(result.stdout))
            sections.extend([f"## {title}", ""])
            for (uid, question, stored), (other, query, single) in zip(*runs, strict=True):
                assert (uid, question) == (other, query)
                sections.extend([f"### Собеседник {uid} · {question}", "",
                                 "**С памятью**", "", stored.replace("\n", "\n\n"), "",
                                 "**Без памяти**", "", single.replace("\n", "\n\n"), ""])
    markdown = "\n".join(sections)
    if output == Path("-"):
        print(markdown)
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(markdown, encoding="utf-8")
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
