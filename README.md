# RoomReady

A housekeeping board for hotel staff, with rooms grouped as Occupied, Dirty, and Ready.

Built with Python 3.11+, FastAPI, PostgreSQL, psycopg 3, Jinja2, plain CSS, and vanilla JavaScript.

## Features

- Check guests in and out, assign cleaners, and mark rooms cleaned.
- Add room notes and arrival dates, with today's arrivals highlighted.
- Guests submit messages through `/guest/{room_number}`.
- Optional Gemini integration turns clear messages into tasks or notes. The original message is saved first; unclear requests and AI failures go to staff review.
- A booking webhook accepts check-in and checkout events, checks duplicate event IDs, and orders booking updates by event time.

## Run locally

Install Python 3.11+ and have a PostgreSQL server running. From the project folder in Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
notepad .env
```

Set `DATABASE_URL` in `.env` to your PostgreSQL connection URL, then run:

```powershell
python -m app.setup_db
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8765
```

Open [the board](http://127.0.0.1:8765). API endpoints and request formats are documented at [`/docs`](http://127.0.0.1:8765/docs).

Database setup seeds rooms 101–110. Running it again preserves existing room states. If the database does not exist, the configured PostgreSQL user needs permission to create it.

## Configuration

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | PostgreSQL connection URL. For local access to Railway PostgreSQL, use its public URL. |
| `GEMINI_API_KEY` | Optional. Without it, guest messages go to staff review. |
| `BOOKING_WEBHOOK_TOKEN` | Bearer token for `POST /api/booking-events`. |
| `HOTEL_TIMEZONE` | Time zone for arrival priority, such as `Asia/Kolkata`. Defaults to UTC if unset. |

Keep `.env` and API keys out of Git.

Booking events use this format:

```json
{"event_id":"e1","type":"checkout","room":"101","occurred_at":"2027-01-10T10:00:00Z"}
```

Use `checkin` or `checkout` and send `Authorization: Bearer <BOOKING_WEBHOOK_TOKEN>`. Retries must retain the original event ID and timestamp. Reusing an ID with different data returns a conflict.

## Tests

```powershell
python -m pytest -q
```

The tests cover room transitions and guest request handling using database test doubles; they do not replace testing against PostgreSQL or checking the browser workflow.

## Railway

Create an app service from this repository and a PostgreSQL service. Set the app's `DATABASE_URL` to the PostgreSQL service's connection URL and add the other variables as needed.

The included `railway.toml` configures:

- Pre-deploy: `python -c "from app.setup_db import initialize_schema; initialize_schema()"`
- Start: `python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT`

Generate a public domain for the app service to access the board.

## Project files

- `app/main.py`: API routes and input validation.
- `app/room_operations.py`: room status and cleaning actions.
- `app/guest_requests.py`: guest messages, AI classification, and staff review.
- `app/booking_events.py`, `app/arrivals.py`: booking events and arrival dates.
- `app/schema.sql`, `app/setup_db.py`, `app/db.py`: database schema, setup, and connections.
- `app/web.py`, `app/templates/`, `app/static/`: pages, styles, and browser interactions.
- `tests/`: automated tests.
