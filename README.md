# Simple Banking Transfer System — Distributed Database Systems

A distributed banking transfer REST API built with **CockroachDB (v23.1)**, **HAProxy**, and **Python (`psycopg3`)** for the Distributed Database Systems course (Fall 2026 — Faculty of Computers and Data Sciences, Alexandria University).

---

## Team & Task Progress

> **Instructions for team members:** When you finish your task, update your status below to `✅ Done` and fill in your dedicated section in this README before opening your PR / pushing.

| Task | Role | Status | Key Files |
| :--- | :--- | :---: | :--- |
| **Task 1** | Infrastructure & Cluster Setup | ✅ Done | `docker-compose.yml`, `haproxy/haproxy.cfg` |
| **Task 2** | Database Architect (Schema & ERD) | ✅ Done | `db/schema.sql`, `db/seed.sql`, `docs/ERD.png` |
| **Task 3** | DB Layer & Reliability | ✅ Done | `app/db.py`, `app/test_failover.py`, `app/test_concurrency.py` |
| **Task 4** | Core Banking API & Repo Lead | ✅ Done | `app/api.py`, `app/requirements.txt` |
| **Task 5** | Load & Concurrency Testing | ⏳ Pending | `tests/` |
| **Task 6** | Failover Testing & Final Report | ⏳ Pending | `tests/`, `README.md`, PDF Report |

---

## Project Structure

```text
├── app/
│   ├── api.py              # Task 4: Banking REST API endpoints (FastAPI)
│   ├── db.py               # Task 3: psycopg3 pool, retry (40001), idempotency, failover
│   ├── requirements.txt    # Task 4: Python dependencies
│   ├── test_concurrency.py # Task 3: Concurrent transfer stress check
│   └── test_failover.py    # Task 3: Failover loop check
├── db/
│   ├── schema.sql          # Task 2: Distributed database schema
│   └── seed.sql            # Task 2: Initial seed data
├── docs/
│   ├── schema_design.md    # Task 2: Schema design documentation
│   └── ERD.png             # Task 2: Entity Relationship Diagram
├── haproxy/
│   └── haproxy.cfg         # Task 1: HAProxy load balancer & health checks
├── tests/                  # Tasks 5 & 6: Load, concurrency, and failover stress tests
├── docker-compose.yml      # Task 1: 3-node CockroachDB v23.1 + HAProxy stack
└── README.md
```

---

## Task 1: Infrastructure & Cluster Setup (Done)

### What Was Built

- **3-Node CockroachDB v23.1.28 Cluster (`roach1`, `roach2`, `roach3`):** Configured on a dedicated Docker bridge network (`roachnet`) with persistent volumes and bounded memory (`--cache=256MiB --max-sql-memory=256MiB`). Running 3 nodes ensures Raft maintains quorum (2/3) if a node goes down.
- **Automated Initialization (`roach-init`):** Automatically initializes the cluster and creates the `bankdb` database on startup.
- **HAProxy 3.4 Load Balancer (`haproxy/haproxy.cfg`):**
  - Routes TCP SQL traffic on port `26257` using `balance roundrobin`.
  - Performs HTTP readiness checks (`GET /health?ready=1` on port `8080`, `inter 2s fall 3 rise 2`) with `on-marked-down shutdown-sessions` and `option redispatch` for automatic failover.
  - Exposes the HAProxy stats dashboard on port `8404` (`/stats`).

### How to Run & Verify

```bash
# Start the cluster and HAProxy
docker compose up -d

# Check cluster node status (all 3 nodes should be is_live = true)
docker exec roach1 cockroach node status --insecure

# Stop cluster (keeps data) / Full reset (deletes volumes)
docker compose down
docker compose down -v
```

### Endpoints & Connection String

