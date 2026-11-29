"""Тести виправлень лабораторної 09: CSRF, обмеження спроб входу, переходи статусів,
заголовки безпеки, правила логіна й перевірка конфігурації."""
import re

import pytest

import models
from security import LoginLimiter, config_warnings

unit = pytest.mark.unit
integration = pytest.mark.integration

ADMIN = {'username': 'admin', 'password': 'admin123'}


# =================================================================== CSRF

@pytest.fixture
def csrf_client(app):
    """Клієнт із УВІМКНЕНОЮ перевіркою CSRF (в інших тестах вона вимкнена в conftest)."""
    app.config['CSRF_ENABLED'] = True
    return app.test_client()


def token_from(client, url='/login'):
    html = client.get(url).get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([0-9a-f]+)"', html).group(1)


def login_with_token(client):
    return client.post('/login', data={**ADMIN, 'csrf_token': token_from(client)})


@integration
def test_post_without_csrf_token_is_rejected(csrf_client):
    response = csrf_client.post('/login', data=ADMIN)
    assert response.status_code == 400


@integration
def test_post_with_wrong_csrf_token_is_rejected(csrf_client):
    csrf_client.get('/login')  # сесія отримала справжній токен
    response = csrf_client.post('/login', data={**ADMIN, 'csrf_token': 'підроблений'})
    assert response.status_code == 400


@integration
def test_post_with_valid_csrf_token_works(csrf_client):
    response = login_with_token(csrf_client)
    assert response.status_code == 302


@integration
def test_csrf_token_in_header_is_accepted(csrf_client):
    token = token_from(csrf_client)
    response = csrf_client.post('/login', data=ADMIN, headers={'X-CSRF-Token': token})
    assert response.status_code == 302


@integration
def test_csrf_attack_cannot_delete_product(csrf_client, app):
    """Сценарій атаки: адмін залогінений, а чужа сторінка шле POST без токена."""
    login_with_token(csrf_client)
    with app.app_context():
        product_id = models.get_products()[0]['id']

    response = csrf_client.post(f'/admin/products/{product_id}/delete')

    assert response.status_code == 400
    with app.app_context():
        assert models.get_product(product_id) is not None  # товар лишився


@integration
@pytest.mark.parametrize('url', ['/login', '/register', '/shop'])
def test_forms_contain_csrf_token(csrf_client, url):
    assert re.search(r'name="csrf_token" value="[0-9a-f]{32}"', csrf_client.get(url).get_data(as_text=True))


@integration
def test_api_is_not_affected_by_csrf(csrf_client):
    """API авторизується заголовком Authorization, а не куками, тому токен CSRF йому не потрібен."""
    response = csrf_client.post('/api/v1/auth/login', json=ADMIN)
    assert response.status_code == 200


@integration
def test_session_cookie_is_httponly_and_samesite(csrf_client):
    cookie = csrf_client.get('/login').headers['Set-Cookie']
    assert 'HttpOnly' in cookie and 'SameSite=Lax' in cookie


# ============================================================ обмеження входу

class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def limiter():
    clock = FakeClock()
    limiter = LoginLimiter(max_attempts=3, window=60, ip_max_attempts=5, clock=clock)
    limiter.fake_clock = clock
    return limiter


@unit
def test_limiter_allows_attempts_below_limit(limiter):
    limiter.register_failure('1.1.1.1', 'admin')
    limiter.register_failure('1.1.1.1', 'admin')
    assert limiter.retry_after('1.1.1.1', 'admin') == 0


@unit
def test_limiter_blocks_after_max_attempts(limiter):
    for _ in range(3):
        limiter.register_failure('1.1.1.1', 'admin')
    assert limiter.retry_after('1.1.1.1', 'admin') == 60


@unit
def test_limiter_username_is_case_insensitive(limiter):
    for _ in range(3):
        limiter.register_failure('1.1.1.1', 'Admin')
    assert limiter.retry_after('1.1.1.1', 'aDMIN') > 0


@unit
def test_limiter_unblocks_after_window(limiter):
    for _ in range(3):
        limiter.register_failure('1.1.1.1', 'admin')
    limiter.fake_clock.now += 61
    assert limiter.retry_after('1.1.1.1', 'admin') == 0


