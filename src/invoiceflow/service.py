from sqlalchemy.orm import Session
from invoiceflow.models import InvoiceRecord
from invoiceflow.exceptions import InvoiceConflictError

from invoiceflow.processor import (
    filter_invoices,
    summarize_invoices
)
from invoiceflow.repository import insert_invoices, get_invoices_by_ids

def process_batch(session: Session, invoices: list[dict]) -> dict:
    approved = filter_invoices(invoices)
    with session.begin():
        processed = insert_invoices(session, approved)
        skiped_invoices_ids = identify_skipped_invoices(approved, processed)
        if skiped_invoices_ids:
            stored = get_invoices_by_ids(session, skiped_invoices_ids)
            retrieved_ids = {invoice.invoice_id for invoice in stored}
            if retrieved_ids != skiped_invoices_ids:
                raise RuntimeError("Retrieved invoice IDs do not match skipped invoice IDs")
            validate_stored_invoices(approved, stored)
            
        summary = summarize_invoices(processed)
    return summary


def identify_skipped_invoices(approved: list[dict],processed: list[dict]) -> set[str]:
    approved_ids = set()
    for invoice in approved:
        approved_ids.add(invoice["id"])
    processed_ids = set()
    for invoice in processed:
        processed_ids.add(invoice["invoice_id"])

    return approved_ids - processed_ids

def invoices_match(incoming: dict, stored: InvoiceRecord) -> bool:
    return (
        incoming["id"] == stored.invoice_id
        and incoming["customer"] == stored.customer
        and incoming["amount_cents"] == stored.amount_cents
        and incoming["status"] == stored.status
    )

def validate_stored_invoices(approved: list[dict],stored: list[InvoiceRecord]) -> None:
    approved_by_id = {invoice["id"]: invoice for invoice in approved}
    for stored_invoice in stored:
        incoming = approved_by_id[stored_invoice.invoice_id]
        if not invoices_match(incoming, stored_invoice):    
            raise InvoiceConflictError(f"Conflicting invoice: {stored_invoice.invoice_id}")



