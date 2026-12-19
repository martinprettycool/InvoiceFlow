from contextlib import nullcontext
from unittest.mock import Mock
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from invoiceflow.database import database_url, get_session
from invoiceflow.gemini_extractor import GeminiExtractor
from invoiceflow.main import app

@pytest.fixture
def clean_database(test_engine):

    # Independent connections share a fresh copy of the migrated table.
    schema = f"test_{uuid4().hex}"
    with test_engine.begin() as connection:
        connection.execute(text(f"CREATE SCHEMA {schema}"))
        connection.execute(text(f"CREATE TABLE {schema}.invoices (LIKE public.invoices INCLUDING ALL)"))

    try:
        yield test_engine.execution_options(schema_translate_map={None: schema})
    finally:
        with test_engine.begin() as connection:
            connection.execute(text(f"DROP TABLE {schema}.invoices"))
            connection.execute(text(f"DROP SCHEMA {schema}"))


@pytest.fixture
def gemini_client():
    return Mock()


@pytest.fixture
def mock_gemini_extractor(monkeypatch, gemini_client):
    monkeypatch.setattr(
        "invoiceflow.main.open_gemini_extractor",
        lambda: nullcontext(GeminiExtractor(gemini_client, model="test")),
    )


@pytest.fixture
def client(test_session_factory, clean_database, monkeypatch, mock_gemini_extractor):
    monkeypatch.setattr("invoiceflow.main.engine", clean_database)

    def override_get_session():
        with test_session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session

    try:
        with TestClient(app) as test_client:
            yield test_client

    finally:
        app.dependency_overrides.pop(get_session, None)

@pytest.fixture
def make_invoice():
    def factory(invoice_id="INV-001", customer="Acme", amount_cents=150000, status="paid"):
        return {
            "id" : invoice_id,
            "customer" : customer,
            "amount_cents" : amount_cents,
            "status" : status 
        }
    return factory

@pytest.fixture(scope="session")
def test_engine():

    test_url = database_url.set(
        host="127.0.0.1",
        port=5434,
        database="invoiceflow_test"
    )

    engine = create_engine(test_url)

    try:
        with engine.connect() as connection:
            current_db = connection.scalar(
                text("SELECT current_database()")
            )

            if current_db != "invoiceflow_test":
                raise RuntimeError("Unsafe testing database")

        yield engine

    finally:
        engine.dispose()

#RETURN A FACTORY NOT A SINGLES SESSION
@pytest.fixture
def test_session_factory(clean_database):
    return sessionmaker(bind=clean_database)
#RETURN A SINGLE TEST SESSION 
@pytest.fixture
def db_session(test_session_factory, clean_database):
    with test_session_factory() as session:
        yield session

