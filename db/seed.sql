-- add insertions for your sample data here

-- Sample data for the Simple Banking Transfer System
-- CockroachDB v23.1

BEGIN;

-- Insert sample bank accounts
INSERT INTO accounts (id, account_number, holder_name, balance)
VALUES
    ('11111111-1111-4111-8111-111111111111', '1000000001', 'Alice Johnson', 5000.00),
    ('22222222-2222-4222-8222-222222222222', '1000000002', 'Bob Smith', 3500.00),
    ('33333333-3333-4333-8333-333333333333', '1000000003', 'Carol Davis', 2000.00)
ON CONFLICT DO NOTHING;

-- Insert a sample completed transfer
-- Alice sends 500.00 to Bob
INSERT INTO transfers (
    id,
    sender_account_id,
    receiver_account_id,
    amount,
    status
)
VALUES (
    'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
    '11111111-1111-4111-8111-111111111111',
    '22222222-2222-4222-8222-222222222222',
    500.00,
    'completed'
)
ON CONFLICT DO NOTHING;

-- Insert a sample idempotency key
INSERT INTO idempotency_keys (
    id,
    request_key,
    operation
)
VALUES (
    'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb',
    'seed-transfer-alice-bob-001',
    'transfer'
)
ON CONFLICT DO NOTHING;

COMMIT;
