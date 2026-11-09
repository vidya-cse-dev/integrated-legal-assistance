from sqlalchemy import inspect, text

from app.db.database import engine


def migrate_legal_query_history() -> None:
    inspector = inspect(engine)
    if not inspector.has_table("legal_queries") or not inspector.has_table("auth_users"):
        raise RuntimeError(
            "The existing legal_queries and auth_users tables are required."
        )

    legal_columns = {
        column["name"]: column
        for column in inspector.get_columns("legal_queries")
    }
    required_columns = {
        "id",
        "user_id",
        "question",
        "category",
        "status",
        "created_at",
    }
    if not required_columns.issubset(legal_columns):
        raise RuntimeError(
            "The legal_queries table does not match the expected existing schema."
        )
    user_foreign_key = next(
        (
            foreign_key
            for foreign_key in inspector.get_foreign_keys("legal_queries")
            if foreign_key["constrained_columns"] == ["user_id"]
        ),
        None,
    )
    if (
        user_foreign_key is None
        or user_foreign_key["referred_table"] != "users"
        or user_foreign_key["referred_columns"] != ["id"]
    ):
        raise RuntimeError(
            "The existing user_id foreign key does not match users.id."
        )

    with engine.begin() as connection:
        if "answer" not in legal_columns:
            connection.execute(
                text("ALTER TABLE legal_queries ADD COLUMN answer TEXT NULL AFTER question")
            )
        if not legal_columns["user_id"]["nullable"]:
            connection.execute(
                text("ALTER TABLE legal_queries MODIFY COLUMN user_id INTEGER NULL")
            )
        if "auth_user_id" not in legal_columns:
            connection.execute(
                text(
                    "ALTER TABLE legal_queries "
                    "ADD COLUMN auth_user_id INTEGER NULL AFTER user_id"
                )
            )

    inspector = inspect(engine)
    foreign_keys = inspector.get_foreign_keys("legal_queries")
    auth_user_foreign_key = next(
        (
            foreign_key
            for foreign_key in foreign_keys
            if foreign_key["constrained_columns"] == ["auth_user_id"]
        ),
        None,
    )
    if auth_user_foreign_key is None:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "ALTER TABLE legal_queries "
                    "ADD CONSTRAINT fk_legal_queries_auth_user "
                    "FOREIGN KEY (auth_user_id) REFERENCES auth_users (id)"
                )
            )
    elif (
        auth_user_foreign_key["referred_table"] != "auth_users"
        or auth_user_foreign_key["referred_columns"] != ["id"]
    ):
        raise RuntimeError(
            "The existing auth_user_id foreign key does not match auth_users.id."
        )

    index_names = {
        index["name"] for index in inspector.get_indexes("legal_queries")
    }
    if "ix_legal_queries_auth_user_created" not in index_names:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "CREATE INDEX ix_legal_queries_auth_user_created "
                    "ON legal_queries (auth_user_id, created_at)"
                )
            )


if __name__ == "__main__":
    migrate_legal_query_history()
