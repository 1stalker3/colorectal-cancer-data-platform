BEGIN;

-- Deterministic test fixtures.
-- All records are rolled back at the end of this test transaction.

INSERT INTO research.studies (source, accession, title)
VALUES ('CI_TEST', 'CI_ANALYTICAL_VIEWS', 'Analytical views regression test');

INSERT INTO research.patients (study_id, external_patient_id, sex, vital_status)
SELECT study_id, patient_id, sex, vital_status
FROM research.studies
CROSS JOIN (
    VALUES
        ('CI-PATIENT-001', 'female', 'Alive'),
        ('CI-PATIENT-002', 'male', 'Alive'),
        ('CI-PATIENT-003', 'female', 'Dead'),
        ('CI-PATIENT-004', 'male', 'Alive')
) AS fixtures(patient_id, sex, vital_status)
WHERE source = 'CI_TEST'
  AND accession = 'CI_ANALYTICAL_VIEWS';

INSERT INTO research.cases (
    study_id, external_case_id, submitter_id, patient_id, primary_site
)
SELECT
    st.study_id,
    fixtures.external_case_id::UUID,
    fixtures.submitter_id,
    p.patient_id,
    fixtures.primary_site
FROM research.studies st
CROSS JOIN (
    VALUES
        ('00000000-0000-0000-0000-000000000001',
         'CI-CASE-001', 'Colon'),
        ('00000000-0000-0000-0000-000000000002',
         'CI-CASE-002', 'Rectum'),
        ('00000000-0000-0000-0000-000000000003',
         'CI-CASE-003', 'Colon'),
        ('00000000-0000-0000-0000-000000000004',
         'CI-CASE-004', 'Rectosigmoid junction')
) AS fixtures(external_case_id, submitter_id, primary_site)
JOIN research.patients p
  ON p.external_patient_id = CASE fixtures.submitter_id
       WHEN 'CI-CASE-001' THEN 'CI-PATIENT-001'
       WHEN 'CI-CASE-002' THEN 'CI-PATIENT-002'
       WHEN 'CI-CASE-003' THEN 'CI-PATIENT-003'
       WHEN 'CI-CASE-004' THEN 'CI-PATIENT-001'
     END
WHERE st.source = 'CI_TEST'
  AND st.accession = 'CI_ANALYTICAL_VIEWS';

INSERT INTO research.diagnoses (
    case_id,
    external_diagnosis_id,
    submitter_id,
    primary_diagnosis,
    icd_10_code,
    morphology,
    diagnosis_is_primary_disease,
    age_at_diagnosis,
    year_of_diagnosis
)
SELECT
    c.case_id,
    fixtures.external_diagnosis_id::UUID,
    fixtures.submitter_id,
    fixtures.primary_diagnosis,
    fixtures.icd_10_code,
    fixtures.morphology,
    fixtures.is_primary,
    fixtures.age_at_diagnosis,
    fixtures.year_of_diagnosis
FROM (
    VALUES
        ('00000000-0000-0000-0000-000000000001',
         '00000000-0000-0000-0000-000000000011',
         'CI-DIAGNOSIS-001', 'Primary colorectal cancer',
         'C18.7', '8140/3', TRUE, 65, 2020),
        ('00000000-0000-0000-0000-000000000001',
         '00000000-0000-0000-0000-000000000012',
         'CI-DIAGNOSIS-002', 'Additional diagnosis',
         'C77.2', '8010/3', FALSE, 65, 2020),
        ('00000000-0000-0000-0000-000000000001',
         '00000000-0000-0000-0000-000000000013',
         'CI-DIAGNOSIS-003', 'Unclassified diagnosis',
         'C18.9', '8140/3', NULL, 65, 2020),
        ('00000000-0000-0000-0000-000000000002',
         '00000000-0000-0000-0000-000000000014',
         'CI-DIAGNOSIS-004', 'Diagnosis without primary classification',
         'C20', '8140/3', NULL, 70, 2021),
        ('00000000-0000-0000-0000-000000000003',
         '00000000-0000-0000-0000-000000000015',
         'CI-DIAGNOSIS-005', 'Primary rectal cancer',
         'C20', '8140/3', TRUE, 58, 2022),
        ('00000000-0000-0000-0000-000000000004',
         '00000000-0000-0000-0000-000000000016',
         'CI-DIAGNOSIS-006', 'Additional diagnosis on second case',
         'C19', '8140/3', FALSE, 66, 2021)
) AS fixtures(
    external_case_id, external_diagnosis_id, submitter_id,
    primary_diagnosis, icd_10_code, morphology, is_primary,
    age_at_diagnosis, year_of_diagnosis
)
JOIN research.cases c
  ON c.external_case_id = fixtures.external_case_id::UUID;

