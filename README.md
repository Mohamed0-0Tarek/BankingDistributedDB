# Simple Banking Transfer System — Distributed Database Systems

A distributed banking transfer REST API built with **CockroachDB (v23.1)**, **HAProxy**, and **Python (`psycopg3`)** for the Distributed Database Systems course (Fall 2026 — Faculty of Computers and Data Sciences, Alexandria University).

---

## Team & Task Progress

> **Instructions for team members:** When you finish your task, update your status below to `✅ Done` and fill in your dedicated section in this README before opening your PR / pushing.

| Task | Role | Status | Key Files |
| :--- | :--- | :---: | :--- |
| **Task 1** | Infrastructure & Cluster Setup | ✅ Done | `docker-compose.yml`, `haproxy/haproxy.cfg` |
| **Task 2** | Database Architect (Schema & ERD) | ⏳ In Progress | `db/schema.sql`, `db/seed.sql`, ERD |
| **Task 3** | DB Layer & Reliability | ⏳ Pending | `app/db.py` |
| **Task 4** | Core Banking API & Repo Lead | ⏳ Pending | `app/api.py`, `app/requirements.txt` |
| **Task 5** | Load & Concurrency Testing | ⏳ Pending | `tests/` |
| **Task 6** | Failover Testing & Final Report | ⏳ Pending | `tests/`, `README.md`, PDF Report |

---

## Project Structure

```text
.
├── app/
│   ├── api.py              # Task 4: Banking REST API endpoints
│   ├── db.py               # Task 3: psycopg3 pool, retry (40001), idempotency, failover
│   └── requirements.txt    # Task 4: Python dependencies
├── db/
│   ├── schema.sql          # Task 2: Distributed database schema
│   └── seed.sql            # Task 2: Initial seed data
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

## Task 2: Database Schema & ERD (Person 2 — Fill When Done)

### What Was Built

- **Tables & Constraints:** *(List the tables created in `db/schema.sql`, e.g., `accounts`, `transfers`, `idempotency_keys`, and key constraints like `CHECK (balance >= 0)`.)*
- **Distributed Design Decisions:** *(Briefly explain why you chose UUID primary keys, indexes, and idempotency structure to avoid hotspots.)*
- **ERD:** *(Add path/link to the ERD image, e.g., `![ERD](docs/erd.png)`.)*

### How to Apply Schema & Seed Data

```bash
# Replace with exact commands tested against bankdb
docker exec -i roach1 cockroach sql --insecure --database=bankdb < db/schema.sql
docker exec -i roach1 cockroach sql --insecure --database=bankdb < db/seed.sql
```

---

## Task 3: DB Layer & Reliability (Person 3 — Fill When Done)

### What Was Built

- **Connection Pooling:** *(Describe `psycopg3` / `psycopg_pool` configuration and `DATABASE_URL` usage pointing to `bankdb`.)*
- **Serialization Retry (`40001`):** *(Explain the retry wrapper, max attempts, and exponential backoff + jitter strategy.)*
- **Idempotent Sends:** *(Explain how `Idempotency-Key` is checked and saved atomically inside the transaction.)*
- **Connection Failover:** *(Explain how `OperationalError` / dropped connections are caught, discarded, and retried through HAProxy.)*

### Exposed Interface for `app/api.py`

*(List the functions/wrappers and exceptions exported by `app/db.py`.)*

---

## Task 4: Core Banking API (Person 4 — Fill When Done)

### What Was Built

- **Framework & Architecture:** *(Brief note on API framework, validation, decimal handling, and status codes.)*

### Endpoints

| Method | Endpoint | Headers | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/accounts` | `Idempotency-Key` | Create a new bank account |
| `GET` | `/accounts` | — | List accounts |
| `GET` | `/accounts/{id}` | — | Get account details & balance |
| `POST` | `/transfers` | `Idempotency-Key` | Transfer funds between two accounts |
| `GET` | `/health` | — | Check API & cluster connectivity |

### How to Run the API

```bash
# Add virtual env setup, pip install -r app/requirements.txt, and run command
```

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
