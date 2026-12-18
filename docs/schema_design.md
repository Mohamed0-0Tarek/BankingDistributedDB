
# Database Schema Design
## Banking Distributed Database System

### 1. Overview

The database was designed for a simple banking transfer system using CockroachDB v23.1.

It consists of three main tables:

- **accounts:** Stores bank account information, including account number, holder name, and balance.
- **transfers:** Records money transfers between sender and receiver accounts.
- **idempotency_keys:** Stores unique request keys to help prevent duplicate operations.

### 2. Design Decisions

#### UUID Primary Keys
All tables use UUID primary keys generated with `gen_random_uuid()`.

UUIDs avoid relying on sequential IDs and help distribute writes across the CockroachDB cluster.

#### Data Types
- `UUID`: Used for primary and foreign keys.
- `STRING`: Used for names, account numbers, statuses, and request keys.
- `DECIMAL(19,2)`: Used for account balances and transfer amounts to maintain monetary precision.
- `TIMESTAMPTZ`: Used to store timestamps with time zone information.

#### Constraints
The database uses constraints to maintain data integrity:

- `PRIMARY KEY`: Ensures every record has a unique identifier.
- `UNIQUE`: Prevents duplicate account numbers and idempotency request keys.
- `FOREIGN KEY`: Ensures transfers reference existing accounts.
- `CHECK`: Prevents negative balances, non-positive transfer amounts, transfers between the same account, and invalid statuses.

#### Indexes
Two indexes were created on the transfers table:

- `idx_transfers_sender_created`: Supports searching transfers by sender and creation time.
- `idx_transfers_receiver_created`: Supports searching transfers by receiver and creation time.

These indexes improve transfer history queries.

### 3. Table Relationships

- One account can send multiple transfers.
- One account can receive multiple transfers.
- Each transfer has one sender account and one receiver account.
- The `idempotency_keys` table is independent and stores unique request identifiers.

### 4. Idempotency

The `idempotency_keys` table contains a unique `request_key` column.

This allows the application to identify repeated requests and prevent the same operation from being executed more than once.

The application layer must check and insert the key within the same database transaction as the corresponding operation.

### 5. Data Integrity

The schema uses primary keys, foreign keys, unique constraints, and check constraints to protect the consistency of banking data.

Account balances and transfer amounts use DECIMAL instead of floating-point types to avoid precision errors in financial calculations.

### 6. Conclusion

The database schema provides a simple and reliable foundation for the banking transfer application.

It uses CockroachDB distributed SQL features, UUID identifiers, relational constraints, and indexes to support data consistency and distributed operations across the cluster.
