from datetime import date
from decimal import Decimal, InvalidOperation

from psycopg.types.json import Jsonb
from .database import get_connection


def as_text(value):
    return value if isinstance(value, str) else None


def as_date(value):
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        return None


def as_number(value, scale=2):
    try:
        n = Decimal(str(value))
        if not n.is_finite() or abs(n) >= 10 ** (14 - scale):
            return None
        if n != n.quantize(Decimal(1).scaleb(-scale)):
            return None
        return n
    except (InvalidOperation, ValueError, TypeError):
        return None


def save_document(data, raw_text, errors,
                  telegram_user_id, file_unique_id):
    currency = as_text(data.get('currency'))
    if currency and len(currency) != 3:
        currency = None

    with get_connection() as conn:
        doc = conn.execute('''
            INSERT INTO documents (
                telegram_user_id, source_file_unique_id,
                document_type, supplier, document_date,
                document_number, currency, net, vat, gross,
                raw_extraction, validation_errors
            ) VALUES (
                %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s::jsonb, %s
            )
            ON CONFLICT (source_file_unique_id) DO NOTHING
            RETURNING id
        ''', (
            telegram_user_id, file_unique_id,
            as_text(data.get('document_type')),
            as_text(data.get('supplier')),
            as_date(data.get('date')),
            as_text(data.get('document_number')),
            currency,
            as_number(data.get('net')),
            as_number(data.get('vat')),
            as_number(data.get('gross')),
            raw_text, Jsonb(errors)
        )).fetchone()

        if doc is None:
            existing = conn.execute('''
                SELECT id FROM documents
                WHERE source_file_unique_id = %s
                AND telegram_user_id = %s
            ''', (file_unique_id, telegram_user_id)).fetchone()
            if existing is None:
                raise PermissionError('Document already exists')
            return {'id': str(existing['id']), 'duplicate': True}

        items = data.get('items')
        if not isinstance(items, list):
            items = []

        for number, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                continue
            conn.execute('''
                INSERT INTO receipt_items (
                    document_id, line_number, name,
                    article_number, quantity, unit,
                    unit_price, line_total
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ''', (
                doc['id'], number,
                as_text(item.get('name')),
                as_text(item.get('article_number')),
                as_number(item.get('quantity'), 3),
                as_text(item.get('unit')),
                as_number(item.get('unit_price'), 4),
                as_number(item.get('line_total'))
            ))

        return {'id': str(doc['id']), 'duplicate': False}