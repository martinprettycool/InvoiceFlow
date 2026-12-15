import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from invoiceflow.database import database_url, get_session
from invoiceflow.main import app

@pytest.fixture
def clean_database(test_engine):

    def reset_database():
        with test_engine.begin() as connection:
            connection.execute(
                text("TRUNCATE TABLE invoices RESTART IDENTITY")
            )

    reset_database()

    try:
        yield
    finally:
        reset_database()

@pytest.fixture
def client(test_session_factory, clean_database):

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
    def factory(invoice_id = "INV-001", customer = "Acme", amount= 1500, status = "paid"):
        return {
            "id" : invoice_id,
            "customer" : customer,
            "amount" : amount,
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
@pytest.fixture(scope="session")
def test_session_factory(test_engine):
    return sessionmaker(bind=test_engine)
#RETURN A SINGLE TEST SESSION 
@pytest.fixture
def db_session(test_session_factory, clean_database):
    with test_session_factory() as session:
        yield session

