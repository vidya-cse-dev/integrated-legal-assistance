-- Fresh-install base tables required by migrations 001 and 002.
-- Before running, confirm that neither table exists. This migration is not
-- idempotent and must never be used to overwrite an existing schema.

CREATE TABLE court_access_requests (
    id INT NOT NULL AUTO_INCREMENT,
    court_name VARCHAR(200) NOT NULL,
    court_type VARCHAR(100) NOT NULL,
    email VARCHAR(255) NOT NULL,
    contact_person VARCHAR(150) NOT NULL,
    address TEXT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    review_notes TEXT NULL,
    created_at DATETIME NOT NULL,
    reviewed_at DATETIME NULL,
    PRIMARY KEY (id),
    KEY ix_court_access_requests_email (email),
    KEY ix_court_access_requests_status (status)
) ENGINE=InnoDB;

CREATE TABLE court_cases (
    id INT NOT NULL AUTO_INCREMENT,
    case_number VARCHAR(100) NOT NULL,
    title VARCHAR(250) NOT NULL,
    case_type VARCHAR(100) NOT NULL,
    court_name VARCHAR(200) NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'pending',
    filing_date DATE NOT NULL,
    decision_date DATE NULL,
    next_hearing_date DATE NULL,
    description TEXT NULL,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_court_cases_case_number (case_number),
    KEY ix_court_cases_status (status)
) ENGINE=InnoDB;