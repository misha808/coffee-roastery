# Розгортання на PythonAnywhere

Інструкція для безкоштовного акаунта. Сайт буде доступний за адресою **https://misha808.pythonanywhere.com**.
Застосунок (Flask + SQLite) працює без змін у коді: база даних зберігається у файлі на сервері між перезапусками.

## Змінні оточення

| Змінна | Призначення | Значення на сервері |
|---|---|---|
| `SECRET_KEY` | ключ підпису сесій | випадковий рядок (64 символи hex) |
| `ADMIN_USERNAME` | логін адміністратора | `admin` |
| `ADMIN_PASSWORD` | пароль адміністратора (діє лише при створенні нової бази) | власний надійний пароль |
| `FLASK_DEBUG` | режим налагодження | `0` |
| `COOKIE_SECURE` | cookie сесії лише через HTTPS | `1` |
| `BEHIND_PROXY` | брати IP клієнта із заголовка X-Forwarded-For | `1` |
| `DATABASE_PATH` | шлях до файлу бази | `/home/misha808/roastery-data/db.sqlite` |

На PythonAnywhere їх задають у WSGI-файлі (шаблон: `deploy/pythonanywhere_wsgi.py`). Секрети не потрапляють у Git.

## Перше розгортання

1. **Консоль.** На вкладці **Consoles** запустіть **Bash** і виконайте:
   ```bash
   git clone https://github.com/misha808/coffee-roastery.git
   mkvirtualenv --python=python3.12 roastery
   pip install -r coffee-roastery/requirements.txt
   python -c "import secrets; print(secrets.token_hex(32))"
   ```
   Останню команду потрібно виконати один раз: скопіюйте виведений рядок, це `SECRET_KEY`.
2. **Веб-застосунок.** Вкладка **Web** → **Add a new web app** → **Next** → **Manual configuration** → **Python 3.12** → **Next**.
3. **Налаштування на вкладці Web:**
   - **Source code**: `/home/misha808/coffee-roastery`
   - **Working directory**: `/home/misha808/coffee-roastery`
   - **Virtualenv**: `/home/misha808/.virtualenvs/roastery`
   - **Static files** → **Enter URL** `/static/` → **Enter path** `/home/misha808/coffee-roastery/static`
   - **Force HTTPS**: увімкнути (**Enabled**).
4. **WSGI-файл.** Натисніть на посилання **WSGI configuration file** (`/var/www/misha808_pythonanywhere_com_wsgi.py`), видаліть увесь вміст, вставте вміст `deploy/pythonanywhere_wsgi.py` і замініть:
   - `ЗАМІНІТЬ_НА_ВИПАДКОВИЙ_РЯДОК_64_СИМВОЛИ` на значення з кроку 1;
   - `ЗАМІНІТЬ_НА_СВІЙ_ПАРОЛЬ` на пароль адміністратора.

   Збережіть (**Save**).
5. **Запуск.** Поверніться на вкладку **Web** і натисніть зелену кнопку **Reload misha808.pythonanywhere.com**.
6. **Перевірка.** Відкрийте:
   - https://misha808.pythonanywhere.com/ (головна, у каталозі є демо-кава);
   - https://misha808.pythonanywhere.com/health (має повернути `{"status": "healthy", ...}`);
   - вхід адміністратора (`admin` та ваш пароль) і сторінка адмінки з графіками.

База створюється автоматично при першому запуску: таблиці, адміністратор, рівні обсмаження, демо-кава та промокод `COFFEE10`.

## Оновлення застосунку

```bash
cd ~/coffee-roastery
git pull origin main
```
Якщо змінилися залежності: `workon roastery && pip install -r requirements.txt`. Потім на вкладці **Web** натисніть **Reload**.

## Резервна копія бази

```bash
cd ~/coffee-roastery
DATABASE_PATH=/home/misha808/roastery-data/db.sqlite python scripts/backup_db.py --dir ~/backups
```

## Обмеження безкоштовного плану

- Раз на місяць у вкладці **Web** потрібно натиснути **Run until 3 months from today** (або подібну кнопку продовження), інакше застосунок вимкнеться.
- Дозволений один веб-застосунок.
- Вихідні запити лише до дозволених сайтів. Застосунку це не заважає: він не звертається до зовнішніх API.

## Типові проблеми

| Симптом | Що перевірити |
|---|---|
| Сторінка «Something went wrong» | Вкладка **Web** → **Error log**: там видно трейсбек. Найчастіше причина в помилці у WSGI-файлі або не встановлені залежності у virtualenv. |
| Немає стилів | Не налаштовано **Static files** (`/static/` → `.../coffee-roastery/static`) або не натиснуто Reload. |
| `ModuleNotFoundError: flask` | Не вказано **Virtualenv** на вкладці Web або пакети ставилися не в той virtualenv. |
| Не пускає адміна | Пароль з `ADMIN_PASSWORD` діє лише при створенні бази. Якщо база вже є, видаліть файл `~/roastery-data/db.sqlite` і натисніть Reload (дані буде втрачено). |
| Помилка CSRF | Сайт відкрито за `http://`, а не `https://`, або застарілі cookie: очистіть cookie для сайту. |
