"""WSGI-файл для PythonAnywhere (шаблон).

Як користуватися: на вкладці Web відкрийте «WSGI configuration file»,
видаліть увесь його вміст і вставте цей файл. Потім замініть два значення
ЗАМІНІТЬ_... на власні. Ці секрети лежать лише на сервері, у Git їх немає.
"""
import os
import sys

USERNAME = 'misha808'
PROJECT = f'/home/{USERNAME}/coffee-roastery'

if PROJECT not in sys.path:
    sys.path.insert(0, PROJECT)

# Секрети та налаштування (застосунок читає їх з os.environ під час імпорту app)
os.environ['SECRET_KEY'] = 'ЗАМІНІТЬ_НА_ВИПАДКОВИЙ_РЯДОК_64_СИМВОЛИ'   # python -c "import secrets; print(secrets.token_hex(32))"
os.environ['ADMIN_USERNAME'] = 'admin'
os.environ['ADMIN_PASSWORD'] = 'ЗАМІНІТЬ_НА_СВІЙ_ПАРОЛЬ'               # діє лише при створенні нової бази
os.environ['FLASK_DEBUG'] = '0'                                        # production: без режиму налагодження
os.environ['COOKIE_SECURE'] = '1'                                      # сайт працює за HTTPS
os.environ['BEHIND_PROXY'] = '1'                                       # справжня IP клієнта береться з X-Forwarded-For
# База лежить поза папкою репозиторію, тому git pull її не зачепить
os.environ['DATABASE_PATH'] = f'/home/{USERNAME}/roastery-data/db.sqlite'

from app import app as application  # noqa: E402
