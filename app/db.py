"""Small database helpers shared by the app and setup command."""

import os

import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv

load_dotenv()


def database_url() -> str:
    """Return the configured PostgreSQL URL or explain how to set it."""
    value = os.getenv("DATABASE_URL")
    if not value:
        raise RuntimeError("DATABASE_URL is missing. Copy .env.example to .env and set it.")
    return value


def connect():
    """Open a psycopg 3 connection using the configured URL."""
    return psycopg.connect(database_url(), row_factory=dict_row)
