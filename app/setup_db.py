"""Create the configured database when needed, then install schema and seeds."""

from pathlib import Path
from urllib.parse import urlsplit

import psycopg
from psycopg import sql

from app.db import connect, database_url


def create_database_if_missing() -> None:
    """Create the target database using the same credentials as DATABASE_URL."""
    parts = urlsplit(database_url())
    database_name = parts.path.lstrip("/")
    if not database_name:
        raise RuntimeError("DATABASE_URL must include a database name, such as /roomready.")

    # CREATE DATABASE cannot run inside a transaction, so use an autocommit admin connection.
    admin_url = parts._replace(path="/postgres").geturl()
    with psycopg.connect(admin_url, autocommit=True) as connection:
        exists = connection.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (database_name,)
        ).fetchone()
        if not exists:
            connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database_name)))


def initialize_schema() -> None:
    schema_path = Path(__file__).with_name("schema.sql")
    schema = schema_path.read_text(encoding="utf-8")
    with connect() as connection:
        connection.execute(schema)
        # DO NOTHING keeps a rerun from changing room status after housekeeping updates it.
        connection.execute(
            """
            INSERT INTO rooms (room_number, status)
            VALUES
                (101, 'occupied'), (102, 'ready'),
                (103, 'occupied'), (104, 'ready'),
                (105, 'occupied'), (106, 'ready'),
                (107, 'occupied'), (108, 'ready'),
                (109, 'occupied'), (110, 'ready')
            ON CONFLICT (room_number) DO NOTHING
            """
        )


def main() -> None:
    # Railway's provisioned database already exists; only create one when PostgreSQL
    # explicitly reports that the configured database name is missing.
    try:
        with connect():
            pass
    except psycopg.errors.InvalidCatalogName:
        create_database_if_missing()
    initialize_schema()
    print("RoomReady database and schema are ready.")


if __name__ == "__main__":
    main()
