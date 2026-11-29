# Контейнеризація (лабораторна робота 08)

Застосунок Roastery (Flask + SQLite) запускається в Docker: **gunicorn** у контейнері `web`, **Nginx** як reverse proxy перед ним, база даних у **named volume**.

## Швидкий старт

Потрібен Docker Desktop (у Windows із WSL 2). Перевірка: `docker --version`, `docker compose version`.

```bash
git clone https://github.com/misha808/coffee-roastery.git
cd coffee-roastery
copy .env.example .env          # Linux/macOS: cp .env.example .env
docker compose up -d --build
```

Відкрити: **http://localhost:8080**. Адмін: логін і пароль із `.env` (`ADMIN_USERNAME`, `ADMIN_PASSWORD`). Swagger UI: http://localhost:8080/apidocs/

Зупинити: `docker compose down` (дані лишаються). Зупинити **і видалити базу**: `docker compose down -v`.

Режим розробки (зміни в коді видно одразу, `localhost:5000`, debug): `docker compose -f compose.dev.yaml up --build`.

## Архітектура

```mermaid
graph LR
    B[Браузер] -->|:8080| N[nginx]
    N -->|/static/| S[(папка static, read-only)]
    N -->|все інше, :5000| W[web: gunicorn + Flask]
    W --> V[(volume sqlite_data: db.sqlite)]
    K[backup, за профілем] -->|раз на добу| V
    K --> BV[(volume sqlite_backups)]
```

| Сервіс | Образ | Призначення |
|--------|-------|-------------|
| `web` | збирається з `Dockerfile` | застосунок, порт 5000 доступний лише всередині мережі compose |
| `nginx` | `nginx:1.27-alpine` | єдина точка входу (порт 8080 -> 80), віддає `/static/` сам, решту проксує на `web` |
| `backup` | той самий образ, що й `web` | необов'язковий: щодобові копії бази (запускається профілем `backup`) |

## Файли

| Файл | Що робить |
|------|-----------|
| `Dockerfile` | багатоетапна збірка образу |
| `.dockerignore` | що не потрапляє в образ: `.git`, `.env`, база, тести, документація |
| `compose.yaml` | production: web + nginx (+ backup) |
| `compose.dev.yaml` | розробка: код із вашої папки, debug |
| `nginx.conf` | налаштування проксі та статики |
| `.env.example` | шаблон змінних середовища (сам `.env` у Git не потрапляє) |
| `requirements.txt` | залежності для запуску (їх ставить образ) |
| `requirements-dev.txt` | + pytest, pytest-cov (лише для розробки; в образ не потрапляють) |
| `scripts/backup_db.py` | резервна копія SQLite |

## Змінні середовища

