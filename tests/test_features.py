"""Тести нових функцій лабораторної 09 (крок 3): профіль і зміна пароля, скасування замовлення,
«Обране», оцінки товарів, експорт у CSV, дані для графіків адмінки."""
import csv
import io
import re
from datetime import date, timedelta

import pytest

import models
from security import login_limiter

unit = pytest.mark.unit
integration = pytest.mark.integration


# ------------------------------------------------------------ допоміжне

def register(client, name='buyer', password='buyer123'):
    client.post('/register', data={'username': name, 'password': password, 'confirm': password})


def login(client, name='admin', password='admin123'):
    return client.post('/login', data={'username': name, 'password': password})


def make_order(app, client, product_index=0, qty=1):
    """Клієнт (уже в сесії) оформлює замовлення; повертає (order_id, product_id)."""
    with app.app_context():
        pid = models.get_products(sort='name')[product_index]['id']
    for _ in range(qty):
        client.post(f'/cart/add/{pid}')
    client.post('/checkout', data={'address': 'Луцьк, вул. Тестова, 1'})
    with app.app_context():
        order_id = models.get_user_orders(models.get_db().execute(
            'SELECT id FROM users WHERE username = ?', ('buyer',)).fetchone()['id'])[0]['id']
    return order_id, pid


def status_of(app, order_id):
    with app.app_context():
        return models.get_order_details(order_id)[0]['status']


def set_status(app, order_id, status):
    with app.app_context():
        models.update_order_status(order_id, status)


@pytest.fixture
def buyer(client):
    register(client)
    return client


# ================================================== профіль і зміна пароля

@integration
def test_profile_requires_login(client):
    response = client.get('/profile')
    assert response.status_code == 302 and '/login' in response.headers['Location']


@integration
def test_profile_shows_stats(app, buyer):
    make_order(app, buyer, qty=2)
    html = buyer.get('/profile').get_data(as_text=True)
    assert 'buyer' in html and 'Замовлень' in html
    with app.app_context():
        info = models.get_profile(models.get_db().execute("SELECT id FROM users WHERE username='buyer'").fetchone()['id'])
    assert info['orders_count'] == 1 and info['spent'] > 0


@integration
def test_change_password_success(app, buyer):
    response = buyer.post('/profile/password', data={'old_password': 'buyer123', 'new_password': 'newpass1', 'confirm': 'newpass1'},
                          follow_redirects=True)
    assert 'Пароль змінено' in response.get_data(as_text=True)
    other = app.test_client()
    assert login(other, 'buyer', 'newpass1').status_code == 302       # новий працює
    assert 'Невірний' in login(app.test_client(), 'buyer', 'buyer123').get_data(as_text=True)  # старий — ні


@pytest.mark.parametrize('old, new, confirm, expected', [
    ('wrong', 'newpass1', 'newpass1', 'Поточний пароль'),
    ('buyer123', 'short', 'short', 'щонайменше 6'),
    ('buyer123', 'newpass1', 'другий1', 'не збігаються'),
    ('buyer123', 'buyer123', 'buyer123', 'відрізнятися'),
])
@integration
def test_change_password_validation(buyer, old, new, confirm, expected):
    response = buyer.post('/profile/password', data={'old_password': old, 'new_password': new, 'confirm': confirm},
                          follow_redirects=True)
    assert expected in response.get_data(as_text=True)


@integration
def test_change_password_hash_is_not_plaintext(app, buyer):
    buyer.post('/profile/password', data={'old_password': 'buyer123', 'new_password': 'newpass1', 'confirm': 'newpass1'})
    with app.app_context():
        row = models.get_db().execute("SELECT password_hash FROM users WHERE username='buyer'").fetchone()
    assert 'newpass1' not in row['password_hash'] and row['password_hash'].startswith('pbkdf2:')


