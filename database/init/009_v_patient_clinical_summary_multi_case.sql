BEGIN;

DROP VIEW IF EXISTS research.v_patient_clinical_summary;

CREATE VIEW research.v_patient_clinical_summary AS
WITH case_agg AS (
    SELECT
        c.patient_id,
        COUNT(*) AS case_count,
        JSONB_AGG(
            JSONB_BUILD_OBJECT(
                'case_id', c.case_id,
                'external_case_id', c.external_case_id,
                'submitter_id', c.submitter_id,
                'primary_site', c.primary_site,
                'study_id', c.study_id
            )
            ORDER BY c.case_id
        ) AS cases
    FROM research.cases c
    WHERE c.patient_id IS NOT NULL
    GROUP BY c.patient_id
),

diagnosis_agg AS (
    SELECT
        c.patient_id,

        COUNT(d.diagnosis_id) AS diagnosis_count,

        COUNT(d.diagnosis_id) FILTER (
            WHERE d.diagnosis_is_primary_disease IS TRUE
        ) AS primary_diagnosis_count,

        COUNT(d.diagnosis_id) FILTER (
            WHERE d.diagnosis_is_primary_disease IS FALSE
        ) AS additional_diagnosis_count,

        COUNT(d.diagnosis_id) FILTER (
            WHERE d.diagnosis_is_primary_disease IS NULL
        ) AS unclassified_diagnosis_count,

        ARRAY_AGG(
            d.diagnosis_id
            ORDER BY d.diagnosis_id
        ) AS diagnosis_ids,

        ARRAY_AGG(
            DISTINCT d.primary_diagnosis
            ORDER BY d.primary_diagnosis
        ) FILTER (
            WHERE d.diagnosis_is_primary_disease IS TRUE
              AND d.primary_diagnosis IS NOT NULL
        ) AS primary_diagnoses,

        ARRAY_AGG(
            DISTINCT d.icd_10_code
            ORDER BY d.icd_10_code
        ) FILTER (
            WHERE d.diagnosis_is_primary_disease IS TRUE
              AND d.icd_10_code IS NOT NULL
        ) AS icd_10_codes,

        ARRAY_AGG(
            DISTINCT d.morphology
            ORDER BY d.morphology
        ) FILTER (
            WHERE d.diagnosis_is_primary_disease IS TRUE
              AND d.morphology IS NOT NULL
        ) AS primary_morphologies,

        ARRAY_AGG(
            DISTINCT d.ajcc_pathologic_stage
            ORDER BY d.ajcc_pathologic_stage
        ) FILTER (
            WHERE d.diagnosis_is_primary_disease IS TRUE
              AND d.ajcc_pathologic_stage IS NOT NULL
        ) AS primary_stages,

        ARRAY_AGG(
            DISTINCT d.age_at_diagnosis
            ORDER BY d.age_at_diagnosis
        ) FILTER (
            WHERE d.diagnosis_is_primary_disease IS TRUE
              AND d.age_at_diagnosis IS NOT NULL
        ) AS age_at_diagnosis_days,

        ARRAY_AGG(
            DISTINCT d.year_of_diagnosis
            ORDER BY d.year_of_diagnosis
        ) FILTER (
            WHERE d.diagnosis_is_primary_disease IS TRUE
              AND d.year_of_diagnosis IS NOT NULL
        ) AS primary_diagnosis_years,

        ARRAY_AGG(
            DISTINCT d.primary_diagnosis
            ORDER BY d.primary_diagnosis
        ) FILTER (
            WHERE d.diagnosis_is_primary_disease IS FALSE
              AND d.primary_diagnosis IS NOT NULL
        ) AS additional_diagnoses,

        ARRAY_AGG(
            DISTINCT d.icd_10_code
            ORDER BY d.icd_10_code
        ) FILTER (
            WHERE d.diagnosis_is_primary_disease IS FALSE
              AND d.icd_10_code IS NOT NULL
        ) AS additional_icd_10_codes,

        ARRAY_AGG(
            DISTINCT d.morphology
            ORDER BY d.morphology
        ) FILTER (
            WHERE d.diagnosis_is_primary_disease IS FALSE
              AND d.morphology IS NOT NULL
        ) AS additional_morphologies,

        ARRAY_AGG(
            d.primary_diagnosis
            ORDER BY d.diagnosis_id
        ) FILTER (
            WHERE d.diagnosis_is_primary_disease IS NULL
              AND d.primary_diagnosis IS NOT NULL
        ) AS unclassified_diagnoses,

        ARRAY_AGG(
            d.morphology
            ORDER BY d.diagnosis_id
        ) FILTER (
            WHERE d.diagnosis_is_primary_disease IS NULL
              AND d.morphology IS NOT NULL
        ) AS unclassified_morphologies

    FROM research.cases c
    JOIN research.diagnoses d
        ON d.case_id = c.case_id
    GROUP BY c.patient_id
),