@unit
def test_limiter_countdown_decreases(limiter):
    for _ in range(3):
        limiter.register_failure('1.1.1.1', 'admin')
    limiter.fake_clock.now += 20
    assert limiter.retry_after('1.1.1.1', 'admin') == 40


@unit
def test_limiter_other_username_is_not_blocked(limiter):
    for _ in range(3):
        limiter.register_failure('1.1.1.1', 'admin')
    assert limiter.retry_after('1.1.1.1', 'olena') == 0


@unit
def test_limiter_blocks_ip_that_tries_many_usernames(limiter):
    for name in ['a1', 'a2', 'a3', 'a4', 'a5']:  # кожен логін по 1 разу, але з одного IP
        limiter.register_failure('1.1.1.1', name)
    assert limiter.retry_after('1.1.1.1', 'a6') > 0
    assert limiter.retry_after('2.2.2.2', 'a6') == 0  # інший IP вільний


@unit
def test_limiter_reset_after_success(limiter):
    for _ in range(2):
        limiter.register_failure('1.1.1.1', 'admin')
    limiter.reset('1.1.1.1', 'admin')
    limiter.register_failure('1.1.1.1', 'admin')
    assert limiter.retry_after('1.1.1.1', 'admin') == 0


@integration
def test_site_login_is_locked_after_five_failures(client):
    for _ in range(5):
        assert client.post('/login', data={'username': 'admin', 'password': 'wrong'}).status_code == 200

    response = client.post('/login', data=ADMIN)  # навіть правильний пароль не пройде

    assert response.status_code == 429
    assert 'Забагато' in response.get_data(as_text=True)


@integration
def test_api_login_is_locked_with_retry_after(client):
    for _ in range(5):
        assert client.post('/api/v1/auth/login', json={'username': 'admin', 'password': 'wrong'}).status_code == 401

    response = client.post('/api/v1/auth/login', json=ADMIN)

    assert response.status_code == 429
    assert int(response.headers['Retry-After']) > 0
    assert 'Забагато' in response.json['error']


@integration
def test_failures_of_one_user_do_not_block_another(client):
    for _ in range(5):
        client.post('/login', data={'username': 'admin', 'password': 'wrong'})
    client.post('/api/v1/auth/register', json={'username': 'olena', 'password': 'secret123'})

    response = client.post('/login', data={'username': 'olena', 'password': 'secret123'})

    assert response.status_code == 302


# ======================================================== статуси замовлення

def test_transitions_table_is_consistent():
    assert set(models.ORDER_TRANSITIONS) == set(models.ORDER_STATUSES)
    for targets in models.ORDER_TRANSITIONS.values():
        assert set(targets) <= set(models.ORDER_STATUSES)


@unit
@pytest.mark.parametrize('current, expected', [
    ('Нове', ['Нове', 'Оплачено', 'В обробці', 'Скасовано']),
    ('Відправлено', ['Відправлено', 'Доставлено']),
    ('Доставлено', ['Доставлено']),   # кінцевий
    ('Скасовано', ['Скасовано']),     # кінцевий
])
def test_status_options(current, expected):
    assert models.status_options(current) == expected


@pytest.fixture
def order_id(client, client_headers):
    product = client.get('/api/v1/products').json[0]
    order = {'address': 'Луцьк, вул. Тестова, 1', 'items': [{'product_id': product['id'], 'quantity': 1}]}
    return client.post('/api/v1/orders', json=order, headers=client_headers).json['id']


def set_status(client, admin_headers, order_id, status):
    return client.patch(f'/api/v1/orders/{order_id}/status', json={'status': status}, headers=admin_headers)


@integration
@pytest.mark.parametrize('path', [
    ['Оплачено', 'В обробці', 'Відправлено', 'Доставлено'],  # звичайний шлях
    ['Скасовано'],
    ['В обробці', 'Скасовано'],
])
def test_allowed_status_paths(client, admin_headers, order_id, path):
    for status in path:
        response = set_status(client, admin_headers, order_id, status)
        assert response.status_code == 200 and response.json['status'] == status