INSERT INTO research.samples (
    patient_id, case_id, external_sample_id, sample_type, tissue_type
)
SELECT
    p.patient_id,
    c.case_id,
    fixtures.external_sample_id,
    fixtures.sample_type,
    fixtures.tissue_type
FROM (
    VALUES
        ('CI-PATIENT-001', '00000000-0000-0000-0000-000000000001',
         'CI-SAMPLE-001', 'Primary Tumor', 'Tumor'),
        ('CI-PATIENT-001', '00000000-0000-0000-0000-000000000001',
         'CI-SAMPLE-002', 'Solid Tissue Normal', 'Normal'),
        ('CI-PATIENT-001', '00000000-0000-0000-0000-000000000004',
         'CI-SAMPLE-003', 'Primary Tumor', 'Tumor')
) AS fixtures(
    external_patient_id, external_case_id,
    external_sample_id, sample_type, tissue_type
)
JOIN research.patients p
  ON p.external_patient_id = fixtures.external_patient_id
JOIN research.cases c
  ON c.external_case_id = fixtures.external_case_id::UUID;

-- A sample may be linked to a patient through its case even when
-- samples.patient_id is NULL.
INSERT INTO research.samples (
    patient_id, case_id, external_sample_id, sample_type, tissue_type
)
SELECT
    NULL,
    c.case_id,
    'CI-SAMPLE-004',
    'Primary Tumor',
    'Tumor'
FROM research.cases c
WHERE c.external_case_id =
    '00000000-0000-0000-0000-000000000001'::UUID;


DO $$
DECLARE
    v_actual BIGINT;
    v_expected BIGINT;
    v_errors BIGINT;
