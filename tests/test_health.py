from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from invoiceflow.main import app


@pytest.fixture
def unavailable_engine(monkeypatch):
    engine = Mock()
    engine.connect.side_effect = SQLAlchemyError("Connection failed")
    monkeypatch.setattr("invoiceflow.main.engine", engine)
    return engine


@pytest.fixture
def offline_client(unavailable_engine, mock_gemini_extractor):
    with TestClient(app) as client:
        yield client


def test_liveness_without_database(offline_client, unavailable_engine):
    response = offline_client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    unavailable_engine.connect.assert_not_called()


def test_readiness_with_postgres(client):
    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_readiness_on_connection_failure(offline_client, unavailable_engine):
    response = offline_client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}
    unavailable_engine.connect.assert_called_once_with()
