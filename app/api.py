"""
FastAPI REST API for the Simple Banking Transfer System (Task 4).

Integrates with Person 3's reliability layer (app/db.py) for:
  - psycopg3 connection pooling via HAProxy (localhost:26257 -> bankdb)
  - Automatic transaction retries on SQLSTATE 40001 (SerializationFailure)
    and connection failover (OperationalError / InterfaceError)
  - Atomic idempotency via the Idempotency-Key HTTP header
"""
from contextlib import asynccontextmanager
from datetime import datetime
from decimal import Decimal
import logging
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Path, Response, status
from fastapi.responses import JSONResponse
import psycopg
from psycopg import errors
from psycopg_pool import PoolTimeout
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

try:
    from app import db
except ImportError:  # pragma: no cover - fallback if run from inside app/
    import db  # type: ignore[no-redef]

log = logging.getLogger("bank.api")


def _quantize_cents(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"))


NonNegativeMoney = Annotated[
    Decimal,
    Field(ge=Decimal("0.00"), allow_inf_nan=False, max_digits=19, decimal_places=2),
    AfterValidator(_quantize_cents),
]

PositiveMoney = Annotated[
    Decimal,
    Field(gt=Decimal("0.00"), allow_inf_nan=False, max_digits=19, decimal_places=2),
    AfterValidator(_quantize_cents),
]

MoneyOut = Annotated[Decimal, AfterValidator(_quantize_cents)]


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------


class HealthResponse(BaseModel):
    status: Literal["ok"]
    database: str
    gateway_node: int | str


class AccountResponse(BaseModel):
    account_number: str
    holder_name: str
    balance: MoneyOut


class CreateAccountRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    account_number: str = Field(..., min_length=1, description="Unique account number")
    holder_name: str = Field(..., min_length=1, description="Account holder full name")
    initial_balance: NonNegativeMoney = Field(
        default=Decimal("0.00"),
        description="Opening account balance (>= 0.00)",
    )


class CreateAccountResponse(BaseModel):
    status: Literal["created", "duplicate"]
    account_number: str
    holder_name: str | None = None
    balance: MoneyOut | None = None
    created_at: datetime | None = None


class CreateTransferRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    sender_account_number: str = Field(..., min_length=1)
    receiver_account_number: str = Field(..., min_length=1)
    amount: PositiveMoney

    @model_validator(mode="after")
    def validate_distinct_accounts(self) -> "CreateTransferRequest":
        if self.sender_account_number == self.receiver_account_number:
            raise ValueError(
                "sender_account_number and receiver_account_number must be different"
            )
        return self


class TransferResponse(BaseModel):
    status: Literal["ok", "duplicate"]
    idempotency_key: str
    sender_account_number: str
    receiver_account_number: str
    amount: MoneyOut


class TransferHistoryItem(BaseModel):
    id: str
    sender_account_number: str
    receiver_account_number: str
    amount: MoneyOut
    status: str
    created_at: datetime


# ---------------------------------------------------------------------------
# App Lifespan & Exception Handlers
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.open_pool()
    try:
        yield
    finally:
        db.close_pool()


app = FastAPI(
    title="Simple Banking Transfer System API",
    description=(
        "Distributed banking REST API backed by a 3-node CockroachDB v23.1 cluster, "
        "HAProxy load balancer, and psycopg3 connection pooling."
    ),
    version="1.0.0",
    lifespan=lifespan,
)


@app.exception_handler(PoolTimeout)
def handle_pool_timeout(_request, exc: PoolTimeout) -> JSONResponse:
    log.error("Database connection pool timeout: %s", exc)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": "Database connection pool timed out; cluster unavailable."},
    )


@app.exception_handler(psycopg.Error)
def handle_psycopg_error(_request, exc: psycopg.Error) -> JSONResponse:
    log.error("Unhandled database error (%s): %s", type(exc).__name__, exc)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "detail": f"Database service unavailable ({type(exc).__name__})."
        },
    )


def require_idempotency_key(
    idempotency_key: Annotated[
        str,
        Header(
            alias="Idempotency-Key",
            min_length=1,
            description="Unique client-generated key guaranteeing idempotent execution.",
        ),
    ],
) -> str:
    cleaned = idempotency_key.strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key header must not be empty or whitespace.",
        )
    return cleaned


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@app.get(
    "/health",
    response_model=HealthResponse,
    summary="Check API and CockroachDB cluster health",
)
def health_check() -> HealthResponse:
    try:
        def q(conn):
            return conn.execute(
                "SELECT 1, current_setting('node_id'), current_database()"
            ).fetchone()

        row = db.run_transaction(q, max_retries=2)
    except (psycopg.Error, PoolTimeout, OSError) as exc:
        log.error("Health check failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database cluster is unreachable.",
        ) from exc

    raw_node = row[1]
    gateway_node: int | str = int(raw_node) if str(raw_node).isdigit() else str(raw_node)
    return HealthResponse(
        status="ok",
        database=str(row[2]),
        gateway_node=gateway_node,
    )


