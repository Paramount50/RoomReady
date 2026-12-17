CREATE TABLE IF NOT EXISTS rooms (
    id SERIAL PRIMARY KEY,
    room_number INTEGER NOT NULL UNIQUE,
    status TEXT NOT NULL CHECK (status IN ('occupied', 'dirty', 'ready')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS tasks (
    id SERIAL PRIMARY KEY,
    room_id INTEGER NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
    task_type TEXT NOT NULL CHECK (task_type IN ('turnover', 'guest')),
    description TEXT NOT NULL,
    completed BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE tasks ADD COLUMN IF NOT EXISTS assigned_cleaner TEXT;

-- A room can only have one unfinished turnover task at a time.
CREATE UNIQUE INDEX IF NOT EXISTS one_open_turnover_per_room
    ON tasks (room_id)
    WHERE task_type = 'turnover' AND completed = FALSE;

CREATE TABLE IF NOT EXISTS guest_requests (
    id SERIAL PRIMARY KEY,
    room_id INTEGER NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
    request_text TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE guest_requests ADD COLUMN IF NOT EXISTS submission_id UUID;
ALTER TABLE guest_requests ADD COLUMN IF NOT EXISTS classification JSONB;
ALTER TABLE guest_requests ADD COLUMN IF NOT EXISTS staff_seen_at TIMESTAMPTZ;
UPDATE guest_requests SET status = 'review' WHERE status = 'open';
CREATE UNIQUE INDEX IF NOT EXISTS guest_requests_submission_id_unique
    ON guest_requests (submission_id);

CREATE TABLE IF NOT EXISTS room_notes (
    id SERIAL PRIMARY KEY,
    room_id INTEGER NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
    note TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS booking_events (
    id SERIAL PRIMARY KEY,
    room_id INTEGER NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    received_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE booking_events ADD COLUMN IF NOT EXISTS event_id TEXT;
ALTER TABLE booking_events ADD COLUMN IF NOT EXISTS occurred_at TIMESTAMPTZ;
UPDATE booking_events SET event_id = 'legacy-' || id WHERE event_id IS NULL;
UPDATE booking_events SET occurred_at = received_at WHERE occurred_at IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS booking_events_event_id_unique ON booking_events(event_id);

CREATE TABLE IF NOT EXISTS next_arrivals (
    id SERIAL PRIMARY KEY,
    room_id INTEGER NOT NULL UNIQUE REFERENCES rooms(id) ON DELETE CASCADE,
    arrival_date DATE NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