@integration
def test_change_password_is_rate_limited(buyer):
    login_limiter.clear()
    for _ in range(5):
        buyer.post('/profile/password', data={'old_password': 'bad', 'new_password': 'newpass1', 'confirm': 'newpass1'})
    response = buyer.post('/profile/password', data={'old_password': 'buyer123', 'new_password': 'newpass1', 'confirm': 'newpass1'},
                          follow_redirects=True)
    assert 'Забагато' in response.get_data(as_text=True)
    # пароль не змінився навіть із правильним старим
    assert 'Невірний' in login(buyer.application.test_client(), 'buyer', 'newpass1').get_data(as_text=True)


# ============================================ скасування замовлення клієнтом

@integration
def test_client_cancels_new_order(app, buyer):
    order_id, _ = make_order(app, buyer)
    response = buyer.post(f'/orders/{order_id}/cancel', follow_redirects=True)
    assert 'скасовано' in response.get_data(as_text=True)
    assert status_of(app, order_id) == 'Скасовано'


@integration
def test_client_cancels_paid_order(app, buyer):
    order_id, _ = make_order(app, buyer)
    set_status(app, order_id, 'Оплачено')
    buyer.post(f'/orders/{order_id}/cancel')
    assert status_of(app, order_id) == 'Скасовано'


@pytest.mark.parametrize('status', ['В обробці', 'Відправлено', 'Доставлено'])
@integration
def test_client_cannot_cancel_order_in_progress(app, buyer, status):
    order_id, _ = make_order(app, buyer)
    for step in {'В обробці': ['В обробці'], 'Відправлено': ['В обробці', 'Відправлено'],
                 'Доставлено': ['В обробці', 'Відправлено', 'Доставлено']}[status]:
        set_status(app, order_id, step)
    response = buyer.post(f'/orders/{order_id}/cancel', follow_redirects=True)
    assert 'не можна скасувати' in response.get_data(as_text=True)
    assert status_of(app, order_id) == status


@integration
def test_client_cannot_cancel_foreign_order(app, client):
    register(client, 'owner')
    with app.app_context():
        pid = models.get_products()[0]['id']
    client.post(f'/cart/add/{pid}')
    client.post('/checkout', data={'address': 'Київ, вул. Хрещатик, 1'})
    with app.app_context():
        order_id = models.get_orders()[0]['id']
    thief = app.test_client()
    register(thief, 'thief')
    response = thief.post(f'/orders/{order_id}/cancel', follow_redirects=True)
    assert 'не знайдено' in response.get_data(as_text=True)
    assert status_of(app, order_id) == 'Нове'


@integration
def test_cancel_unknown_order_gives_same_message(buyer):
    assert 'не знайдено' in buyer.post('/orders/9999/cancel', follow_redirects=True).get_data(as_text=True)


@integration
def test_cancel_requires_login(client):
    assert client.post('/orders/1/cancel').status_code == 302


@integration
def test_cancel_button_visible_only_when_allowed(app, buyer):
    order_id, _ = make_order(app, buyer)
    assert 'Скасувати' in buyer.get('/orders').get_data(as_text=True)
    set_status(app, order_id, 'В обробці')
    assert 'Скасувати' not in buyer.get('/orders').get_data(as_text=True)


@unit
def test_can_client_cancel_matches_transition_table():
    """Дозволені клієнту скасування мають бути й у таблиці переходів (інакше update_order_status відхилить)."""
    for status in models.CLIENT_CANCELLABLE:
        assert 'Скасовано' in models.ORDER_TRANSITIONS[status]


# ================================================================== обране

@integration
def test_favorite_toggle_adds_and_removes(app, buyer):
    with app.app_context():
        pid = models.get_products()[0]['id']
    buyer.post(f'/favorites/toggle/{pid}')
    assert pid in [p['id'] for p in _favorites(app)]
    buyer.post(f'/favorites/toggle/{pid}')
    assert _favorites(app) == []


def _favorites(app):
    with app.app_context():
        uid = models.get_db().execute("SELECT id FROM users WHERE username='buyer'").fetchone()['id']
        return models.get_favorites(uid)


@integration
def test_favorites_page_lists_products(app, buyer):
    with app.app_context():
        product = models.get_products()[0]
    assert 'порожньо' in buyer.get('/favorites').get_data(as_text=True)
    buyer.post(f'/favorites/toggle/{product["id"]}')
    assert product['name'] in buyer.get('/favorites').get_data(as_text=True)


