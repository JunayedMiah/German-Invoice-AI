"""step 4: save results in a database. SQLite by default, PostgreSQL by changing DATABASE_URL."""

import json
from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import (
    Column,
    Date,
    DateTime,
    Integer,
    MetaData,
    Numeric,
    String,
    Table,
    Text,
    create_engine,
    insert,
    select,
)

from . import config
from .schema import Invoice


class Status(StrEnum):
    """The only two states an invoice can have. Use these instead of typing the words."""
    
    OK = "ok"
    NEEDS_REVIEW = "needs_review"


def status_for(issues: list[str]) -> Status:
    """The one place that decides: no problems -> OK, otherwise -> NEEDS_REVIEW."""
    return Status.OK if not issues else Status.NEEDS_REVIEW

metadata = MetaData()

invoices = Table(
    "invoices",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("file_name", String(255), nullable=False),
    Column("file_hash", String(64), nullable=False, unique=True),  # same file twice -> rejected,
    Column("invoice_number", String(100)),
    Column("invoice_date", Date),
    Column("seller_name", String(255)),
    Column("seller_vat_id", String(20)),
    Column("iban", String(34)),
    Column("net_amount", Numeric(12, 2)),
    Column("vat_rate", Numeric(5, 2)),
    Column("vat_amount", Numeric(12, 2)),
    Column("gross_amount", Numeric(12, 2)),
    Column("currency", String(3)),
    Column("status", String(20), nullable=False),  # "ok" or "needs_review"
    Column("issues", Text),  # JSON list of problems
    Column("created_at", DateTime(timezone=True), nullable=False),
)


class InvoiceStore:
    def __init__(self, url: str | None = None):
        self.engine = create_engine(url or config.DATABASE_URL)
        metadata.create_all(self.engine)  # create the table if it does not exist yet

    def exists(self, file_hash: str) -> bool:
        query = select(invoices.c.id).where(invoices.c.file_hash == file_hash)
        with self.engine.connect() as conn:
            return conn.execute(query).first() is not None

    def save(self, file_name: str, file_hash: str, invoice: Invoice, issues: list[str]) -> int:
        row = {
            **invoice.model_dump(),
            "file_name": file_name,
            "file_hash": file_hash,
            "status": status_for(issues),
            "issues": json.dumps(issues, ensure_ascii=False),
            "created_at": datetime.now(UTC),
        }
        with self.engine.begin() as conn:  # begin() = commit at the end, rollback on error
            return conn.execute(insert(invoices).values(**row)).inserted_primary_key[0]

    def list_invoices(self, status: Status | None = None) -> list[dict]:
        query = select(invoices).order_by(invoices.c.id.desc())
        if status:
            query = query.where(invoices.c.status == status)

        with self.engine.connect() as conn:
            rows = [dict(r._mapping) for r in conn.execute(query)]
        for r in rows:
            r["issues"] = json.loads(r["issues"])
        return rows
