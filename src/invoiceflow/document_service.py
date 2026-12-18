from invoiceflow.extractor import InvoiceExtractor
from invoiceflow.extraction_schemas import ExtractedInvoice

def extract_document(text: str, extractor: InvoiceExtractor) -> ExtractedInvoice:
    return extractor.extract(text)