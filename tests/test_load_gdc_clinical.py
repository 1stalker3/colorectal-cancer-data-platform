import json

import pytest

from ingestion.src import import_gdc_clinical as clinical

CASE_ID = "123e4567-e89b-12d3-a456-426614174000"
DIAGNOSIS_ID = "123e4567-e89b-12d3-a456-426614174001"


def valid_record():
    return {
        "case_id": CASE_ID,
        "diagnoses": [
            {
                "diagnosis_id": DIAGNOSIS_ID,
                "submitter_id": "TCGA-READ-0001_diagnosis",
                "primary_diagnosis": "Adenocarcinoma",
                "tissue_or_organ_of_origin": "Colon",
                "age_at_diagnosis": 65,
                "year_of_diagnosis": 2020,
                "diagnosis_is_primary_disease": True,
                "custom_field": "preserved value",
            }
        ],
    }


def configure_input(tmp_path, monkeypatch, records):
    input_file = tmp_path / "clinical.jsonl"
    input_file.write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8",
    )
    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)


def test_load_diagnoses_returns_mapped_diagnosis_data(tmp_path, monkeypatch):
    configure_input(tmp_path, monkeypatch, [valid_record()])

    result = clinical.load_diagnoses()

    assert list(result) == [DIAGNOSIS_ID]
    assert result[DIAGNOSIS_ID] == {
        "case_external_id": CASE_ID,
        "external_diagnosis_id": DIAGNOSIS_ID,
        "submitter_id": "TCGA-READ-0001_diagnosis",
        "primary_diagnosis": "Adenocarcinoma",
        "tissue_or_organ_of_origin": "Colon",
        "site_of_resection_or_biopsy": None,
        "icd_10_code": None,
        "morphology": None,
        "classification_of_tumor": None,
        "diagnosis_is_primary_disease": True,
        "ajcc_pathologic_stage": None,
        "ajcc_pathologic_t": None,
        "ajcc_pathologic_n": None,
        "ajcc_pathologic_m": None,
        "age_at_diagnosis": 65,
        "year_of_diagnosis": 2020,
        "tumor_grade": None,
        "last_known_disease_status": None,
        "metadata": {"custom_field": "preserved value"},
    }


def test_load_diagnoses_returns_empty_dict_for_empty_file(tmp_path, monkeypatch):
    configure_input(tmp_path, monkeypatch, [])

    assert clinical.load_diagnoses() == {}


def test_load_diagnoses_preserves_identical_duplicate(tmp_path, monkeypatch):
    record = valid_record()
    configure_input(tmp_path, monkeypatch, [record, record])

    result = clinical.load_diagnoses()

    assert len(result) == 1
    assert result[DIAGNOSIS_ID]["submitter_id"] == "TCGA-READ-0001_diagnosis"


def test_load_diagnoses_rejects_conflicting_duplicate(tmp_path, monkeypatch):
    first = valid_record()
    second = valid_record()
    second["diagnoses"][0]["primary_diagnosis"] = "Different diagnosis"
    configure_input(tmp_path, monkeypatch, [first, second])

    with pytest.raises(ValueError, match="Conflicting diagnosis record"):
        clinical.load_diagnoses()


def test_load_diagnoses_rejects_invalid_json(tmp_path, monkeypatch):
    input_file = tmp_path / "clinical.jsonl"
    input_file.write_text("{invalid json}\n", encoding="utf-8")
    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)

    with pytest.raises(json.JSONDecodeError):
        clinical.load_diagnoses()


def test_load_diagnoses_rejects_missing_file(tmp_path, monkeypatch):
    monkeypatch.setattr(clinical, "INPUT_FILE", tmp_path / "missing.jsonl")

    with pytest.raises(FileNotFoundError):
        clinical.load_diagnoses()
