from invoiceflow.schemas import Invoice
from sqlalchemy.orm import Session

from invoiceflow.exceptions import DocumentValidationError, ExtractorResponseError
from invoiceflow.extraction_validator import validate_document_amount, validate_extraction
from invoiceflow.service import process_batch
from invoiceflow.extractor import InvoiceExtractor
from invoiceflow.document_service import extract_document


def process_document(session: Session, text: str, extractor: InvoiceExtractor) -> dict:
    result = extract_document(text, extractor)
    invoice = validate_extraction(result)
    verify_source(text, invoice)
    invoices = [invoice.model_dump()]
    return process_batch(session, invoices)


def verify_source(text: str, invoice: Invoice) -> None:
    verify_amount(text, invoice)
    verify_id(text, invoice)
    verify_customer(text, invoice)
    verify_status(text, invoice)
        
def verify_amount(text: str, invoice: Invoice) -> None:
    total = extract_source_field(text, "Total")
    if not total.startswith("$"):
        raise DocumentValidationError("Missing currency symbol")

    total_in_cents = validate_document_amount(total.removeprefix("$"))

    if total_in_cents != invoice.amount_cents:
        raise ExtractorResponseError("Extracted amount does not match source total")

def verify_id(text: str, invoice: Invoice) -> None:
    result = extract_source_field(text, "Invoice")
    if result != invoice.id:
        raise ExtractorResponseError("Extracted id does not match source id")

def verify_customer(text: str, invoice: Invoice) -> None:
    result = extract_source_field(text, "Customer")
    if result != invoice.customer:
        raise ExtractorResponseError("Extracted customer does not match source customer")
    
def verify_status(text: str, invoice: Invoice) -> None:
    result = extract_source_field(text, "Payment status")
    status = result.lower()
    if status not in ("paid", "unpaid"):
        raise DocumentValidationError("Invalid source payment status")
    if status != invoice.status:
        raise ExtractorResponseError("Extracted status does not match source status")


def extract_source_field(text: str, field: str) -> str:
    results = []
    for line in text.splitlines():
        label, separator, value = line.partition(":")
        if label == field and separator:
            results.append(value.strip())
            
    if len(results) != 1:
        raise DocumentValidationError(f"Missing or ambiguous field: {field}")
    
    if not results[0]:
        raise DocumentValidationError(f"Empty field: {field}")
    
    return results[0]
    
