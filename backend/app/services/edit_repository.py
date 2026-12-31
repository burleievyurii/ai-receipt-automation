from decimal import Decimal, ROUND_HALF_UP
from psycopg.types.json import Jsonb
from .database import get_connection
from .receipt_repository import as_number, as_date
from .validator import validate_receipt


def edit_document(document_id, user_id, revision, changes):
    with get_connection() as conn:
        doc = conn.execute('''
            SELECT * FROM documents
            WHERE id = %s AND telegram_user_id = %s
            FOR UPDATE
        ''', (document_id, user_id)).fetchone()

        if doc is None:
            raise LookupError('Document not found')
        if doc['status'] != 'pending_review' or doc['revision'] != revision:
            raise ValueError('Document finalized or outdated')

        items = conn.execute('''
            SELECT line_number, name, article_number, quantity,
                   unit, unit_price, line_total
            FROM receipt_items WHERE document_id = %s
            ORDER BY line_number
        ''', (document_id,)).fetchall()

        data = {k: doc[k] for k in (
            'document_type', 'supplier', 'document_number',
            'net', 'vat', 'gross', 'currency'
        )}
        data['date'] = str(doc['document_date']) if doc['document_date'] else None
        data['items'] = items
        data['review_flags'] = doc['raw_extraction'].get('review_flags', [])

        recalculate = set()
        for field, value in changes.items():
            value = value.strip()
            if not value:
                raise ValueError('Empty value: ' + field)

            if field.startswith('item.'):
                parts = field.split('.')
                if len(parts) != 3 or not parts[1].isdigit():
                    raise ValueError('Invalid item field')
                line = int(parts[1])
                key = parts[2]
                item = next((i for i in items if i['line_number'] == line), None)
                if item is None:
                    raise ValueError('Item not found')
                scales = {'quantity': 3, 'unit_price': 4, 'line_total': 2}
                if key in scales:
                    number = as_number(value.replace(',', '.'), scales[key])
                    if number is None:
                        raise ValueError('Invalid number: ' + field)
                    item[key] = number
                    if key in ('quantity', 'unit_price'):
                        recalculate.add(line)
                elif key in ('name', 'article_number', 'unit'):
                    item[key] = value
                else:
                    raise ValueError('Unknown item field')
            elif field in ('net', 'vat', 'gross'):
                number = as_number(value.replace(',', '.'))
                if number is None:
                    raise ValueError('Invalid amount: ' + field)
                data[field] = number
            elif field == 'date':
                if as_date(value) is None:
                    raise ValueError('Use YYYY-MM-DD')
                data[field] = value
            elif field in ('supplier', 'document_number', 'document_type', 'currency'):
                if field == 'currency' and len(value) != 3:
                    raise ValueError('Invalid currency')
                data[field] = value
            else:
                raise ValueError('Unknown field: ' + field)

        for item in items:
            line = item['line_number']
            if line in recalculate and f'item.{line}.line_total' not in changes:
                if item['quantity'] is not None and item['unit_price'] is not None:
                    item['line_total'] = (item['quantity'] * item['unit_price']).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

        errors = validate_receipt(data)
        for item in items:
            if not item['name'] or item['line_total'] is None:
                errors.append('Incomplete item ' + str(item['line_number']))
            elif item['quantity'] is not None and item['unit_price'] is not None:
                total = (item['quantity'] * item['unit_price']).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
                if total != item['line_total']:
                    errors.append('Incorrect item total ' + str(item['line_number']))
        if data['document_type'] == 'receipt' and all(i['line_total'] is not None for i in items):
            if sum(i['line_total'] for i in items) != data['gross']:
                errors.append('Items total differs from gross')

        conn.execute('''
            UPDATE documents SET document_type=%s, supplier=%s,
                document_date=%s, document_number=%s, net=%s,
                vat=%s, gross=%s, currency=%s,
                validation_errors=%s, revision=revision+1
            WHERE id=%s
        ''', (data['document_type'], data['supplier'], as_date(data['date']),
              data['document_number'], data['net'], data['vat'], data['gross'],
              data['currency'], Jsonb(errors), document_id))

        for item in items:
            conn.execute('''
                UPDATE receipt_items SET name=%s, article_number=%s,
                    quantity=%s, unit=%s, unit_price=%s, line_total=%s
                WHERE document_id=%s AND line_number=%s
            ''', (item['name'], item['article_number'], item['quantity'], item['unit'],
                  item['unit_price'], item['line_total'], document_id, item['line_number']))

        return {'id': str(document_id), 'duplicate': False,
                'revision': revision + 1, 'status': 'pending_review',
                'valid': not errors, 'errors': errors, 'receipt': data}