# RoomReady

A small housekeeping backend foundation built with Python 3.11+, FastAPI, PostgreSQL, and psycopg 3. The initial stage creates the database schema and seed rooms and exposes a health endpoint. The frontend and booking webhook are intentionally outside this stage.

## Windows PowerShell setup

Install PostgreSQL 14 or newer and Python 3.11 or newer. In PowerShell, from this project directory:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
```

Edit `.env` and replace `your_password` with the password for your local PostgreSQL `postgres` role. The example URL assumes PostgreSQL listens on `localhost:5432`.

Initialize the database and schema. This command creates the `roomready` database if needed, creates missing tables, and seeds rooms 101–110. It is safe to run again; existing room statuses are preserved.

```powershell
python -m app.setup_db
```

Start the development server:

```powershell
python -m uvicorn app.main:app --reload
```

Check the health endpoint at <http://127.0.0.1:8000/health>. It returns `{"status":"ok"}`. Interactive API docs are at <http://127.0.0.1:8000/docs>.

## Database tables

- `rooms`: unique room number and `occupied`, `dirty`, or `ready` status.
- `tasks`: room tasks of type `turnover` or `guest`.
- `guest_requests`: guest requests associated with a room.
- `room_notes`: notes associated with a room.
- `booking_events`: room booking events with JSON details.
- `next_arrivals`: at most one next arrival date per room, enforced by a unique room reference.
