SET @workflow_stage_exists := (
    SELECT COUNT(*)
    FROM information_schema.columns
    WHERE table_schema = DATABASE()
      AND table_name = 'uploaded_case_statuses'
      AND column_name = 'workflow_stage'
);

SET @workflow_stage_sql := IF(
    @workflow_stage_exists = 0,
    'ALTER TABLE uploaded_case_statuses ADD COLUMN workflow_stage VARCHAR(20) NOT NULL DEFAULT ''pending''',
    'SELECT 1'
);
PREPARE workflow_stage_statement FROM @workflow_stage_sql;
EXECUTE workflow_stage_statement;
DEALLOCATE PREPARE workflow_stage_statement;
