"""FastAPI routes for RoomReady."""

from typing import Annotated, Any
from pathlib import Path as FilePath
from uuid import UUID
from datetime import datetime

from fastapi import FastAPI, Header, Path as ApiPath
from fastapi.staticfiles import StaticFiles
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from pydantic import ConfigDict, AliasChoices, model_validator
from datetime import date
from secrets import compare_digest
import os

from app.room_operations import (
    RoomConflict,
    RoomNotFound,
    TurnoverNotFound,
    assign_cleaner,
    add_room_note,
    checkin_room,
    checkout_room,
    complete_turnover,
    list_rooms,
)
from app.web import web_router
from app.guest_requests import (
    RequestConflict, RequestNotFound, complete_guest_task, list_ai_notifications,
    list_review_requests, mark_ai_notification_seen, resolve_request, submit_request,
)
from app.booking_events import receive_booking_event
from app.arrivals import clear_next_arrival, set_next_arrival

app = FastAPI(title="RoomReady", version="0.2.0")
app.mount(
    "/static",
    StaticFiles(directory=str(FilePath(__file__).parent / "static")),
    name="static",
)
app.include_router(web_router)


class GuestMessage(BaseModel):
    room_number: int = Field(gt=0)
    submission_id: UUID
    message: str = Field(min_length=1, max_length=1500)


class RequestResolution(BaseModel):
    action: str = Field(pattern="^(task|note|both|close|checkout)$")
    tasks: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class BookingEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: str = Field(min_length=1, max_length=200)
    event_type: str = Field(validation_alias=AliasChoices("type"), pattern="^(checkout|checkin)$")
    room: str = Field(pattern="^[0-9]+$")
    occurred_at: datetime

    @model_validator(mode="after")
    def require_timezone(self):
        if self.occurred_at.tzinfo is None:
            raise ValueError("occurred_at must include a timezone.")
        return self


class ArrivalDate(BaseModel):
    arrival_date: date


class RoomNote(BaseModel):
    note: str = Field(min_length=1, max_length=500)

    @field_validator("note")
    @classmethod
    def note_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Note cannot be blank.")
        return value


@app.exception_handler(RequestNotFound)
def request_not_found_handler(_request: Any, error: RequestNotFound) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": str(error)})


@app.exception_handler(RequestConflict)
def request_conflict_handler(_request: Any, error: RequestConflict) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": str(error)})


class CleanerAssignment(BaseModel):
    cleaner_name: str = Field(min_length=1, max_length=120)

    @field_validator("cleaner_name")
    @classmethod
    def cleaner_name_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Cleaner name cannot be blank.")
        return value


@app.exception_handler(RoomNotFound)
def room_not_found_handler(_request: Any, error: RoomNotFound) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": str(error)})


@app.exception_handler(TurnoverNotFound)
def turnover_not_found_handler(_request: Any, error: TurnoverNotFound) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": str(error)})


@app.exception_handler(RoomConflict)
def room_conflict_handler(_request: Any, error: RoomConflict) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": str(error)})


@app.exception_handler(RequestValidationError)
def invalid_request_handler(_request: Any, error: RequestValidationError) -> JSONResponse:
    first_error = error.errors()[0]
    return JSONResponse(
        status_code=400,
        content={"detail": f"Invalid request: {first_error['msg']}"},
    )


@app.get("/health")
def health() -> dict[str, str]:
    """Simple process health check."""
    return {"status": "ok"}


@app.get("/api/rooms")
def get_rooms() -> list[dict[str, Any]]:
    return list_rooms()


@app.post("/api/guest-requests")
def create_guest_request(request: GuestMessage) -> dict[str, Any]:
    return submit_request(request.room_number, request.submission_id, request.message)


@app.get("/api/guest-requests/review")
def get_review_requests() -> list[dict[str, Any]]:
    return list_review_requests()


@app.get("/api/guest-requests/notifications")
def get_ai_notifications() -> list[dict[str, Any]]:
    return list_ai_notifications()


@app.post("/api/guest-requests/{request_id}/seen")
def acknowledge_ai_notification(request_id: int) -> dict[str, Any]:
    return mark_ai_notification_seen(request_id)


@app.post("/api/guest-requests/{request_id}/resolve")
def resolve_guest_request(request_id: int, resolution: RequestResolution) -> dict[str, Any]:
    return resolve_request(request_id, resolution.action, resolution.tasks, resolution.notes)


@app.post("/api/guest-tasks/{task_id}/complete")
def complete_guest_task_route(task_id: int) -> dict[str, Any]:
    return complete_guest_task(task_id)


@app.post("/api/booking-events")
def booking_event(event: BookingEvent, authorization: Annotated[str | None, Header()] = None) -> dict[str, Any]:
    token = os.getenv("BOOKING_WEBHOOK_TOKEN")
    if not token or not authorization or not compare_digest(authorization.removeprefix("Bearer "), token):
        from fastapi import HTTPException
        raise HTTPException(status_code=401, detail="Invalid booking webhook token.")
    return receive_booking_event(event.event_id, event.event_type, int(event.room), event.occurred_at)


@app.put("/api/rooms/{room_number}/next-arrival")
def update_next_arrival(room_number: int, arrival: ArrivalDate) -> dict[str, Any]:
    return set_next_arrival(room_number, arrival.arrival_date)


@app.delete("/api/rooms/{room_number}/next-arrival")
def remove_next_arrival(room_number: int) -> dict[str, Any]:
    return clear_next_arrival(room_number)


@app.post("/api/rooms/{room_number}/notes")
def create_room_note(room_number: int, note: RoomNote) -> dict[str, Any]:
    return add_room_note(room_number, note.note)


@app.post("/api/rooms/{room_number}/checkin")
def staff_checkin(room_number: int) -> dict[str, Any]:
    return checkin_room(room_number)


@app.post("/api/rooms/{room_number}/checkout")
def checkout(
    room_number: Annotated[int, ApiPath(gt=0)],
) -> dict[str, Any]:
    return checkout_room(room_number)


@app.post("/api/rooms/{room_number}/turnover/assign")
def assign_room_cleaner(
    room_number: Annotated[int, ApiPath(gt=0)], assignment: CleanerAssignment
) -> dict[str, Any]:
    return assign_cleaner(room_number, assignment.cleaner_name)


@app.post("/api/turnovers/{task_id}/complete")
def mark_turnover_cleaned(
    task_id: Annotated[int, ApiPath(gt=0)],
) -> dict[str, Any]:
    return complete_turnover(task_id)
