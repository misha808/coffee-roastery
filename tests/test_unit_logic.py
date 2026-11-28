"""Unit тести: підрахунок знижки, токени, пагінація.

Тут немає бази даних і HTTP-запитів. Для токенів і пагінації потрібен лише контекст Flask.
"""
import pytest

import models
from routes.api import common
from routes.api.common import ApiError, get_page_args, make_token, paginate, read_token

pytestmark = pytest.mark.unit


# ------------------------------------------------------------ calc_totals

@pytest.mark.parametrize('subtotal, promo, discount, total', [
    (100, {'discount_percent': 10}, 10.0, 90.0),
    (250, {'discount_percent': 20}, 50.0, 200.0),
    (99.99, {'discount_percent': 15}, 15.0, 84.99),   # округлення до копійок
    (100, None, 0, 100),                              # без промокоду знижки немає
    (0, {'discount_percent': 10}, 0.0, 0.0),          # порожній підсумок
    (100, {'discount_percent': 100}, 100.0, 0.0),     # знижка 100%
    (1_000_000, {'discount_percent': 10}, 100000.0, 900000.0),
])
def test_calc_totals(subtotal, promo, discount, total):
    # Act
    result = models.calc_totals(subtotal, promo)

    # Assert
    assert result == (discount, total)


# ----------------------------------------------------------------- токени

def test_token_roundtrip(app):
    with app.app_context():
        token = make_token(42)
        assert read_token(token) == 42


def test_tampered_token_is_rejected(app):
    with app.app_context():
        token = make_token(42)
        assert read_token(token[:-2] + 'xx') is None


@pytest.mark.parametrize('garbage', ['', 'abc', 'a.b.c', '....'])
def test_garbage_token_is_rejected(app, garbage):
    with app.app_context():
        assert read_token(garbage) is None


def test_expired_token_is_rejected(app, monkeypatch):
    with app.app_context():
        token = make_token(7)
        monkeypatch.setattr(common, 'TOKEN_MAX_AGE', -1)  # «термін дії» вже минув
        assert read_token(token) is None


# -------------------------------------------------------------- пагінація

@pytest.mark.parametrize('query, expected', [
    ('', (1, 10)),
    ('?page=3', (3, 10)),
    ('?page=2&per_page=50', (2, 50)),
    ('?per_page=1', (1, 1)),
])
def test_page_args_valid(app, query, expected):
    with app.test_request_context('/' + query):
        assert get_page_args() == expected


@pytest.mark.parametrize('query, bad_field', [
    ('?page=0', 'page'),
    ('?page=-1', 'page'),
    ('?page=abc', 'page'),
    ('?per_page=0', 'per_page'),
    ('?per_page=51', 'per_page'),
])
def test_page_args_invalid(app, query, bad_field):
    with app.test_request_context('/' + query):
        with pytest.raises(ApiError) as info:
            get_page_args()
    assert bad_field in info.value.details


def test_paginate_last_page_and_meta(app):
    items = list(range(25))
    with app.test_request_context('/?page=3&per_page=10'):
        page_items, meta = paginate(items, lambda x: x)
    assert page_items == [20, 21, 22, 23, 24]
    assert meta == {'page': 3, 'per_page': 10, 'total': 25, 'pages': 3}


def test_paginate_empty_list_has_one_page(app):
    with app.test_request_context('/'):
        page_items, meta = paginate([], lambda x: x)
    assert page_items == [] and meta['pages'] == 1 and meta['total'] == 0


# ------------------------------------------- захист від open redirect (сайт)

@pytest.mark.parametrize('target, expected', [
    ('/shop', '/shop'),
    ('/orders/5', '/orders/5'),
    ('//evil.example', '/'),            # схожа на внутрішню, але веде на чужий сайт
    ('https://evil.example', '/'),
    ('javascript:alert(1)', '/'),
    ('', '/'),
    (None, '/'),
])
def test_safe_next_blocks_external_redirects(app, target, expected):
    from routes.auth import safe_next

    with app.test_request_context('/'):
        assert safe_next(target) == expected
