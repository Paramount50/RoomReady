"""Database operations for room checkout and turnover work."""

from typing import Any
from datetime import datetime
from zoneinfo import ZoneInfo
from uuid import uuid4
import os

from app.db import connect


class RoomNotFound(Exception):
    """Raised when a room number does not exist."""


class TurnoverNotFound(Exception):
    """Raised when a turnover task does not exist."""


class RoomConflict(Exception):
    """Raised when a room or task is not in a state that allows the action."""


def add_room_note(room_number: int, note: str) -> dict[str, Any]:
    with connect() as connection:
        room = connection.execute(
            "SELECT id FROM rooms WHERE room_number = %s", (room_number,)
        ).fetchone()
        if room is None:
            raise RoomNotFound(f"Room {room_number} was not found.")
        saved = connection.execute(
            "INSERT INTO room_notes (room_id, note) VALUES (%s, %s) RETURNING id, note",
            (room["id"], note.strip()),
        ).fetchone()
        return {"room_number": room_number, "note": saved}


def checkin_room(room_number: int) -> dict[str, Any]:
    """Check a guest into a ready room and record it for arrival priority."""
    with connect() as connection:
        room = connection.execute(
            "SELECT id, status FROM rooms WHERE room_number = %s FOR UPDATE",
            (room_number,),
        ).fetchone()
        if room is None:
            raise RoomNotFound(f"Room {room_number} was not found.")
        if room["status"] != "ready":
            raise RoomConflict(f"Room {room_number} must be ready before check-in.")
        connection.execute(
            "INSERT INTO booking_events (room_id, event_id, event_type, occurred_at) "
            "VALUES (%s, %s, 'checkin', NOW())",
            (room["id"], f"staff-checkin-{uuid4()}"),
        )
        connection.execute(
            "UPDATE rooms SET status = 'occupied' WHERE id = %s", (room["id"],)
        )
        return {"room_number": room_number, "status": "occupied"}


def list_rooms() -> list[dict[str, Any]]:
    """Return rooms with their current open work, notes, and arrival priority."""
    query = """
        SELECT
            rooms.room_number,
            rooms.status,
            turnover.id AS turnover_task_id,
            turnover.description AS turnover_description,
            turnover.assigned_cleaner,
            COALESCE(guest_tasks.items, '[]'::jsonb) AS open_guest_tasks,
            COALESCE(room_notes.items, '[]'::jsonb) AS notes,
            next_arrivals.arrival_date,
            COALESCE(next_arrivals.arrival_date = %s, FALSE) AS arrival_priority
        FROM rooms
        LEFT JOIN tasks AS turnover
            ON turnover.room_id = rooms.id
            AND turnover.task_type = 'turnover'
            AND turnover.completed = FALSE
        LEFT JOIN next_arrivals ON next_arrivals.room_id = rooms.id
            -- A staff check-in consumes the scheduled arrival even for an early guest.
            AND NOT EXISTS (
                SELECT 1 FROM booking_events AS checkin
                WHERE checkin.room_id = rooms.id AND checkin.event_type = 'checkin'
                  AND checkin.occurred_at >= next_arrivals.updated_at
                  AND (checkin.event_id LIKE 'staff-checkin-%%'
                       OR (checkin.occurred_at AT TIME ZONE %s)::date = next_arrivals.arrival_date)
            )
        LEFT JOIN LATERAL (
            SELECT jsonb_agg(jsonb_build_object(
                'id', id, 'description', description
            ) ORDER BY id) AS items
            FROM tasks
            WHERE room_id = rooms.id AND task_type = 'guest' AND completed = FALSE
        ) AS guest_tasks ON TRUE
        LEFT JOIN LATERAL (
            SELECT jsonb_agg(jsonb_build_object(
                'id', id, 'note', note, 'created_at', created_at
            ) ORDER BY created_at DESC) AS items
            FROM room_notes
            WHERE room_id = rooms.id
        ) AS room_notes ON TRUE
        ORDER BY arrival_priority DESC, rooms.room_number
    """
    with connect() as connection:
        timezone = os.getenv("HOTEL_TIMEZONE", "UTC")
        today = datetime.now(ZoneInfo(timezone)).date()
        rows = connection.execute(query, (today, timezone)).fetchall()

    rooms = []
    for row in rows:
        turnover_task = None
        if row["turnover_task_id"] is not None:
            turnover_task = {
                "id": row["turnover_task_id"],
                "description": row["turnover_description"],
                "assigned_cleaner": row["assigned_cleaner"],
            }
        rooms.append(
            {
                "room_number": row["room_number"],
                "status": row["status"],
                "current_open_turnover_task": turnover_task,
                "open_guest_tasks": row["open_guest_tasks"],
                "notes": row["notes"],
                "arrival_priority": {
                    "arrival_date": row["arrival_date"],
                    "is_today": row["arrival_priority"],
                },
            }
        )
    return rooms


