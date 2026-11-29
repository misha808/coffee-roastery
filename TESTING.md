# Тестування (лабораторна робота 07)

Фреймворк: **pytest** + **pytest-cov**. Усього **167 тестів**, усі проходять.

## Запуск

```bash
pip install -r requirements-dev.txt
pytest                 # усі тести
pytest -v              # з назвою кожного тесту
pytest -m unit         # лише unit тести
pytest -m integration  # лише integration тести
pytest --cov=app --cov=models --cov=routes --cov-report=term-missing   # покриття
```

Налаштування: `pytest.ini` (`testpaths = tests`, `pythonpath = .`, маркери `unit` і `integration`). Автозапуск у GitHub Actions: `.github/workflows/tests.yml`.

## Структура

| Файл | Тип | Тестів | Що перевіряє |
|------|-----|--------|--------------|
| `tests/conftest.py` | fixtures | — | `app` (нова тимчасова база для кожного тесту), `client`, `admin_headers`, `client_headers` |
| `tests/test_unit_validators.py` | unit | 39 | функція `validate()` і правила `PRODUCT_SPEC`, `ROAST_SPEC` |
| `tests/test_unit_logic.py` | unit | 32 | `calc_totals`, токени, пагінація, `safe_next` |
| `tests/test_integration_api.py` | integration | 42 | REST API v1/v2 через тестовий клієнт Flask |
| `tests/test_integration_site.py` | integration | 26 | сторінки сайту: доступ за ролями, вхід, кошик, замовлення |
| `tests/test_api.py` | integration (unittest, лаб. 05) | 28 | сценарії API з лабораторної 05, pytest запускає їх теж |

Усі тести пишуться за схемою **AAA** (Arrange, Act, Assert), у складніших тестах кроки підписані коментарями.

## Unit тести

Працюють без бази даних і без HTTP: функція отримує дані й повертає результат або кидає `ApiError`.

| Тест | Що перевіряє | Очікується |
|------|--------------|------------|
| `test_valid_product_returns_clean_values` | обрізання пробілів, округлення ціни | `'  Колумбія  '` -> `'Колумбія'`, `199.999` -> `200.0` |
| `test_missing_optional_field_gets_default` | необов'язкове поле `description` | значення за замовчуванням `''` |
| `test_partial_skips_missing_fields` | режим PATCH (`partial=True`) | відсутні поля пропускаються |
| `test_price_boundaries_are_valid` (x4) | межі ціни: 0, 0.01, 99.99, 100000 | помилок немає |
| `test_name_length_boundaries_are_valid` (x2) | довжина назви 1 і 100 символів | помилок немає |
| `test_invalid_price_is_rejected` (x9) | -1, -0.01, 100000.01, `'abc'`, `'10'`, `None`, `True`, `NaN`, `inf` | 400, помилка лише в полі `price` |
| `test_invalid_name_is_rejected` (x5) | `''`, `'   '`, 101 символ, число, `None` | 400, помилка в полі `name` |
| `test_invalid_roast_id_is_rejected` (x6) | 0, -5, 1.5, `'1'`, `None`, `True` | 400, помилка в полі `roast_id` |
| `test_roast_color_valid` / `..._invalid` (x3 / x5) | формат кольору `#rrggbb` | коректні проходять, `#FFF`, `red`, `#gggggg` відхиляються |
| `test_empty_body_reports_all_required_fields` | порожній об'єкт | помилки для `name`, `price`, `roast_id` |
| `test_all_errors_are_collected_together` | кілька помилок одразу | усі поля в одній відповіді |
| `test_calc_totals` (x7) | знижка за промокодом: 10%, 20%, округлення, без промокоду, 0, 100%, велика сума | правильні `(знижка, підсумок)` |
| `test_token_roundtrip` | створити й прочитати токен | повертається той самий `user_id` |
| `test_tampered_token_is_rejected`, `test_garbage_token_is_rejected` (x4), `test_expired_token_is_rejected` | підроблений, сміттєвий, прострочений токен | `None` |
| `test_page_args_valid` (x4), `test_page_args_invalid` (x5) | параметри `page`, `per_page` | коректні розбираються, некоректні дають 400 |
| `test_paginate_last_page_and_meta`, `test_paginate_empty_list_has_one_page` | остання сторінка, порожній список | правильні елементи й `meta` |
| `test_safe_next_blocks_external_redirects` (x7) | захист від open redirect | `//evil.example`, `https://...`, `javascript:` -> `/` |

## Integration тести API

Кожен тест працює з власною порожньою базою в `tmp_path`, тому робоча `db.sqlite` не змінюється (це перевіряє `test_tests_use_temporary_database`).

