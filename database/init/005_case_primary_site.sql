BEGIN;

-- Store the clinical primary site at the case level.
-- Source: GDC Cases API, primary_site field.
-- Values are preserved exactly as provided by the source.

ALTER TABLE research.cases
    ADD COLUMN IF NOT EXISTS primary_site VARCHAR(150);

COMMENT ON COLUMN research.cases.primary_site IS
    'Primary anatomical site of the case as reported by the source dataset.';

COMMIT;