@integration
@pytest.mark.parametrize('route, target', [
    (['Доставлено'], 'Доставлено'),                      # перескочити кроки
    (['Скасовано', 'Нове'], 'Нове'),                     # воскресити скасоване
    (['Скасовано', 'Відправлено'], 'Відправлено'),
    (['Оплачено', 'Нове'], 'Нове'),                      # назад
    (['В обробці', 'Відправлено', 'Доставлено', 'Скасовано'], 'Скасовано'),  # скасувати доставлене
])
def test_forbidden_status_transitions_return_409(client, admin_headers, order_id, route, target):
    for status in route[:-1]:
        set_status(client, admin_headers, order_id, status)
    response = set_status(client, admin_headers, order_id, target)

    assert response.status_code == 409
    assert 'Не можна змінити статус' in response.json['error']


@integration
def test_same_status_is_a_harmless_noop(client, admin_headers, order_id):
    assert set_status(client, admin_headers, order_id, 'Нове').status_code == 200


@integration
def test_admin_page_cannot_reopen_delivered_order(client, app, admin_headers, order_id):
    for status in ('В обробці', 'Відправлено', 'Доставлено'):
        set_status(client, admin_headers, order_id, status)
    client.post('/login', data=ADMIN)

    response = client.post(f'/admin/orders/{order_id}/status', data={'status': 'Нове'}, follow_redirects=True)

    assert 'Не можна змінити статус' in response.get_data(as_text=True)
    with app.app_context():
        assert models.get_order_details(order_id)[0]['status'] == 'Доставлено'


@integration
def test_admin_page_offers_only_allowed_statuses(client, order_id, admin_headers):
    client.post('/login', data=ADMIN)
    html = client.get(f'/admin/orders/{order_id}').get_data(as_text=True)
    select = re.search(r'<select name="status".*?</select>', html, re.S).group(0)
    assert 'Оплачено' in select and 'Доставлено' not in select


# ============================================================ заголовки безпеки

@integration
def test_security_headers_on_every_page(client):
    headers = client.get('/shop').headers
    assert headers['X-Frame-Options'] == 'DENY'
    assert headers['X-Content-Type-Options'] == 'nosniff'
    assert "frame-ancestors 'none'" in headers['Content-Security-Policy']


@integration
def test_swagger_ui_is_exempt_from_csp(client):
    response = client.get('/apidocs/')
    assert response.status_code == 200
    assert 'Content-Security-Policy' not in response.headers
    assert response.headers['X-Frame-Options'] == 'DENY'


# ================================================================ логін

@integration
@pytest.mark.parametrize('username', ['<script>alert(1)</script>', 'user name', 'a@b.c', 'ім\'я!'])
def test_site_register_rejects_bad_username(client, app, username):
    response = client.post('/register', data={'username': username, 'password': 'secret123', 'confirm': 'secret123'})

    assert response.status_code == 200  # лишаємось на формі з помилкою
    with app.app_context():
        assert models.get_db().execute('SELECT 1 FROM users WHERE username = ?', (username,)).fetchone() is None


@integration
@pytest.mark.parametrize('username', ['olena', 'Олена_К', 'user.name-1'])
def test_site_register_accepts_good_username(client, username):
    response = client.post('/register', data={'username': username, 'password': 'secret123', 'confirm': 'secret123'})
    assert response.status_code == 302


# ========================================================= конфігурація

@unit
def test_no_warnings_in_debug_mode():
    assert config_warnings('dev-only-change-me', 'admin123', debug=True) == []


@unit
def test_default_secret_key_and_admin_password_warn():
    assert len(config_warnings('dev-only-change-me', 'admin123', debug=False)) == 2


@unit
@pytest.mark.parametrize('secret', ['', 'short', 'change-this-to-random-string'])
def test_weak_secret_key_warns(secret):
    warnings = config_warnings(secret, 'Str0ng-unique-pass', debug=False)
    assert len(warnings) == 1 and 'SECRET_KEY' in warnings[0]


@unit
def test_strong_config_has_no_warnings():
    assert config_warnings('a' * 64, 'Str0ng-unique-pass', debug=False) == []
