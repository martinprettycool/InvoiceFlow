import os

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine
from collections.abc import Iterator
from sqlalchemy.orm import Session, sessionmaker

load_dotenv()

database_url = URL.create(
    drivername="postgresql+psycopg",
    username="invoiceflow",
    password=os.environ["POSTGRES_PASSWORD"],
    host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
    port=int(os.getenv("POSTGRES_PORT", "5433")),
    database=os.getenv("POSTGRES_DB", "invoiceflow")
)

engine = create_engine(database_url)

SessionLocal = sessionmaker(bind=engine)

def get_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session