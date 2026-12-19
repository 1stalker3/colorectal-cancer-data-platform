import json
from unittest.mock import MagicMock

import pytest

from ingestion.src import import_gdc_catalog as catalog


def test_import_study_returns_study_id():
    cursor = MagicMock()
    cursor.fetchone.return_value = (42,)

    study_id = catalog.import_study(cursor)

    assert study_id == 42
    cursor.execute.assert_called_once()

    query, params = cursor.execute.call_args.args

    assert "INSERT INTO research.studies" in query
    assert "ON CONFLICT (source, accession)" in query
    assert "RETURNING study_id" in query

    assert params[:6] == (
        "GDC",
        catalog.PROJECT_ID,
        catalog.PROJECT_NAME,
        catalog.PROJECT_NAME,
        "Homo sapiens",
        catalog.PROJECT_URL,
    )

    assert params[6].obj == catalog.PROJECT_METADATA
    cursor.fetchone.assert_called_once_with()


def test_import_cases_imports_unique_cases(tmp_path, monkeypatch):
    records = [
        {
            "file_id": "file-uuid",
            "file_name": "sample.txt",
            "data_format": "TXT",
            "access": "open",
            "data_category": "Clinical",
            "data_type": "Clinical Supplement",
            "file_size": 1024,
            "md5sum": "abc123",
            "cases": [
                {
                    "case_id": "case-uuid-1",
                    "project": {"project_id": "TCGA-READ"},
                    "submitter_id": "TCGA-AA-0001",
                    "samples": [{"sample_id": "sample-uuid-1"}],
                },
                {
                    "case_id": "case-uuid-2",
                    "project": {"project_id": "TCGA-READ"},
                    "submitter_id": "TCGA-AA-0002",
                    "samples": [],
                },
            ],
        }
    ]

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(
        "\n".join(__import__("json").dumps(record) for record in records) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchone.side_effect = [(101,), (102,)]

    imported = catalog.import_cases(cursor, study_id=42)

    assert imported == 2
    assert cursor.execute.call_count == 2
    assert cursor.fetchone.call_count == 2

    first_query, first_params = cursor.execute.call_args_list[0].args
    second_query, second_params = cursor.execute.call_args_list[1].args

    assert "INSERT INTO research.cases" in first_query
    assert "ON CONFLICT (study_id, external_case_id)" in first_query
    assert "RETURNING case_id" in first_query
    assert "INSERT INTO research.cases" in second_query

    assert first_params[:3] == (42, "case-uuid-1", "TCGA-AA-0001")
    assert first_params[3].obj == {"project": {"project_id": "TCGA-READ"}}

    assert second_params[:3] == (42, "case-uuid-2", "TCGA-AA-0002")
    assert second_params[3].obj == {"project": {"project_id": "TCGA-READ"}}


def test_import_cases_deduplicates_identical_cases(tmp_path, monkeypatch):
    import json

    record = {
        "file_id": "file-uuid",
        "file_name": "sample.txt",
        "data_format": "TXT",
        "access": "open",
        "data_category": "Clinical",
        "data_type": "Clinical Supplement",
        "file_size": 1024,
        "md5sum": "abc123",
        "cases": [
            {
                "case_id": "case-uuid-1",
                "project": {"project_id": "TCGA-READ"},
                "submitter_id": "TCGA-AA-0001",
                "samples": [],
            },
            {
                "case_id": "case-uuid-1",
                "project": {"project_id": "TCGA-READ"},
                "submitter_id": "TCGA-AA-0001",
                "samples": [{"sample_id": "sample-uuid-2"}],
            },
        ],
    }

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchone.return_value = (101,)

    imported = catalog.import_cases(cursor, study_id=42)

    assert imported == 1
    cursor.execute.assert_called_once()
    cursor.fetchone.assert_called_once_with()


def test_import_cases_rejects_conflicting_submitter_ids(tmp_path, monkeypatch):
    import json

    record = {
        "file_id": "file-uuid",
        "file_name": "sample.txt",
        "data_format": "TXT",
        "access": "open",
        "data_category": "Clinical",
        "data_type": "Clinical Supplement",
        "file_size": 1024,
        "md5sum": "abc123",
        "cases": [
            {
                "case_id": "case-uuid-1",
                "project": {"project_id": "TCGA-READ"},
                "submitter_id": "TCGA-AA-0001",
                "samples": [],
            },
            {
                "case_id": "case-uuid-1",
                "project": {"project_id": "TCGA-READ"},
                "submitter_id": "TCGA-AA-9999",
                "samples": [],
            },
        ],
    }

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()

    with pytest.raises(ValueError, match="Conflicting case submitter_id"):
        catalog.import_cases(cursor, study_id=42)

    cursor.execute.assert_not_called()
    cursor.fetchone.assert_not_called()


def test_import_cases_rejects_invalid_json(tmp_path, monkeypatch):
    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text('{"file_id": invalid json}\n', encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()

    with pytest.raises(json.JSONDecodeError):
        catalog.import_cases(cursor, study_id=42)

    cursor.execute.assert_not_called()
    cursor.fetchone.assert_not_called()


def test_import_samples_imports_samples(tmp_path, monkeypatch):
    record = {
        "file_id": "file-uuid",
        "file_name": "sample.txt",
        "data_format": "TXT",
        "access": "open",
        "data_category": "Clinical",
        "data_type": "Clinical Supplement",
        "file_size": 1024,
        "md5sum": "abc123",
        "cases": [
            {
                "case_id": "case-uuid-1",
                "project": {"project_id": "TCGA-READ"},
                "submitter_id": "TCGA-AA-0001",
                "samples": [
                    {
                        "sample_id": "sample-uuid-1",
                        "submitter_id": "TCGA-AA-0001-01A",
                        "sample_type": "Primary Tumor",
                        "tissue_type": "Tumor",
                        "tumor_descriptor": "Primary",
                    },
                    {
                        "sample_id": "sample-uuid-2",
                        "submitter_id": "TCGA-AA-0001-11A",
                        "sample_type": "Solid Tissue Normal",
                        "tissue_type": "Normal",
                        "tumor_descriptor": None,
                    },
                ],
            }
        ],
    }

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchall.return_value = [("case-uuid-1", 101)]

    imported = catalog.import_samples(cursor, study_id=42)

    assert imported == 2
    assert cursor.execute.call_count == 3
    assert cursor.fetchone.call_count == 2

    mapping_query, mapping_params = cursor.execute.call_args_list[0].args
    first_query, first_params = cursor.execute.call_args_list[1].args
    second_query, second_params = cursor.execute.call_args_list[2].args

    assert "SELECT external_case_id, case_id" in mapping_query
    assert mapping_params == (42,)

    assert "INSERT INTO research.samples" in first_query
    assert "ON CONFLICT (case_id, external_sample_id)" in first_query
    assert "RETURNING sample_id" in first_query
    assert "INSERT INTO research.samples" in second_query

    assert first_params[:4] == (
        101,
        "sample-uuid-1",
        "Primary Tumor",
        "Tumor",
    )
    assert first_params[4].obj == {
        "submitter_id": "TCGA-AA-0001-01A",
        "tumor_descriptor": "Primary",
    }

    assert second_params[:4] == (
        101,
        "sample-uuid-2",
        "Solid Tissue Normal",
        "Normal",
    )
    assert second_params[4].obj == {
        "submitter_id": "TCGA-AA-0001-11A",
        "tumor_descriptor": None,
    }


def test_import_samples_rejects_incomplete_metadata(tmp_path, monkeypatch):
    record = {
        "file_id": "file-uuid",
        "file_name": "sample.txt",
        "data_format": "TXT",
        "access": "open",
        "data_category": "Clinical",
        "data_type": "Clinical Supplement",
        "file_size": 1024,
        "md5sum": "abc123",
        "cases": [
            {
                "case_id": "case-uuid-1",
                "project": {"project_id": "TCGA-READ"},
                "submitter_id": "TCGA-AA-0001",
                "samples": [
                    {
                        "sample_id": "sample-uuid-1",
                        "submitter_id": None,
                        "sample_type": "Primary Tumor",
                    }
                ],
            }
        ],
    }

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchall.return_value = [("case-uuid-1", 101)]

    with pytest.raises(ValueError, match="Incomplete sample metadata"):
        catalog.import_samples(cursor, study_id=42)

    assert cursor.execute.call_count == 1
    cursor.fetchone.assert_not_called()


def test_import_samples_rejects_conflicting_metadata(tmp_path, monkeypatch):
    record = {
        "file_id": "file-uuid",
        "file_name": "sample.txt",
        "data_format": "TXT",
        "access": "open",
        "data_category": "Clinical",
        "data_type": "Clinical Supplement",
        "file_size": 1024,
        "md5sum": "abc123",
        "cases": [
            {
                "case_id": "case-uuid-1",
                "project": {"project_id": "TCGA-READ"},
                "submitter_id": "TCGA-AA-0001",
                "samples": [
                    {
                        "sample_id": "sample-uuid-1",
                        "submitter_id": "TCGA-AA-0001-01A",
                        "sample_type": "Primary Tumor",
                    }
                ],
            },
            {
                "case_id": "case-uuid-2",
                "project": {"project_id": "TCGA-READ"},
                "submitter_id": "TCGA-AA-0002",
                "samples": [
                    {
                        "sample_id": "sample-uuid-1",
                        "submitter_id": "TCGA-AA-0002-01A",
                        "sample_type": "Primary Tumor",
                    }
                ],
            },
        ],
    }

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()

    with pytest.raises(ValueError, match="Conflicting sample metadata"):
        catalog.import_samples(cursor, study_id=42)

    assert cursor.execute.call_count == 1
    cursor.fetchone.assert_not_called()


def test_import_samples_rejects_unknown_case(tmp_path, monkeypatch):
    record = {
        "file_id": "file-uuid",
        "file_name": "sample.txt",
        "data_format": "TXT",
        "access": "open",
        "data_category": "Clinical",
        "data_type": "Clinical Supplement",
        "file_size": 1024,
        "md5sum": "abc123",
        "cases": [
            {
                "case_id": "case-uuid-missing",
                "project": {"project_id": "TCGA-READ"},
                "submitter_id": "TCGA-AA-0001",
                "samples": [
                    {
                        "sample_id": "sample-uuid-1",
                        "submitter_id": "TCGA-AA-0001-01A",
                        "sample_type": "Primary Tumor",
                    }
                ],
            }
        ],
    }

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchall.return_value = []

    with pytest.raises(ValueError, match="Case not found for sample"):
        catalog.import_samples(cursor, study_id=42)

    assert cursor.execute.call_count == 1
    cursor.fetchone.assert_not_called()


def test_import_files_imports_files_and_links(tmp_path, monkeypatch):
    record = {
        "id": "file-uuid-1",
        "file_id": "file-uuid-1",
        "file_name": "clinical.txt",
        "data_format": "TXT",
        "access": "open",
        "data_category": "Clinical",
        "data_type": "Clinical Supplement",
        "file_size": 2048,
        "md5sum": "abc123",
        "cases": [
            {
                "case_id": "case-uuid-1",
                "project": {"project_id": "TCGA-READ"},
                "samples": [
                    {"sample_id": "sample-uuid-1"},
                    {"sample_id": "sample-uuid-2"},
                ],
            },
            {
                "case_id": "case-uuid-2",
                "project": {"project_id": "TCGA-READ"},
                "samples": [],
            },
        ],
    }

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchall.side_effect = [
        [("case-uuid-1", 101), ("case-uuid-2", 102)],
        [("sample-uuid-1", 201), ("sample-uuid-2", 202)],
    ]
    cursor.fetchone.return_value = (301,)

    result = catalog.import_files(cursor, study_id=42)

    assert result == (1, 2, 2)
    assert cursor.execute.call_count == 7
    assert cursor.fetchone.call_count == 1
    assert cursor.fetchall.call_count == 2

    case_query, case_params = cursor.execute.call_args_list[0].args
    sample_query, sample_params = cursor.execute.call_args_list[1].args
    file_query, file_params = cursor.execute.call_args_list[2].args

    assert "FROM research.cases" in case_query
    assert case_params == (42,)
    assert "FROM research.samples" in sample_query
    assert sample_params == (42,)

    assert "INSERT INTO research.files" in file_query
    assert "ON CONFLICT (external_file_id)" in file_query
    assert "RETURNING file_id" in file_query

    assert file_params[:6] == (
        "file-uuid-1",
        "clinical.txt",
        "TXT",
        2048,
        "abc123",
        "open",
    )
    assert file_params[6].obj == {
        "data_category": "Clinical",
        "data_type": "Clinical Supplement",
        "cases": record["cases"],
    }

    case_link_query, case_link_params = cursor.execute.call_args_list[3].args
    assert "INSERT INTO research.file_cases" in case_link_query
    assert case_link_params == (301, 101)

    sample_link_query, sample_link_params = cursor.execute.call_args_list[4].args
    assert "INSERT INTO research.file_samples" in sample_link_query
    assert sample_link_params == (301, 201)

    second_sample_link = cursor.execute.call_args_list[5].args
    assert second_sample_link[1] == (301, 202)

    second_case_link = cursor.execute.call_args_list[6].args
    assert second_case_link[1] == (301, 102)


def test_import_files_rejects_file_id_mismatch(tmp_path, monkeypatch):
    record = {
        "id": "different-file-uuid",
        "file_id": "file-uuid-1",
        "file_name": "clinical.txt",
        "data_format": "TXT",
        "access": "open",
        "data_category": "Clinical",
        "data_type": "Clinical Supplement",
        "file_size": 2048,
        "md5sum": "abc123",
        "cases": [],
    }

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchall.side_effect = [[], []]

    with pytest.raises(ValueError, match="id does not match file_id"):
        catalog.import_files(cursor, study_id=42)

    assert cursor.execute.call_count == 2
    cursor.fetchone.assert_not_called()


def test_import_files_rejects_unknown_case(tmp_path, monkeypatch):
    record = {
        "id": "file-uuid-1",
        "file_id": "file-uuid-1",
        "file_name": "clinical.txt",
        "data_format": "TXT",
        "access": "open",
        "data_category": "Clinical",
        "data_type": "Clinical Supplement",
        "file_size": 2048,
        "md5sum": "abc123",
        "cases": [
            {
                "case_id": "case-uuid-missing",
                "project": {"project_id": "TCGA-READ"},
                "samples": [],
            }
        ],
    }

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchall.side_effect = [[], []]
    cursor.fetchone.return_value = (301,)

    with pytest.raises(ValueError, match="Unknown case UUID"):
        catalog.import_files(cursor, study_id=42)

    assert cursor.execute.call_count == 2
    cursor.fetchone.assert_not_called()

    assert all(
        "INSERT INTO research.files" not in call.args[0]
        for call in cursor.execute.call_args_list
    )


def test_import_files_rejects_unknown_sample(tmp_path, monkeypatch):
    record = {
        "id": "file-uuid-1",
        "file_id": "file-uuid-1",
        "file_name": "clinical.txt",
        "data_format": "TXT",
        "access": "open",
        "data_category": "Clinical",
        "data_type": "Clinical Supplement",
        "file_size": 2048,
        "md5sum": "abc123",
        "cases": [
            {
                "case_id": "case-uuid-1",
                "project": {"project_id": "TCGA-READ"},
                "samples": [
                    {"sample_id": "sample-uuid-missing"},
                ],
            }
        ],
    }

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchall.side_effect = [
        [("case-uuid-1", 101)],
        [],
    ]
    cursor.fetchone.return_value = (301,)

    with pytest.raises(ValueError, match="Unknown sample UUID"):
        catalog.import_files(cursor, study_id=42)

    assert cursor.execute.call_count == 2
    cursor.fetchone.assert_not_called()

    assert all(
        "INSERT INTO research.files" not in call.args[0]
        and "INSERT INTO research.file_cases" not in call.args[0]
        for call in cursor.execute.call_args_list
    )


def test_import_files_preflights_all_records_before_inserting(
    tmp_path,
    monkeypatch,
):
    records = [
        {
            "id": "file-uuid-1",
            "file_id": "file-uuid-1",
            "file_name": "valid.txt",
            "data_format": "TXT",
            "access": "open",
            "data_category": "Clinical",
            "data_type": "Clinical Supplement",
            "file_size": 1024,
            "md5sum": "abc123",
            "cases": [
                {
                    "case_id": "case-uuid-1",
                    "project": {"project_id": "TCGA-READ"},
                    "samples": [{"sample_id": "sample-uuid-1"}],
                }
            ],
        },
        {
            "id": "file-uuid-2",
            "file_id": "file-uuid-2",
            "file_name": "invalid.txt",
            "data_format": "TXT",
            "access": "open",
            "data_category": "Clinical",
            "data_type": "Clinical Supplement",
            "file_size": 2048,
            "md5sum": "def456",
            "cases": [
                {
                    "case_id": "case-uuid-2",
                    "project": {"project_id": "TCGA-READ"},
                    "samples": [{"sample_id": "sample-uuid-missing"}],
                }
            ],
        },
    ]

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(
        "\n".join(json.dumps(record) for record in records) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchall.side_effect = [
        [("case-uuid-1", 101), ("case-uuid-2", 102)],
        [("sample-uuid-1", 201)],
    ]

    with pytest.raises(ValueError, match="Unknown sample UUID"):
        catalog.import_files(cursor, study_id=42)

    assert cursor.execute.call_count == 2
    cursor.fetchone.assert_not_called()

    for call in cursor.execute.call_args_list:
        query = call.args[0]
        assert "INSERT INTO research.files" not in query
        assert "INSERT INTO research.file_cases" not in query
        assert "INSERT INTO research.file_samples" not in query
