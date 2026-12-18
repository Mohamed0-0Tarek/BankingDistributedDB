"""
Database access helpers for the chat project.

Provided to students:
  - a connection pool that points at HAProxy (so node failures are survivable)
  - run_transaction(): retries on serialization conflicts and dropped connections

NOT provided (your job): idempotent writes. If a retry happens after an
ambiguous failure, your INSERT must not create a duplicate message.
Hint: client-generated message IDs + ON CONFLICT DO NOTHING.
"""
import os
import random
import time
import logging
import uuid
import psycopg
from psycopg import errors
from psycopg_pool import ConnectionPool
from decimal import Decimal
log = logging.getLogger("bank.db")

DSN = os.getenv(
    "DATABASE_URL",
    "postgresql://root@localhost:26257/bankdb?sslmode=disable",
)

# Short max_lifetime and a health check make the pool drop connections to a
# node that has died instead of handing them to your code.
pool = ConnectionPool(
    DSN,
    min_size=2,
    max_size=20,
    max_lifetime=60,
    check=ConnectionPool.check_connection,
    open=False,
)


def open_pool():
    pool.open(wait=True, timeout=30)


def close_pool():
    pool.close()


# SQLSTATE 40001: serialization failure (CockroachDB asks you to retry).
# Connection-level errors happen when a node dies mid-request.
RETRYABLE = (
    errors.SerializationFailure,
    psycopg.OperationalError,
    psycopg.InterfaceError,
)


def run_transaction(fn, max_retries=8, base_delay=0.05, max_delay=2.0):
    """
    Run fn(conn) inside a transaction, retrying on retryable errors.

    fn must be safe to run more than once: it gets a fresh transaction each
    attempt, and nothing from a failed attempt is kept.

    Example:
        def send(conn):
            conn.execute("INSERT INTO messages ... VALUES (%s, %s)", (a, b))
        run_transaction(send)
    """
    attempt = 0
    while True:
        try:
            with pool.connection() as conn:
                with conn.transaction():
                    return fn(conn)
        except RETRYABLE as e:
            attempt += 1
            kind = "serialization" if isinstance(e, errors.SerializationFailure) else "connection"
            if attempt > max_retries:
                log.error("giving up after %d retries kind=%s error=%s", max_retries, kind, e)
                raise
            log.warning(
                "retry %d/%d kind=%s sqlstate=%s error=%s",
                attempt, max_retries, kind, getattr(e, "sqlstate", None), type(e).__name__,
            )
            # Exponential backoff with full jitter
            delay = min(max_delay, base_delay * (2 ** attempt))
            time.sleep(random.uniform(0, delay))
        # Any other exception (constraint violation, bad SQL) is a real bug:
        # let it propagate.

def list_accounts():
    def q(conn):
        return conn.execute(
            "SELECT account_number, holder_name, balance FROM accounts ORDER BY account_number"
        ).fetchall()
    return run_transaction(q)

def get_account(account_number):
    def q(conn):
        return conn.execute(
            "SELECT account_number, holder_name, balance FROM accounts WHERE account_number = %s",
            (account_number,),
        ).fetchone()
    return run_transaction(q)


def transfer(sender, receiver, amount, idempotency_key):
    amount = Decimal(str(amount))
    if amount <= 0:
        raise ValueError("amount must be positive")
    if sender == receiver:
        raise ValueError("cannot transfer to the same account")
    def q(conn):
        inserted = conn.execute(
            "INSERT INTO idempotency_keys (request_key, operation) "
            "VALUES (%s, 'transfer') "
            "ON CONFLICT (request_key) DO NOTHING RETURNING request_key",
            (idempotency_key,),
        ).fetchone()
        if inserted is None:
            return {"status": "duplicate"}

        rows = conn.execute(
            "SELECT account_number, balance FROM accounts WHERE account_number IN (%s, %s)",
            (sender, receiver),
        ).fetchall()
        if len(rows) != 2:
            raise ValueError("account not found")

        balances = {row[0]: row[1] for row in rows}
        if balances[sender] < amount:
            raise ValueError("insufficient funds")

        conn.execute(
            "UPDATE accounts SET balance = balance - %s WHERE account_number = %s",
            (amount, sender),
        )
        conn.execute(
            "UPDATE accounts SET balance = balance + %s WHERE account_number = %s",
            (amount, receiver),
        )
        conn.execute(
            "INSERT INTO transfers (sender_account_id, receiver_account_id, amount) "
            "SELECT s.id, r.id, %s FROM accounts s, accounts r "
            "WHERE s.account_number = %s AND r.account_number = %s",
            (amount, sender, receiver),
        )
        return {"status": "ok"}
    return run_transaction(q)


if __name__ == "__main__":
    open_pool()
    logging.basicConfig(level=logging.INFO)
    try:
        key = str(uuid.uuid4())
        print("--- transfer first time ---")
        print(transfer("1000000001", "1000000002", 100, key))
        print(get_account("1000000001"))
        print(get_account("1000000002"))
        print("--- same transfer again ---")
        print(transfer("1000000001", "1000000002", 100, key))
        print(get_account("1000000001"))
        print(get_account("1000000002"))
        print("--- bad amount ---")
        try:
            transfer("1000000001", "1000000002", -50, str(uuid.uuid4()))
            print("ACCEPTED - BAD")
        except ValueError as e:
            print("rejected - good:", e)
    finally:
        close_pool()