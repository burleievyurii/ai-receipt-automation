from decimal import Decimal, ROUND_HALF_UP
from .database import get_connection


def decide_document(document_id, user_id, action, revision=0):
    with get_connection() as conn:
        doc = conn.execute('''
            SELECT * FROM documents
            WHERE id = %s AND telegram_user_id = %s
            FOR UPDATE
        ''', (document_id, user_id)).fetchone()

        if doc is None:
            raise LookupError('Document not found')
        if doc['revision'] != revision:
            raise ValueError('Receipt was modified. Use the latest card')
        target = {'approve': 'approved', 'reject': 'rejected'}[action]
        if doc['status'] not in ('pending_review', target):
            raise ValueError('Document already finalized')

        if action == 'reject':
            conn.execute('''
                UPDATE documents SET status = 'rejected'
                WHERE id = %s
            ''', (document_id,))
            return {'id': str(document_id), 'status': 'rejected'}

        items = conn.execute('''
            SELECT line_number, name, article_number,
                   quantity, unit, unit_price, line_total
            FROM receipt_items WHERE document_id = %s
            ORDER BY line_number
        ''', (document_id,)).fetchall()

        if doc['status'] == 'pending_review':
            if doc['validation_errors'] or not items:
                raise ValueError('Document requires correction')
            for item in items:
                if not item['name'] or item['line_total'] is None:
                    raise ValueError('Incomplete item')
                if item['quantity'] is not None and item['unit_price'] is not None:
                    total = (item['quantity'] * item['unit_price']).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
                    if total != item['line_total']:
                        raise ValueError('Incorrect item total')

            if doc['document_type'] == 'receipt':
                if sum(i['line_total'] for i in items) != doc['gross']:
                    raise ValueError('Items total differs from gross')

            conn.execute('''
                INSERT INTO expenses (document_id)
                VALUES (%s) ON CONFLICT (document_id) DO NOTHING
            ''', (document_id,))
            conn.execute('''
                UPDATE documents SET status = 'approved'
                WHERE id = %s
            ''', (document_id,))

        expense = conn.execute('''
            SELECT id, sheets_synced_at FROM expenses
            WHERE document_id = %s
        ''', (document_id,)).fetchone()

        return {
            'id': str(document_id),
            'status': 'approved',
            'expense_id': str(expense['id']),
            'sheets_synced_at': expense['sheets_synced_at'],
            'receipt': {
                'supplier': doc['supplier'],
                'date': doc['document_date'],
                'document_number': doc['document_number'],
                'document_type': doc['document_type'],
                'net': doc['net'], 'vat': doc['vat'],
                'gross': doc['gross'], 'currency': doc['currency'],
                'items': items
            }
        }