| Змінна | Де задається | Значення |
|--------|--------------|----------|
| `SECRET_KEY` | `.env` | ключ підпису сесій. **Змініть** на випадковий: `python -c "import secrets; print(secrets.token_hex(32))"` |
| `FLASK_DEBUG` | `.env` | `0` у production, `1` лише для розробки |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD` | `.env` | адмін створюється **один раз** при першому запуску з порожньою базою; пізніше зміна `.env` пароль не змінить |
| `COOKIE_SECURE` | `.env` | `1` за HTTPS: cookie сесії ходить лише захищеним каналом; `0` для http://localhost |
| `BEHIND_PROXY` | `compose.yaml` | `1`, бо застосунок стоїть за Nginx: справжня IP клієнта береться з `X-Forwarded-For` (інакше ліміт спроб входу бачив би всіх як одну адресу) |
| `HTTP_PORT` | `.env` | порт на вашому комп'ютері (за замовчуванням 8080) |
| `DATABASE_PATH` | `compose.yaml`, `Dockerfile` | шлях до бази всередині контейнера: `/app/data/db.sqlite` |
| `BACKUP_DIR` | `Dockerfile`, `compose.yaml` | тека для копій: `/app/backups` |
| `FLASK_HOST`, `PORT` | `compose.dev.yaml` | адреса й порт вбудованого сервера (у dev `0.0.0.0:5000`) |

## Прийняті рішення

**Образ `python:3.13-slim`.** Менший за повний образ Python і, на відміну від `alpine`, використовує glibc, тому Python-пакети працюють без проблем.

**Багатоетапна збірка.** Етап `builder` створює віртуальне середовище `/opt/venv` і ставить туди залежності. Фінальний образ копіює лише готове середовище: кеш pip і тимчасові файли в нього не потрапляють. Обидва етапи на одному базовому образі.

**Кешування шарів.** Спочатку копіюється тільки `requirements.txt` і ставляться пакети, а код копіюється останнім. Поки залежності не змінилися, зміна коду не викликає повторного завантаження пакетів.

**Тестові залежності окремо.** `pytest` і `pytest-cov` лежать у `requirements-dev.txt`, тож у production-образі їх немає. Тести, документація й `.git` не потрапляють в образ через `.dockerignore`.

**gunicorn замість `python app.py`.** Вбудований сервер Flask призначений лише для розробки. gunicorn запущено з **1 процесом і 4 потоками**: SQLite зберігає все в одному файлі й дозволяє одночасно лише один запис, кілька процесів лише створювали б блокування.

**Користувач без прав root.** У контейнері працює користувач `app` (uid 1000), права на запис він має лише в `/app/data` і `/app/backups`.

**Дані в named volume.** База лежить у `/app/data` (volume `sqlite_data`), а не поруч із кодом. Тому вона не потрапляє в образ, переживає `docker compose down`, перезбирання образу й оновлення. Права на запис: теку `/app/data` у Dockerfile створено й передано користувачу `app`, і Docker копіює ці права в новий volume. Якщо замість volume підключити bind mount (`./data:/app/data`) у Linux, потрібно самим дати права на цю папку користувачу з uid 1000.

**Health check.** Docker кожні 30 с запитує `/health`. Цей маршрут виконує `SELECT 1` у базі та повертає `200 healthy` або `500 unhealthy`. У slim-образі немає `curl`, тому перевірка зроблена Python. Nginx стартує лише тоді, коли `web` став `healthy` (`depends_on: condition: service_healthy`).

**Restart policy `unless-stopped`.** Після збою або перезапуску Docker сервіси піднімаються самі, крім тих, які ви зупинили вручну.

**Логування.** Застосунок пише логи в stdout (`--access-logfile -`), їх показує `docker compose logs`. Драйвер `json-file` обмежений (10 МБ x 3 файли), тож логи не заповнять диск.

**Окремі конфігурації.** `compose.yaml` для production (gunicorn, nginx, `restart`, без debug) і `compose.dev.yaml` для розробки (код підключено з диска, вбудований сервер із автоперезапуском). У dev підключаються окремі папки коду, а не вся `/app`, щоб не перекрити теку з базою.

## Розмір образів

Результат `docker images` після збірки:

| Образ | DISK USAGE | CONTENT SIZE |
|-------|-----------|--------------|
| `roastery-web:latest` (наш застосунок) | 232 МБ | 55 МБ |
| `nginx:1.27-alpine` | 74.5 МБ | 21.9 МБ |

`DISK USAGE` це розмір розпакованого образу на диску, `CONTENT SIZE` розмір стиснутих шарів, які завантажуються з реєстру. Основну частину нашого образу займає сам Python (`python:3.13-slim`) і встановлені пакети (Flask, flasgger, gunicorn). У фінальний образ не потрапляють кеш pip, тести, документація й `.git`, їх виключає багатоетапна збірка та `.dockerignore`.

## Резервні копії бази

Скрипт `scripts/backup_db.py` використовує вбудований механізм `sqlite3 backup`: копія узгоджена, навіть коли застосунок працює (простий `cp` файлу під час запису міг би зіпсувати копію). Старі копії видаляються, лишаються 7 останніх.

**Вручну (один раз):**
```bash
docker compose exec web python scripts/backup_db.py
docker compose cp web:/app/data/backups ./backups
```

**Автоматично раз на добу:**
```bash
docker compose --profile backup up -d
docker compose cp backup:/app/backups ./backups     # забрати копії на свій комп'ютер
```

**Відновлення** (зупиняємо застосунок, підставляємо копію, запускаємо):
```bash
docker compose stop web
docker compose cp ./backups/db-20260101-120000.sqlite web:/app/data/db.sqlite
docker compose start web
```
Копії автоматичного сервісу лежать в окремому volume `sqlite_backups`, щоб вони не пропали разом із базою. Для надійності регулярно копіюйте їх також на свій комп'ютер або в хмару.

## Корисні команди

| Команда | Дія |
|---------|-----|
| `docker compose ps` | стан контейнерів і health (`healthy`) |
| `docker compose logs -f web` | логи застосунку в реальному часі |
| `docker compose exec web sh` | консоль усередині контейнера |
| `docker images` | розмір образів |
| `docker inspect --format "{{json .State.Health}}" roastery-web-1` | деталі health check |
| `docker volume ls` | список volumes (`roastery_sqlite_data`) |
| `docker compose down -v` | зупинити й **видалити дані** |

## Troubleshooting

| Проблема | Причина й розв'язання |
|----------|----------------------|
| `env file .env not found` | створіть `.env`: `copy .env.example .env` |
| `port is already allocated` / `bind: Only one usage of each socket address` | порт 8080 зайнятий: змініть `HTTP_PORT` у `.env` |
| Сторінка не відкривається, контейнер працює | перевірте `docker compose ps` і `docker compose logs web`; у dev-режимі має бути `FLASK_HOST=0.0.0.0` |
| `nginx` не стартує, `web` має статус `unhealthy` | `docker compose logs web`: зазвичай це помилка в коді або відсутній пакет |
| `ModuleNotFoundError` | пакета немає в `requirements.txt`; додайте і перезберіть: `docker compose build --no-cache` |
| `unable to open database file` / `readonly database` | немає прав на запис у `/app/data`. Перевірте: `docker compose exec web ls -ld /app/data`; не підключайте bind mount без прав для uid 1000 |
| У логах `Безпека: SECRET_KEY слабкий...` | у `.env` лишилися значення з `.env.example`. Застосунок працює, але змініть `SECRET_KEY` і `ADMIN_PASSWORD` на свої |
| Після зміни `ADMIN_PASSWORD` пароль не змінився | адмін створюється лише у порожній базі. Змініть пароль через сайт або видаліть дані: `docker compose down -v` |
| Дані «зникли» | ви виконали `docker compose down -v` (це видаляє volume) або змінили назву проєкту/теки |
| Змінив код, а сайт старий | production-образ не підхоплює зміни: `docker compose up -d --build`; для розробки використовуйте `compose.dev.yaml` |
| Docker Desktop: `error during connect` | Docker Desktop не запущений (або не ввімкнено WSL 2) |

## Перевірка на «чистій» системі

```bash
docker compose down -v
git clone https://github.com/misha808/coffee-roastery.git roastery-clean
cd roastery-clean
copy .env.example .env
docker compose up --build
```

GitHub Actions (`.github/workflows/tests.yml`, job `docker`) виконує таку саму перевірку при кожному пуші: збирає образ, піднімає compose, чекає `healthy` і запитує `/health`.