- **SQL via HAProxy:** `postgresql://root@localhost:26257/bankdb?sslmode=disable`
- **HAProxy Stats:** `http://localhost:8404/stats`
- **CockroachDB Admin UIs:** `http://localhost:8080` (`roach1`), `http://localhost:8081` (`roach2`), `http://localhost:8082` (`roach3`)

### Verification Summary

- Verified all 3 nodes are **Live** and `bankdb` is created automatically.
- Verified round-robin routing via HAProxy (`gateway_node` rotated across nodes `3 -> 2 -> 1`).
- Verified failover sanity check: stopping `roach2` marked it `DOWN` in HAProxy while queries continued across the remaining 2 nodes; restarting `roach2` rejoined it as **Live** and `UP`.

---

## Task 2: Database Schema & ERD (Person 2 — Done)

### What Was Built

- **Tables & Constraints:** Created three tables in `db/schema.sql`:
  - `accounts`: Stores account information, including account number, holder name, balance, and creation timestamp.
  - `transfers`: Stores money transfer records, including sender, receiver, amount, status, and creation timestamp.
  - `idempotency_keys`: Stores unique request keys to help prevent duplicate operations.

- **Data Integrity:** Added the following constraints:
  - UUID primary keys for all three tables.
  - `UNIQUE` constraints on account numbers and idempotency request keys.
  - Foreign keys connecting transfers to existing accounts.
  - `CHECK (balance >= 0)` to prevent negative account balances.
  - `CHECK (amount > 0)` to prevent invalid transfer amounts.
  - Additional checks to prevent transfers between the same account and invalid statuses.
  - Checks to prevent empty account numbers, holder names, and request keys.

- **Distributed Design Decisions:**
  - Used UUID primary keys generated by `gen_random_uuid()` instead of sequential IDs.
  - Used `DECIMAL(19,2)` for monetary values to maintain financial precision.
  - Added indexes on sender and receiver account IDs with creation timestamps to improve transfer history queries.
  - Used a unique idempotency request key to help the application identify duplicate requests.

- **Seed Data:** Created `db/seed.sql` containing three sample bank accounts, one sample completed transfer, and one idempotency key.

- **Schema Documentation:** Created `docs/schema_design.md` explaining the tables, relationships, constraints, indexes, and design decisions.

- **ERD:** Designed an Entity Relationship Diagram showing the relationships between `accounts`, `transfers`, and `idempotency_keys`.

### How to Apply Schema & Seed Data

```bash
# Apply database schema
docker exec -i roach1 cockroach sql --insecure --database=bankdb < db/schema.sql

# Insert sample data
docker exec -i roach1 cockroach sql --insecure --database=bankdb < db/seed.sql

# Verify created tables
docker exec roach1 cockroach sql --insecure --database=bankdb --execute="SHOW TABLES;"

# Verify sample accounts
docker exec roach1 cockroach sql --insecure --database=bankdb --execute="SELECT * FROM accounts;"
```

### Documentation Files

- `db/schema.sql` — Database schema and constraints.
- `db/seed.sql` — Initial sample data.
- `docs/schema_design.md` — Schema design explanation.
- `docs/ERD.png` — Entity Relationship Diagram.

### Verification Summary

- Successfully applied `schema.sql` to the running CockroachDB cluster.
- Verified that all three tables (`accounts`, `transfers`, and `idempotency_keys`) were created in `bankdb`.
- Prepared and applied the seed data for testing the database structure and relationships.

## Task 3: DB Layer & Reliability (Done)

### What Was Built

- **Connection Pooling:** `psycopg_pool.ConnectionPool` connects through HAProxy on `localhost:26257` to the `bankdb` database. The pool uses `min_size=2`, `max_size=20`, `max_lifetime=60` and `check=ConnectionPool.check_connection`, so connections to a dead node are dropped instead of being handed to the code.

- **Serialization Retry (`40001`):** `run_transaction(fn)` runs `fn(conn)` inside a transaction and retries on `SerializationFailure` (40001), `OperationalError` and `InterfaceError`, up to 8 attempts, with exponential backoff and full jitter (base 0.05s, capped at 2s). Every retry is logged with the attempt number, error kind and SQLSTATE.

