"""Integration тести REST API: тестовий клієнт Flask + окрема тимчасова база для кожного тесту.

Перевіряємо, що запит доходить до ендпоінта, проходить валідацію, читає/пише в базу
і повертає потрібний код та JSON. Схема кожного тесту: Arrange - Act - Assert.
"""
import pytest

pytestmark = pytest.mark.integration

NEW_PRODUCT = {'name': 'Тестова Кенія', 'price': 320, 'description': 'Чорна смородина', 'roast_id': 1}


# ------------------------------------------------------ ізоляція від робочої бази

def test_tests_use_temporary_database(app, tmp_path):
    assert app.config['DATABASE'].startswith(str(tmp_path))
    assert not app.config['DATABASE'].endswith('db.sqlite')


# ------------------------------------------------------------- читання (GET)

def test_get_products_returns_seeded_list(client):
    # Act
    response = client.get('/api/v1/products')

    # Assert
    assert response.status_code == 200
    assert isinstance(response.json, list) and len(response.json) >= 1
    assert {'id', 'name', 'price', 'roast_id'} <= set(response.json[0])


def test_get_product_by_id(client):
    product = client.get('/api/v1/products').json[0]

    response = client.get(f"/api/v1/products/{product['id']}")

    assert response.status_code == 200
    assert response.json['name'] == product['name']


@pytest.mark.parametrize('url', [
    '/api/v1/products/99999',
    '/api/v1/roasts/99999',
    '/api/v2/products/99999',
])
def test_unknown_resource_returns_404(client, url):
    response = client.get(url)
    assert response.status_code == 404
    assert response.is_json  # навіть помилка приходить як JSON


def test_unknown_api_path_returns_json_404(client):
    response = client.get('/api/v1/no-such-endpoint')
    assert response.status_code == 404 and response.is_json


def test_products_search_and_sort(client):
    response = client.get('/api/v1/products?sort=price_asc')
    prices = [p['price'] for p in response.json]
    assert response.status_code == 200
    assert prices == sorted(prices)


# ------------------------------------------------------------ створення (POST)

def test_create_product_as_admin(client, admin_headers):
    # Act
    response = client.post('/api/v1/products', json=NEW_PRODUCT, headers=admin_headers)

    # Assert
    assert response.status_code == 201
    assert response.json['name'] == 'Тестова Кенія'
    assert 'Location' in response.headers


def test_create_then_read_back(client, admin_headers):
    created = client.post('/api/v1/products', json=NEW_PRODUCT, headers=admin_headers).json

    response = client.get(f"/api/v1/products/{created['id']}")

    assert response.status_code == 200
    assert response.json['price'] == 320


@pytest.mark.parametrize('payload, bad_field', [
    ({**NEW_PRODUCT, 'name': ''}, 'name'),
    ({**NEW_PRODUCT, 'name': '   '}, 'name'),
    ({**NEW_PRODUCT, 'price': -10}, 'price'),
    ({**NEW_PRODUCT, 'price': 'дорого'}, 'price'),
    ({**NEW_PRODUCT, 'price': 100001}, 'price'),
    ({**NEW_PRODUCT, 'roast_id': 0}, 'roast_id'),
    ({**NEW_PRODUCT, 'roast_id': 99999}, 'roast_id'),  # неіснуюче обсмаження
])
def test_create_product_invalid_returns_400(client, admin_headers, payload, bad_field):
    response = client.post('/api/v1/products', json=payload, headers=admin_headers)

    assert response.status_code == 400
    assert bad_field in response.json['details']


def test_create_product_without_json_returns_400(client, admin_headers):
    response = client.post('/api/v1/products', data='не json', headers=admin_headers)
    assert response.status_code == 400


# --------------------------------------------------------------- права доступу

def test_create_without_token_returns_401(client):
    response = client.post('/api/v1/products', json=NEW_PRODUCT)
    assert response.status_code == 401


def test_create_with_fake_token_returns_401(client):
    response = client.post('/api/v1/products', json=NEW_PRODUCT, headers={'Authorization': 'Bearer fake'})
    assert response.status_code == 401


def test_client_role_cannot_create_product_403(client, client_headers):
    response = client.post('/api/v1/products', json=NEW_PRODUCT, headers=client_headers)
    assert response.status_code == 403


# ----------------------------------------------------------- вхід і реєстрація

