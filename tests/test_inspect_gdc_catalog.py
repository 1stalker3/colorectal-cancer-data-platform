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