sample_agg AS (
    SELECT
        c.patient_id,

        COUNT(s.sample_id) AS sample_count,

        COUNT(s.sample_id) FILTER (
            WHERE s.tissue_type = 'Tumor'
        ) AS tumor_sample_count,

        COUNT(s.sample_id) FILTER (
            WHERE s.tissue_type = 'Normal'
        ) AS normal_sample_count,

        ARRAY_AGG(
            s.sample_id
            ORDER BY s.sample_id
        ) AS sample_ids,

        ARRAY_AGG(
            s.external_sample_id
            ORDER BY s.sample_id
        ) AS external_sample_ids,

        ARRAY_AGG(
            DISTINCT s.sample_type
            ORDER BY s.sample_type
        ) AS sample_types,

        ARRAY_AGG(
            DISTINCT s.tissue_type
            ORDER BY s.tissue_type
        ) AS tissue_types

    FROM research.cases c
    JOIN research.samples s
        ON s.case_id = c.case_id
    GROUP BY c.patient_id
)

SELECT
    p.patient_id,
    p.external_patient_id,
    p.sex,
    p.vital_status,

    COALESCE(ca.case_count, 0) AS case_count,
    COALESCE(ca.cases, '[]'::jsonb) AS cases,

    p.study_id,
    st.source AS study_source,
    st.accession AS study_accession,
    st.title AS study_title,

    COALESCE(da.diagnosis_count, 0) AS diagnosis_count,
    COALESCE(da.primary_diagnosis_count, 0) AS primary_diagnosis_count,
    COALESCE(da.additional_diagnosis_count, 0) AS additional_diagnosis_count,
    COALESCE(da.unclassified_diagnosis_count, 0) AS unclassified_diagnosis_count,

    COALESCE(da.diagnosis_ids, ARRAY[]::BIGINT[]) AS diagnosis_ids,

    COALESCE(da.primary_diagnoses, ARRAY[]::TEXT[]) AS primary_diagnoses,
    COALESCE(da.icd_10_codes, ARRAY[]::VARCHAR[]) AS icd_10_codes,
    COALESCE(da.primary_morphologies, ARRAY[]::VARCHAR[]) AS primary_morphologies,
    COALESCE(da.primary_stages, ARRAY[]::VARCHAR[]) AS primary_stages,
    COALESCE(da.age_at_diagnosis_days, ARRAY[]::INTEGER[]) AS age_at_diagnosis_days,
    COALESCE(da.primary_diagnosis_years, ARRAY[]::INTEGER[]) AS primary_diagnosis_years,

    COALESCE(da.additional_diagnoses, ARRAY[]::TEXT[]) AS additional_diagnoses,
    COALESCE(da.additional_icd_10_codes, ARRAY[]::VARCHAR[]) AS additional_icd_10_codes,
    COALESCE(da.additional_morphologies, ARRAY[]::VARCHAR[]) AS additional_morphologies,

    COALESCE(da.unclassified_diagnoses, ARRAY[]::TEXT[]) AS unclassified_diagnoses,
    COALESCE(da.unclassified_morphologies, ARRAY[]::VARCHAR[]) AS unclassified_morphologies,

    COALESCE(sa.sample_count, 0) AS sample_count,
    COALESCE(sa.tumor_sample_count, 0) AS tumor_sample_count,
    COALESCE(sa.normal_sample_count, 0) AS normal_sample_count,

    COALESCE(sa.sample_ids, ARRAY[]::BIGINT[]) AS sample_ids,
    COALESCE(sa.external_sample_ids, ARRAY[]::VARCHAR[]) AS external_sample_ids,
    COALESCE(sa.sample_types, ARRAY[]::VARCHAR[]) AS sample_types,
    COALESCE(sa.tissue_types, ARRAY[]::VARCHAR[]) AS tissue_types

FROM research.patients p

JOIN research.studies st
    ON st.study_id = p.study_id

LEFT JOIN case_agg ca
    ON ca.patient_id = p.patient_id

LEFT JOIN diagnosis_agg da
    ON da.patient_id = p.patient_id

LEFT JOIN sample_agg sa
    ON sa.patient_id = p.patient_id;

COMMENT ON VIEW research.v_patient_clinical_summary IS
    'One row per patient with all associated cases aggregated into a JSONB array, study context, separately aggregated primary, additional and unclassified diagnoses, diagnosis lineage, and sample metadata. Patients without cases, diagnoses, or samples are retained with empty collections. Diagnosis ages remain arrays in days.';

COMMIT;