def test_login_success_returns_token(client):
    response = client.post('/api/v1/auth/login', json={'username': 'admin', 'password': 'admin123'})
    assert response.status_code == 200 and response.json['token']


@pytest.mark.parametrize('payload, status', [
    ({'username': 'admin', 'password': 'wrong'}, 401),
    ({'username': 'nobody', 'password': 'admin123'}, 401),
    ({'username': 'admin'}, 400),
    ({}, 400),
])
def test_login_errors(client, payload, status):
    assert client.post('/api/v1/auth/login', json=payload).status_code == status


def test_register_duplicate_username_returns_409(client):
    body = {'username': 'twice', 'password': 'secret123'}
    assert client.post('/api/v1/auth/register', json=body).status_code == 201
    assert client.post('/api/v1/auth/register', json=body).status_code == 409


def test_register_short_password_returns_400(client):
    response = client.post('/api/v1/auth/register', json={'username': 'newbie', 'password': '123'})
    assert response.status_code == 400


# --------------------------------------------------------- зміна і видалення

def test_patch_product_price(client, admin_headers):
    product = client.get('/api/v1/products').json[0]

    response = client.patch(f"/api/v1/products/{product['id']}", json={'price': 1}, headers=admin_headers)

    assert response.status_code == 200 and response.json['price'] == 1


def test_delete_product_then_404(client, admin_headers):
    created = client.post('/api/v1/products', json=NEW_PRODUCT, headers=admin_headers).json
    url = f"/api/v1/products/{created['id']}"

    assert client.delete(url, headers=admin_headers).status_code == 204
    assert client.get(url).status_code == 404


# -------------------------------------------------------------------- замовлення

def test_order_with_promo_applies_discount(client, client_headers):
    # Arrange
    product = client.get('/api/v1/products').json[0]
    order = {'address': 'Луцьк, вул. Тестова, 1', 'promo_code': 'COFFEE10',
             'items': [{'product_id': product['id'], 'quantity': 2}]}

    # Act
    response = client.post('/api/v1/orders', json=order, headers=client_headers)

    # Assert: сервер сам рахує ціну й знижку 10%
    assert response.status_code == 201
    assert response.json['total_price'] == round(product['price'] * 2 * 0.9, 2)


@pytest.mark.parametrize('items', [[], [{'product_id': 1, 'quantity': 0}], [{'product_id': 99999, 'quantity': 1}]])
def test_order_invalid_items_returns_400(client, client_headers, items):
    order = {'address': 'Луцьк, вул. Тестова, 1', 'items': items}
    assert client.post('/api/v1/orders', json=order, headers=client_headers).status_code == 400


def test_client_does_not_see_foreign_order(client, client_headers):
    product = client.get('/api/v1/products').json[0]
    order = {'address': 'Луцьк, вул. Тестова, 1', 'items': [{'product_id': product['id'], 'quantity': 1}]}
    order_id = client.post('/api/v1/orders', json=order, headers=client_headers).json['id']
    other = client.post('/api/v1/auth/register', json={'username': 'other', 'password': 'other123'})
    other_headers = {'Authorization': 'Bearer ' + other.json['token']}

    assert client.get(f'/api/v1/orders/{order_id}', headers=other_headers).status_code == 404


# ---------------------------------------------------------------------- API v2

def test_v2_products_have_pagination_meta(client):
    response = client.get('/api/v2/products?per_page=5')

    assert response.status_code == 200
    assert len(response.json['data']) <= 5
    assert response.json['meta']['per_page'] == 5


@pytest.mark.parametrize('query', ['?page=0', '?page=abc', '?per_page=0', '?per_page=51'])
def test_v2_bad_pagination_returns_400(client, query):
    assert client.get('/api/v2/products' + query).status_code == 400


# --------------------------------------------------- сторінка api-demo (лаб. 06)

def test_api_demo_page_for_anonymous_has_no_token(client):
    response = client.get('/api-demo')
    assert response.status_code == 200
    assert 'window.API_TOKEN = null' in response.get_data(as_text=True)


def test_api_demo_gives_admin_a_working_token(client):
    import re

    client.post('/login', data={'username': 'admin', 'password': 'admin123'})
    html = client.get('/api-demo').get_data(as_text=True)
    token = re.search(r'window\.API_TOKEN = "([^"]+)"', html).group(1)

    response = client.post('/api/v1/products', json=NEW_PRODUCT, headers={'Authorization': 'Bearer ' + token})

    assert response.status_code == 201
