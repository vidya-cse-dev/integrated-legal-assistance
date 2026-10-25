CREATE TABLE users (
    id INT NOT NULL AUTO_INCREMENT,
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(255) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(30) NOT NULL DEFAULT 'public_user',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_users_email (email),
    KEY ix_users_role (role)
) ENGINE=InnoDB;

CREATE TABLE lawyers (
    id INT NOT NULL AUTO_INCREMENT,
    name VARCHAR(150) NOT NULL,
    specialization VARCHAR(100) NOT NULL,
    experience SMALLINT UNSIGNED NOT NULL,
    location VARCHAR(100) NOT NULL,
    languages VARCHAR(255) NOT NULL,
    consultation_fee DECIMAL(10, 2) NOT NULL,
    description TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_demo BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (id),
    KEY ix_lawyers_active (is_active)
) ENGINE=InnoDB;

INSERT INTO lawyers
    (id, name, specialization, experience, location, languages,
     consultation_fee, description, is_active, is_demo)
VALUES
    (1, 'Ananya Sharma', 'Family Law', 8, 'Bengaluru',
     'English, Kannada, Hindi', 400.00,
     'Family disputes, divorce proceedings and maintenance matters.', TRUE, TRUE),
    (2, 'Rahul Mehta', 'Property Law', 10, 'Bengaluru',
     'English, Hindi', 800.00,
     'Property disputes, rental agreements and documentation.', TRUE, TRUE),
    (3, 'Priya Nair', 'Consumer Rights', 6, 'Mysuru',
     'English, Kannada, Malayalam', 600.00,
     'Consumer complaints, refunds and service-related disputes.', TRUE, TRUE),
    (4, 'Arjun Rao', 'Cyber Law', 7, 'Bengaluru',
     'English, Kannada', 1000.00,
     'Online fraud, digital privacy and cybercrime-related matters.', TRUE, TRUE),
    (5, 'Sneha Reddy', 'Employment Law', 5, 'Hyderabad',
     'English, Telugu, Hindi', 1200.00,
     'Workplace disputes, employment agreements and labour matters.', TRUE, TRUE),
    (6, 'Kiran Kumar', 'Criminal Law', 12, 'Bengaluru',
     'English, Kannada, Hindi', 1800.00,
     'Criminal proceedings, legal representation and case guidance.', TRUE, TRUE);

CREATE TABLE legal_queries (
    id INT NOT NULL AUTO_INCREMENT,
    user_id INT NOT NULL,
    question TEXT NOT NULL,
    category VARCHAR(100) NOT NULL DEFAULT 'General',
    status VARCHAR(30) NOT NULL DEFAULT 'submitted',
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    KEY ix_legal_queries_user_created (user_id, created_at),
    CONSTRAINT fk_legal_queries_user
        FOREIGN KEY (user_id) REFERENCES users (id)
) ENGINE=InnoDB;

CREATE TABLE consultation_requests (
    id INT NOT NULL AUTO_INCREMENT,
    user_id INT NOT NULL,
    lawyer_id INT NULL,
    subject VARCHAR(200) NOT NULL,
    description TEXT NOT NULL,
    contact_name VARCHAR(150) NOT NULL,
    contact_email VARCHAR(255) NOT NULL,
    contact_phone VARCHAR(50) NOT NULL,
    requested_date DATETIME NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'Pending',
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    KEY ix_consultation_requests_user (user_id),
    KEY ix_consultation_requests_lawyer (lawyer_id),
    CONSTRAINT fk_consultation_requests_user
        FOREIGN KEY (user_id) REFERENCES users (id),
    CONSTRAINT fk_consultation_requests_lawyer
        FOREIGN KEY (lawyer_id) REFERENCES lawyers (id)
) ENGINE=InnoDB;
