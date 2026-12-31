CREATE TABLE documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    telegram_user_id BIGINT NOT NULL,
    source_file_unique_id TEXT NOT NULL UNIQUE,
    document_type TEXT,
    supplier TEXT,
    document_date DATE,
    document_number TEXT,
    currency VARCHAR(3),
    net NUMERIC(14, 2),
    vat NUMERIC(14, 2),
    gross NUMERIC(14, 2),
    status TEXT NOT NULL DEFAULT 'pending_review'
        CHECK (status IN ('pending_review', 'approved', 'rejected')),
    raw_extraction JSONB NOT NULL,
    validation_errors JSONB NOT NULL DEFAULT '[]',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE receipt_items (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id UUID NOT NULL REFERENCES documents(id),
    line_number INTEGER NOT NULL,
    name TEXT,
    article_number TEXT,
    quantity NUMERIC(14, 3),
    unit TEXT,
    unit_price NUMERIC(14, 4),
    line_total NUMERIC(14, 2),
    UNIQUE (document_id, line_number)
);

CREATE TABLE expenses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL UNIQUE REFERENCES documents(id),
    approved_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    sheets_synced_at TIMESTAMPTZ
);
ALTER TABLE documents ADD COLUMN IF NOT EXISTS revision INTEGER NOT NULL DEFAULT 0;
ALTER TABLE expenses
    ADD COLUMN IF NOT EXISTS sheets_sync_token UUID,
    ADD COLUMN IF NOT EXISTS sheets_sync_claimed_at TIMESTAMPTZ;