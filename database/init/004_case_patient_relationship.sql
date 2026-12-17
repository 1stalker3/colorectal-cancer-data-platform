BEGIN;

ALTER TABLE research.cases
    ADD COLUMN IF NOT EXISTS patient_id BIGINT;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'fk_cases_patient'
          AND conrelid = 'research.cases'::regclass
    ) THEN
        ALTER TABLE research.cases
            ADD CONSTRAINT fk_cases_patient
            FOREIGN KEY (patient_id)
            REFERENCES research.patients(patient_id)
            ON DELETE RESTRICT;
    END IF;
END
$$;

CREATE INDEX IF NOT EXISTS idx_cases_patient
    ON research.cases(patient_id);

COMMIT;
