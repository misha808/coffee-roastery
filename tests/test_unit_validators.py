"""Unit тести: функція validate() і правила PRODUCT_SPEC / ROAST_SPEC.

Без бази даних, без HTTP: функція отримує словник і повертає результат або кидає ApiError.
"""
import pytest

from routes.api.common import PRODUCT_SPEC, ROAST_SPEC, ApiError, validate

pytestmark = pytest.mark.unit


def valid_product(**changes):
    data = {'name': 'Ефіопія', 'price': 250, 'roast_id': 1}
    data.update(changes)
    return data


def errors_of(data, spec=PRODUCT_SPEC, **kwargs):
    """Повертає словник помилок валідації (details) або None, якщо дані коректні."""
    try:
        validate(data, spec, **kwargs)
    except ApiError as error:
        assert error.status == 400
        return error.details
    return None


# ---------------------------------------------------------------- позитивні

def test_valid_product_returns_clean_values():
    # Arrange
    data = valid_product(name='  Колумбія  ', price=199.999, description='Горіх')

    # Act
    clean = validate(data, PRODUCT_SPEC)

    # Assert
    assert clean == {'name': 'Колумбія', 'description': 'Горіх', 'price': 200.0, 'roast_id': 1}


def test_missing_optional_field_gets_default():
    clean = validate(valid_product(), PRODUCT_SPEC)
    assert clean['description'] == ''


def test_partial_skips_missing_fields():
    clean = validate({'price': 10}, PRODUCT_SPEC, partial=True)
    assert clean == {'price': 10.0}


@pytest.mark.parametrize('price', [0, 0.01, 99.99, 100000])
def test_price_boundaries_are_valid(price):
    assert errors_of(valid_product(price=price)) is None


@pytest.mark.parametrize('name', ['a', 'a' * 100])
def test_name_length_boundaries_are_valid(name):
    assert errors_of(valid_product(name=name)) is None


@pytest.mark.parametrize('color', ['#8a6a4f', '#FFFFFF', '#000000'])
def test_roast_color_valid(color):
    assert errors_of({'name': 'Світле', 'color': color}, ROAST_SPEC) is None


# ---------------------------------------------------------------- негативні

@pytest.mark.parametrize('price', [-1, -0.01, 100000.01, 'abc', '10', None, True, float('nan'), float('inf')])
def test_invalid_price_is_rejected(price):
    errors = errors_of(valid_product(price=price))
    assert list(errors) == ['price']


@pytest.mark.parametrize('name', ['', '   ', 'a' * 101, 123, None])
def test_invalid_name_is_rejected(name):
    errors = errors_of(valid_product(name=name))
    assert list(errors) == ['name']


@pytest.mark.parametrize('roast_id', [0, -5, 1.5, '1', None, True])
def test_invalid_roast_id_is_rejected(roast_id):
    errors = errors_of(valid_product(roast_id=roast_id))
    assert list(errors) == ['roast_id']


@pytest.mark.parametrize('color', ['#FFF', 'red', '#gggggg', '8a6a4f', '#8a6a4f1'])
def test_invalid_roast_color_is_rejected(color):
    errors = errors_of({'name': 'Світле', 'color': color}, ROAST_SPEC)
    assert 'color' in errors


def test_empty_body_reports_all_required_fields():
    errors = errors_of({})
    assert set(errors) == {'name', 'price', 'roast_id'}


def test_all_errors_are_collected_together():
    errors = errors_of({'name': '', 'price': -5, 'roast_id': 0})
    assert set(errors) == {'name', 'price', 'roast_id'}