BEGIN
    -- 1. One row per source case.
    SELECT COUNT(*) INTO v_actual
    FROM research.v_case_clinical;

    SELECT COUNT(*) INTO v_expected
    FROM research.cases;

    IF v_actual <> v_expected THEN
        RAISE EXCEPTION
            'FAIL: case view/source count mismatch: view=%, source=%',
            v_actual, v_expected;
    END IF;

    SELECT COUNT(*) INTO v_errors
    FROM (
        SELECT case_id
        FROM research.v_case_clinical
        GROUP BY case_id
        HAVING COUNT(*) <> 1
    ) duplicates;

    IF v_errors <> 0 THEN
        RAISE EXCEPTION
            'FAIL: % duplicated cases in v_case_clinical',
            v_errors;
    END IF;

    -- A case with multiple primary diagnoses would multiply rows.
    SELECT COUNT(*) INTO v_errors
    FROM (
        SELECT case_id
        FROM research.diagnoses
        WHERE diagnosis_is_primary_disease IS TRUE
        GROUP BY case_id
        HAVING COUNT(*) > 1
    ) multiple_primary;

    IF v_errors <> 0 THEN
        RAISE EXCEPTION
            'FAIL: % cases have multiple primary diagnoses',
            v_errors;
    END IF;

    -- 2. One row per source diagnosis.
    SELECT COUNT(*) INTO v_actual
    FROM research.v_diagnosis_detail;

    SELECT COUNT(*) INTO v_expected
    FROM research.diagnoses;

    IF v_actual <> v_expected THEN
        RAISE EXCEPTION
            'FAIL: diagnosis detail/source count mismatch: view=%, source=%',
            v_actual, v_expected;
    END IF;

    SELECT COUNT(*) INTO v_errors
    FROM (
        SELECT diagnosis_id
        FROM research.v_diagnosis_detail
        GROUP BY diagnosis_id
        HAVING COUNT(*) <> 1
    ) duplicates;

    IF v_errors <> 0 THEN
        RAISE EXCEPTION
            'FAIL: % duplicated diagnoses in v_diagnosis_detail',
            v_errors;
    END IF;

    -- Verify that no source diagnosis is missing from the detail view.
    SELECT COUNT(*) INTO v_errors
    FROM research.diagnoses d
    LEFT JOIN research.v_diagnosis_detail v
        ON v.diagnosis_id = d.diagnosis_id
    WHERE v.diagnosis_id IS NULL;

    IF v_errors <> 0 THEN
        RAISE EXCEPTION
            'FAIL: % source diagnoses are missing from v_diagnosis_detail',
            v_errors;
    END IF;

    -- Verify that the view contains no unknown diagnosis records.
    SELECT COUNT(*) INTO v_errors
    FROM research.v_diagnosis_detail v
    LEFT JOIN research.diagnoses d
        ON d.diagnosis_id = v.diagnosis_id
    WHERE d.diagnosis_id IS NULL;

    IF v_errors <> 0 THEN
        RAISE EXCEPTION
            'FAIL: % unknown diagnoses found in v_diagnosis_detail',
            v_errors;
    END IF;

    -- 3. One row per source patient.
    SELECT COUNT(*) INTO v_actual
    FROM research.v_patient_clinical_summary;

    SELECT COUNT(*) INTO v_expected
    FROM research.patients;

    IF v_actual <> v_expected THEN
        RAISE EXCEPTION
            'FAIL: patient summary/source count mismatch: view=%, source=%',
            v_actual, v_expected;
    END IF;

    SELECT COUNT(*) INTO v_errors
    FROM (
        SELECT patient_id
        FROM research.v_patient_clinical_summary
        GROUP BY patient_id
        HAVING COUNT(*) <> 1
    ) duplicates;

    IF v_errors <> 0 THEN
        RAISE EXCEPTION
            'FAIL: % duplicated patients in patient summary',
            v_errors;
    END IF;

    -- 3a. Case counts and JSONB arrays must match source cases.
    SELECT COUNT(*) INTO v_errors
    FROM research.v_patient_clinical_summary v
    WHERE v.case_count <> (
        SELECT COUNT(*)
        FROM research.cases c
        WHERE c.patient_id = v.patient_id
    )
       OR jsonb_array_length(v.cases) <> v.case_count;

    IF v_errors <> 0 THEN
        RAISE EXCEPTION
            'FAIL: case count/JSONB array mismatch in % patient rows',
            v_errors;
    END IF;

    -- A patient with multiple cases must still have exactly one summary row.
    SELECT COUNT(*) INTO v_errors
    FROM research.v_patient_clinical_summary
    WHERE external_patient_id = 'CI-PATIENT-001'
      AND case_count = 2
      AND jsonb_array_length(cases) = 2;

    IF v_errors <> 1 THEN
        RAISE EXCEPTION
            'FAIL: patient with multiple cases is not represented correctly';
    END IF;

    -- A patient without cases, diagnoses or samples must be retained.
    SELECT COUNT(*) INTO v_errors
    FROM research.v_patient_clinical_summary
    WHERE external_patient_id = 'CI-PATIENT-004'
      AND case_count = 0
      AND cases = '[]'::jsonb
      AND diagnosis_count = 0
      AND cardinality(diagnosis_ids) = 0
      AND sample_count = 0
      AND cardinality(sample_ids) = 0;

    IF v_errors <> 1 THEN
        RAISE EXCEPTION
            'FAIL: patient without cases is missing or incorrectly represented';
    END IF;

    -- 4. Every source diagnosis must be represented in patient aggregates.
    SELECT COUNT(*) INTO v_actual
    FROM research.diagnoses;

    SELECT COALESCE(SUM(diagnosis_count), 0) INTO v_expected
    FROM research.v_patient_clinical_summary;

    IF v_actual <> v_expected THEN
        RAISE EXCEPTION
            'FAIL: aggregated diagnosis count mismatch: source=%, summary=%',
            v_actual, v_expected;
    END IF;

    -- Diagnosis categories must match source records.
    SELECT COUNT(*) INTO v_actual
    FROM research.diagnoses
    WHERE diagnosis_is_primary_disease IS TRUE;

    SELECT COALESCE(SUM(primary_diagnosis_count), 0) INTO v_expected
    FROM research.v_patient_clinical_summary;

    IF v_actual <> v_expected THEN
        RAISE EXCEPTION
            'FAIL: primary diagnosis count mismatch: source=%, summary=%',
            v_actual, v_expected;
    END IF;

    SELECT COUNT(*) INTO v_actual
    FROM research.diagnoses
    WHERE diagnosis_is_primary_disease IS FALSE;

    SELECT COALESCE(SUM(additional_diagnosis_count), 0) INTO v_expected
    FROM research.v_patient_clinical_summary;

    IF v_actual <> v_expected THEN
        RAISE EXCEPTION
            'FAIL: additional diagnosis count mismatch: source=%, summary=%',
            v_actual, v_expected;
    END IF;

    SELECT COUNT(*) INTO v_actual
    FROM research.diagnoses
    WHERE diagnosis_is_primary_disease IS NULL;

    SELECT COALESCE(SUM(unclassified_diagnosis_count), 0) INTO v_expected
    FROM research.v_patient_clinical_summary;

    IF v_actual <> v_expected THEN
        RAISE EXCEPTION
            'FAIL: unclassified diagnosis count mismatch: source=%, summary=%',
            v_actual, v_expected;
    END IF;

    -- 5. Diagnosis category totals must reconcile per patient.
    SELECT COUNT(*) INTO v_errors
    FROM research.v_patient_clinical_summary
    WHERE diagnosis_count <>
          primary_diagnosis_count
        + additional_diagnosis_count
        + unclassified_diagnosis_count;

    IF v_errors <> 0 THEN
        RAISE EXCEPTION
            'FAIL: diagnosis category mismatch in % patient rows',
            v_errors;
    END IF;

    -- 6. Every source sample must be represented in patient aggregates.
    SELECT COUNT(*) INTO v_actual
    FROM research.samples;

    SELECT COALESCE(SUM(sample_count), 0) INTO v_expected
    FROM research.v_patient_clinical_summary;

    IF v_actual <> v_expected THEN
        RAISE EXCEPTION
            'FAIL: sample count mismatch: source=%, summary=%',
            v_actual, v_expected;
    END IF;

    -- Tumor samples.
    SELECT COUNT(*) INTO v_actual
    FROM research.samples
    WHERE tissue_type = 'Tumor';

    SELECT COALESCE(SUM(tumor_sample_count), 0) INTO v_expected
    FROM research.v_patient_clinical_summary;

    IF v_actual <> v_expected THEN
        RAISE EXCEPTION
            'FAIL: tumor sample count mismatch: source=%, summary=%',
            v_actual, v_expected;
    END IF;

    -- Normal samples.
    SELECT COUNT(*) INTO v_actual
    FROM research.samples
    WHERE tissue_type = 'Normal';

    SELECT COALESCE(SUM(normal_sample_count), 0) INTO v_expected
    FROM research.v_patient_clinical_summary;

    IF v_actual <> v_expected THEN
        RAISE EXCEPTION
            'FAIL: normal sample count mismatch: source=%, summary=%',
            v_actual, v_expected;
    END IF;

    -- 7. Sample categories must reconcile per patient.
    SELECT COUNT(*) INTO v_errors
    FROM research.v_patient_clinical_summary
    WHERE sample_count <>
          tumor_sample_count + normal_sample_count;

    IF v_errors <> 0 THEN
        RAISE EXCEPTION
            'FAIL: sample category mismatch in % patient rows',
            v_errors;
    END IF;

    -- 8. Arrays must match their corresponding counters.
    SELECT COUNT(*) INTO v_errors
    FROM research.v_patient_clinical_summary
    WHERE cardinality(diagnosis_ids) <> diagnosis_count
       OR cardinality(sample_ids) <> sample_count
       OR cardinality(sample_ids) <> cardinality(external_sample_ids);

    IF v_errors <> 0 THEN
        RAISE EXCEPTION
            'FAIL: array/counter mismatch in % patient rows',
            v_errors;
    END IF;

    -- A sample with NULL samples.patient_id must be aggregated
    -- to the patient through research.cases.patient_id.
    SELECT COUNT(*) INTO v_errors
    FROM research.samples s
    JOIN research.cases c ON c.case_id = s.case_id
    JOIN research.v_patient_clinical_summary v
      ON v.patient_id = c.patient_id
    WHERE s.external_sample_id = 'CI-SAMPLE-004'
      AND s.patient_id IS NULL
      AND 'CI-SAMPLE-004' = ANY(v.external_sample_ids);

    IF v_errors <> 1 THEN
        RAISE EXCEPTION
            'FAIL: sample with NULL patient_id was not correctly aggregated through its case';
    END IF;

    -- 9. Patients without samples must be retained.
    SELECT COUNT(*) INTO v_errors
    FROM research.patients p
    WHERE NOT EXISTS (
        SELECT 1
        FROM research.cases c
        JOIN research.samples s
            ON s.case_id = c.case_id
        WHERE c.patient_id = p.patient_id
    )
    AND NOT EXISTS (
        SELECT 1
        FROM research.v_patient_clinical_summary v
        WHERE v.patient_id = p.patient_id
          AND v.sample_count = 0
          AND cardinality(v.sample_ids) = 0
          AND cardinality(v.external_sample_ids) = 0
    );

    IF v_errors <> 0 THEN
        RAISE EXCEPTION
            'FAIL: % patients without samples are missing or incorrectly represented',
            v_errors;
    END IF;

    -- 10. Cases without a primary diagnosis must remain in the case view.
    SELECT COUNT(*) INTO v_errors
    FROM research.cases c
    WHERE NOT EXISTS (
        SELECT 1
        FROM research.diagnoses d
        WHERE d.case_id = c.case_id
          AND d.diagnosis_is_primary_disease IS TRUE
    )
    AND NOT EXISTS (
        SELECT 1
        FROM research.v_case_clinical v
        WHERE v.case_id = c.case_id
          AND v.diagnosis_id IS NULL
    );

    IF v_errors <> 0 THEN
        RAISE EXCEPTION
            'FAIL: % cases without primary diagnosis are missing from v_case_clinical',
            v_errors;
    END IF;

    -- 11. Patients without a primary diagnosis must remain in the summary.
    SELECT COUNT(*) INTO v_errors
    FROM research.patients p
    WHERE NOT EXISTS (
        SELECT 1
        FROM research.cases c
        JOIN research.diagnoses d ON d.case_id = c.case_id
        WHERE c.patient_id = p.patient_id
          AND d.diagnosis_is_primary_disease IS TRUE
    )
    AND NOT EXISTS (
        SELECT 1
        FROM research.v_patient_clinical_summary v
        WHERE v.patient_id = p.patient_id
          AND v.primary_diagnosis_count = 0
    );

    IF v_errors <> 0 THEN
        RAISE EXCEPTION
            'FAIL: % patients without primary diagnoses are missing or incorrectly represented',
            v_errors;
    END IF;

    RAISE NOTICE 'PASS: all dynamic analytical view regression tests passed';
END
$$;

ROLLBACK;
