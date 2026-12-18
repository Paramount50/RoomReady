"""Hotel-local next-arrival operations."""

from datetime import date
from zoneinfo import ZoneInfo
import os

from app.db import connect
from app.guest_requests import RequestNotFound


def set_next_arrival(room_number: int, arrival_date: date) -> dict:
    with connect() as connection:
        room = connection.execute("SELECT id FROM rooms WHERE room_number=%s", (room_number,)).fetchone()
        if not room:
            raise RequestNotFound(f"Room {room_number} was not found.")
        saved = connection.execute(
            """INSERT INTO next_arrivals(room_id,arrival_date) VALUES (%s,%s)
            ON CONFLICT(room_id) DO UPDATE SET arrival_date=EXCLUDED.arrival_date, updated_at=NOW()
            RETURNING arrival_date""", (room["id"], arrival_date)
        ).fetchone()
        return {"room_number": room_number, "arrival_date": saved["arrival_date"],
                "hotel_time_zone": ZoneInfo(os.getenv("HOTEL_TIMEZONE", "UTC")).key}


def clear_next_arrival(room_number: int) -> dict:
    with connect() as connection:
        room = connection.execute(
            "SELECT id FROM rooms WHERE room_number = %s", (room_number,)
        ).fetchone()
        if room is None:
            raise RequestNotFound(f"Room {room_number} was not found.")
        connection.execute(
            "DELETE FROM next_arrivals WHERE room_id = %s", (room["id"],)
        )
        return {"room_number": room_number, "arrival_date": None}
