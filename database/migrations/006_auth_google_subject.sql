-- Additive compatibility migration for the AuthUser ORM mapping.
-- Inspect information_schema.columns first. Apply only if google_subject is
-- absent. Preserve any existing values and uniqueness constraints.
ALTER TABLE auth_users
    ADD COLUMN google_subject VARCHAR(255) NULL,
    ADD UNIQUE KEY uq_auth_users_google_subject (google_subject);