| Група | Запит | Очікується |
|-------|-------|------------|
| Читання | `GET /api/v1/products`, `GET /api/v1/products/{id}`, пошук і сортування | 200, правильна структура JSON, сортування за ціною |
| Неіснуючий ресурс | `GET` для `/products/99999`, `/roasts/99999`, `/api/v2/products/99999`, невідомий шлях | 404 і JSON |
| Створення | `POST /api/v1/products` від адміна, потім `GET` | 201, заголовок `Location`, дані зчитуються назад |
| Некоректні дані (x7 + 1) | порожня назва, від'ємна ціна, текст замість ціни, ціна > 100000, `roast_id` 0 або неіснуючий, не-JSON | 400 і назва поля в `details` |
| Права доступу | без токена, підроблений токен, роль «клієнт» | 401, 401, 403 |
| Вхід і реєстрація | правильний/неправильний пароль, немає поля, дубль логіну, короткий пароль | 200, 401, 400, 409, 400 |
| Зміна й видалення | `PATCH` ціни, `DELETE` а потім `GET` | 200, 204, потім 404 |
| Замовлення | замовлення з промокодом `COFFEE10`, порожній кошик, кількість 0, неіснуючий товар, чуже замовлення | сума зі знижкою 10%, 400, 400, 400, 404 |
| API v2 | пагінація і `meta`, некоректні `page`/`per_page` | 200, 400 |
| Сторінка `/api-demo` (лаб. 06) | без входу, і після входу адміна | токен `null`; токен дає змогу створити товар (201) |

## Integration тести сайту

Публічні сторінки відповідають 200; захищені перенаправляють анонімного користувача на вхід (302); усі розділи адмінки відкриваються для адміна; клієнт не потрапляє в адмінку; неправильний пароль не дає доступу; вхід не перенаправляє на чужий сайт; кошик і оформлення замовлення створюють запис у базі; кількість у кошику обмежується діапазоном 0..99.

## Що знайшли тести

Тест `test_page_args_invalid[?page=abc]` виявив помилку в `get_page_args()`: запит `?page=abc` не давав 400, а мовчки перетворювався на сторінку 1 (`request.args.get(type=int)` підставляє значення за замовчуванням). У `routes/api/common.py` розбір чисел виправлено, тепер `?page=abc` повертає 400, як і задумано повідомленням про помилку. Інтеграційний `test_v2_bad_pagination_returns_400` це також перевіряє.

## Покриття коду

```
Name                     Stmts   Miss  Cover
--------------------------------------------
app.py                      55      3    95%
models.py                  187     10    95%
routes/__init__.py           5      0   100%
routes/admin.py            184    123    33%
routes/api/__init__.py      12      0   100%
routes/api/auth.py          28      0   100%
routes/api/catalog.py      102     14    86%
routes/api/common.py       166      0   100%
routes/api/docs.py           2      0   100%
routes/api/extras.py        67      5    93%
routes/api/orders.py        77      6    92%
routes/api/v2.py            30      4    87%
routes/auth.py              68     10    85%
routes/feedback.py          16      6    62%
routes/shop.py             103     27    74%
--------------------------------------------
TOTAL                     1102    208    81%
```

Код REST API (`routes/api/`) покрито на 86-100%. Найнижче покриття в `routes/admin.py` (33%): тести перевіряють відкриття адмін-сторінок, але не форми створення, редагування та видалення. Це наступний крок, якщо потрібне вище покриття.

## Доповнення (лабораторна 08)

До 167 тестів лаб. 07 додано `tests/test_health.py` (8 тестів): ендпоінт `/health` для Docker health check (200 `healthy`, 500 `unhealthy`, якщо база недоступна) і скрипт резервного копіювання `scripts/backup_db.py` (копія містить ті самі дані, ротація залишає N останніх, помилка для неіснуючої бази). Разом **175 тестів**. Скріншоти нижче зроблені на 167 тестах (стан лаб. 07).

## Скріншоти

![Результат pytest -v](docs/pytest-run.png)

![Звіт про покриття](docs/pytest-coverage.png)

## Висновки

Ми розділили тести на unit (чисті функції без бази й HTTP, швидкі) та integration (запит -> валідація -> база -> відповідь). Для integration тестів кожному тесту дається своя тимчасова база через fixture, тому тести незалежні один від одного й не псують робочі дані. Параметризовані тести (`@pytest.mark.parametrize`) дозволили перевірити багато граничних значень без дублювання коду, а перевірка помилкових сценаріїв (400, 401, 403, 404, 409) виявила реальну помилку з пагінацією. Покриття 81% не гарантує відсутності помилок, але показує, які частини (форми адмін-панелі) ще не перевірені.
