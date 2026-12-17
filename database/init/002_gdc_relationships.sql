BEGIN;

-- 1. GDC cases
CREATE TABLE IF NOT EXISTS research.cases (
    case_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    study_id BIGINT NOT NULL,
    external_case_id UUID NOT NULL,
    submitter_id VARCHAR(150),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_cases_study
        FOREIGN KEY (study_id)
        REFERENCES research.studies(study_id)
        ON DELETE RESTRICT,

    CONSTRAINT uq_cases_study_external
        UNIQUE (study_id, external_case_id)
);

CREATE INDEX IF NOT EXISTS idx_cases_submitter_id
    ON research.cases(submitter_id);

CREATE INDEX IF NOT EXISTS idx_cases_metadata
    ON research.cases USING GIN(metadata);

-- 2. Add GDC case relationship to samples
ALTER TABLE research.samples
    ADD COLUMN IF NOT EXISTS case_id BIGINT;

-- Allow samples to be stored without a legacy patient record.
ALTER TABLE research.samples
    ALTER COLUMN patient_id DROP NOT NULL;

-- Add foreign key only if it does not already exist.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'fk_samples_case'
          AND conrelid = 'research.samples'::regclass
    ) THEN
        ALTER TABLE research.samples
            ADD CONSTRAINT fk_samples_case
            FOREIGN KEY (case_id)
            REFERENCES research.cases(case_id)
            ON DELETE RESTRICT;
    END IF;
END
$$;

CREATE INDEX IF NOT EXISTS idx_samples_case
    ON research.samples(case_id);


-- 3. Ensure sample identifiers are unique within a GDC case.
CREATE UNIQUE INDEX IF NOT EXISTS uq_samples_case_external
    ON research.samples(case_id, external_sample_id)
    WHERE case_id IS NOT NULL;

-- 4. A GDC file may exist without an assay record.
ALTER TABLE research.files
    ALTER COLUMN assay_id DROP NOT NULL;

-- 5. Many-to-many relationship: files <-> cases.
CREATE TABLE IF NOT EXISTS research.file_cases (
    file_id BIGINT NOT NULL,
    case_id BIGINT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT pk_file_cases
        PRIMARY KEY (file_id, case_id),

    CONSTRAINT fk_file_cases_file
        FOREIGN KEY (file_id)
        REFERENCES research.files(file_id)
        ON DELETE RESTRICT,

    CONSTRAINT fk_file_cases_case
        FOREIGN KEY (case_id)
        REFERENCES research.cases(case_id)
        ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_file_cases_case
    ON research.file_cases(case_id);

-- 6. Many-to-many relationship: files <-> samples.
CREATE TABLE IF NOT EXISTS research.file_samples (
    file_id BIGINT NOT NULL,
    sample_id BIGINT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT pk_file_samples
        PRIMARY KEY (file_id, sample_id),

    CONSTRAINT fk_file_samples_file
        FOREIGN KEY (file_id)
        REFERENCES research.files(file_id)
        ON DELETE RESTRICT,

    CONSTRAINT fk_file_samples_sample
        FOREIGN KEY (sample_id)
        REFERENCES research.samples(sample_id)
        ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_file_samples_sample
    ON research.file_samples(sample_id);

-- Ensure every GDC file UUID is globally unique.
CREATE UNIQUE INDEX IF NOT EXISTS uq_files_external_file_id
    ON research.files(external_file_id)
    WHERE external_file_id IS NOT NULL;

COMMIT;