@app.get(
    "/accounts",
    response_model=list[AccountResponse],
    summary="List all bank accounts",
)
def list_accounts() -> list[AccountResponse]:
    rows = db.list_accounts()
    return [
        AccountResponse(
            account_number=row[0],
            holder_name=row[1],
            balance=row[2],
        )
        for row in rows
    ]


@app.get(
    "/accounts/{account_number}",
    response_model=AccountResponse,
    summary="Get account details and balance",
)
def get_account(
    account_number: Annotated[str, Path(min_length=1)],
) -> AccountResponse:
    row = db.get_account(account_number)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Account '{account_number}' not found.",
        )
    return AccountResponse(
        account_number=row[0],
        holder_name=row[1],
        balance=row[2],
    )


@app.post(
    "/accounts",
    response_model=CreateAccountResponse,
    response_model_exclude_none=True,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new bank account (idempotent)",
)
def create_account(
    payload: CreateAccountRequest,
    response: Response,
    idempotency_key: Annotated[str, Depends(require_idempotency_key)],
) -> CreateAccountResponse:
    def txn(conn):
        inserted_key = conn.execute(
            "INSERT INTO idempotency_keys (request_key, operation) "
            "VALUES (%s, 'create_account') "
            "ON CONFLICT (request_key) DO NOTHING RETURNING id",
            (idempotency_key,),
        ).fetchone()
        if inserted_key is None:
            existing = conn.execute(
                "SELECT account_number, holder_name, balance, created_at "
                "FROM accounts WHERE account_number = %s",
                (payload.account_number,),
            ).fetchone()
            return ("duplicate", existing)

        created = conn.execute(
            "INSERT INTO accounts (account_number, holder_name, balance) "
            "VALUES (%s, %s, %s) "
            "RETURNING account_number, holder_name, balance, created_at",
            (payload.account_number, payload.holder_name, payload.initial_balance),
        ).fetchone()
        return ("created", created)

    try:
        outcome, row = db.run_transaction(txn)
    except errors.UniqueViolation as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Account '{payload.account_number}' already exists.",
        ) from exc

    if outcome == "duplicate":
        response.status_code = status.HTTP_200_OK
        if row is not None:
            return CreateAccountResponse(
                status="duplicate",
                account_number=row[0],
                holder_name=row[1],
                balance=row[2],
                created_at=row[3],
            )
        return CreateAccountResponse(
            status="duplicate",
            account_number=payload.account_number,
        )

    response.status_code = status.HTTP_201_CREATED
    return CreateAccountResponse(
        status="created",
        account_number=row[0],
        holder_name=row[1],
        balance=row[2],
        created_at=row[3],
    )


@app.post(
    "/transfers",
    response_model=TransferResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Transfer funds between two accounts (idempotent)",
)
def create_transfer(
    payload: CreateTransferRequest,
    response: Response,
    idempotency_key: Annotated[str, Depends(require_idempotency_key)],
) -> TransferResponse:
    try:
        result = db.transfer(
            payload.sender_account_number,
            payload.receiver_account_number,
            payload.amount,
            idempotency_key,
        )
    except ValueError as exc:
        msg = str(exc)
        if "not found" in msg.lower():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=msg,
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg,
        ) from exc

    if result.get("status") == "duplicate":
        response.status_code = status.HTTP_200_OK
        tx_status: Literal["ok", "duplicate"] = "duplicate"
    else:
        response.status_code = status.HTTP_201_CREATED
        tx_status = "ok"

    return TransferResponse(
        status=tx_status,
        idempotency_key=idempotency_key,
        sender_account_number=payload.sender_account_number,
        receiver_account_number=payload.receiver_account_number,
        amount=payload.amount,
    )


@app.get(
    "/accounts/{account_number}/transfers",
    response_model=list[TransferHistoryItem],
    summary="List transfer history for an account",
)
def get_account_transfers(
    account_number: Annotated[str, Path(min_length=1)],
) -> list[TransferHistoryItem]:
    def txn(conn):
        acct = conn.execute(
            "SELECT id FROM accounts WHERE account_number = %s",
            (account_number,),
        ).fetchone()
        if acct is None:
            return None

        acct_id = acct[0]
        rows = conn.execute(
            "SELECT "
            "    t.id::STRING, "
            "    s.account_number AS sender_account_number, "
            "    r.account_number AS receiver_account_number, "
            "    t.amount, "
            "    t.status, "
            "    t.created_at "
            "FROM transfers t "
            "JOIN accounts s ON s.id = t.sender_account_id "
            "JOIN accounts r ON r.id = t.receiver_account_id "
            "WHERE t.sender_account_id = %s OR t.receiver_account_id = %s "
            "ORDER BY t.created_at DESC",
            (acct_id, acct_id),
        ).fetchall()
        return rows

    rows = db.run_transaction(txn)
    if rows is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Account '{account_number}' not found.",
        )

    return [
        TransferHistoryItem(
            id=row[0],
            sender_account_number=row[1],
            receiver_account_number=row[2],
            amount=row[3],
            status=row[4],
            created_at=row[5],
        )
        for row in rows
    ]