@integration
def test_favorite_unknown_product(buyer):
    assert 'не існує' in buyer.post('/favorites/toggle/9999', follow_redirects=True).get_data(as_text=True)


@integration
def test_favorites_are_private_per_user(app, buyer):
    with app.app_context():
        pid = models.get_products()[0]['id']
    buyer.post(f'/favorites/toggle/{pid}')
    other = app.test_client()
    register(other, 'other')
    assert 'порожньо' in other.get('/favorites').get_data(as_text=True)


@integration
def test_favorites_require_login(client):
    assert client.get('/favorites').status_code == 302
    assert client.post('/favorites/toggle/1').status_code == 302


@integration
def test_favorite_redirect_is_local_only(app, buyer):
    with app.app_context():
        pid = models.get_products()[0]['id']
    response = buyer.post(f'/favorites/toggle/{pid}', data={'next': '//evil.example'})
    assert 'evil.example' not in response.headers['Location']


@integration
def test_deleting_product_removes_it_from_favorites(app, buyer):
    with app.app_context():
        pid = models.get_products()[0]['id']
    buyer.post(f'/favorites/toggle/{pid}')
    with app.app_context():
        models.delete_product(pid)
    assert _favorites(app) == []


# ================================================================== оцінки

@integration
def test_cannot_rate_without_purchase(app, buyer):
    with app.app_context():
        pid = models.get_products()[0]['id']
    response = buyer.post(f'/product/{pid}/rate', data={'stars': 5}, follow_redirects=True)
    assert 'після замовлення' in response.get_data(as_text=True) or 'ви замовляли' in response.get_data(as_text=True)
    with app.app_context():
        assert models.get_product(pid)['ratings_count'] == 0


@integration
def test_rate_after_purchase_and_update(app, buyer):
    _, pid = make_order(app, buyer)
    buyer.post(f'/product/{pid}/rate', data={'stars': 4})
    buyer.post(f'/product/{pid}/rate', data={'stars': 2})  # друга оцінка замінює першу, а не додається
    with app.app_context():
        product = models.get_product(pid)
    assert product['ratings_count'] == 1 and product['avg_rating'] == 2


@pytest.mark.parametrize('value', ['0', '6', '-1', 'abc', '', '4.5'])
@integration
def test_invalid_rating_rejected(app, buyer, value):
    _, pid = make_order(app, buyer)
    buyer.post(f'/product/{pid}/rate', data={'stars': value})
    with app.app_context():
        assert models.get_product(pid)['ratings_count'] == 0


@integration
def test_cancelled_order_does_not_allow_rating(app, buyer):
    order_id, pid = make_order(app, buyer)
    buyer.post(f'/orders/{order_id}/cancel')
    buyer.post(f'/product/{pid}/rate', data={'stars': 5})
    with app.app_context():
        assert models.get_product(pid)['ratings_count'] == 0


@integration
def test_average_rating_across_users(app, buyer):
    _, pid = make_order(app, buyer)
    buyer.post(f'/product/{pid}/rate', data={'stars': 5})
    second = app.test_client()
    register(second, 'buyer2')
    second.post(f'/cart/add/{pid}')
    second.post('/checkout', data={'address': 'Львів, вул. Тестова, 2'})
    second.post(f'/product/{pid}/rate', data={'stars': 4})
    with app.app_context():
        product = models.get_product(pid)
        breakdown = models.get_rating_breakdown(pid)
    assert product['avg_rating'] == 4.5 and product['ratings_count'] == 2
    assert breakdown[5] == 1 and breakdown[4] == 1 and breakdown[1] == 0


@integration
def test_catalog_sorted_by_rating_puts_unrated_last(app, buyer):
    _, pid = make_order(app, buyer)
    buyer.post(f'/product/{pid}/rate', data={'stars': 5})
    with app.app_context():
        products = models.get_products(sort='rating')
    assert products[0]['id'] == pid and products[-1]['avg_rating'] is None


