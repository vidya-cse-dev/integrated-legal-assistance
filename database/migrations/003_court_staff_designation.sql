-- Additive migration: preserves existing court access requests.
-- Inspect information_schema.columns first and apply only if this column is absent.
ALTER TABLE court_access_requests
    ADD COLUMN designation VARCHAR(150) NULL;
