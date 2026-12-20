CREATE TABLE IF NOT EXISTS lawyer_feedback (
    id INT NOT NULL AUTO_INCREMENT,
    consultation_id INT NOT NULL,
    lawyer_id INT NOT NULL,
    reviewer_user_id INT NOT NULL,
    rating INT NOT NULL,
    comment TEXT NULL,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_lawyer_feedback_consultation (consultation_id),
    KEY ix_lawyer_feedback_id (id),
    KEY ix_lawyer_feedback_lawyer_id (lawyer_id),
    KEY ix_lawyer_feedback_reviewer_user_id (reviewer_user_id),
    CONSTRAINT ck_lawyer_feedback_rating CHECK (rating BETWEEN 1 AND 5)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
