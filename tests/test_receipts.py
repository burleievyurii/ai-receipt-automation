import json
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.services.validator import validate_receipt

client = TestClient(app)


@pytest.fixture
def receipt():
    return {
        'document_type': 'receipt',
        'supplier': 'Demo Store',
        'date': '2026-12-01',
        'currency': 'EUR',
        'net': '10.00',
        'vat': '1.90',
        'gross': '11.90',
        'items': [{'name': 'Demo item', 'line_total': '11.90'}],
    }


def test_valid_receipt(receipt):
    assert validate_receipt(receipt) == []


@pytest.mark.parametrize('field,value,error', [
    ('gross', '12.00', 'Net + VAT must equal gross'),
    ('net', '-1', 'Invalid amount'),
    ('vat', None, 'Missing or invalid amount'),
    ('currency', 'USD', 'Unsupported currency'),
    ('date', 'not-a-date', 'Invalid date'),
    ('supplier', '', 'Supplier is missing'),
    ('items', [], 'No product items found'),
    ('document_type', 'other', 'Not a receipt or invoice'),
])
def test_invalid_receipt(receipt, field, value, error):
    receipt[field] = value
    assert error in validate_receipt(receipt)


def test_validate_endpoint(receipt):
    response = client.post('/validate', json={'raw_text': json.dumps(receipt)})
    assert response.status_code == 200
    assert response.json()['valid'] is True


def test_invalid_json():
    response = client.post('/validate', json={'raw_text': 'not json'})
    assert response.status_code == 422


def test_unauthorized_document(receipt, monkeypatch):
    monkeypatch.setenv('RECEIPT_API_KEY', 'test-key')
    response = client.post('/documents', json={
        'raw_text': json.dumps(receipt),
        'telegram_user_id': 1,
        'file_unique_id': 'test-file',
    })
    assert response.status_code == 401
