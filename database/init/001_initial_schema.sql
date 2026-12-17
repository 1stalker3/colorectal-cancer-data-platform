CREATE SCHEMA IF NOT EXISTS research AUTHORIZATION crc_admin;

CREATE TABLE IF NOT EXISTS research.studies (
    study_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source VARCHAR(50) NOT NULL,
    accession VARCHAR(100) NOT NULL,
    title TEXT NOT NULL,
    disease VARCHAR(100),
    data_type VARCHAR(100),
    organism VARCHAR(100) DEFAULT 'Homo sapiens',
    description TEXT,
    source_url TEXT,
    release_version VARCHAR(100),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_studies_source_accession UNIQUE (source, accession)
);

CREATE TABLE IF NOT EXISTS research.patients (
    patient_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    study_id BIGINT NOT NULL,
    external_patient_id VARCHAR(150) NOT NULL,
    sex VARCHAR(30),
    age_at_diagnosis NUMERIC(5,2),
    diagnosis VARCHAR(200),
    tumor_site VARCHAR(100),
    tumor_stage VARCHAR(50),
    vital_status VARCHAR(50),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT fk_patients_study
        FOREIGN KEY (study_id)
        REFERENCES research.studies(study_id)
        ON DELETE RESTRICT,
    CONSTRAINT uq_patients_study_external
        UNIQUE (study_id, external_patient_id),
    CONSTRAINT chk_patient_age
        CHECK (age_at_diagnosis IS NULL OR age_at_diagnosis BETWEEN 0 AND 120)
);

CREATE INDEX IF NOT EXISTS idx_patients_diagnosis
    ON research.patients(diagnosis);

CREATE INDEX IF NOT EXISTS idx_patients_tumor_site
    ON research.patients(tumor_site);

CREATE TABLE IF NOT EXISTS research.samples (
    sample_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    patient_id BIGINT NOT NULL,
    external_sample_id VARCHAR(150) NOT NULL,
    sample_type VARCHAR(100) NOT NULL,
    tissue_type VARCHAR(100),
    tumor_status VARCHAR(50),
    collection_date DATE,
    preservation_method VARCHAR(100),
    tumor_percentage NUMERIC(5,2),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT fk_samples_patient
        FOREIGN KEY (patient_id)
        REFERENCES research.patients(patient_id)
        ON DELETE RESTRICT,
    CONSTRAINT uq_samples_patient_external
        UNIQUE (patient_id, external_sample_id),
    CONSTRAINT chk_tumor_percentage
        CHECK (tumor_percentage IS NULL OR tumor_percentage BETWEEN 0 AND 100)
);

CREATE INDEX IF NOT EXISTS idx_samples_patient
    ON research.samples(patient_id);

CREATE INDEX IF NOT EXISTS idx_samples_type
    ON research.samples(sample_type);

CREATE INDEX IF NOT EXISTS idx_samples_tumor_status
    ON research.samples(tumor_status);

CREATE TABLE IF NOT EXISTS research.assays (
    assay_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sample_id BIGINT NOT NULL,
    external_assay_id VARCHAR(150),
    assay_type VARCHAR(100) NOT NULL,
    platform VARCHAR(150),
    technology VARCHAR(100),
    reference_genome VARCHAR(50),
    pipeline_name VARCHAR(150),
    pipeline_version VARCHAR(100),
    assay_date DATE,
    quality_status VARCHAR(50),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT fk_assays_sample
        FOREIGN KEY (sample_id)
        REFERENCES research.samples(sample_id)
        ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_assays_sample
    ON research.assays(sample_id);

CREATE INDEX IF NOT EXISTS idx_assays_type
    ON research.assays(assay_type);

CREATE INDEX IF NOT EXISTS idx_assays_reference_genome
    ON research.assays(reference_genome);

CREATE TABLE IF NOT EXISTS research.files (
    file_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    assay_id BIGINT NOT NULL,
    external_file_id VARCHAR(150),
    file_name TEXT NOT NULL,
    file_format VARCHAR(50) NOT NULL,
    file_role VARCHAR(100),
    file_size_bytes BIGINT,
    checksum_algorithm VARCHAR(30),
    checksum_value VARCHAR(256),
    storage_uri TEXT,
    access_level VARCHAR(50),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT fk_files_assay
        FOREIGN KEY (assay_id)
        REFERENCES research.assays(assay_id)
        ON DELETE RESTRICT,
    CONSTRAINT chk_file_size
        CHECK (file_size_bytes IS NULL OR file_size_bytes >= 0),
    CONSTRAINT uq_files_assay_external
        UNIQUE (assay_id, external_file_id)
);

CREATE INDEX IF NOT EXISTS idx_files_assay
    ON research.files(assay_id);

CREATE INDEX IF NOT EXISTS idx_files_format
    ON research.files(file_format);

CREATE INDEX IF NOT EXISTS idx_files_access_level
    ON research.files(access_level);
