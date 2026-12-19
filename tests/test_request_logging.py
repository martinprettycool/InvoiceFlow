import json
import subprocess
import sys

import pytest

def read_event(caplog):
    record, = [r for r in caplog.records if r.name == "invoiceflow.request"]
    caplog.clear()
    event = json.loads(record.getMessage())
    assert event["duration_ms"] >= 0
    assert event["request_id"]
    return event


def test_completed_requests(client, caplog):
    request_ids = set()
    for _ in range(2):
        response = client.get("/health")
        event = read_event(caplog)
        assert event["event"] == "request_completed"
        assert event["method"] == "GET"
        assert event["path"] == "/health"
        assert event["status_code"] == response.status_code == 200
        assert event["request_id"] == response.headers["X-Request-ID"]
        request_ids.add(event["request_id"])
    assert len(request_ids) == 2


def test_handled_error_omits_sensitive_input(client, caplog):
    response = client.post(
        "/private-customer?token=secret-query",
        headers={"Authorization": "Bearer secret-credential"},
        json={"invoice": "private-invoice", "amount": "12345.67"},
    )
    event = read_event(caplog)
    assert event == {
        "event": "request_completed",
        "method": "POST",
        "path": "<unmatched>",
        "status_code": 404,
        "request_id": response.headers["X-Request-ID"],
        "duration_ms": event["duration_ms"],
    }
    assert response.status_code == 404


def test_unexpected_exception(client, monkeypatch, caplog):
    error = RuntimeError("sensitive\nfinancial details")

    def fail(session, invoices):
        raise error

    monkeypatch.setattr("invoiceflow.main.process_batch", fail)
    with pytest.raises(RuntimeError) as caught:
        client.post("/invoices/process", json={"invoices": []})
    assert caught.value is error
    event = read_event(caplog)
    assert event == {
        "event": "request_failed",
        "method": "POST",
        "path": "/invoices/process",
        "error_type": "RuntimeError",
        "request_id": event["request_id"],
        "duration_ms": event["duration_ms"],
    }


def test_uvicorn_request_output():
    # A fresh process exercises the real stdout handler without pytest capture.
    script = """
from fastapi.testclient import TestClient
from uvicorn import Config

config = Config("invoiceflow.main:app", access_log=False)
config.load()
response = TestClient(config.loaded_app).get("/health")
assert response.status_code == 200
"""
    result = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, check=True,
    )
    line, = result.stdout.splitlines()
    assert json.loads(line)["event"] == "request_completed"
    assert "request_completed" not in result.stderr
