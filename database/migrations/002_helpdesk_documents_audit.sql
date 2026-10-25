CREATE TABLE support_tickets (
    id INT NOT NULL AUTO_INCREMENT,
    ticket_key VARCHAR(24) NOT NULL,
    subject VARCHAR(200) NOT NULL,
    description TEXT NOT NULL,
    category VARCHAR(40) NOT NULL,
    priority VARCHAR(20) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'open',
    requester_id INT NOT NULL,
    assigned_admin_id INT NULL,
    resolution_notes TEXT NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_support_tickets_ticket_key (ticket_key),
    KEY ix_support_tickets_id (id),
    KEY ix_support_tickets_status (status),
    KEY ix_support_tickets_priority (priority),
    KEY ix_support_tickets_requester_id (requester_id),
    CONSTRAINT fk_support_tickets_requester
        FOREIGN KEY (requester_id) REFERENCES auth_users (id),
    CONSTRAINT fk_support_tickets_assigned_admin
        FOREIGN KEY (assigned_admin_id) REFERENCES auth_users (id)
) ENGINE=InnoDB;

CREATE TABLE ticket_status_history (
    id INT NOT NULL AUTO_INCREMENT,
    ticket_id INT NOT NULL,
    changed_by_id INT NOT NULL,
    previous_status VARCHAR(20) NULL,
    new_status VARCHAR(20) NOT NULL,
    note VARCHAR(500) NULL,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    KEY ix_ticket_status_history_id (id),
    KEY ix_ticket_status_history_ticket_id (ticket_id),
    CONSTRAINT fk_ticket_status_history_ticket
        FOREIGN KEY (ticket_id) REFERENCES support_tickets (id),
    CONSTRAINT fk_ticket_status_history_actor
        FOREIGN KEY (changed_by_id) REFERENCES auth_users (id)
) ENGINE=InnoDB;

CREATE TABLE ticket_internal_notes (
    id INT NOT NULL AUTO_INCREMENT,
    ticket_id INT NOT NULL,
    author_id INT NOT NULL,
    body TEXT NOT NULL,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    KEY ix_ticket_internal_notes_id (id),
    KEY ix_ticket_internal_notes_ticket_id (ticket_id),
    CONSTRAINT fk_ticket_internal_notes_ticket
        FOREIGN KEY (ticket_id) REFERENCES support_tickets (id),
    CONSTRAINT fk_ticket_internal_notes_author
        FOREIGN KEY (author_id) REFERENCES auth_users (id)
) ENGINE=InnoDB;

CREATE TABLE court_documents (
    id INT NOT NULL AUTO_INCREMENT,
    case_id INT NOT NULL,
    filename VARCHAR(255) NOT NULL,
    document_type VARCHAR(40) NOT NULL,
    stored_filename VARCHAR(64) NOT NULL,
    content_type VARCHAR(100) NOT NULL DEFAULT 'application/pdf',
    size_bytes INT NOT NULL,
    uploaded_by_id INT NOT NULL,
    uploaded_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_court_documents_stored_filename (stored_filename),
    KEY ix_court_documents_id (id),
    KEY ix_court_documents_case_id (case_id),
    CONSTRAINT fk_court_documents_case
        FOREIGN KEY (case_id) REFERENCES court_cases (id),
    CONSTRAINT fk_court_documents_uploader
        FOREIGN KEY (uploaded_by_id) REFERENCES auth_users (id)
) ENGINE=InnoDB;

CREATE TABLE admin_audit_logs (
    id INT NOT NULL AUTO_INCREMENT,
    actor_id INT NULL,
    action VARCHAR(100) NOT NULL,
    record_type VARCHAR(50) NOT NULL,
    record_id VARCHAR(64) NOT NULL,
    details TEXT NULL,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    KEY ix_admin_audit_logs_id (id),
    KEY ix_admin_audit_logs_actor_id (actor_id),
    KEY ix_admin_audit_logs_action (action),
    KEY ix_admin_audit_logs_created_at (created_at),
    CONSTRAINT fk_admin_audit_logs_actor
        FOREIGN KEY (actor_id) REFERENCES auth_users (id)
) ENGINE=InnoDB;
