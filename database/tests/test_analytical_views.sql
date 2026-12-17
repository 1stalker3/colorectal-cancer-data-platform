BEGIN;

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
