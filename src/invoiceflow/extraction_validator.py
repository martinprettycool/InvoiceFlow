from invoiceflow.exceptions import DocumentValidationError
from invoiceflow.extraction_schemas import ExtractedInvoice
from invoiceflow.schemas import Invoice
from invoiceflow.money import to_cents


def validate_document_amount(amount: str) -> int:
    try:
        amount_cents = to_cents(amount)
    except ValueError as exc:
        raise DocumentValidationError(str(exc)) from exc

    if amount_cents <= 0:
        raise DocumentValidationError("Invoice amount must be positive")
    return amount_cents


def validate_extraction(extracted: ExtractedInvoice) -> Invoice:
    if extracted.id is None or not extracted.id.strip():
        raise DocumentValidationError("Missing or empty invoice ID")
    if extracted.customer is None or not extracted.customer.strip():
        raise DocumentValidationError("Missing or empty customer")
    if extracted.amount is None:
        raise DocumentValidationError("Missing invoice amount")
    if extracted.status != "paid":
        raise DocumentValidationError("Invoice payment status must be paid")

    amount_cents = validate_document_amount(extracted.amount)

    return Invoice(id=extracted.id, customer=extracted.customer, amount_cents=amount_cents, status=extracted.status)
