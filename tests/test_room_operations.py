"""Focused tests for transactional room and turnover state changes."""

from collections import deque
from typing import Any

import pytest

from app import room_operations
from app.main import CleanerAssignment


class FakeResult:
    def __init__(self, row: dict[str, Any] | None = None):
        self.row = row

    def fetchone(self) -> dict[str, Any] | None:
        return self.row


class FakeConnection:
    """Supply expected database rows while recording the operation's SQL."""

    def __init__(self, results: list[FakeResult]):
        self.results = deque(results)
        self.queries: list[tuple[str, tuple[Any, ...] | None]] = []
        self.exit_error: type[BaseException] | None = None

    def __enter__(self) -> "FakeConnection":
        return self

    def __exit__(self, error_type, _error, _traceback) -> bool:
        self.exit_error = error_type
        return False

    def execute(self, query: str, params: tuple[Any, ...] | None = None) -> FakeResult:
        self.queries.append((query, params))
        if not self.results:
            raise AssertionError("Unexpected SQL query")
        return self.results.popleft()


def use_connection(monkeypatch, connection: FakeConnection) -> None:
    monkeypatch.setattr(room_operations, "connect", lambda: connection)


def query_texts(connection: FakeConnection) -> list[str]:
    return [" ".join(query.split()).upper() for query, _ in connection.queries]


def test_checkout_changes_status_and_creates_one_turnover(monkeypatch):
    task = {"id": 22, "description": "Room turnover", "assigned_cleaner": None}
    connection = FakeConnection(
        [FakeResult({"id": 4, "status": "occupied"}), FakeResult(), FakeResult(task)]
    )
    use_connection(monkeypatch, connection)

    result = room_operations.checkout_room(101)

    assert result["status"] == "dirty"
    assert result["turnover_task"] == task
    assert result["already_checked_out"] is False
    queries = query_texts(connection)
    assert sum(query.startswith("INSERT INTO TASKS") for query in queries) == 1
    assert queries.index("UPDATE ROOMS SET STATUS = 'DIRTY' WHERE ID = %S") < next(
        index for index, query in enumerate(queries) if query.startswith("INSERT INTO TASKS")
    )
    assert connection.exit_error is None


def test_repeated_checkout_returns_existing_task_without_inserting(monkeypatch):
    task = {"id": 22, "description": "Room turnover", "assigned_cleaner": "Asha"}
    connection = FakeConnection(
        [FakeResult({"id": 4, "status": "dirty"}), FakeResult(task)]
    )
    use_connection(monkeypatch, connection)

    result = room_operations.checkout_room(101)

    assert result["already_checked_out"] is True
    assert result["turnover_task"] == task
    assert not any(query.startswith("INSERT INTO TASKS") for query in query_texts(connection))
    assert connection.exit_error is None


def test_checkout_of_ready_room_fails_without_writes(monkeypatch):
    connection = FakeConnection([FakeResult({"id": 4, "status": "ready"})])
    use_connection(monkeypatch, connection)

    with pytest.raises(room_operations.RoomConflict, match="only occupied rooms"):
        room_operations.checkout_room(101)

    assert len(connection.queries) == 1
    assert connection.exit_error is room_operations.RoomConflict


def test_cleaning_completes_task_and_marks_room_ready_in_order(monkeypatch):
    connection = FakeConnection(
        [
            FakeResult(
                {
                    "room_id": 4,
                    "room_number": 101,
                    "status": "dirty",
                    "task_id": 22,
                    "completed": False,
                }
            ),
            FakeResult({"id": 22}),
            FakeResult(),
        ]
    )
    use_connection(monkeypatch, connection)

    result = room_operations.complete_turnover(22)

    assert result == {"room_number": 101, "status": "ready", "task_id": 22}
    queries = query_texts(connection)
    task_update = next(i for i, query in enumerate(queries) if query.startswith("UPDATE TASKS"))
    room_update = next(i for i, query in enumerate(queries) if query.startswith("UPDATE ROOMS"))
    assert task_update < room_update
    assert connection.exit_error is None


def test_repeated_cleaning_cannot_change_later_room_state(monkeypatch):
    connection = FakeConnection(
        [
            FakeResult(
                {
                    "room_id": 4,
                    "room_number": 101,
                    "status": "occupied",
                    "task_id": 22,
                    "completed": True,
                }
            )
        ]
    )
    use_connection(monkeypatch, connection)

    with pytest.raises(room_operations.RoomConflict, match="already completed"):
        room_operations.complete_turnover(22)

    assert len(connection.queries) == 1
    assert connection.exit_error is room_operations.RoomConflict


def test_assignment_updates_open_turnover_cleaner(monkeypatch):
    connection = FakeConnection(
        [
            FakeResult({"id": 4, "status": "dirty"}),
            FakeResult({"id": 22}),
            FakeResult({"id": 22, "assigned_cleaner": "Mira"}),
        ]
    )
    use_connection(monkeypatch, connection)

    result = room_operations.assign_cleaner(101, "  Mira  ")

    assert result["turnover_task"]["assigned_cleaner"] == "Mira"
    assert connection.queries[-1][1] == ("Mira", 22)
    assert connection.exit_error is None


def test_cleaner_input_is_trimmed_and_blank_names_are_rejected():
    assert CleanerAssignment(cleaner_name="  Mira  ").cleaner_name == "Mira"
    with pytest.raises(ValueError, match="cannot be blank"):
        CleanerAssignment(cleaner_name="   ")
