import json

import pytest

from ingestion.src import import_gdc_patients as patients

CASE_ID = "123e4567-e89b-12d3-a456-426614174000"
DEMOGRAPHIC_ID = "123e4567-e89b-12d3-a456-426614174001"


def valid_record():
    return {
        "case_id": CASE_ID,
        "submitter_id": "TCGA-READ-0001",
        "demographic": {
            "demographic_id": DEMOGRAPHIC_ID,
            "submitter_id": "TCGA-READ-0001_demographic",
            "sex_at_birth": "female",
            "vital_status": "Alive",
            "age_at_index": 65,
        },
    }


def configure_input(tmp_path, monkeypatch, records):
    input_file = tmp_path / "patients.jsonl"
    input_file.write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8",
    )
    monkeypatch.setattr(patients, "INPUT_FILE", input_file)


def test_load_patients_returns_mapped_patient_data(tmp_path, monkeypatch):
    configure_input(tmp_path, monkeypatch, [valid_record()])

    result = patients.load_patients()

    assert list(result) == ["TCGA-READ-0001"]
    assert result["TCGA-READ-0001"] == {
        "external_case_id": CASE_ID,
        "sex": "female",
        "vital_status": "Alive",
        "metadata": valid_record()["demographic"],
    }


def test_load_patients_returns_empty_dict_for_empty_file(tmp_path, monkeypatch):
    configure_input(tmp_path, monkeypatch, [])

    assert patients.load_patients() == {}


def test_load_patients_rejects_invalid_demographic(tmp_path, monkeypatch):
    record = valid_record()
    record["demographic"]["age_at_index"] = 121
    configure_input(tmp_path, monkeypatch, [record])

    with pytest.raises(ValueError, match="invalid age_at_index"):
        patients.load_patients()


def test_load_patients_rejects_invalid_json(tmp_path, monkeypatch):
    input_file = tmp_path / "patients.jsonl"
    input_file.write_text("{invalid json}\n", encoding="utf-8")
    monkeypatch.setattr(patients, "INPUT_FILE", input_file)

    with pytest.raises(json.JSONDecodeError):
        patients.load_patients()


def test_load_patients_rejects_missing_file(tmp_path, monkeypatch):
    monkeypatch.setattr(patients, "INPUT_FILE", tmp_path / "missing.jsonl")

    with pytest.raises(FileNotFoundError):
        patients.load_patients()
