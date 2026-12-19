from fastapi import FastAPI, Depends, HTTPException, Request

from .processor import process_invoices
from .schemas import InvoiceBatch, InvoiceSummary, DocumentRequest
from invoiceflow.database import get_session
from invoiceflow.service import process_batch

from typing import Annotated
from fastapi import Depends
from sqlalchemy.orm import Session
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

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
from invoiceflow.database import engine

import json
import logging
import sys

from time import perf_counter
from uuid import uuid4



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
def health_live() -> dict[str, str]:
    return {"status": "ok"}


logger = logging.getLogger("invoiceflow.request")
logger.setLevel(logging.INFO)
logger.propagate = False
if not logger.handlers:
    logger.addHandler(logging.StreamHandler(sys.stdout))

@app.middleware("http")
async def log_request(request: Request, call_next):
    request_id = uuid4().hex
    start = perf_counter()

    def emit(level, **fields):
        fields.update(
            request_id=request_id,
            method=request.method,
            path=getattr(request.scope.get("route"), "path", "<unmatched>"),
            duration_ms=round((perf_counter() - start) * 1000, 2),
        )
        logger.log(level, json.dumps(fields))

    try:
        response = await call_next(request)
    except Exception as exc:
        emit(logging.ERROR, event="request_failed", error_type=type(exc).__name__)
        raise

    emit(logging.INFO, event="request_completed", status_code=response.status_code)
    response.headers["X-Request-ID"] = request_id
    return response


@app.get("/health/ready")
def health_ready() -> dict[str, str]:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail='Database unavailable'
        ) from None
    return {"status" : "ready"}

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