@integration
def test_product_page(app, client):
    with app.app_context():
        product = models.get_products()[0]
    response = client.get(f'/product/{product["id"]}')
    html = response.get_data(as_text=True)
    assert response.status_code == 200 and product['name'] in html and 'ще ніхто не оцінив' in html
    assert client.get('/product/9999').status_code == 404


@integration
def test_rating_requires_login(client):
    assert client.post('/product/1/rate', data={'stars': 5}).status_code == 302


@integration
def test_deleting_user_cascades_to_favorites_and_ratings(app, buyer):
    """ON DELETE CASCADE: у користувача без замовлень вилучення прибирає його обране й оцінки."""
    with app.app_context():
        db = models.get_db()
        uid = db.execute("SELECT id FROM users WHERE username='buyer'").fetchone()['id']
        pid = models.get_products()[0]['id']
        with db:
            db.execute('INSERT INTO favorites VALUES (?, ?, ?)', (uid, pid, models.now()))
            db.execute('INSERT INTO ratings VALUES (?, ?, ?, ?)', (uid, pid, 5, models.now()))
            db.execute('DELETE FROM users WHERE id = ?', (uid,))
        assert db.execute('SELECT COUNT(*) FROM favorites').fetchone()[0] == 0
        assert db.execute('SELECT COUNT(*) FROM ratings').fetchone()[0] == 0


# ============================================================= експорт у CSV

def parse_csv(response):
    text = response.get_data(as_text=True)
    assert text.startswith('﻿')  # BOM: Excel правильно читає кирилицю
    return list(csv.reader(io.StringIO(text.lstrip('﻿')), delimiter=';'))


@integration
def test_export_csv_for_admin(app, client):
    register(client)
    make_order(app, client)
    admin = app.test_client()
    login(admin)
    response = admin.get('/admin/orders/export.csv')
    assert response.status_code == 200
    assert response.mimetype == 'text/csv'
    assert 'attachment' in response.headers['Content-Disposition'] and '.csv' in response.headers['Content-Disposition']
    rows = parse_csv(response)
    assert rows[0][0] == '№' and len(rows) == 2 and rows[1][2] == 'buyer' and rows[1][3] == 'Нове'


@integration
def test_export_csv_status_filter(app, client):
    register(client)
    order_id, _ = make_order(app, client)
    client.post(f'/orders/{order_id}/cancel')
    admin = app.test_client()
    login(admin)
    assert len(parse_csv(admin.get('/admin/orders/export.csv?status=Нове'))) == 1      # лише заголовок
    assert len(parse_csv(admin.get('/admin/orders/export.csv?status=Скасовано'))) == 2
    assert len(parse_csv(admin.get('/admin/orders/export.csv?status=вигадка'))) == 2   # невідомий статус = без фільтра


@integration
def test_export_csv_forbidden_for_client_and_anonymous(app, buyer):
    assert buyer.get('/admin/orders/export.csv').status_code == 403
    assert app.test_client().get('/admin/orders/export.csv').status_code == 302


@integration
def test_export_csv_neutralizes_formulas(app, client):
    register(client)
    with app.app_context():
        pid = models.get_products()[0]['id']
    client.post(f'/cart/add/{pid}')
    client.post('/checkout', data={'address': '=HYPERLINK("http://evil.example")'})
    admin = app.test_client()
    login(admin)
    rows = parse_csv(admin.get('/admin/orders/export.csv'))
    assert rows[1][4].startswith("'=")


@pytest.mark.parametrize('raw, expected', [('=1+1', "'=1+1"), ('+1', "'+1"), ('-1', "'-1"), ('@SUM(A1)', "'@SUM(A1)"),
                                           ('звичайний текст', 'звичайний текст'), (None, ''), (5, '5')])
@unit
def test_csv_safe(raw, expected):
    assert models.csv_safe(raw) == expected


# ========================================================= дані для графіків

@integration
def test_sales_by_day_fills_missing_days(app):
    with app.app_context():
        days = models.get_sales_by_day(14)
    assert len(days) == 14
    assert days[-1]['date'] == date.today().isoformat()
    assert days[0]['date'] == (date.today() - timedelta(days=13)).isoformat()
    assert all(d['revenue'] == 0 and d['orders'] == 0 for d in days)


