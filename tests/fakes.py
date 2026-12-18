from invoiceflow.extraction_schemas import ExtractedInvoice
class FakeExtractor:
    def __init__(self, response : ExtractedInvoice) -> None:
        self.response = response

    def extract(self, text: str) ->  ExtractedInvoice:
        return self.response
