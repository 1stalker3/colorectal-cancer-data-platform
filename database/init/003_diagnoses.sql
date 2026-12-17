BEGIN;

-- Clinical diagnoses retrieved from the GDC Cases API.
-- One case may have multiple diagnosis records.

CREATE TABLE IF NOT EXISTS research.diagnoses (
    diagnosis_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    case_id BIGINT NOT NULL,

    external_diagnosis_id UUID NOT NULL,
    submitter_id VARCHAR(200) NOT NULL,

    primary_diagnosis TEXT,
    tissue_or_organ_of_origin TEXT,
    site_of_resection_or_biopsy TEXT,
    icd_10_code VARCHAR(30),
    morphology VARCHAR(30),

    classification_of_tumor VARCHAR(100),
    diagnosis_is_primary_disease BOOLEAN,

    ajcc_pathologic_stage VARCHAR(100),
    ajcc_pathologic_t VARCHAR(30),
    ajcc_pathologic_n VARCHAR(30),
    ajcc_pathologic_m VARCHAR(30),

    age_at_diagnosis INTEGER,
    year_of_diagnosis INTEGER,

    tumor_grade VARCHAR(100),
    last_known_disease_status VARCHAR(150),

    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_diagnoses_case
        FOREIGN KEY (case_id)
        REFERENCES research.cases(case_id)
        ON DELETE RESTRICT,

    CONSTRAINT uq_diagnoses_external_id
        UNIQUE (external_diagnosis_id),

    CONSTRAINT chk_diagnoses_age
        CHECK (age_at_diagnosis IS NULL OR age_at_diagnosis >= 0),

    CONSTRAINT chk_diagnoses_year
        CHECK (year_of_diagnosis IS NULL OR year_of_diagnosis BETWEEN 1800 AND 2200)
);

CREATE INDEX IF NOT EXISTS idx_diagnoses_case
    ON research.diagnoses(case_id);

CREATE INDEX IF NOT EXISTS idx_diagnoses_icd10
    ON research.diagnoses(icd_10_code);

CREATE INDEX IF NOT EXISTS idx_diagnoses_morphology
    ON research.diagnoses(morphology);

CREATE INDEX IF NOT EXISTS idx_diagnoses_stage
    ON research.diagnoses(ajcc_pathologic_stage);

CREATE INDEX IF NOT EXISTS idx_diagnoses_classification
    ON research.diagnoses(classification_of_tumor);

CREATE INDEX IF NOT EXISTS idx_diagnoses_metadata
    ON research.diagnoses USING GIN(metadata);

COMMIT;
