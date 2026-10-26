-- Additive legal workflow schema using the existing auth_users identity.
-- Apply only after confirming migrations 001-004 are in the deployment history.

CREATE TABLE user_profiles (
    user_id INT NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    location VARCHAR(150) NULL,
    preferred_language VARCHAR(20) NOT NULL DEFAULT 'en',
    PRIMARY KEY (user_id),
    CONSTRAINT fk_user_profiles_account
        FOREIGN KEY (user_id) REFERENCES auth_users (id)
) ENGINE=InnoDB;

CREATE TABLE lawyer_profiles (
    id INT NOT NULL AUTO_INCREMENT,
    user_id INT NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    specialization VARCHAR(100) NOT NULL,
    experience_years INT NOT NULL,
    city VARCHAR(150) NULL,
    languages VARCHAR(255) NOT NULL DEFAULT '',
    consultation_fee DECIMAL(10, 2) NULL,
    biography TEXT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_verified BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (id),
    UNIQUE KEY uq_lawyer_profiles_user (user_id),
    KEY ix_lawyer_profiles_active (is_active),
    KEY ix_lawyer_profiles_specialization (specialization),
    CONSTRAINT fk_lawyer_profiles_account
        FOREIGN KEY (user_id) REFERENCES auth_users (id)
) ENGINE=InnoDB;

CREATE TABLE assistance_queries (
    id INT NOT NULL AUTO_INCREMENT,
    user_id INT NOT NULL,
    question TEXT NOT NULL,
    category VARCHAR(100) NOT NULL DEFAULT 'General',
    answer TEXT NULL,
    analysis_status VARCHAR(30) NOT NULL DEFAULT 'submitted',
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    KEY ix_assistance_queries_owner_created (user_id, created_at),
    CONSTRAINT fk_assistance_queries_owner
        FOREIGN KEY (user_id) REFERENCES auth_users (id)
) ENGINE=InnoDB;

CREATE TABLE legal_consultation_requests (
    id INT NOT NULL AUTO_INCREMENT,
    user_id INT NOT NULL,
    lawyer_id INT NOT NULL,
    legal_query_id INT NULL,
    subject VARCHAR(200) NOT NULL,
    description TEXT NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'pending',
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    decided_at DATETIME NULL,
    PRIMARY KEY (id),
    KEY ix_legal_requests_owner (user_id),
    KEY ix_legal_requests_lawyer_status (lawyer_id, status),
    KEY ix_legal_requests_query (legal_query_id),
    CONSTRAINT fk_legal_requests_owner
        FOREIGN KEY (user_id) REFERENCES auth_users (id),
    CONSTRAINT fk_legal_requests_lawyer
        FOREIGN KEY (lawyer_id) REFERENCES lawyer_profiles (id),
    CONSTRAINT fk_legal_requests_query
        FOREIGN KEY (legal_query_id) REFERENCES assistance_queries (id)
) ENGINE=InnoDB;

CREATE TABLE lawyer_availability_slots (
    id INT NOT NULL AUTO_INCREMENT,
    lawyer_id INT NOT NULL,
    starts_at DATETIME NOT NULL COMMENT 'UTC',
    ends_at DATETIME NOT NULL COMMENT 'UTC',
    mode VARCHAR(20) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_lawyer_slot_time (lawyer_id, starts_at, ends_at),
    KEY ix_lawyer_slots_available (lawyer_id, is_active, starts_at),
    CONSTRAINT fk_lawyer_slots_profile
        FOREIGN KEY (lawyer_id) REFERENCES lawyer_profiles (id)
) ENGINE=InnoDB;

CREATE TABLE legal_appointments (
    id INT NOT NULL AUTO_INCREMENT,
    request_id INT NOT NULL,
    slot_id INT NOT NULL,
    proposed_slot_id INT NULL,
    mode VARCHAR(20) NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'pending_confirmation',
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_legal_appointments_request (request_id),
    KEY ix_legal_appointments_slot (slot_id),
    KEY ix_legal_appointments_status (status),
    CONSTRAINT fk_legal_appointments_request
        FOREIGN KEY (request_id) REFERENCES legal_consultation_requests (id),
    CONSTRAINT fk_legal_appointments_slot
        FOREIGN KEY (slot_id) REFERENCES lawyer_availability_slots (id),
    CONSTRAINT fk_legal_appointments_proposed_slot
        FOREIGN KEY (proposed_slot_id) REFERENCES lawyer_availability_slots (id)
) ENGINE=InnoDB;

CREATE TABLE consultation_messages (
    id INT NOT NULL AUTO_INCREMENT,
    request_id INT NOT NULL,
    sender_id INT NOT NULL,
    body TEXT NOT NULL,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    KEY ix_consultation_messages_request_created (request_id, created_at),
    CONSTRAINT fk_consultation_messages_request
        FOREIGN KEY (request_id) REFERENCES legal_consultation_requests (id),
    CONSTRAINT fk_consultation_messages_sender
        FOREIGN KEY (sender_id) REFERENCES auth_users (id)
) ENGINE=InnoDB;

CREATE TABLE user_notifications (
    id INT NOT NULL AUTO_INCREMENT,
    recipient_id INT NOT NULL,
    event_type VARCHAR(50) NOT NULL,
    resource_id INT NOT NULL,
    message VARCHAR(255) NOT NULL,
    created_at DATETIME NOT NULL,
    read_at DATETIME NULL,
    PRIMARY KEY (id),
    KEY ix_user_notifications_recipient_created (recipient_id, created_at),
    CONSTRAINT fk_user_notifications_recipient
        FOREIGN KEY (recipient_id) REFERENCES auth_users (id)
) ENGINE=InnoDB;

-- Reuse legacy public-user credentials instead of making the legacy users
-- table an active authentication store. Conflicting emails are left untouched
-- for explicit account reconciliation rather than merging unrelated roles.
INSERT INTO auth_users (email, password_hash, role, is_active, created_at)
SELECT legacy.email, legacy.password_hash, 'public_user', legacy.is_active,
             legacy.created_at
FROM users AS legacy
LEFT JOIN auth_users AS existing_account
    ON LOWER(existing_account.email) = LOWER(legacy.email)
WHERE legacy.role = 'public_user'
    AND existing_account.id IS NULL;

INSERT INTO user_profiles (user_id, full_name, location, preferred_language)
SELECT account.id, legacy.full_name, NULL, 'en'
FROM users AS legacy
JOIN auth_users AS account
    ON LOWER(account.email) = LOWER(legacy.email)
 AND account.role = 'public_user'
LEFT JOIN user_profiles AS profile ON profile.user_id = account.id
WHERE legacy.role = 'public_user'
    AND profile.user_id IS NULL;

INSERT INTO assistance_queries
        (user_id, question, category, analysis_status, created_at)
SELECT account.id, legacy_query.question, legacy_query.category,
             legacy_query.status, legacy_query.created_at
FROM legal_queries AS legacy_query
JOIN users AS legacy_user ON legacy_user.id = legacy_query.user_id
JOIN auth_users AS account
    ON LOWER(account.email) = LOWER(legacy_user.email)
 AND account.role = 'public_user';
