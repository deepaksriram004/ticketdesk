-- TicketDesk schema (PostgreSQL).
-- The app creates these tables automatically on startup (SQLAlchemy create_all).
-- This script documents the schema and can be run manually:
--   psql "$DATABASE_URL" -f app/db/schema.sql

CREATE TABLE IF NOT EXISTS users (
    id            SERIAL PRIMARY KEY,
    username      VARCHAR(50)  NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,           -- PBKDF2-SHA256, never plain text
    role          VARCHAR(10)  NOT NULL DEFAULT 'user'
                  CHECK (role IN ('user', 'agent', 'admin')),
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS tickets (
    id            SERIAL PRIMARY KEY,
    title         VARCHAR(200) NOT NULL,
    description   TEXT         NOT NULL,
    category      VARCHAR(30)  NOT NULL DEFAULT 'Other',
    priority      VARCHAR(10)  NOT NULL DEFAULT 'Medium'
                  CHECK (priority IN ('Low', 'Medium', 'High')),
    status        VARCHAR(20)  NOT NULL DEFAULT 'Open'
                  CHECK (status IN ('Open', 'In Progress', 'Resolved', 'Closed')),
    created_by_id INTEGER      NOT NULL REFERENCES users(id),
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_tickets_status ON tickets (status);

CREATE TABLE IF NOT EXISTS attachments (
    id             SERIAL PRIMARY KEY,
    ticket_id      INTEGER      NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    filename       VARCHAR(255) NOT NULL,
    storage_key    VARCHAR(500) NOT NULL,          -- S3 key: attachments/<ticket>/<uuid>-<name>
    content_type   VARCHAR(100) NOT NULL,
    size_bytes     INTEGER      NOT NULL,
    uploaded_by_id INTEGER      NOT NULL REFERENCES users(id),
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_attachments_ticket_id ON attachments (ticket_id);

CREATE TABLE IF NOT EXISTS status_history (
    id            SERIAL PRIMARY KEY,
    ticket_id     INTEGER     NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    from_status   VARCHAR(20),
    to_status     VARCHAR(20) NOT NULL,
    changed_by_id INTEGER     NOT NULL REFERENCES users(id),
    changed_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_status_history_ticket_id ON status_history (ticket_id);
