
import os
import tempfile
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
DB_CA_CERT = os.getenv("DB_CA_CERT", "")
DB_CA_CERT_PATH = os.getenv("DB_CA_CERT_PATH", "")

CA_CERT = PROJECT_ROOT / "database" / "certs" / "ca.pem"

if not all([DB_HOST, DB_NAME, DB_USER, DB_PASSWORD]):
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
    if DB_CA_CERT:
        cert_path = Path(tempfile.gettempdir()) / "nyayamarga-db-ca.pem"
        cert_path.write_text(DB_CA_CERT, encoding="utf-8")
    elif DB_CA_CERT_PATH:
        cert_path = Path(DB_CA_CERT_PATH)
    else:
        cert_path = CA_CERT
    if not cert_path.is_file():
        raise FileNotFoundError(f"MySQL CA certificate not found: {cert_path}")

    connect_args["ssl"] = {
        "ca": str(cert_path),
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
