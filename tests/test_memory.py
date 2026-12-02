import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from tests.telegram_fixture import phase
from llm import Ollama
from memory import Context, Memory, RECENT_PAIRS


class MemoryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "bot.sqlite3"
        self.prompts = []
        self.model = Ollama(transport=httpx.MockTransport(self.ollama_reply))
        self.addAsyncCleanup(self.model.close)

    def ollama_reply(self, request):
        payload = json.loads(request.content)
        messages = payload["messages"]
        text = messages[1]["content"]
        if "format" in payload:
            facts = ["Я Алла."] if "Я Алла." in text else []
            facts.append("https://example.org")
            result = json.dumps({"facts": facts}, ensure_ascii=False)
        else:
            self.prompts.append(messages[0]["content"])
            result = "Принято."
        return httpx.Response(200, json={"message": {"content": result}})

    async def test_restart_injects_facts_beyond_recent_window(self):
        steps = [(1, "Я Алла.")] + [(1, f"Вопрос {i}") for i in range(RECENT_PAIRS + 1)]
        await phase("memory", steps, self.path, self.model)
        await phase("memory", [(1, "Вспомни имя")], self.path, self.model)
        snapshot = json.loads(self.prompts[-1].split("\n")[-1])
        self.assertEqual(snapshot["facts"], ["Я Алла."])
        self.assertEqual(len(snapshot["recent"]), RECENT_PAIRS)
        self.assertNotIn("Я Алла.", str(snapshot["recent"]))

    async def test_reset_is_durable_and_scoped(self):
        first = await phase("memory", [(1, "Я Алла."), (2, "Я Алла."), (1, "/reset")],
                            self.path, self.model)
        self.assertIn("очищена", first[-1][2])
        rows = await phase("memory", [(1, "/memory"), (2, "/memory"), (1, "Кто я?")],
                           self.path, self.model)
        self.assertIn("пока нет", rows[0][2])
        self.assertIn("Алла", rows[1][2])
        self.assertNotIn("Алла", self.prompts[-1])
        self.assertNotIn('"recent":', self.prompts[-1])

    async def test_stateless_never_reads_or_writes_context(self):
        rows = await phase("stateless", [(1, "Я Алла."), (1, "Кто я?"), (1, "/reset")],
                           self.path, self.model)
        self.assertEqual(self.prompts[0], self.prompts[1])
        self.assertFalse(self.path.exists())
        self.assertIn("Очищать нечего", rows[-1][2])

    async def test_failed_answer_leaves_saved_snapshot_intact(self):
        await phase("memory", [(1, "Я Алла.")], self.path, self.model)
        with patch.object(self.model, "answer", side_effect=ValueError("invalid JSON")):
            with self.assertRaisesRegex(RuntimeError, "Нет ответа"):
                await phase("memory", [(1, "Несохранённая реплика")], self.path, self.model)
        db = Memory(self.path)
        try:
            self.assertEqual(db.get(1).recent, [["Я Алла.", "Принято."]])
        finally:
            db.close()

    async def test_failed_fact_selection_keeps_reply_and_earlier_facts(self):
        await phase("memory", [(1, "Я Алла.")], self.path, self.model)
        with patch.object(self.model, "extract_facts", side_effect=ValueError("invalid JSON")):
            rows = await phase("memory", [(1, "Еду в Тулу.")], self.path, self.model)
        self.assertEqual(rows[0][2], "Принято.")
        db = Memory(self.path)
        try:
            self.assertEqual(db.get(1).facts, ["Я Алла."])
            self.assertEqual(db.get(1).recent[-1], ["Еду в Тулу.", "Принято."])
        finally:
            db.close()

    def test_corrections_keep_their_order(self):
        first = Context().updated("A", "B", ["Еду в Орёл."])
        second = first.updated("C", "D", ["Еду в Тулу."])
        self.assertEqual(second.facts, ["Еду в Орёл.", "Еду в Тулу."])
        third = second.updated("E", "F", ["Еду в Орёл."])
        self.assertEqual(third.facts, ["Еду в Тулу.", "Еду в Орёл."])


if __name__ == "__main__":
    unittest.main()
