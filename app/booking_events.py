"""Idempotent booking webhook operations."""

from datetime import datetime

from app.db import connect
from app.guest_requests import RequestConflict, RequestNotFound


def receive_booking_event(event_id: str, event_type: str, room_number: int, occurred_at: datetime) -> dict:
    with connect() as connection:
        room = connection.execute(
            "SELECT id, room_number FROM rooms WHERE room_number = %s FOR UPDATE",
            (room_number,),
        ).fetchone()
        if room is None:
            raise RequestNotFound(f"Room {room_number} was not found.")
        inserted = connection.execute(
            """INSERT INTO booking_events (room_id, event_id, event_type, occurred_at, details)
            VALUES (%s, %s, %s, %s, '{}'::jsonb)
            ON CONFLICT (event_id) DO NOTHING RETURNING id""",
            (room["id"], event_id, event_type, occurred_at),
        ).fetchone()
        if not inserted:
            previous = connection.execute(
                "SELECT rooms.room_number, event_type, occurred_at FROM booking_events JOIN rooms ON rooms.id=booking_events.room_id WHERE event_id=%s",
                (event_id,),
            ).fetchone()
            if (previous["room_number"], previous["event_type"], previous["occurred_at"]) != (room_number, event_type, occurred_at):
                raise RequestConflict("event_id was already used with different event data.")
            return {"event_id": event_id, "duplicate": True, "room_status": None}

        latest = connection.execute(
            "SELECT event_type FROM booking_events WHERE room_id=%s ORDER BY occurred_at DESC, event_id DESC LIMIT 1",
            (room["id"],),
        ).fetchone()
        status = "occupied" if latest["event_type"] == "checkin" else "dirty"
        connection.execute("UPDATE rooms SET status=%s WHERE id=%s", (status, room["id"]))
        if status == "dirty":
            connection.execute(
                """INSERT INTO tasks(room_id,task_type,description) VALUES (%s,'turnover','Room turnover')
                ON CONFLICT (room_id) WHERE task_type='turnover' AND completed=FALSE DO NOTHING""",
                (room["id"],),
            )
        else:
            connection.execute(
                "UPDATE tasks SET completed=TRUE WHERE room_id=%s AND task_type='turnover' AND completed=FALSE",
                (room["id"],),
            )
        return {"event_id": event_id, "duplicate": False, "room_status": status}
