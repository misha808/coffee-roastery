# Розподіл роботи в команді

| Учасник | Роль | Файли |
|---------|------|-------|
| **Наконечний Михайло** | Архітектор БД, авторизація й ролі (рівень 3: ролі) | `app.py`, `models.py` (схема, users, функції доступу), `init_db.py`, `seed_data.py`, `routes/auth.py`, `templates/base.html`, `login.html`, `register.html`, `error.html`, `static/style.css`, `README.md` |
| **Бондар Роман** | Клієнтська частина: каталог, кошик, замовлення (рівень 1 + рівень 3: пошук/фільтр, промокоди в кошику, історія замовлень) | `routes/shop.py`, `routes/feedback.py`, `templates/home.html`, `shop.html`, `cart.html`, `orders.html`, `order_details.html`, `feedback.html`, `_macros.html` |
| **Данильчук Олександр** | Адмін-панель (рівень 1 + рівень 2: CRUD обсмажень + промокоди й користувачі) | `routes/admin.py`, `templates/admin/*` |

## Порядок комітів у Git

1. Наконечний Михайло: репозиторій, `app.py`, `models.py`, `routes/auth.py`, базові шаблони → `git push`.
2. Бондар Роман: гілка `shop` → `routes/shop.py`, `routes/feedback.py` і свої шаблони → pull request.
3. Данильчук Олександр: гілка `admin` → `routes/admin.py`, `templates/admin/` → pull request.
4. Кожен пише звіт у `lab-reports/` і пушить його у свою гілку.

Приклад повідомлень комітів: `Додано кошик у сесії`, `Додано CRUD обсмажень в адмінці`, `Хешування паролів і ролі`.


# Лабораторна 05: REST API

| Учасник | Файли |
|---------|-------|
| **Наконечний Михайло** | `routes/api/__init__.py`, `routes/api/common.py`, `routes/api/auth.py`, `routes/api/docs.py`, `app.py`, `requirements.txt`, `README.md` |
| **Бондар Роман** | `routes/api/catalog.py`, `routes/api/v2.py`, `tests/` |
| **Данильчук Олександр** | `routes/api/orders.py`, `routes/api/extras.py`, `postman/`, `docs/postman-run-results.txt` |

Порядок: Наконечний Михайло першим пушить `common.py`, `__init__.py`, `auth.py`, `docs.py` і `app.py`, потім Бондар Роман і Данильчук Олександр роблять `git pull` і додають свої файли в окремих комітах.


# Лабораторна 06: інтеграція клієнтської частини з API

| Учасник | Файли |
|---------|-------|
| **Наконечний Михайло** | `app.py` (маршрут `/api-demo` передає токен API), `TEAM.md`, `lab-reports/lab06-report.md` (звіт), перевірка й злиття pull request |
| **Бондар Роман** | `static/js/api-demo.js` (fetch, заголовок Authorization, обробка помилок, валідація) |
| **Данильчук Олександр** | `templates/api-demo.html` (форма, вибір обсмаження, передача токена в JS), скріншоти `lab-reports/img/api-demo-*.png` |

Порядок: Наконечний пушить `TEAM.md` і звіт; Бондар і Данильчук роблять `git pull`, кожен у своїй гілці додає свої файли й відкриває pull request.


# Лабораторна 07: unit та integration тести (pytest)

| Учасник | Файли |
|---------|-------|
| **Наконечний Михайло** | `pytest.ini`, `tests/conftest.py`, `requirements.txt`, `.gitignore`, `.github/workflows/tests.yml`, `TESTING.md`, `README.md`, виправлення `get_page_args` у `routes/api/common.py` |
| **Бондар Роман** | `tests/test_unit_validators.py`, `tests/test_unit_logic.py` (unit тести) |
| **Данильчук Олександр** | `tests/test_integration_api.py`, `tests/test_integration_site.py` (integration тести), скріншоти `docs/pytest-run.png`, `docs/pytest-coverage.png` |


# Лабораторна 08: контейнеризація (Docker)

| Учасник | Файли |
|---------|-------|
| **Наконечний Михайло** | `app.py` (`/health`, `DATABASE_PATH`, запуск), `requirements.txt`, `requirements-dev.txt`, `tests/test_health.py`, `scripts/backup_db.py`, `.github/workflows/tests.yml`, `.gitignore`, `README.md`, `TESTING.md`, `TEAM.md` |
| **Бондар Роман** | `Dockerfile`, `.dockerignore` |
| **Данильчук Олександр** | `compose.yaml`, `compose.dev.yaml`, `nginx.conf`, `.env.example`, `DOCKER.md` |


# Лабораторна 09, крок 2: виправлення помилок і безпека

| Учасник | Файли |
|---------|-------|
| **Бондар Роман** | `models.py` (таблиця переходів статусів), `routes/admin.py`, `routes/api/orders.py` |
| **Наконечний Михайло** | `security.py`, `app.py`, `routes/auth.py`, `routes/api/auth.py`, `routes/api/common.py`, `tests/conftest.py`, `tests/test_security.py`, `CHANGELOG.md`, `README.md`, `TESTING.md`, `TEAM.md` |
| **Данильчук Олександр** | 16 шаблонів (CSRF-токен у формах, `error.html`, статуси в адмінці), `compose.yaml`, `.env.example`, `DOCKER.md` |


# Лабораторна 09, кроки 3–4: нові функції та інтерфейс

| Учасник | Гілка | Файли |
|---------|-------|-------|
| **Бондар Роман** | `lab09-features-backend` | `models.py`, `routes/account.py`, `routes/__init__.py`, `routes/admin.py`, `tests/test_api.py` |
| **Наконечний Михайло** | `lab09-ui-core` | `app.py`, `static/style.css`, `static/js/ui.js`, `templates/base.html`, `_icons.html`, `_macros.html`, `README.md`, `CHANGELOG.md`, `TEAM.md`, `docs/` |
| **Данильчук Олександр** | `lab09-features-pages` | `templates/profile.html`, `favorites.html`, `product.html`, `orders.html`, `order_details.html`, `shop.html`, `home.html`, `admin/dashboard.html`, `admin/orders.html`, `tests/test_features.py` |

Порядок злиття: Бондар Роман, потім Наконечний Михайло, потім Данильчук Олександр. Після кожного кроку набір тестів лишається зеленим.
