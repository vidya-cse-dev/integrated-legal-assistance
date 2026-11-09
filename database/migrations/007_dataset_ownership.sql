ALTER TABLE dataset_uploads
    ADD COLUMN uploaded_by_id INT NULL,
    ADD COLUMN uploaded_at DATETIME NULL,
    ADD COLUMN source_type VARCHAR(80) NOT NULL DEFAULT 'unknown',
    ADD COLUMN processing_status VARCHAR(40) NOT NULL DEFAULT 'unknown',
    ADD KEY ix_dataset_uploads_uploaded_by_id (uploaded_by_id),
    ADD CONSTRAINT fk_dataset_uploads_uploader
        FOREIGN KEY (uploaded_by_id) REFERENCES auth_users (id);

UPDATE dataset_uploads AS dataset
LEFT JOIN auth_users AS uploader
    ON LOWER(uploader.email) = LOWER(dataset.uploaded_by)
SET dataset.uploaded_by_id = uploader.id
WHERE dataset.uploaded_by_id IS NULL;

UPDATE dataset_uploads
SET uploaded_at = created_at
WHERE uploaded_at IS NULL;

UPDATE dataset_uploads
SET source_type = CASE
    WHEN JSON_VALID(validation_report)
        THEN COALESCE(
            NULLIF(JSON_UNQUOTE(JSON_EXTRACT(validation_report, '$.dataset_type')), ''),
            'unknown'
        )
    ELSE 'unknown'
END,
processing_status = CASE
    WHEN JSON_VALID(validation_report)
        THEN COALESCE(
            NULLIF(JSON_UNQUOTE(JSON_EXTRACT(validation_report, '$.processing_status')), ''),
            'unknown'
        )
    ELSE 'unknown'
END;

ALTER TABLE dataset_uploads
    MODIFY COLUMN uploaded_at DATETIME NOT NULL;
