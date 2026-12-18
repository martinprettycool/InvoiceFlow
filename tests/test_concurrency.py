from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from invoiceflow import service
from invoiceflow.models import InvoiceRecord

from queue import Queue
from time import monotonic, sleep

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from invoiceflow.repository import insert_invoices
from invoiceflow.exceptions import InvoiceConflictError
from invoiceflow.service import process_batch
import pytest

def polling(session : Session, pid_a : int, pid_b : int, timeout : float = 10.0) -> bool:
    dead_line = monotonic() + timeout
    stmt = text("SELECT pg_blocking_pids(:pid)")
    while monotonic() < dead_line:
        blockers = session.scalar(stmt, {"pid" : pid_b})
        if pid_a in blockers:
            return True 
        sleep(0.05)
    return False


def test_concurrent_duplicate_invoices(test_session_factory, clean_database, make_invoice):
    invoice = make_invoice()
    barrier = Barrier(2, timeout=5)

    def worker(invoice):
        with test_session_factory() as session:
            barrier.wait()
            return service.process_batch(session, [invoice])

    with ThreadPoolExecutor(max_workers=2) as executor:

        future_a = executor.submit(worker, invoice)
        future_b = executor.submit(worker, invoice)

        result_a = future_a.result()
        result_b = future_b.result()

    # Assert: verify both financial summaries
    results = sorted(
        [result_a, result_b],
        key=lambda summary: summary["processed_count"]
    )

    loser_expected = {
        "customers_cents" : {},
        "total_revenue_cents": 0,
        "processed_count" : 0
    }
    winner_expected = {
        "customers_cents" : {
            "Acme" : 150000
        },
        "total_revenue_cents": 150000,
        "processed_count" : 1
    }
    assert results[0] == loser_expected
    assert results[1] == winner_expected

    with test_session_factory() as verification_session:
        stored = verification_session.scalars(select(InvoiceRecord)).one()
    
        assert stored.invoice_id == invoice["id"]
        assert stored.customer == invoice["customer"]
        assert stored.amount_cents == invoice["amount_cents"]
        assert stored.status == invoice["status"]

def test_duplicate_insert_waits_for_commit(test_session_factory, clean_database, make_invoice):
    invoice =  make_invoice()
    pid_queue = Queue()
    def worker():
        with test_session_factory() as session_b:
            with session_b.begin():
                session_b.execute(text("SET LOCAL statement_timeout = '20s'"))
                stmt = text("SELECT pg_backend_pid()")
                pid_b = session_b.scalar(stmt)
                pid_queue.put(pid_b)
                return insert_invoices(session_b, [invoice])
            
    with ThreadPoolExecutor(max_workers=1) as executor:
        with test_session_factory() as session_a:
            with session_a.begin():
                result = insert_invoices(session_a,[invoice])
                expected = [{
                    "invoice_id" : "INV-001",
                    "customer" : "Acme",
                    "amount_cents" : 150000
                }]
                assert result == expected
                stmt = text("SELECT pg_backend_pid()")
                pid_a = session_a.scalar(stmt)
                future_b = executor.submit(worker)
                pid_b = pid_queue.get(timeout=5)
                assert pid_b != pid_a
                blocking_detected = polling(session_a, pid_a, pid_b)
                assert blocking_detected, "Session B was not blocked by Session A"
        assert future_b.result(timeout=5) == []
    

    with test_session_factory() as verification_session:
        stored = verification_session.scalars(select(InvoiceRecord)).one()
        assert stored.invoice_id == invoice["id"]
        assert stored.customer == invoice["customer"]
        assert stored.amount_cents == invoice["amount_cents"]
        assert stored.status == invoice["status"]

def test_duplicate_insert_waits_for_rollback(test_session_factory, clean_database, make_invoice):
    invoice_a = make_invoice(amount_cents=150000)
    invoice_b = make_invoice(amount_cents=300000)
    pid_queue = Queue()

    def worker(invoice_b):
        with test_session_factory() as session_b:
            with session_b.begin():
                session_b.execute(text("SET LOCAL statement_timeout = '20s'"))
                stmt = text("SELECT pg_backend_pid()")
                pid_b = session_b.scalar(stmt)
                pid_queue.put(pid_b)
                return insert_invoices(session_b, [invoice_b])
    
            
    with ThreadPoolExecutor(max_workers=1) as executor:
        with test_session_factory() as session_a:
            with pytest.raises(RuntimeError, match="Simulated transaction failure"):
                with session_a.begin():
                    result = insert_invoices(session_a,[invoice_a])
                    expected = [{
                        "invoice_id" : "INV-001",
                        "customer" : "Acme",
                        "amount_cents" : 150000
                    }]
                    assert result == expected
                    stmt = text("SELECT pg_backend_pid()")
                    pid_a = session_a.scalar(stmt)
                    future_b = executor.submit(worker, invoice_b)
                    pid_b = pid_queue.get(timeout=5)
                    assert pid_b != pid_a
                    blocking_detected = polling(session_a, pid_a, pid_b)
                    assert blocking_detected 
                    raise RuntimeError("Simulated transaction failure")
                
            assert future_b.result(timeout=5)
            
        with test_session_factory() as verification_session:
            stored = verification_session.scalars(select(InvoiceRecord)).one()
            assert stored.invoice_id == invoice_b["id"]
            assert stored.customer == invoice_b["customer"]
            assert stored.amount_cents == invoice_b["amount_cents"]
            assert stored.status == invoice_b["status"]

def test_concurrent_conflicting_invoices(test_session_factory, clean_database, make_invoice):
    invoice_a = make_invoice(amount_cents=150000)
    invoice_b = make_invoice(amount_cents=300000)
    barrier = Barrier(2, timeout=5)

    def worker(invoice):
        with test_session_factory() as session:
            barrier.wait()
            return process_batch(session, [invoice])
    with ThreadPoolExecutor(max_workers= 2) as executor:
        future_a = executor.submit(worker, invoice_a)
        future_b = executor.submit(worker, invoice_b)
        futures = [future_a, future_b]
        successful_results = []
        conflicts = []
        for future in futures:
            try:
                result = future.result(timeout=10)
                successful_results.append(result)
            except InvoiceConflictError as exc:
                conflicts.append(exc)

    assert len(successful_results) == 1
    assert len(conflicts) == 1
    assert "INV-001" in str(conflicts[0])

    winner = successful_results[0]
    assert winner["processed_count"] == 1
    assert winner["total_revenue_cents"] in {150000, 300000}
    assert winner["customers_cents"] == {"Acme": winner["total_revenue_cents"]}

    with test_session_factory() as session:
        persisted = session.scalars(select(InvoiceRecord)).one()
        assert persisted.amount_cents == successful_results[0]["total_revenue_cents"]
        assert persisted.invoice_id == "INV-001"
        assert persisted.customer == "Acme"
        assert persisted.status == "paid"
        assert persisted.amount_cents == winner["total_revenue_cents"]

                

