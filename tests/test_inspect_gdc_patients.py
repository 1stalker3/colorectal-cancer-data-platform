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


def write_records(path, records):
    path.write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8",
    )


def configure_input(tmp_path, monkeypatch, records):
    input_file = tmp_path / "patients.jsonl"
    write_records(input_file, records)
    monkeypatch.setattr(patients, "INPUT_FILE", input_file)
    monkeypatch.setattr(patients, "EXPECTED_CASES", 1)
    monkeypatch.setattr(patients, "EXPECTED_PATIENTS", 1)


def test_inspect_data_accepts_valid_record(tmp_path, monkeypatch, capsys):
    configure_input(tmp_path, monkeypatch, [valid_record()])

    patients.inspect_data()

    output = capsys.readouterr().out
    assert "Cases: 1" in output
    assert "Unique patient IDs: 1" in output
    assert "Missing age_at_index: 0" in output
    assert "PASS: patient demographic validation completed" in output


def test_inspect_data_counts_missing_age(tmp_path, monkeypatch, capsys):
    record = valid_record()
    record["demographic"]["age_at_index"] = None
    configure_input(tmp_path, monkeypatch, [record])

    patients.inspect_data()

    output = capsys.readouterr().out
    assert "Missing age_at_index: 1" in output


def test_inspect_data_rejects_missing_file(tmp_path, monkeypatch):
    monkeypatch.setattr(patients, "INPUT_FILE", tmp_path / "missing.jsonl")

    with pytest.raises(FileNotFoundError):
        patients.inspect_data()


def test_inspect_data_rejects_duplicate_case_uuid(tmp_path, monkeypatch):
    first = valid_record()
    second = valid_record()
    second["submitter_id"] = "TCGA-READ-0002"
    second["demographic"]["submitter_id"] = "TCGA-READ-0002_demographic"
    second["demographic"]["demographic_id"] = "123e4567-e89b-12d3-a456-426614174002"
    configure_input(tmp_path, monkeypatch, [first, second])
    monkeypatch.setattr(patients, "EXPECTED_CASES", 2)
    monkeypatch.setattr(patients, "EXPECTED_PATIENTS", 2)

    with pytest.raises(ValueError, match="duplicate case UUID"):
        patients.inspect_data()


def test_inspect_data_rejects_duplicate_patient_id(tmp_path, monkeypatch):
    first = valid_record()
    second = valid_record()
    second["case_id"] = "123e4567-e89b-12d3-a456-426614174002"
    second["demographic"]["demographic_id"] = "123e4567-e89b-12d3-a456-426614174003"
    configure_input(tmp_path, monkeypatch, [first, second])
    monkeypatch.setattr(patients, "EXPECTED_CASES", 2)
    monkeypatch.setattr(patients, "EXPECTED_PATIENTS", 2)

    with pytest.raises(ValueError, match="duplicate patient ID"):
        patients.inspect_data()


def test_inspect_data_rejects_unexpected_case_count(tmp_path, monkeypatch):
    configure_input(tmp_path, monkeypatch, [valid_record()])
    monkeypatch.setattr(patients, "EXPECTED_CASES", 2)

    with pytest.raises(ValueError, match="Expected 2 cases, found 1"):
        patients.inspect_data()


def test_inspect_data_rejects_unexpected_patient_count(tmp_path, monkeypatch):
    configure_input(tmp_path, monkeypatch, [valid_record()])
    monkeypatch.setattr(patients, "EXPECTED_PATIENTS", 2)

    with pytest.raises(ValueError, match="Expected 2 patients, found 1"):
        patients.inspect_data()
