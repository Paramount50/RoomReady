from uuid import uuid4

import pytest

from app import guest_requests as workflow


class Result:
    def __init__(self, row=None):
        self.row = row

    def fetchone(self):
        return self.row


class Connection:
    def __init__(self, results):
        self.results = iter(results)
        self.sql = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, query, params=None):
        self.sql.append((query, params))
        return next(self.results)


def test_duplicate_uuid_does_not_call_ai(monkeypatch):
    monkeypatch.setattr(workflow, "save_original_request", lambda *_: {"id": 4, "status": "review", "duplicate": True})
    monkeypatch.setattr(workflow, "classify_message", lambda _message: pytest.fail("duplicate was classified"))
    result = workflow.submit_request(101, uuid4(), "Two towels, please")
    assert result == {"id": 4, "status": "review", "duplicate": True}


def test_ai_failure_keeps_original_in_review(monkeypatch):
    monkeypatch.setattr(workflow, "save_original_request", lambda *_: {"id": 5, "status": "review", "duplicate": False})
    monkeypatch.setattr(workflow, "classify_message", lambda _message: None)
    result = workflow.submit_request(101, uuid4(), "Please bring two towels")
    assert result["status"] == "review"


def test_review_resolution_creates_task_and_note_atomically(monkeypatch):
    connection = Connection([Result({"room_id": 9, "status": "review"}), Result(), Result(), Result()])
    monkeypatch.setattr(workflow, "connect", lambda: connection)
    result = workflow.resolve_request(5, "both", ["Bring two towels"], ["Guest arrives at 8 pm"])
    assert result["status"] == "resolved"
    assert "INSERT INTO TASKS" in connection.sql[1][0].upper()
    assert "INSERT INTO ROOM_NOTES" in connection.sql[2][0].upper()
    assert "UPDATE GUEST_REQUESTS" in connection.sql[3][0].upper()