- **Idempotent Sends:** `transfer()` inserts the `Idempotency-Key` into `idempotency_keys` inside the same transaction using `ON CONFLICT (request_key) DO NOTHING RETURNING request_key`. If the key already exists it returns `{"status": "duplicate"}` and no money moves. The key insert, both balance updates and the `transfers` row commit together, so a failed attempt leaves no key behind and can be retried safely.

- **Connection Failover:** Dead connections surface as `OperationalError` / `InterfaceError`, the pool discards them, and the retry is routed by HAProxy to a live node. Verified by stopping a node mid-run: 321 transfers completed with 0 errors and 0 duplicates after a single retry (`57P01 AdminShutdown`).

### Exposed Interface for `app/api.py`

`open_pool()`, `close_pool()`, `run_transaction(fn)`, `list_accounts()`, `get_account(account_number)`, and `transfer(sender, receiver, amount, idempotency_key)`, which returns `{"status": "ok"}` or `{"status": "duplicate"}` and raises `ValueError` for insufficient funds or a missing account.

### How to Test

```bash
# Idempotency: transfer twice with the same key, the second must be blocked
python app/db.py

# Concurrency: 20 parallel transfers from the same account
python app/test_concurrency.py

# Failover: run for 60 seconds, then stop a node from another terminal
python app/test_failover.py
# during the run:
docker stop roach3
# afterwards:
docker start roach3
```

### Verification Summary

- **Idempotency:** sending the same `Idempotency-Key` twice returns `{"status": "ok"}` then `{"status": "duplicate"}`, and the balance changes only once.
- **Invalid input:** negative amounts and transfers to the same account are rejected with `ValueError`.
- **Serialization retry:** 20 parallel transfers from one account all succeeded (20 of 20), the final balance was exactly `before - 20 × amount`, and the contention produced `40001` serialization failures that were retried successfully, up to 7 attempts on the busiest thread.
- **Failover:** with a node stopped mid-run, 321 transfers completed with 0 errors and 0 duplicates after a single retry (`57P01 AdminShutdown`); the node rejoined as Live afterwards.

## Task 4: Core Banking API (Done)

### What Was Built

- **Framework & Architecture:** Implemented the Banking REST API in `app/api.py` using **FastAPI**, **Pydantic v2**, and **Uvicorn**, with dependencies declared in `app/requirements.txt`.
- **Pool Lifecycle & Concurrency:** Uses FastAPI's `lifespan` context manager to call `db.open_pool()` on startup and `db.close_pool()` on shutdown. Endpoints are synchronous (`def`) so FastAPI dispatches blocking `psycopg_pool` calls and retry backoffs across its worker threadpool without blocking the event loop.
- **Exact Monetary Precision:** All monetary inputs and outputs (`initial_balance`, `balance`, `amount`) use Python `Decimal` (`max_digits=19`, `decimal_places=2`, quantized to `0.01`) instead of floats.
- **Idempotency & Error Handling:**
  - `POST /accounts` runs atomically inside `db.run_transaction()` using `idempotency_keys` (`operation = 'create_account'`) and returns `201 Created` on first creation, `200 OK` (`{"status": "duplicate"}`) on key replay, and `409 Conflict` on duplicate `account_number` with a new key (rolling back the unused key cleanly).
  - `POST /transfers` delegates to `db.transfer()`, returning `201 Created` (`{"status": "ok"}`) or `200 OK` (`{"status": "duplicate"}`), and maps `ValueError` to `404 Not Found` (missing account) or `400 Bad Request` (insufficient funds).
  - Unexpected `psycopg.Error` and `PoolTimeout` exceptions map cleanly to `503 Service Unavailable`.

### Endpoints

