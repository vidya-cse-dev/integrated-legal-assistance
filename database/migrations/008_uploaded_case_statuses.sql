CREATE TABLE uploaded_case_statuses (
    id INT NOT NULL AUTO_INCREMENT,
    dataset_id INT NOT NULL,
    case_number VARCHAR(100) NOT NULL,
    case_key VARCHAR(100) NOT NULL,
    title VARCHAR(250) NOT NULL,
    case_type VARCHAR(100) NOT NULL,
    court_name VARCHAR(200) NOT NULL,
    filing_date DATE NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    decision_date DATE NULL,
    public_user_id INT NULL,
    lawyer_user_id INT NULL,
    updated_by_id INT NOT NULL,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_uploaded_case_status_dataset_case (dataset_id, case_key),
    KEY ix_uploaded_case_statuses_dataset_id (dataset_id),
    KEY ix_uploaded_case_statuses_public_user_id (public_user_id),
    KEY ix_uploaded_case_statuses_lawyer_user_id (lawyer_user_id),
    CONSTRAINT fk_uploaded_case_statuses_dataset
        FOREIGN KEY (dataset_id) REFERENCES dataset_uploads (id) ON DELETE CASCADE,
    CONSTRAINT fk_uploaded_case_statuses_public_user
        FOREIGN KEY (public_user_id) REFERENCES auth_users (id) ON DELETE SET NULL,
    CONSTRAINT fk_uploaded_case_statuses_lawyer_user
        FOREIGN KEY (lawyer_user_id) REFERENCES auth_users (id) ON DELETE SET NULL,
    CONSTRAINT fk_uploaded_case_statuses_updated_by
        FOREIGN KEY (updated_by_id) REFERENCES auth_users (id)
);