@integration
def test_sales_exclude_cancelled_and_sum_per_day(app, client):
    register(client)
    first, _ = make_order(app, client)
    second, _ = make_order(app, client, product_index=1)
    client.post(f'/orders/{second}/cancel')
    with app.app_context():
        today = models.get_sales_by_day(7)[-1]
        total = models.get_order_details(first)[0]['total_price']
    assert today['orders'] == 1 and today['revenue'] == round(total, 2)


@integration
def test_status_counts_include_zeros(app, client):
    register(client)
    make_order(app, client)
    with app.app_context():
        counts = {c['status']: c['count'] for c in models.get_status_counts()}
    assert list(counts) == models.ORDER_STATUSES
    assert counts['Нове'] == 1 and counts['Доставлено'] == 0


@integration
def test_top_products_sorted_and_without_cancelled(app, client):
    register(client)
    _, popular = make_order(app, client, product_index=0, qty=3)
    _, other = make_order(app, client, product_index=1, qty=1)
    cancelled, hidden = make_order(app, client, product_index=2, qty=9)
    client.post(f'/orders/{cancelled}/cancel')
    with app.app_context():
        top = models.get_top_products(5)
    assert [t['id'] for t in top] == [popular, other] and top[0]['quantity'] == 3
    assert hidden not in [t['id'] for t in top]


@integration
def test_dashboard_renders_charts(app, client):
    register(client)
    make_order(app, client)
    admin = app.test_client()
    login(admin)
    html = admin.get('/admin/').get_data(as_text=True)
    for title in ('Виручка за 14 днів', 'Замовлення за статусами', 'Найпопулярніша кава'):
        assert title in html


@integration
def test_dashboard_charts_work_on_empty_shop(app):
    admin = app.test_client()
    login(admin)
    response = admin.get('/admin/')
    assert response.status_code == 200 and 'Продажів поки немає' in response.get_data(as_text=True)


# ===================================== CSRF на нових формах (крок 2 + крок 3)

@pytest.fixture
def csrf_client(app):
    app.config['CSRF_ENABLED'] = True
    return app.test_client()


@pytest.mark.parametrize('url', ['/profile/password', '/orders/1/cancel', '/favorites/toggle/1', '/product/1/rate'])
@integration
def test_new_post_routes_reject_missing_csrf_token(csrf_client, url):
    assert csrf_client.post(url, data={}).status_code == 400


@integration
def test_new_pages_contain_csrf_tokens(app, buyer):
    make_order(app, buyer)
    with app.app_context():
        pid = models.get_products()[0]['id']
    for url in ('/profile', '/orders', f'/product/{pid}', '/shop'):
        html = buyer.get(url).get_data(as_text=True)
        forms = re.findall(r'<form[^>]*method="post"[^>]*>.*?</form>', html, re.S)
        assert forms, url
        assert all('name="csrf_token"' in form for form in forms), url


# =================================================================== доступність

@integration
def test_base_layout_has_accessibility_landmarks(client):
    html = client.get('/').get_data(as_text=True)
    assert 'class="skip-link"' in html and 'id="main"' in html
    assert 'role="region" aria-label="Повідомлення"' in html and 'js/ui.js' in html


@integration
def test_flash_error_uses_alert_role(client):
    html = client.post('/login', data={'username': 'x', 'password': 'y'}).get_data(as_text=True)
    assert 'role="alert"' in html


@integration
def test_icons_are_hidden_from_screen_readers(client):
    html = client.get('/shop').get_data(as_text=True)
    assert '<svg class="icon"' in html
    assert all('aria-hidden="true"' in svg for svg in re.findall(r'<svg class="icon"[^>]*>', html))


@integration
def test_heart_button_shown_to_logged_in_user_only(app, buyer):
    """Макроси імпортуються `with context`: без цього змінні username/favorite_ids у картці не видно."""
    assert 'class="fav' in buyer.get('/shop').get_data(as_text=True)
    assert 'class="fav' in buyer.get('/').get_data(as_text=True)
    assert 'class="fav' not in app.test_client().get('/shop').get_data(as_text=True)
