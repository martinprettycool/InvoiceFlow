from fastapi import FastAPI, Depends, HTTPException

from .processor import process_invoices
from .schemas import InvoiceBatch, InvoiceSummary
from invoiceflow.database import get_session
from invoiceflow.service import process_batch

from typing import Annotated
from fastapi import Depends
from sqlalchemy.orm import Session

from invoiceflow.exceptions import InvoiceConflictError


SessionDep = Annotated[Session, Depends(get_session)]

app = FastAPI()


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
