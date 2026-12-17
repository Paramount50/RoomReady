"""Server-rendered staff board page."""

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates
from fastapi import HTTPException

from app.db import connect

templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
web_router = APIRouter()


@web_router.get("/")
def room_board(request: Request):
    return templates.TemplateResponse(request, "rooms.html", {})


@web_router.get("/guest/{room_number}")
def guest_form(request: Request, room_number: int):
    with connect() as connection:
        room = connection.execute(
            "SELECT room_number, status FROM rooms WHERE room_number = %s", (room_number,)
        ).fetchone()
    if room is None:
        raise HTTPException(404, "Room not found.")
    if room["status"] != "occupied":
        raise HTTPException(409, "Guest requests are only available for occupied rooms.")
    return templates.TemplateResponse(request, "guest_request.html", {"room_number": room_number})
