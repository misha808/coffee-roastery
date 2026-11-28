"""Integration тести вебсайту (HTML-сторінки): доступ за ролями, вхід, кошик, замовлення."""
import pytest

import models

pytestmark = pytest.mark.integration


def login(client, username='admin', password='admin123', **extra):
    return client.post('/login', data={'username': username, 'password': password, **extra})


@pytest.mark.parametrize('url', ['/', '/shop', '/feedback', '/login', '/register', '/cart', '/api-demo'])
def test_public_pages_are_available(client, url):
    assert client.get(url).status_code == 200


@pytest.mark.parametrize('url', ['/orders', '/admin/', '/admin/products', '/admin/orders'])
def test_protected_pages_redirect_anonymous_to_login(client, url):
    response = client.get(url)
    assert response.status_code == 302 and '/login' in response.headers['Location']


@pytest.mark.parametrize('url', ['/admin/', '/admin/products', '/admin/roasts', '/admin/orders',
                                 '/admin/promos', '/admin/users', '/admin/feedback'])
def test_admin_pages_open_for_admin(client, url):
    login(client)
    assert client.get(url).status_code == 200


def test_admin_pages_forbidden_for_client(client):
    client.post('/register', data={'username': 'buyer', 'password': 'buyer123', 'confirm': 'buyer123'})
    login(client, 'buyer', 'buyer123')
    assert client.get('/admin/products').status_code in (302, 403)


def test_login_wrong_password_stays_on_page(client):
    response = login(client, password='wrong')
    assert response.status_code == 200
    assert client.get('/admin/').status_code == 302  # доступу немає


def test_login_does_not_redirect_to_external_site(client):
    response = login(client, next='//evil.example')
    assert response.status_code == 302
    assert 'evil.example' not in response.headers['Location']


def test_cart_checkout_creates_order(client, app):
    # Arrange
    login(client)
    with app.app_context():
        product = models.get_products()[0]

    # Act
    client.post(f"/cart/add/{product['id']}")
    client.post(f"/cart/add/{product['id']}")  # кожне додавання збільшує кількість на 1
    cart_page = client.get('/cart')
    client.post('/checkout', data={'address': 'Луцьк, вул. Тестова, 1'})

    # Assert
    assert product['name'] in cart_page.get_data(as_text=True)
    with app.app_context():
        orders = models.get_orders()
    assert len(orders) == 1 and orders[0]['total_price'] == product['price'] * 2


@pytest.mark.parametrize('raw, expected', [('3', 3), ('abc', 1), ('-5', 0), ('1000', 99)])
def test_cart_update_quantity_is_clamped(client, app, raw, expected):
    login(client)
    with app.app_context():
        product_id = models.get_products()[0]['id']
    client.post(f'/cart/add/{product_id}')

    client.post(f'/cart/update/{product_id}', data={'quantity': raw})

    with client.session_transaction() as session:
        assert session['cart'].get(str(product_id), 0) == expected
