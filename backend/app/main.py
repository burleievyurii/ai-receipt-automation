import os
import secrets
import psycopg
from fastapi import Depends, Header
from pydantic import Field
from backend.app.services.receipt_repository import save_document
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from backend.app.services.parser import parse_receipt
from backend.app.services.validator import validate_receipt
from uuid import UUID
from typing import Literal
from backend.app.services.decision_repository import decide_document
from backend.app.services.edit_repository import edit_document
from backend.app.services.database import get_connection

app = FastAPI(title="AI Receipt API", version="0.1.0")

class ParseRequest(BaseModel):
    raw_text: str

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/parse")
def parse_document(request: ParseRequest):
    try:
        return parse_receipt(request.raw_text)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid AI JSON")

@app.post("/validate")
def validate_document(request: ParseRequest):
    try:
        data = parse_receipt(request.raw_text)
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail="Invalid AI JSON"
        )
    errors = validate_receipt(data)
    return {
        "valid": not errors,
        "errors": errors,
        "receipt": data
    }
class CreateDocumentRequest(ParseRequest):
    telegram_user_id: int = Field(gt=0)
    file_unique_id: str = Field(min_length=1, max_length=255)


def require_api_key(x_api_key: str = Header(default='')):
    expected = os.getenv('RECEIPT_API_KEY', '')
    if not expected or not secrets.compare_digest(
        x_api_key.encode(), expected.encode()
    ):
        raise HTTPException(status_code=401, detail='Unauthorized')


@app.post('/documents', dependencies=[Depends(require_api_key)])
def create_document(request: CreateDocumentRequest):
    try:
        data = parse_receipt(request.raw_text)
    except ValueError:
        raise HTTPException(status_code=422, detail='Invalid AI JSON')

    errors = validate_receipt(data)

    try:
        result = save_document(
            data,
            request.raw_text,
            errors,
            request.telegram_user_id,
            request.file_unique_id,
        )
    except PermissionError:
        raise HTTPException(status_code=409, detail='Document already exists')
    except psycopg.Error:
        raise HTTPException(status_code=503, detail='Database write failed')

    if result['duplicate']:
        return result

    return {
        **result,
        'valid': not errors,
        'errors': errors,
        'status': 'pending_review',
        'receipt': data,
    }
class DecisionRequest(BaseModel):
    telegram_user_id: int = Field(gt=0)
    action: Literal['approve', 'reject']
    revision: int = Field(default=0, ge=0)


@app.post('/documents/{document_id}/decision',
          dependencies=[Depends(require_api_key)])
def document_decision(document_id: UUID, request: DecisionRequest):
    try:
        return decide_document(
            document_id,
            request.telegram_user_id,
            request.action,
            request.revision
        )
    except LookupError:
        raise HTTPException(status_code=404, detail='Document not found')
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except psycopg.Error:
        raise HTTPException(status_code=503, detail='Database error')
class EditRequest(BaseModel):
    telegram_user_id: int = Field(gt=0)
    revision: int = Field(default=0, ge=0)
    changes: dict[str, str] = Field(min_length=1, max_length=30)


@app.post('/documents/{document_id}/edit',
          dependencies=[Depends(require_api_key)])
def document_edit(document_id: UUID, request: EditRequest):
    try:
        return edit_document(
            document_id,
            request.telegram_user_id,
            request.revision,
            request.changes
        )
    except LookupError:
        raise HTTPException(status_code=404, detail='Document not found')
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except psycopg.Error:
        raise HTTPException(status_code=503, detail='Database error')
class SyncClaimRequest(BaseModel):
    telegram_user_id: int = Field(gt=0)


class SyncCompleteRequest(SyncClaimRequest):
    token: UUID


@app.post('/documents/{document_id}/sheets/claim',
          dependencies=[Depends(require_api_key)])
def claim_sheets(document_id: UUID, request: SyncClaimRequest):
    try:
        with get_connection() as conn:
            row = conn.execute('''
                UPDATE expenses e
                SET sheets_sync_token = gen_random_uuid(),
                    sheets_sync_claimed_at = NOW()
                FROM documents d
                WHERE e.document_id = d.id
                  AND d.id = %s AND d.telegram_user_id = %s
                  AND d.status = 'approved'
                  AND e.sheets_synced_at IS NULL
                  AND (e.sheets_sync_claimed_at IS NULL
                       OR e.sheets_sync_claimed_at < NOW() - INTERVAL '15 minutes')
                RETURNING e.sheets_sync_token AS token
            ''', (document_id, request.telegram_user_id)).fetchone()
            return {'claimed': row is not None,
                    'token': str(row['token']) if row else None}
    except psycopg.Error:
        raise HTTPException(status_code=503, detail='Database error')


@app.post('/documents/{document_id}/sheets/complete',
          dependencies=[Depends(require_api_key)])
def complete_sheets(document_id: UUID, request: SyncCompleteRequest):
    try:
        with get_connection() as conn:
            row = conn.execute('''
                UPDATE expenses e
                SET sheets_synced_at = COALESCE(e.sheets_synced_at, NOW())
                FROM documents d
                WHERE e.document_id = d.id
                  AND d.id = %s AND d.telegram_user_id = %s
                  AND d.status = 'approved'
                  AND e.sheets_sync_token = %s
                RETURNING e.sheets_synced_at
            ''', (document_id, request.telegram_user_id, request.token)).fetchone()
            if row is None:
                raise HTTPException(status_code=409, detail='Invalid sync token')
            return {'synced': True, **row}
    except psycopg.Error:
        raise HTTPException(status_code=503, detail='Database error')