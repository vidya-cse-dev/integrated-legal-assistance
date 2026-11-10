ALTER TABLE lawyers
    ADD COLUMN source_lawyer_id VARCHAR(10) NULL,
    ADD UNIQUE KEY uq_lawyers_source_lawyer_id (source_lawyer_id);
