CREATE TABLE auth_users (
    id INT NOT NULL AUTO_INCREMENT,
    email VARCHAR(255) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL,
    access_request_id INT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_auth_users_email (email),
    UNIQUE KEY uq_auth_users_access_request_id (access_request_id),
    KEY ix_auth_users_id (id),
    KEY ix_auth_users_role (role),
    CONSTRAINT fk_auth_users_access_request
        FOREIGN KEY (access_request_id)
        REFERENCES court_access_requests (id)
) ENGINE=InnoDB;

CREATE TABLE staff_invites (
    id INT NOT NULL AUTO_INCREMENT,
    access_request_id INT NOT NULL,
    token_digest CHAR(64) NOT NULL,
    expires_at DATETIME NOT NULL,
    used_at DATETIME NULL,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_staff_invites_token_digest (token_digest),
    KEY ix_staff_invites_id (id),
    CONSTRAINT fk_staff_invites_access_request
        FOREIGN KEY (access_request_id)
        REFERENCES court_access_requests (id)
) ENGINE=InnoDB;
