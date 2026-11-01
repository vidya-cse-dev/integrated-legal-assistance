ALTER TABLE lawyers
    ADD COLUMN auth_user_id INT NULL,
    ADD COLUMN availability VARCHAR(20) NOT NULL DEFAULT 'Available',
    ADD COLUMN profile_photo_filename VARCHAR(80) NULL,
    ADD UNIQUE KEY uq_lawyers_auth_user_id (auth_user_id),
    ADD CONSTRAINT fk_lawyers_auth_user_id
        FOREIGN KEY (auth_user_id) REFERENCES auth_users (id)
        ON DELETE SET NULL;