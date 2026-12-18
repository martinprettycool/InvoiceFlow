from fastapi import FastAPI, Depends, HTTPException, Request

from .processor import process_invoices
from .schemas import InvoiceBatch, InvoiceSummary, DocumentRequest
from invoiceflow.database import get_session
from invoiceflow.service import process_batch

from typing import Annotated
from fastapi import Depends
from sqlalchemy.orm import Session

from invoiceflow.exceptions import (
    DocumentValidationError,
    ExtractorResponseError,
    ExtractorUnavailableError,
    InvoiceConflictError,
)

from contextlib import asynccontextmanager
from invoiceflow.gemini_extractor import open_gemini_extractor
from invoiceflow.extractor import InvoiceExtractor
from invoiceflow.source_verifier import process_document


@asynccontextmanager
async def lifespan(app: FastAPI):
    with open_gemini_extractor() as extractor:
        app.state.extractor = extractor
        yield

def get_extractor(request: Request) -> InvoiceExtractor:
    return request.app.state.extractor

SessionDep = Annotated[Session, Depends(get_session)]
ExtractorDep = Annotated[InvoiceExtractor, Depends(get_extractor)]

app = FastAPI(lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/invoices/process", response_model=InvoiceSummary)
def process_invoice_batch(batch: InvoiceBatch, session : SessionDep) -> dict:
    invoices = batch.model_dump()["invoices"]
    try:
        return process_batch(session, invoices)
    except InvoiceConflictError as exc:
        raise HTTPException(409, detail=str(exc)) from exc

@app.post("/documents/process", response_model=InvoiceSummary)
def process_invoice_document(payload: DocumentRequest, session: SessionDep, extractor: ExtractorDep):
    try:
        return process_document(session, payload.text, extractor)
    except InvoiceConflictError as exc:
        raise HTTPException(409, detail="Invoice conflicts with an existing invoice") from exc
    except DocumentValidationError as exc:
        raise HTTPException(
            422, detail="Document must contain one complete, paid invoice with a positive total"
        ) from exc
    except ExtractorResponseError as exc:
        raise HTTPException(502, detail="Extraction service returned invalid invoice data") from exc
    except ExtractorUnavailableError as exc:
        raise HTTPException(503, detail="Extraction service temporarily unavailable") from exc
