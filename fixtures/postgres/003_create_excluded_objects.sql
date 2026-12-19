CREATE TABLE retail.audit_log (
    audit_id BIGSERIAL PRIMARY KEY,
    event_name TEXT NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO retail.audit_log (event_name)
VALUES ('synthetic fixture initialised');
