"""Server-rendered staff board page."""

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates

templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
web_router = APIRouter()


@web_router.get("/")
def room_board(request: Request):
    return templates.TemplateResponse(request, "rooms.html", {})
