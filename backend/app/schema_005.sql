-- Opting out or removing a Gmail grant stops monitoring. History is independent.
CREATE TABLE alert_monitors (
    organization_id uuid NOT NULL,
    user_id uuid NOT NULL,
    service text NOT NULL DEFAULT 'gmail' CHECK (service='gmail'),
    categories text[] NOT NULL,
    started_at timestamptz NOT NULL DEFAULT now(),
    checked_at timestamptz,
    next_check timestamptz NOT NULL DEFAULT now(),
    lease uuid,
    page_token text,
    window_end timestamptz,
    watch_until timestamptz,
    failed boolean NOT NULL DEFAULT false,
    PRIMARY KEY (organization_id, user_id),
    FOREIGN KEY (organization_id, user_id, service) REFERENCES google_grants ON DELETE CASCADE
);
CREATE INDEX monitor_schedule ON alert_monitors(next_check);

CREATE TABLE notifications (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    organization_id uuid NOT NULL,
    user_id uuid NOT NULL,
    message_hash text NOT NULL,
    thread_hash text NOT NULL,
    category text NOT NULL,
    encrypted_details bytea NOT NULL,
    received_at timestamptz NOT NULL,
    read_at timestamptz,
    UNIQUE (organization_id, user_id, message_hash),
    FOREIGN KEY (organization_id, user_id) REFERENCES organization_members ON DELETE CASCADE
);
CREATE INDEX notification_history ON notifications(organization_id, user_id, received_at DESC, id DESC);
CREATE INDEX unread_notifications ON notifications(organization_id, user_id) WHERE read_at IS NULL;

-- One endpoint per sign-in. Ownership is determined by the session, never a client-supplied ID.
CREATE TABLE push_devices (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id uuid NOT NULL UNIQUE REFERENCES sessions ON DELETE CASCADE,
    endpoint_hash text NOT NULL UNIQUE,
    encrypted_subscription bytea NOT NULL,
    label text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- Each row is a pending delivery. Failed attempts can be resumed after a restart.
CREATE TABLE push_deliveries (
    notification_id bigint NOT NULL REFERENCES notifications ON DELETE CASCADE,
    device_id uuid NOT NULL REFERENCES push_devices ON DELETE CASCADE,
    attempts integer NOT NULL DEFAULT 0,
    available_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (notification_id, device_id)
);
CREATE INDEX push_schedule ON push_deliveries(available_at);
