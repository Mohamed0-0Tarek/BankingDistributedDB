-- Simple Banking Transfer System
-- CockroachDB v23.1
-- Role 2: Database Architect

CREATE TABLE IF NOT EXISTS accounts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_number STRING NOT NULL UNIQUE,
    holder_name STRING NOT NULL,
    balance DECIMAL(19, 2) NOT NULL DEFAULT 0.00,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT chk_accounts_holder_name
        CHECK (length(trim(holder_name)) > 0),
    CONSTRAINT chk_accounts_account_number
        CHECK (length(trim(account_number)) > 0),
    CONSTRAINT chk_accounts_balance_nonnegative
        CHECK (balance >= 0)
);

CREATE TABLE IF NOT EXISTS transfers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    sender_account_id UUID NOT NULL
        REFERENCES accounts(id),
    receiver_account_id UUID NOT NULL
        REFERENCES accounts(id),
    amount DECIMAL(19, 2) NOT NULL,
    status STRING NOT NULL DEFAULT 'completed',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT chk_transfers_amount_positive
        CHECK (amount > 0),
    CONSTRAINT chk_transfers_different_accounts
        CHECK (sender_account_id <> receiver_account_id),
    CONSTRAINT chk_transfers_status
        CHECK (status IN ('pending', 'completed', 'failed'))
);

-- Supports account transfer-history queries.
CREATE INDEX IF NOT EXISTS idx_transfers_sender_created
    ON transfers (sender_account_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_transfers_receiver_created
    ON transfers (receiver_account_id, created_at DESC);

CREATE TABLE IF NOT EXISTS idempotency_keys (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_key STRING NOT NULL UNIQUE,
    operation STRING NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT chk_idempotency_request_key
        CHECK (length(trim(request_key)) > 0),
    CONSTRAINT chk_idempotency_operation
        CHECK (operation IN ('create_account', 'transfer'))
);
