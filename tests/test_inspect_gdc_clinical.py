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
                "age_at_diagnosis": 65,
                "year_of_diagnosis": 2020,
                "diagnosis_is_primary_disease": True,
            }
        ],
    }


def write_records(path, records):
    path.write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8",
    )


def configure_input(tmp_path, monkeypatch, records):
    input_file = tmp_path / "clinical.jsonl"
    write_records(input_file, records)
    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)
    monkeypatch.setattr(clinical, "EXPECTED_CASES", 1)
    monkeypatch.setattr(clinical, "EXPECTED_DIAGNOSES", 1)


def test_inspect_clinical_data_accepts_valid_record(tmp_path, monkeypatch, capsys):
    configure_input(tmp_path, monkeypatch, [valid_record()])

    clinical.inspect_clinical_data()

    output = capsys.readouterr().out
    assert "Cases: 1" in output
    assert "Diagnoses: 1" in output
    assert "PASS: clinical data validation completed" in output


def test_inspect_clinical_data_rejects_missing_file(tmp_path, monkeypatch):
    monkeypatch.setattr(clinical, "INPUT_FILE", tmp_path / "missing.jsonl")

    with pytest.raises(FileNotFoundError):
        clinical.inspect_clinical_data()


def test_inspect_clinical_data_rejects_missing_case_id(tmp_path, monkeypatch):
    record = valid_record()
    record["case_id"] = None
    configure_input(tmp_path, monkeypatch, [record])

    with pytest.raises(ValueError, match="missing case_id"):
        clinical.inspect_clinical_data()


def test_inspect_clinical_data_rejects_invalid_case_uuid(tmp_path, monkeypatch):
    record = valid_record()
    record["case_id"] = "invalid-uuid"
    configure_input(tmp_path, monkeypatch, [record])

    with pytest.raises(ValueError, match="invalid case UUID"):
        clinical.inspect_clinical_data()


@pytest.mark.parametrize("diagnoses", [None, {}, "invalid"])
def test_inspect_clinical_data_rejects_non_list_diagnoses(
    tmp_path, monkeypatch, diagnoses
):
    record = valid_record()
    record["diagnoses"] = diagnoses
    configure_input(tmp_path, monkeypatch, [record])

    with pytest.raises(TypeError, match="diagnoses must be a list"):
        clinical.inspect_clinical_data()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("diagnosis_id", None),
        ("submitter_id", None),
    ],
)
def test_inspect_clinical_data_rejects_missing_diagnosis_fields(
    tmp_path, monkeypatch, field, value
):
    record = valid_record()
    record["diagnoses"][0][field] = value
    configure_input(tmp_path, monkeypatch, [record])

    with pytest.raises(ValueError, match="missing diagnosis_id or submitter_id"):
        clinical.inspect_clinical_data()


def test_inspect_clinical_data_rejects_invalid_diagnosis_uuid(tmp_path, monkeypatch):
    record = valid_record()
    record["diagnoses"][0]["diagnosis_id"] = "invalid-uuid"
    configure_input(tmp_path, monkeypatch, [record])

    with pytest.raises(ValueError, match="invalid diagnosis UUID"):
        clinical.inspect_clinical_data()


def test_inspect_clinical_data_rejects_duplicate_diagnosis_uuid(tmp_path, monkeypatch):
    first = valid_record()
    second = valid_record()
    second["case_id"] = "123e4567-e89b-12d3-a456-426614174002"
    configure_input(tmp_path, monkeypatch, [first, second])
    monkeypatch.setattr(clinical, "EXPECTED_CASES", 2)

    with pytest.raises(ValueError, match="duplicate diagnosis UUID"):
        clinical.inspect_clinical_data()


@pytest.mark.parametrize(
    "field",
    ["age_at_diagnosis", "year_of_diagnosis"],
)
def test_inspect_clinical_data_rejects_invalid_integer_fields(
    tmp_path, monkeypatch, field
):
    record = valid_record()
    record["diagnoses"][0][field] = "invalid"
    configure_input(tmp_path, monkeypatch, [record])

    with pytest.raises(ValueError, match=f"{field} must be an integer or null"):
        clinical.inspect_clinical_data()


@pytest.mark.parametrize(
    "value",
    ["yes", 1, 0],
)
def test_inspect_clinical_data_rejects_invalid_primary_flag(
    tmp_path, monkeypatch, value
):
    record = valid_record()
    record["diagnoses"][0]["diagnosis_is_primary_disease"] = value
    configure_input(tmp_path, monkeypatch, [record])

    with pytest.raises(
        ValueError,
        match="diagnosis_is_primary_disease must be boolean or null",
    ):
        clinical.inspect_clinical_data()


def test_inspect_clinical_data_rejects_unexpected_case_count(tmp_path, monkeypatch):
    configure_input(tmp_path, monkeypatch, [valid_record()])
    monkeypatch.setattr(clinical, "EXPECTED_CASES", 2)

    with pytest.raises(ValueError, match="Expected 2 cases, found 1"):
        clinical.inspect_clinical_data()


def test_inspect_clinical_data_rejects_unexpected_diagnosis_count(
    tmp_path, monkeypatch
):
    configure_input(tmp_path, monkeypatch, [valid_record()])
    monkeypatch.setattr(clinical, "EXPECTED_DIAGNOSES", 2)

    with pytest.raises(ValueError, match="Expected 2 diagnoses, found 1"):
        clinical.inspect_clinical_data()