| Method | Endpoint | Headers | Request / Notes | Status Codes |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/health` | — | Checks DB connectivity & returns `gateway_node` | `200`, `503` |
| `GET` | `/accounts` | — | Lists all accounts (`account_number`, `holder_name`, `balance`) | `200`, `503` |
| `GET` | `/accounts/{account_number}` | — | Returns single account details & balance | `200`, `404`, `503` |
| `POST` | `/accounts` | `Idempotency-Key` (required) | JSON: `account_number`, `holder_name`, `initial_balance` | `201`, `200` (dup), `409`, `422`, `503` |
| `POST` | `/transfers` | `Idempotency-Key` (required) | JSON: `sender_account_number`, `receiver_account_number`, `amount` | `201`, `200` (dup), `400`, `404`, `422`, `503` |
| `GET` | `/accounts/{account_number}/transfers` | — | Lists account transfer history ordered `created_at DESC` | `200`, `404`, `503` |

### How to Run the API

```bash
# 1. Create and activate virtual environment (or use uv venv --python 3.12 --seed .venv)
python3 -m venv .venv
source .venv/bin/activate

# 2. Install dependencies
pip install -r app/requirements.txt

# 3. Start the API server (run from the repo root)
uvicorn app.api:app --host 0.0.0.0 --port 8000

# Interactive Swagger UI / OpenAPI docs:
# http://localhost:8000/docs
```

Quick smoke test with `curl`:

```bash
curl -s http://localhost:8000/health
curl -s http://localhost:8000/accounts

curl -s -X POST http://localhost:8000/transfers \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: demo-transfer-001" \
  -d '{"sender_account_number":"1000000001","receiver_account_number":"1000000002","amount":"100.00"}'
```

### Verification Summary

- **Cluster Routing (`GET /health`):** Verified `200 OK` across all 3 CockroachDB gateway nodes (`gateway_node`: `1`, `2`, `3`) routed by HAProxy.
- **Idempotency & Conflict (`POST /accounts`):** Verified `201 Created` on initial creation, `200 duplicate` on key replay, and `409 Conflict` when reusing an existing `account_number` with a new key (confirming clean rollback of the rejected key in `idempotency_keys`).
- **Transfers & Integrity (`POST /transfers` & `GET /accounts/{account_number}/transfers`):** Verified `201 Created` balance transfer, `200 duplicate` replay with no double deduction, `400` on insufficient funds, `404` on missing account, and ordered transfer history retrieval.

---

## Task 5: Load & Concurrency Testing (Person 5 — Fill When Done)

### What Was Tested

- **Concurrent Insertions Stress Test:** *(Describe test setup, concurrency level, and verification that zero rows were lost/corrupted.)*
- **Contention & Serialization Retries:** *(Describe concurrent transfers on the same accounts, retry counts observed, and final balance integrity.)*
- **Idempotency Verification:** *(Prove that re-sending the same `Idempotency-Key` only executes the transfer once.)*
- **Node Utilization:** *(Summarize evidence / screenshots from CockroachDB Admin UI & HAProxy stats proving all 3 nodes handled traffic.)*

### How to Run the Load Tests

```bash
# Add exact commands to run scripts in tests/
```

---

## Task 6: Failover Testing & Final Report (Person 6 — Fill When Done)

### Node-Down Stress Test Under Load

- **Procedure:** *(Describe starting the load test, running `docker stop roach2` / `docker kill roach2`, observing failover, and restarting with `docker start roach2`.)*
- **Results & Recovery:** *(Summarize request success rate during outage, HAProxy status transitions, and Raft catch-up/recovery once `roach2` returned.)*

### Final Deliverables Checklist

- [ ] Schema (`db/schema.sql`) & ERD
- [ ] Working Banking API + Reliability Layer (`app/`)
- [ ] Load, Concurrency & Failover Test Scripts (`tests/`)
- [ ] Final PDF Report compiled & team submission form completed
