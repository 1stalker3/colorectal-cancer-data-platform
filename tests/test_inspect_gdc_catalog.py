import json

import pytest

from ingestion.src import import_gdc_catalog as catalog


def valid_record():
    return {
        "file_id": "11111111-1111-4111-8111-111111111111",
        "file_name": "sample.txt",
        "data_format": "TXT",
        "access": "open",
        "data_category": "Clinical",
        "data_type": "Clinical Supplement",
        "file_size": 1024,
        "md5sum": "abc123",
        "cases": [
            {
                "case_id": "22222222-2222-4222-8222-222222222222",
                "project": {"project_id": "TCGA-READ"},
                "samples": [{"sample_id": "33333333-3333-4333-8333-333333333333"}],
            }
        ],
    }


def write_records(path, records):
    path.write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8",
    )


def test_inspect_catalog_rejects_missing_file(tmp_path, monkeypatch):
    monkeypatch.setattr(catalog, "INPUT_FILE", tmp_path / "missing.jsonl")

    with pytest.raises(FileNotFoundError):
        catalog.inspect_catalog()


def test_inspect_catalog_rejects_duplicate_file_uuid(tmp_path, monkeypatch):
    input_file = tmp_path / "catalog.jsonl"
    record = valid_record()
    write_records(input_file, [record, record.copy()])
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match="Duplicate file UUID"):
        catalog.inspect_catalog()


def test_inspect_catalog_rejects_missing_case_uuid(tmp_path, monkeypatch):
    input_file = tmp_path / "catalog.jsonl"
    record = valid_record()
    record["cases"][0]["case_id"] = None
    write_records(input_file, [record])
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match="Missing case UUID"):
        catalog.inspect_catalog()


def test_inspect_catalog_rejects_missing_sample_uuid(tmp_path, monkeypatch):
    input_file = tmp_path / "catalog.jsonl"
    record = valid_record()
    record["cases"][0]["samples"][0]["sample_id"] = None
    write_records(input_file, [record])
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match="Missing sample UUID"):
        catalog.inspect_catalog()


def test_inspect_catalog_rejects_unexpected_statistics(tmp_path, monkeypatch):
    input_file = tmp_path / "catalog.jsonl"
    write_records(input_file, [valid_record()])
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match="Unexpected catalog statistics"):
        catalog.inspect_catalog()


def test_inspect_catalog_rejects_non_string_file_uuid(tmp_path, monkeypatch):
    input_file = tmp_path / "catalog.jsonl"
    record = valid_record()
    record["file_id"] = 123
    write_records(input_file, [record])
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)
    monkeypatch.setattr(catalog, "validate_record", lambda record, line: None)

    with pytest.raises(TypeError, match="file_id must be a UUID string"):
        catalog.inspect_catalog()


def test_inspect_catalog_rejects_invalid_file_uuid(tmp_path, monkeypatch):
    input_file = tmp_path / "catalog.jsonl"
    record = valid_record()
    record["file_id"] = "not-a-uuid"
    write_records(input_file, [record])
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match="invalid file_id"):
        catalog.inspect_catalog()


def test_inspect_catalog_rejects_missing_case_uuid_after_record_validation(
    tmp_path, monkeypatch
):
    input_file = tmp_path / "catalog.jsonl"
    record = valid_record()
    record["cases"][0]["case_id"] = None
    write_records(input_file, [record])
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)
    monkeypatch.setattr(catalog, "validate_record", lambda record, line: None)

    with pytest.raises(ValueError, match="Missing case UUID"):
        catalog.inspect_catalog()


def test_inspect_catalog_rejects_conflicting_case_metadata(tmp_path, monkeypatch):
    input_file = tmp_path / "catalog.jsonl"
    first = valid_record()
    second = valid_record()
    second["file_id"] = "44444444-4444-4444-8444-444444444444"
    second["cases"][0]["submitter_id"] = "DIFFERENT-CASE"
    write_records(input_file, [first, second])
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match="Conflicting metadata for case UUID"):
        catalog.inspect_catalog()


def test_inspect_catalog_rejects_missing_sample_uuid_after_record_validation(
    tmp_path, monkeypatch
):
    input_file = tmp_path / "catalog.jsonl"
    record = valid_record()
    record["cases"][0]["samples"][0]["sample_id"] = None
    write_records(input_file, [record])
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)
    monkeypatch.setattr(catalog, "validate_record", lambda record, line: None)

    with pytest.raises(ValueError, match="Missing sample UUID"):
        catalog.inspect_catalog()


def test_inspect_catalog_rejects_conflicting_sample_metadata(tmp_path, monkeypatch):
    input_file = tmp_path / "catalog.jsonl"
    first = valid_record()
    second = valid_record()
    second["file_id"] = "44444444-4444-4444-8444-444444444444"
    second["cases"][0]["samples"][0]["sample_type"] = "DIFFERENT-TYPE"
    write_records(input_file, [first, second])
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match="Conflicting metadata for sample UUID"):
        catalog.inspect_catalog()
