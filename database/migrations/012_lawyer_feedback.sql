CREATE TABLE IF NOT EXISTS lawyer_feedback (
    id INT NOT NULL AUTO_INCREMENT,
    consultation_id INT NOT NULL,
    lawyer_id INT NOT NULL,
    reviewer_user_id INT NOT NULL,
    rating TINYINT NOT NULL,
    comment TEXT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_lawyer_feedback_consultation (consultation_id),
    KEY idx_lawyer_feedback_lawyer (lawyer_id),
    KEY idx_lawyer_feedback_reviewer (reviewer_user_id),
    CONSTRAINT ck_lawyer_feedback_rating CHECK (rating BETWEEN 1 AND 5)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
