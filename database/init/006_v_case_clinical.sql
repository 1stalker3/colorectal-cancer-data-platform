BEGIN;

CREATE OR REPLACE VIEW research.v_case_clinical AS
SELECT
    c.case_id,
    c.external_case_id,
    c.submitter_id AS case_submitter_id,

    c.study_id,
    st.source AS study_source,
    st.accession AS study_accession,
    st.title AS study_title,

    c.patient_id,
    p.external_patient_id,
    p.sex,
    p.vital_status,

    c.primary_site,

    d.diagnosis_id,
    d.submitter_id AS diagnosis_submitter_id,
    d.primary_diagnosis,
    d.tissue_or_organ_of_origin,
    d.site_of_resection_or_biopsy,
    d.icd_10_code,
    d.morphology,
    d.classification_of_tumor,
    d.diagnosis_is_primary_disease,

    d.ajcc_pathologic_stage,
    d.ajcc_pathologic_t,
    d.ajcc_pathologic_n,
    d.ajcc_pathologic_m,

    d.age_at_diagnosis,
    d.year_of_diagnosis,
    d.tumor_grade,
    d.last_known_disease_status

FROM research.cases c

JOIN research.studies st
    ON st.study_id = c.study_id

LEFT JOIN research.patients p
    ON p.patient_id = c.patient_id

LEFT JOIN research.diagnoses d
    ON d.case_id = c.case_id
   AND d.diagnosis_is_primary_disease IS TRUE;

COMMENT ON VIEW research.v_case_clinical IS
    'One row per case with its primary clinical diagnosis, patient demographics, study and case-level primary site. Cases without a flagged primary diagnosis are retained.';

COMMIT;
