# RoomReady

A small housekeeping backend built with Python 3.11+, FastAPI, PostgreSQL, and psycopg 3. The API supports room status, checkout, cleaner assignment, and turnover completion. The frontend and booking webhook are not part of this stage.

## Windows PowerShell setup

Install PostgreSQL 14 or newer and Python 3.11 or newer. In PowerShell, from this project directory:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
Copy-Item .env.example .env
notepad .env
```

Edit `.env` and replace `your_password` with the password for your local PostgreSQL `postgres` role. The example URL assumes PostgreSQL listens on `localhost:5432`.

Optional request classification: set `GEMINI_API_KEY` in `.env` to enable Gemini `gemini-3.5-flash-lite`. Leave it blank to keep every guest message in staff review. Never commit `.env` or paste the key into source files.

Initialize the database and schema. This command creates the `roomready` database if needed, creates missing tables, and seeds rooms 101–110. It is safe to run again; existing room statuses are preserved.

```powershell
python -m app.setup_db
```

If the database was created during Stage 1, rerun the same command to add the cleaner assignment column and the one-open-turnover constraint.

Start the development server:

```powershell
python -m uvicorn app.main:app --reload
```

Check the health endpoint at <http://127.0.0.1:8000/health>. It returns `{"status":"ok"}`. Interactive API docs are at <http://127.0.0.1:8000/docs>.

## Room and turnover API

- `GET /api/rooms` returns each room, its current open turnover and cleaner, open guest tasks, notes, and next-arrival priority.
- `POST /api/rooms/{room_number}/checkout` checks out an occupied room. Repeating it for a dirty room returns its existing turnover task.
- `POST /api/rooms/{room_number}/turnover/assign` assigns or reassigns a cleaner. Send `{"cleaner_name":"Mira"}`.
- `POST /api/turnovers/{task_id}/complete` completes that specific turnover and makes its room ready. The task ID prevents a retry from completing a later turnover for the same room.

Invalid request data returns 400, unknown rooms or turnover IDs return 404, and actions that do not match the room/task state return 409.

Run the focused state transition tests with:

```powershell
python -m pytest -q
```

## Interview code map

- `app/main.py`: HTTP routes, request validation, and mapping operation errors to HTTP responses.
- `app/room_operations.py`: room reads and the checkout, assignment, and cleaning database transactions.
- `app/db.py`: loads `DATABASE_URL` and opens psycopg 3 connections.
- `app/schema.sql`: tables, cleaner assignment migration, and the one-open-turnover database constraint.
- `app/setup_db.py`: creates the database if needed, applies the schema, and seeds rooms.
- `tests/test_room_operations.py`: focused tests for transitions, retries, rejected actions, and cleaner input.

## Staff board file map

- `app/templates/rooms.html`: page shell and initial loading, error, and retry controls.
- `app/static/board.css`: desktop and phone layout, room rows, and room details dialog.
- `app/static/board.js`: room grouping, detail rendering, refresh behavior, and checkout, cleaner, and cleaning actions.
- `app/web.py`: Jinja2 page route. API routes remain in `app/main.py`; their database behavior stays in `app/room_operations.py`.
- `app/templates/guest_request.html` and `app/static/guest-request.js`: guest form and retry behavior; each draft keeps one UUID until success.
- `app/guest_requests.py`: request persistence, optional classification, staff review, and task completion.

Guest messages are first stored with the browser-generated submission UUID. Gemini only promotes exact, clearly supported task or note text; unavailable or unclear classification leaves the request in the review queue. Staff can inspect `GET /api/guest-requests/review`, resolve with `POST /api/guest-requests/{id}/resolve` using `task`, `note`, `both`, or `close`, and complete guest tasks with `POST /api/guest-tasks/{id}/complete`.

## Railway

`railway.toml` defines the FastAPI start command and listens on Railway's injected `PORT`. In Railway, add a PostgreSQL service and set the app service's `DATABASE_URL` to that service's connection URL. Set `GEMINI_API_KEY` as a Railway service variable only if you want automatic classification; it is optional. Deploy the `feature/guest-requests` branch after configuring those variables.

## Database tables

- `rooms`: unique room number and `occupied`, `dirty`, or `ready` status.
- `tasks`: room tasks of type `turnover` or `guest`.
- `guest_requests`: guest requests associated with a room.
- `room_notes`: notes associated with a room.
- `booking_events`: room booking events with JSON details.
- `next_arrivals`: at most one next arrival date per room, enforced by a unique room reference.
