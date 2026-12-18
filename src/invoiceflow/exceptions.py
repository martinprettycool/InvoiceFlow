class InvoiceConflictError(Exception):
    pass


class DocumentValidationError(ValueError):
    pass


class ExtractorResponseError(RuntimeError):
    pass


class ExtractorUnavailableError(RuntimeError):
    pass
