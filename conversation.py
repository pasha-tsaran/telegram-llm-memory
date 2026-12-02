"""Команды, запросы к модели и сохранение контекста одного собеседника."""

from llm import Ollama
from memory import Memory


class Conversation:
    def __init__(self, model: Ollama, memory: Memory | None = None):
        self.model = model
        self.memory = memory

    def command(self, user_id: int, name: str) -> str:
        if name in ("/start", "/help"):
            if self.memory is None:
                return "Каждый вопрос я читаю отдельно. Отправьте текст, чтобы начать."
            return ("Я запоминаю нашу беседу. /memory покажет сохранённые факты, "
                    "/reset очистит факты и последние реплики.")
        if name == "/reset":
            if self.memory is None:
                return "В этом режиме история не сохраняется. Очищать нечего."
            self.memory.reset(user_id)
            return "Память очищена. Начнём заново."
        if name == "/memory":
            if self.memory is None:
                return "В этом режиме история не сохраняется."
            facts = self.memory.get(user_id).facts
            return "\n".join(f"• {value}" for value in facts) or "Сохранённых фактов пока нет."
        return "Такой команды нет. Список команд — /help."

    async def answer(self, user_id: int, text: str) -> str:
        context = self.memory.get(user_id) if self.memory is not None else None
        reply, facts = await self.model.answer(text, context)
        if self.memory is not None:
            self.memory.save(user_id, context.updated(text, reply, facts))
        return reply
