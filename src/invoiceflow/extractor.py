from typing import Protocol
from invoiceflow.extraction_schemas import ExtractedInvoice

class InvoiceExtractor(Protocol):
    def extract(self, text : str) -> ExtractedInvoice:
        ...
