
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import declarative_base, sessionmaker

# Load the project's root .env file
PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env")

DB_HOST = os.getenv("DB_HOST")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_NAME = os.getenv("DB_NAME")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_SSL_REQUIRED = os.getenv("DB_SSL_REQUIRED", "false").lower() == "true"

CA_CERT = PROJECT_ROOT / "database" / "certs" / "ca.pem"

if not all([DB_HOST, DB_NAME, DB_USER]) or DB_PASSWORD is None:
    raise RuntimeError("Database settings are missing from the root .env file.")

DATABASE_URL = URL.create(
    drivername="mysql+pymysql",
    username=DB_USER,
    password=DB_PASSWORD,
    host=DB_HOST,
    port=DB_PORT,
    database=DB_NAME,
)

connect_args = {}

if DB_SSL_REQUIRED:
    if not CA_CERT.is_file():
        raise FileNotFoundError(f"MySQL CA certificate not found: {CA_CERT}")

    connect_args["ssl"] = {
        "ca": str(CA_CERT),
        "check_hostname": True,
    }

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
