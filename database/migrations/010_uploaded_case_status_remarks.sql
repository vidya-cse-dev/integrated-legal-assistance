SET @status_remarks_exists := (
    SELECT COUNT(*)
    FROM information_schema.columns
    WHERE table_schema = DATABASE()
      AND table_name = 'uploaded_case_statuses'
      AND column_name = 'status_remarks'
);

SET @status_remarks_sql := IF(
    @status_remarks_exists = 0,
    'ALTER TABLE uploaded_case_statuses ADD COLUMN status_remarks TEXT NULL',
    'SELECT 1'
);
PREPARE status_remarks_statement FROM @status_remarks_sql;
EXECUTE status_remarks_statement;
DEALLOCATE PREPARE status_remarks_statement;

SET @status_source_exists := (
    SELECT COUNT(*)
    FROM information_schema.columns
    WHERE table_schema = DATABASE()
      AND table_name = 'uploaded_case_statuses'
      AND column_name = 'status_source'
);

SET @status_source_sql := IF(
    @status_source_exists = 0,
    'ALTER TABLE uploaded_case_statuses ADD COLUMN status_source VARCHAR(32) NOT NULL DEFAULT ''manual_verification''',
    'SELECT 1'
);
PREPARE status_source_statement FROM @status_source_sql;
EXECUTE status_source_statement;
DEALLOCATE PREPARE status_source_statement;

UPDATE uploaded_case_statuses
SET status = 'ongoing'
WHERE status = 'in_progress';
