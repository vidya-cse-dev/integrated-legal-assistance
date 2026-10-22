
from sqlalchemy import inspect

from app.db.database import engine


if __name__ == "__main__":
    inspector = inspect(engine)
    tables = inspector.get_table_names()

    if tables:
        print("Existing tables:")
        for table in tables:
            print(f"- {table}")
    else:
        print("The database has no tables yet.")
