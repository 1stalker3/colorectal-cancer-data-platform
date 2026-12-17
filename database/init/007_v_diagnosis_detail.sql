BEGIN;

CREATE OR REPLACE VIEW research.v_diagnosis_detail AS
SELECT
    d.diagnosis_id,
    d.external_diagnosis_id,
    d.submitter_id AS diagnosis_submitter_id,

    d.case_id,
    c.external_case_id,
    c.submitter_id AS case_submitter_id,
    c.primary_site,

    c.patient_id,
    p.external_patient_id,

    c.study_id,
    st.source AS study_source,
    st.accession AS study_accession,
    st.title AS study_title,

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

FROM research.diagnoses d

JOIN research.cases c
    ON c.case_id = d.case_id

JOIN research.studies st
    ON st.study_id = c.study_id

LEFT JOIN research.patients p
    ON p.patient_id = c.patient_id;

COMMENT ON VIEW research.v_diagnosis_detail IS
    'One row per clinical diagnosis, preserving primary and additional diagnoses with case, patient, study and anatomical site context.';

COMMIT;
