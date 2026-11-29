"""Спільні fixtures для всіх тестів. pytest підключає цей файл автоматично.

ВАЖЛИВО: змінну DATABASE задаємо ДО імпорту app. Так навіть код, який виконується
під час імпорту, ніколи не торкнеться робочої бази db.sqlite.
"""
import os
import tempfile

_BOOT_DIR = tempfile.mkdtemp(prefix='roastery_tests_')
os.environ['DATABASE'] = os.path.join(_BOOT_DIR, 'bootstrap.sqlite')

import pytest  # noqa: E402

import models  # noqa: E402
from app import app as flask_app  # noqa: E402
from security import login_limiter  # noqa: E402

ADMIN = {'username': 'admin', 'password': 'admin123'}


@pytest.fixture
def app(tmp_path):
    """Застосунок із власною порожньою базою (нова тимчасова директорія для кожного тесту)."""
    old_db = flask_app.config['DATABASE']
    # CSRF вимкнено для більшості тестів (вони надсилають форми без токена); перевіряє його tests/test_security.py
    flask_app.config.update(TESTING=True, DATABASE=str(tmp_path / 'test.sqlite'), CSRF_ENABLED=False)
    login_limiter.clear()  # лічильники невдалих входів не переходять між тестами
    with flask_app.app_context():
        models.init_db()  # таблиці + адмін + демо-кава + промокод COFFEE10
    yield flask_app
    flask_app.config.update(DATABASE=old_db, CSRF_ENABLED=True)


@pytest.fixture
def client(app):
    """Тестовий клієнт Flask: надсилає запити без запуску справжнього сервера."""
    return app.test_client()


def _bearer(response):
    return {'Authorization': 'Bearer ' + response.json['token']}


@pytest.fixture
def admin_headers(client):
    response = client.post('/api/v1/auth/login', json=ADMIN)
    assert response.status_code == 200
    return _bearer(response)


@pytest.fixture
def client_headers(client):
    response = client.post('/api/v1/auth/register', json={'username': 'buyer', 'password': 'buyer123'})
    assert response.status_code == 201
    return _bearer(response)
