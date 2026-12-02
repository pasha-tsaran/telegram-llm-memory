"""Снимок памяти одного пользователя и его хранение в SQLite."""

import json
import sqlite3
from dataclasses import asdict, dataclass, field
from pathlib import Path

RECENT_PAIRS = 4
FACT_LIMIT = 24


@dataclass
class Context:
    facts: list[str] = field(default_factory=list)
    recent: list[list[str]] = field(default_factory=list)

    def updated(self, question, answer, additions):
        # Хронология сохраняет исправления, даже если модель по-разному называет свойство.
        latest = dict.fromkeys(additions)
        facts = [fact for fact in self.facts if fact not in latest] + list(latest)
        recent = self.recent + [[question[:700], answer[:700]]]
        return Context(facts[-FACT_LIMIT:], recent[-RECENT_PAIRS:])

    def as_json(self):
        return json.dumps(asdict(self), ensure_ascii=False, separators=(",", ":"))


class Memory:
    """Один процесс бота обрабатывает сообщения последовательно."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS contexts "
            "(user_id INTEGER PRIMARY KEY, snapshot TEXT NOT NULL)"
        )
        self.contexts = {
            user_id: Context(**json.loads(snapshot))
            for user_id, snapshot in self.db.execute("SELECT user_id, snapshot FROM contexts")
        }

    def get(self, user_id):
        return self.contexts.get(user_id, Context())

    def save(self, user_id, context):
        with self.db:
            self.db.execute(
                "INSERT INTO contexts (user_id, snapshot) VALUES (?, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET snapshot = excluded.snapshot",
                (user_id, context.as_json()),
            )
        self.contexts[user_id] = context

    def reset(self, user_id):
        with self.db:
            self.db.execute("DELETE FROM contexts WHERE user_id = ?", (user_id,))
        self.contexts.pop(user_id, None)

    def close(self):
        self.db.close()
