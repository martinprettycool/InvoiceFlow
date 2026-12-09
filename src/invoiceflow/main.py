from fastapi import FastAPI

from .processor import process_invoices
from .schemas import InvoiceBatch, InvoiceSummary

app = FastAPI()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/invoices/process", response_model=InvoiceSummary)
def process_invoice_batch(batch: InvoiceBatch):
    return process_invoices(batch.model_dump()["invoices"])
