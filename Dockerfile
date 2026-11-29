# syntax=docker/dockerfile:1

# ───────── Етап 1: збираємо віртуальне середовище із залежностями ─────────
FROM python:3.13-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Спершу лише список залежностей: поки requirements.txt не змінився,
# Docker бере цей шар із кешу, і пакети не завантажуються щоразу
COPY requirements.txt .
RUN pip install -r requirements.txt


# ───────── Етап 2: фінальний образ (тільки те, що потрібно для запуску) ─────────
FROM python:3.13-slim

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DATABASE_PATH=/app/data/db.sqlite \
    BACKUP_DIR=/app/backups

# Звичайний користувач без прав root: якщо застосунок зламають, шкоди менше
RUN useradd --system --uid 1000 --no-create-home app

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv

# Теки для бази й копій належать користувачу app. Саме з них Docker створює
# named volume, тож volume одразу має правильні права на запис
RUN mkdir -p /app/data /app/backups && chown app:app /app/data /app/backups

# Код копіюємо останнім: він змінюється найчастіше (кеш попередніх шарів зберігається)
COPY . .

USER app

EXPOSE 5000

# У slim-образі немає curl, тому перевіряємо /health самим Python
HEALTHCHECK --interval=30s --timeout=3s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/health')" || exit 1

# Робочий сервер gunicorn замість вбудованого сервера Flask.
# 1 процес + 4 потоки: SQLite має один файл, кілька процесів лише заважали б один одному писати.
# Логи (запити й помилки) йдуть у stdout, їх читає `docker compose logs`
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "4", \
     "--access-logfile", "-", "--error-logfile", "-", "app:app"]
