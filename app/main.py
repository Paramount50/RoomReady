"""FastAPI routes for RoomReady."""

from typing import Annotated, Any
from pathlib import Path as FilePath
from uuid import UUID

from fastapi import FastAPI, Path as ApiPath
from fastapi.staticfiles import StaticFiles
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from app.room_operations import (
    RoomConflict,
    RoomNotFound,
    TurnoverNotFound,
    assign_cleaner,
    checkout_room,
    complete_turnover,
    list_rooms,
)
from app.web import web_router
from app.guest_requests import (
    RequestConflict, RequestNotFound, complete_guest_task, list_review_requests,
    resolve_request, submit_request,
)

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
    action: str = Field(pattern="^(task|note|both|close)$")
    tasks: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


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


@app.post("/api/guest-requests/{request_id}/resolve")
def resolve_guest_request(request_id: int, resolution: RequestResolution) -> dict[str, Any]:
    return resolve_request(request_id, resolution.action, resolution.tasks, resolution.notes)


@app.post("/api/guest-tasks/{task_id}/complete")
def complete_guest_task_route(task_id: int) -> dict[str, Any]:
    return complete_guest_task(task_id)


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
