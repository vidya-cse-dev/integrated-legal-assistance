ALTER TABLE lawyers
    ADD COLUMN practice_level VARCHAR(16) NOT NULL DEFAULT 'licensed',
    ADD COLUMN supervisor_name VARCHAR(150) NULL;