def checkout_room(room_number: int) -> dict[str, Any]:
    """Move an occupied room to dirty and create its one open turnover task."""
    with connect() as connection:
        room = connection.execute(
            "SELECT id, status FROM rooms WHERE room_number = %s FOR UPDATE",
            (room_number,),
        ).fetchone()
        if room is None:
            raise RoomNotFound(f"Room {room_number} was not found.")

        if room["status"] == "dirty":
            task = connection.execute(
                """
                SELECT id, description, assigned_cleaner
                FROM tasks
                WHERE room_id = %s AND task_type = 'turnover' AND completed = FALSE
                """,
                (room["id"],),
            ).fetchone()
            if task is None:
                raise RoomConflict(
                    f"Room {room_number} is dirty but has no open turnover task."
                )
            return {
                "room_number": room_number,
                "status": "dirty",
                "turnover_task": task,
                "already_checked_out": True,
            }

        if room["status"] != "occupied":
            raise RoomConflict(
                f"Room {room_number} is {room['status']}; only occupied rooms can be checked out."
            )

        connection.execute(
            "UPDATE rooms SET status = 'dirty' WHERE id = %s", (room["id"],)
        )
        task = connection.execute(
            """
            INSERT INTO tasks (room_id, task_type, description)
            VALUES (%s, 'turnover', 'Room turnover')
            RETURNING id, description, assigned_cleaner
            """,
            (room["id"],),
        ).fetchone()
        return {
            "room_number": room_number,
            "status": "dirty",
            "turnover_task": task,
            "already_checked_out": False,
        }


def assign_cleaner(room_number: int, cleaner_name: str) -> dict[str, Any]:
    """Assign or reassign a cleaner to the room's open turnover task."""
    cleaner_name = cleaner_name.strip()
    with connect() as connection:
        room = connection.execute(
            "SELECT id, status FROM rooms WHERE room_number = %s FOR UPDATE",
            (room_number,),
        ).fetchone()
        if room is None:
            raise RoomNotFound(f"Room {room_number} was not found.")
        if room["status"] != "dirty":
            raise RoomConflict(f"Room {room_number} has no active dirty-room turnover.")

        task = connection.execute(
            """
            SELECT id FROM tasks
            WHERE room_id = %s AND task_type = 'turnover' AND completed = FALSE
            FOR UPDATE
            """,
            (room["id"],),
        ).fetchone()
        if task is None:
            raise RoomConflict(f"Room {room_number} has no open turnover task to assign.")

        updated = connection.execute(
            "UPDATE tasks SET assigned_cleaner = %s WHERE id = %s "
            "RETURNING id, assigned_cleaner",
            (cleaner_name, task["id"]),
        ).fetchone()
        return {"room_number": room_number, "turnover_task": updated}


def complete_turnover(task_id: int) -> dict[str, Any]:
    """Complete a specific turnover and make its dirty room ready atomically."""
    with connect() as connection:
        task = connection.execute(
            """
            SELECT rooms.id AS room_id, rooms.room_number, rooms.status,
                   tasks.id AS task_id, tasks.completed
            FROM tasks
            JOIN rooms ON rooms.id = tasks.room_id
            WHERE tasks.id = %s AND tasks.task_type = 'turnover'
            FOR UPDATE OF rooms, tasks
            """,
            (task_id,),
        ).fetchone()
        if task is None:
            raise TurnoverNotFound(f"Turnover task {task_id} was not found.")
        if task["completed"]:
            raise RoomConflict(f"Turnover task {task_id} is already completed.")
        if task["status"] != "dirty":
            raise RoomConflict(
                f"Room {task['room_number']} is {task['status']}; it cannot be marked cleaned."
            )

        completed = connection.execute(
            "UPDATE tasks SET completed = TRUE "
            "WHERE id = %s AND completed = FALSE RETURNING id",
            (task_id,),
        ).fetchone()
        if completed is None:
            raise RoomConflict(f"Turnover task {task_id} is already completed.")
        connection.execute(
            "UPDATE rooms SET status = 'ready' WHERE id = %s", (task["room_id"],)
        )
        return {"room_number": task["room_number"], "status": "ready", "task_id": task_id}
