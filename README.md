# RoomReady

Python 3.11+, FastAPI, PostgreSQL, psycopg 3, Jinja2, plain CSS, vanilla JavaScript, and optional Gemini (`gemini-3.5-flash-lite`).

## Local setup (Windows PowerShell)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
Copy-Item .env.example .env
notepad .env
python -m app.setup_db
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8765
```

Set `DATABASE_URL` in `.env` to your local PostgreSQL database. When connecting locally to Railway PostgreSQL, use its public TCP proxy URL, not the private `*.railway.internal` hostname. Keep the URL secret. Optional settings: `BOOKING_WEBHOOK_TOKEN` protects the booking endpoint; `HOTEL_TIMEZONE` is an IANA zone such as `America/New_York`; `GEMINI_API_KEY` enables optional guest-message classification. Keep secrets out of source control. Open `http://127.0.0.1:8765`; API docs are at `/docs`.

## APIs

Booking retries must keep their original event ID and `occurred_at`. Events are ordered by event time; delivery order does not determine room state.

```powershell
$headers = @{ Authorization = "Bearer $env:BOOKING_WEBHOOK_TOKEN" }
$body = '{"event_id":"e1","type":"checkout","room":"101","occurred_at":"2027-01-10T10:00:00Z"}'
Invoke-RestMethod -Method Post -Uri http://localhost:8765/api/booking-events -Headers $headers -ContentType 'application/json' -Body $body
Invoke-RestMethod -Method Put -Uri http://localhost:8000/api/rooms/101/next-arrival -ContentType 'application/json' -Body '{"arrival_date":"2027-01-10"}'
```

Other routes: `GET /api/rooms`; `POST /api/rooms/{room}/checkout`; `POST /api/rooms/{room}/checkin`; `POST /api/rooms/{room}/notes`; `PUT /api/rooms/{room}/next-arrival`; cleaner and cleaning actions; guest form `/guest/{room}`. The room in that URL is attached to the saved message by the server, so guests do not need to mention a room number. With Gemini enabled, clear requests become room tasks or notes automatically. Unread AI-created work appears in an in-board alert, checked every 15 seconds and kept there until staff marks it seen. Ambiguous requests stay in the review queue. A checkout intent is shown as a staff-confirmed action; accepting it marks the room dirty and creates its turnover task atomically. Other review actions are task, note, both, or close. Without Gemini or after an AI error, the original message remains available for staff review. Staff can mark guest tasks done from room details.

## Railway

Deploy the app service with the included `railway.toml` start command. Add a PostgreSQL service and set app `DATABASE_URL` using Railway's Postgres reference variable. Set `BOOKING_WEBHOOK_TOKEN`, `HOTEL_TIMEZONE`, and optionally `GEMINI_API_KEY` as service variables. Set this Railway pre-deploy command to apply the schema and seed rooms in the provisioned database: `python -c "from app.setup_db import initialize_schema; initialize_schema()"`. Locally, use `python -m app.setup_db` to create the database if needed, then initialize it.

## Interview file map

- `app/main.py`: validated API routes and webhook authentication.
- `app/booking_events.py`, `app/arrivals.py`: booking idempotency/state and next arrival persistence.
- `app/room_operations.py`, `app/guest_requests.py`: room transactions and guest request workflow.
- `app/schema.sql`, `app/setup_db.py`, `app/db.py`: schema, initialization, and database connections.
- `app/templates/`, `app/static/`, `app/web.py`: Jinja2 pages and frontend behavior.
- `tests/`: focused operation and workflow tests.
