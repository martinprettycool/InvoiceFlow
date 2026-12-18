from sqlalchemy.orm import Session
from sqlalchemy.dialects.postgresql import insert

from invoiceflow.models import InvoiceRecord
from sqlalchemy import select 



def insert_invoices(session: Session, invoices: list[dict]) -> list[dict]:
    if not invoices:
        return []
    records = []
    for invoice in invoices:
        records.append({
            "invoice_id": invoice["id"],
            "customer": invoice["customer"],
            "amount_cents": invoice["amount_cents"],
            "status": invoice["status"]
        })
    statement = (
        insert(InvoiceRecord)
        .values(records)
        .on_conflict_do_nothing(
            index_elements=[InvoiceRecord.invoice_id]
        )
        .returning(
            InvoiceRecord.invoice_id,
            InvoiceRecord.customer,
            InvoiceRecord.amount_cents
        )
    )
    result = session.execute(statement)
    return [dict(row) for row in result.mappings().all() ]

def get_invoices_by_ids(session: Session, invoice_ids: set[str]) -> list[InvoiceRecord]:

    if not invoice_ids:
        return []

    stmt = select(InvoiceRecord).where(InvoiceRecord.invoice_id.in_(invoice_ids))
    return list(session.scalars(stmt).all())


