FROM python:3.12-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --gid 10001 bot \
    && useradd --uid 10001 --gid bot --no-create-home bot \
    && install -d -o bot -g bot /app/data
COPY bot.py conversation.py telegram_app.py settings.py llm.py memory.py ./
USER bot
CMD ["python", "bot.py", "memory"]

FROM runtime AS dev
COPY compare.py ./
COPY tests/ ./tests/
