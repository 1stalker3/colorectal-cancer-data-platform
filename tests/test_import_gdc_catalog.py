import sys

import pytest

from ingestion.src.import_gdc_catalog import parse_args, validate_record


def valid_record():
    return {
        "file_id": "file-uuid",
        "file_name": "sample.txt",
        "data_format": "TXT",
        "access": "open",
        "data_category": "Clinical",
        "data_type": "Clinical Supplement",
        "file_size": 1024,
        "md5sum": "abc123",
        "cases": [],
    }


def test_validate_record_accepts_valid_record():
    validate_record(valid_record(), 1)


def test_validate_record_rejects_missing_required_field():
    record = valid_record()
    del record["file_name"]

    with pytest.raises(ValueError, match="missing fields"):
        validate_record(record, 1)


def test_validate_record_rejects_non_list_cases():
    record = valid_record()
    record["cases"] = {}

    with pytest.raises(TypeError, match="cases must be a list"):
        validate_record(record, 1)


def test_validate_record_accepts_case_and_sample_from_target_project():
    record = valid_record()
    record["cases"] = [
        {
            "case_id": "case-uuid",
            "project": {"project_id": "TCGA-READ"},
            "samples": [{"sample_id": "sample-uuid"}],
        }
    ]

    validate_record(record, 1)


@pytest.mark.parametrize("case_id", [None, "", "   ", 123])
def test_validate_record_rejects_invalid_case_id(case_id):
    record = valid_record()
    record["cases"] = [
        {
            "case_id": case_id,
            "project": {"project_id": "TCGA-READ"},
            "samples": [],
        }
    ]

    with pytest.raises(ValueError, match="case_id"):
        validate_record(record, 1)


@pytest.mark.parametrize(
    "project",
    [None, {}, {"project_id": None}, {"project_id": ""}],
)
def test_validate_record_rejects_missing_project_id(project):
    record = valid_record()
    record["cases"] = [
        {
            "case_id": "case-uuid",
            "project": project,
            "samples": [],
        }
    ]

    with pytest.raises(ValueError, match="project_id"):
        validate_record(record, 1)


def test_validate_record_rejects_foreign_project():
    record = valid_record()
    record["cases"] = [
        {
            "case_id": "case-uuid",
            "project": {"project_id": "TCGA-LUAD"},
            "samples": [],
        }
    ]

    with pytest.raises(ValueError, match="TCGA-READ"):
        validate_record(record, 1)


@pytest.mark.parametrize("sample_id", [None, "", "   ", 123])
def test_validate_record_rejects_invalid_sample_id(sample_id):
    record = valid_record()
    record["cases"] = [
        {
            "case_id": "case-uuid",
            "project": {"project_id": "TCGA-READ"},
            "samples": [{"sample_id": sample_id}],
        }
    ]

    with pytest.raises(ValueError, match="sample_id"):
        validate_record(record, 1)


def test_parse_args_uses_default_values(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["import_gdc_catalog.py"])

    args = parse_args()

    assert args.database == "crc_schema_test"
    assert args.validate_only is False


def test_parse_args_accepts_custom_database(monkeypatch):
    monkeypatch.setattr(
        sys,
        "argv",
        ["import_gdc_catalog.py", "--database", "test_database"],
    )

    args = parse_args()

    assert args.database == "test_database"
    assert args.validate_only is False


def test_parse_args_accepts_validate_only(monkeypatch):
    monkeypatch.setattr(
        sys,
        "argv",
        ["import_gdc_catalog.py", "--validate-only"],
    )

    args = parse_args()

    assert args.database == "crc_schema_test"
    assert args.validate_only is True


def test_parse_args_accepts_both_options(monkeypatch):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "import_gdc_catalog.py",
            "--database",
            "test_database",
            "--validate-only",
        ],
    )

    args = parse_args()

    assert args.database == "test_database"
    assert args.validate_only is True


def test_get_connection_rejects_missing_environment_variables(monkeypatch):
    from ingestion.src.import_gdc_catalog import get_connection

    monkeypatch.delenv("POSTGRES_USER", raising=False)
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)

    with pytest.raises(RuntimeError, match="Missing environment variables"):
        get_connection("test_database")


def test_get_connection_uses_environment_variables(monkeypatch):
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_catalog as catalog

    monkeypatch.setenv("POSTGRES_USER", "test_user")
    monkeypatch.setenv("POSTGRES_PASSWORD", "test_password")
    monkeypatch.setenv("POSTGRES_PORT", "5433")

    connect_mock = MagicMock()
    monkeypatch.setattr(catalog.psycopg, "connect", connect_mock)

    result = catalog.get_connection("test_database")

    connect_mock.assert_called_once_with(
        host="127.0.0.1",
        port="5433",
        dbname="test_database",
        user="test_user",
        password="test_password",
    )
    assert result is connect_mock.return_value


def test_get_connection_uses_default_port(monkeypatch):
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_catalog as catalog

    monkeypatch.setenv("POSTGRES_USER", "test_user")
    monkeypatch.setenv("POSTGRES_PASSWORD", "test_password")
    monkeypatch.delenv("POSTGRES_PORT", raising=False)

    connect_mock = MagicMock()
    monkeypatch.setattr(catalog.psycopg, "connect", connect_mock)

    catalog.get_connection("test_database")

    assert connect_mock.call_args.kwargs["port"] == "5432"


def test_main_validate_only_does_not_connect_to_database(monkeypatch):
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_catalog as catalog

    monkeypatch.setattr(
        sys,
        "argv",
        ["import_gdc_catalog.py", "--validate-only"],
    )

    inspect_mock = MagicMock()
    connection_mock = MagicMock()

    monkeypatch.setattr(catalog, "inspect_catalog", inspect_mock)
    monkeypatch.setattr(catalog, "get_connection", connection_mock)

    catalog.main()

    inspect_mock.assert_called_once_with()
    connection_mock.assert_not_called()


def test_main_rejects_missing_input_file(monkeypatch, tmp_path):
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_catalog as catalog

    monkeypatch.setattr(
        catalog,
        "parse_args",
        lambda: type(
            "Args",
            (),
            {"validate_only": False, "database": "test_database"},
        )(),
    )

    missing_file = tmp_path / "missing.jsonl"
    monkeypatch.setattr(catalog, "INPUT_FILE", missing_file)

    connection_mock = MagicMock()
    monkeypatch.setattr(catalog, "get_connection", connection_mock)

    with pytest.raises(FileNotFoundError):
        catalog.main()

    connection_mock.assert_not_called()


def test_main_imports_catalog_and_verifies_database_counts(monkeypatch, tmp_path):
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_catalog as catalog

    monkeypatch.setattr(
        catalog,
        "parse_args",
        lambda: type(
            "Args",
            (),
            {"validate_only": False, "database": "test_database"},
        )(),
    )
    monkeypatch.setattr(catalog, "INPUT_FILE", tmp_path / "catalog.jsonl")
    catalog.INPUT_FILE.touch()
    inspect_mock = MagicMock()
    monkeypatch.setattr(catalog, "inspect_catalog", inspect_mock)

    connection_mock = MagicMock()
    cursor_mock = MagicMock()

    connection_mock.__enter__.return_value = connection_mock
    connection_mock.transaction.return_value.__enter__.return_value = None
    connection_mock.cursor.return_value.__enter__.return_value = cursor_mock

    cursor_mock.fetchone.side_effect = [(1,), (2,), (3,), (4,), (5,), (6,)]

    monkeypatch.setattr(
        catalog,
        "get_connection",
        MagicMock(return_value=connection_mock),
    )
    monkeypatch.setattr(catalog, "import_study", MagicMock(return_value=101))
    monkeypatch.setattr(catalog, "import_cases", MagicMock(return_value=2))
    monkeypatch.setattr(catalog, "import_samples", MagicMock(return_value=3))
    monkeypatch.setattr(
        catalog,
        "import_files",
        MagicMock(return_value=(4, 5, 6)),
    )

    catalog.main()

    catalog.get_connection.assert_called_once_with("test_database")
    catalog.import_study.assert_called_once_with(cursor_mock)
    catalog.import_cases.assert_called_once_with(cursor_mock, 101)
    catalog.import_samples.assert_called_once_with(cursor_mock, 101)
    catalog.import_files.assert_called_once_with(cursor_mock, 101)

    assert cursor_mock.execute.call_count == 6
    assert cursor_mock.fetchone.call_count == 6


def test_main_rejects_database_count_mismatch(monkeypatch, tmp_path):
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_catalog as catalog

    monkeypatch.setattr(
        catalog,
        "parse_args",
        lambda: type(
            "Args",
            (),
            {"validate_only": False, "database": "test_database"},
        )(),
    )
    monkeypatch.setattr(catalog, "INPUT_FILE", tmp_path / "catalog.jsonl")
    catalog.INPUT_FILE.touch()
    inspect_mock = MagicMock()
    monkeypatch.setattr(catalog, "inspect_catalog", inspect_mock)

    connection_mock = MagicMock()
    cursor_mock = MagicMock()

    connection_mock.__enter__.return_value = connection_mock
    connection_mock.transaction.return_value.__enter__.return_value = None
    connection_mock.cursor.return_value.__enter__.return_value = cursor_mock

    cursor_mock.fetchone.return_value = (0,)

    monkeypatch.setattr(
        catalog,
        "get_connection",
        MagicMock(return_value=connection_mock),
    )
    monkeypatch.setattr(catalog, "import_study", MagicMock(return_value=101))
    monkeypatch.setattr(catalog, "import_cases", MagicMock(return_value=2))
    monkeypatch.setattr(catalog, "import_samples", MagicMock(return_value=3))
    monkeypatch.setattr(
        catalog,
        "import_files",
        MagicMock(return_value=(4, 5, 6)),
    )

    with pytest.raises(RuntimeError, match="studies count mismatch"):
        catalog.main()

    transaction_mock = connection_mock.transaction.return_value
    transaction_mock.__exit__.assert_called_once()

    exc_type, exc_value, exc_traceback = transaction_mock.__exit__.call_args.args
    assert exc_type is RuntimeError
    assert "studies count mismatch" in str(exc_value)
    assert exc_traceback is not None

    cursor_mock.execute.assert_called_once()
    cursor_mock.fetchone.assert_called_once()


def test_inspect_catalog_rejects_missing_input_file(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_catalog as catalog

    missing_file = tmp_path / "missing.jsonl"
    monkeypatch.setattr(catalog, "INPUT_FILE", missing_file)

    with pytest.raises(FileNotFoundError):
        catalog.inspect_catalog()


def test_inspect_catalog_rejects_malformed_json(monkeypatch, tmp_path):
    import json

    from ingestion.src import import_gdc_catalog as catalog

    input_file = tmp_path / "malformed.jsonl"
    input_file.write_text("{invalid json}\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    with pytest.raises(json.JSONDecodeError):
        catalog.inspect_catalog()


def test_inspect_catalog_rejects_duplicate_file_uuid(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_catalog as catalog

    input_file = tmp_path / "duplicate.jsonl"
    record = {
        "file_id": "00000000-0000-4000-8000-000000000001",
        "file_name": "sample.txt",
        "file_size": 1024,
        "md5sum": "0123456789abcdef0123456789abcdef",
        "data_format": "TXT",
        "access": "open",
        "data_category": "Clinical",
        "data_type": "Clinical Supplement",
        "cases": [],
    }

    import json

    input_file.write_text(
        json.dumps(record) + "\n" + json.dumps(record) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match="Duplicate file UUID"):
        catalog.inspect_catalog()


def test_inspect_catalog_rejects_missing_case_uuid(monkeypatch, tmp_path):
    import json

    from ingestion.src import import_gdc_catalog as catalog

    input_file = tmp_path / "missing_case.jsonl"
    record = {
        "file_id": "00000000-0000-4000-8000-000000000002",
        "file_name": "sample.txt",
        "file_size": 1024,
        "md5sum": "0123456789abcdef0123456789abcdef",
        "data_format": "TXT",
        "access": "open",
        "data_category": "Clinical",
        "data_type": "Clinical Supplement",
        "cases": [{}],
    }

    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match="Missing case UUID"):
        catalog.inspect_catalog()


def test_inspect_catalog_rejects_missing_sample_uuid(monkeypatch, tmp_path):
    import json

    from ingestion.src import import_gdc_catalog as catalog

    input_file = tmp_path / "missing_sample.jsonl"
    record = {
        "file_id": "00000000-0000-4000-8000-000000000003",
        "file_name": "sample.txt",
        "file_size": 1024,
        "md5sum": "0123456789abcdef0123456789abcdef",
        "data_format": "TXT",
        "access": "open",
        "data_category": "Clinical",
        "data_type": "Clinical Supplement",
        "cases": [
            {
                "case_id": "00000000-0000-4000-8000-000000000004",
                "project": {"project_id": "TCGA-READ"},
                "samples": [{}],
            }
        ],
    }

    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match="Missing sample UUID"):
        catalog.inspect_catalog()


def test_inspect_catalog_rejects_unexpected_statistics(monkeypatch, tmp_path):
    import json

    from ingestion.src import import_gdc_catalog as catalog

    input_file = tmp_path / "unexpected_statistics.jsonl"
    record = {
        "file_id": "00000000-0000-4000-8000-000000000005",
        "file_name": "sample.txt",
        "file_size": 1024,
        "md5sum": "0123456789abcdef0123456789abcdef",
        "data_format": "TXT",
        "access": "open",
        "data_category": "Clinical",
        "data_type": "Clinical Supplement",
        "cases": [],
    }

    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match="Unexpected catalog statistics"):
        catalog.inspect_catalog()


def test_inspect_catalog_accepts_expected_statistics(monkeypatch, tmp_path, capsys):
    import hashlib
    import json
    import uuid

    from ingestion.src import import_gdc_catalog as catalog

    input_file = tmp_path / "valid_catalog.jsonl"

    cases = [
        {
            "case_id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"case-{index}")),
            "project": {"project_id": "TCGA-READ"},
            "samples": (
                [
                    {
                        "sample_id": str(
                            uuid.uuid5(uuid.NAMESPACE_URL, f"sample-{sample_index}")
                        )
                    }
                    for sample_index in range(545)
                ]
                if index == 0
                else []
            ),
        }
        for index in range(172)
    ]

    with input_file.open("w", encoding="utf-8") as file:
        for index in range(10387):
            record = {
                "file_id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"file-{index}")),
                "file_name": f"sample-{index}.txt",
                "file_size": 1024,
                "md5sum": "0123456789abcdef0123456789abcdef",
                "data_format": "TXT",
                "access": "open",
                "data_category": "Clinical",
                "data_type": "Clinical Supplement",
                "cases": cases if index == 0 else [],
            }
            file.write(json.dumps(record) + "\n")

    sha256 = hashlib.sha256(input_file.read_bytes()).hexdigest()

    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    manifest_file = tmp_path / "manifest_enriched.json"
    manifest = {
        "project_id": "TCGA-READ",
        "sha256_algorithm": "sha256",
        "sha256": sha256,
        "api_endpoint": "https://api.gdc.cancer.gov/files",
        "total_files_reported_by_gdc": 10387,
        "files_processed": 10387,
        "unique_file_ids": 10387,
        "page_size": 1000,
        "fields": [
            "file_id",
            "file_name",
            "data_category",
            "data_type",
            "data_format",
            "access",
            "file_size",
            "md5sum",
            "state",
            "experimental_strategy",
            "platform",
            "cases.case_id",
            "cases.project.project_id",
            "cases.submitter_id",
            "cases.samples.sample_id",
            "cases.samples.submitter_id",
            "cases.samples.sample_type",
            "cases.samples.tissue_type",
            "cases.samples.tumor_descriptor",
        ],
        "access_levels": {"open": 10387},
        "data_categories": {"Clinical": 10387},
        "data_types": {"Clinical Supplement": 10387},
        "data_formats": {"TXT": 10387},
        "states": {"Unknown": 10387},
        "experimental_strategies": {"Unknown": 10387},
        "platforms": {"Unknown": 10387},
        "output_file": "data/raw/gdc/tcga-read/files_enriched.jsonl",
    }
    manifest_file.write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(catalog, "MANIFEST_FILE", manifest_file)

    catalog.inspect_catalog()

    output = capsys.readouterr().out

    assert "Files: 10387" in output
    assert "Cases: 172" in output
    assert "Samples: 545" in output
    assert "PASS: catalog and manifest validation completed" in output


def test_cli_reports_error_and_exits_with_status_one(monkeypatch, capsys):
    import runpy
    import sys
    from pathlib import Path

    script_path = (
        Path(__file__).resolve().parents[1]
        / "ingestion"
        / "src"
        / "import_gdc_catalog.py"
    )

    monkeypatch.setattr(sys, "argv", [str(script_path), "--validate-only"])
    monkeypatch.setattr(Path, "is_file", lambda self: False)

    with pytest.raises(SystemExit) as exc_info:
        runpy.run_path(str(script_path), run_name="__main__")

    assert exc_info.value.code == 1

    captured = capsys.readouterr()
    assert "ERROR:" in captured.err
    assert "files_enriched.jsonl" in captured.err


def test_import_study_executes_upsert_and_returns_study_id():
    from unittest.mock import MagicMock

    from ingestion.src.import_gdc_catalog import import_study

    cursor = MagicMock()
    cursor.fetchone.return_value = (101,)

    study_id = import_study(cursor)

    assert study_id == 101
    cursor.execute.assert_called_once()

    query, params = cursor.execute.call_args.args

    assert "INSERT INTO research.studies" in query
    assert "ON CONFLICT (source, accession)" in query
    assert "DO UPDATE SET" in query
    assert params[0] == "GDC"
    assert params[1] == "TCGA-READ"
    assert params[2] == "Rectum Adenocarcinoma"


def test_import_study_wraps_metadata_in_jsonb():
    from unittest.mock import MagicMock

    from psycopg.types.json import Jsonb

    from ingestion.src.import_gdc_catalog import PROJECT_METADATA, import_study

    cursor = MagicMock()
    cursor.fetchone.return_value = (101,)

    import_study(cursor)

    params = cursor.execute.call_args.args[1]

    assert isinstance(params[6], Jsonb)
    assert params[6].obj == PROJECT_METADATA


def test_import_cases_inserts_case_and_wraps_metadata(tmp_path, monkeypatch):
    import json
    from unittest.mock import MagicMock

    from psycopg.types.json import Jsonb

    from ingestion.src import import_gdc_catalog as catalog

    record = valid_record()
    record["cases"] = [
        {
            "case_id": "case-uuid-1",
            "project": {"project_id": "TCGA-READ"},
            "submitter_id": "TCGA-CASE-001",
            "samples": [],
        }
    ]

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchone.return_value = (101,)

    imported = catalog.import_cases(cursor, 10)

    assert imported == 1
    cursor.execute.assert_called_once()

    query, params = cursor.execute.call_args.args

    assert "INSERT INTO research.cases" in query
    assert "ON CONFLICT (study_id, external_case_id)" in query
    assert params[0] == 10
    assert params[1] == "case-uuid-1"
    assert params[2] == "TCGA-CASE-001"
    assert isinstance(params[3], Jsonb)
    assert params[3].obj == {"project": {"project_id": "TCGA-READ"}}


def test_import_cases_deduplicates_same_case(tmp_path, monkeypatch):
    import json
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_catalog as catalog

    record1 = valid_record()
    record1["cases"] = [
        {
            "case_id": "case-uuid-1",
            "project": {"project_id": "TCGA-READ"},
            "submitter_id": "TCGA-CASE-001",
            "samples": [],
        }
    ]

    record2 = valid_record()
    record2["cases"] = [
        {
            "case_id": "case-uuid-1",
            "project": {"project_id": "TCGA-READ"},
            "submitter_id": "TCGA-CASE-001",
            "samples": [],
        }
    ]

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(
        json.dumps(record1) + "\n" + json.dumps(record2) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchone.return_value = (101,)

    imported = catalog.import_cases(cursor, 10)

    assert imported == 1
    cursor.execute.assert_called_once()


def test_import_cases_rejects_conflicting_submitter_ids(tmp_path, monkeypatch):
    import json
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_catalog as catalog

    record1 = valid_record()
    record1["cases"] = [
        {
            "case_id": "case-uuid-1",
            "project": {"project_id": "TCGA-READ"},
            "submitter_id": "TCGA-CASE-001",
            "samples": [],
        }
    ]

    record2 = valid_record()
    record2["cases"] = [
        {
            "case_id": "case-uuid-1",
            "project": {"project_id": "TCGA-READ"},
            "submitter_id": "TCGA-CASE-999",
            "samples": [],
        }
    ]

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(
        json.dumps(record1) + "\n" + json.dumps(record2) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()

    with pytest.raises(
        ValueError,
        match="Conflicting case submitter_id: case-uuid-1",
    ):
        catalog.import_cases(cursor, 10)

    cursor.execute.assert_not_called()


def test_import_samples_inserts_sample_and_wraps_metadata(tmp_path, monkeypatch):
    import json
    from unittest.mock import MagicMock

    from psycopg.types.json import Jsonb

    from ingestion.src import import_gdc_catalog as catalog

    record = valid_record()
    record["cases"] = [
        {
            "case_id": "case-uuid-1",
            "project": {"project_id": "TCGA-READ"},
            "submitter_id": "TCGA-CASE-001",
            "samples": [
                {
                    "sample_id": "sample-uuid-1",
                    "submitter_id": "TCGA-SAMPLE-001",
                    "sample_type": "Primary Tumor",
                    "tissue_type": "Tumor",
                    "tumor_descriptor": "Primary",
                }
            ],
        }
    ]

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchall.return_value = [("case-uuid-1", 101)]
    cursor.fetchone.return_value = (201,)

    imported = catalog.import_samples(cursor, 10)

    assert imported == 1
    assert cursor.execute.call_count == 2

    query, params = cursor.execute.call_args.args

    assert "INSERT INTO research.samples" in query
    assert "ON CONFLICT (case_id, external_sample_id)" in query
    assert params[0] == 101
    assert params[1] == "sample-uuid-1"
    assert params[2] == "Primary Tumor"
    assert params[3] == "Tumor"
    assert isinstance(params[4], Jsonb)
    assert params[4].obj == {
        "submitter_id": "TCGA-SAMPLE-001",
        "tumor_descriptor": "Primary",
    }


def test_import_samples_deduplicates_identical_samples(tmp_path, monkeypatch):
    import json
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_catalog as catalog

    sample = {
        "sample_id": "sample-uuid-1",
        "submitter_id": "TCGA-SAMPLE-001",
        "sample_type": "Primary Tumor",
        "tissue_type": "Tumor",
        "tumor_descriptor": "Primary",
    }

    record = valid_record()
    record["cases"] = [
        {
            "case_id": "case-uuid-1",
            "project": {"project_id": "TCGA-READ"},
            "submitter_id": "TCGA-CASE-001",
            "samples": [sample, sample.copy()],
        }
    ]

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchall.return_value = [("case-uuid-1", 101)]

    imported = catalog.import_samples(cursor, 10)

    assert imported == 1
    assert cursor.execute.call_count == 2


def test_import_samples_rejects_incomplete_metadata(tmp_path, monkeypatch):
    import json
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_catalog as catalog

    record = valid_record()
    record["cases"] = [
        {
            "case_id": "case-uuid-1",
            "project": {"project_id": "TCGA-READ"},
            "submitter_id": "TCGA-CASE-001",
            "samples": [
                {
                    "sample_id": "sample-uuid-1",
                    "submitter_id": None,
                    "sample_type": "Primary Tumor",
                }
            ],
        }
    ]

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchall.return_value = [("case-uuid-1", 101)]

    with pytest.raises(
        ValueError,
        match="Incomplete sample metadata: sample-uuid-1",
    ):
        catalog.import_samples(cursor, 10)

    assert cursor.execute.call_count == 1


def test_import_samples_rejects_missing_parent_case(tmp_path, monkeypatch):
    import json
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_catalog as catalog

    record = valid_record()
    record["cases"] = [
        {
            "case_id": "case-uuid-1",
            "project": {"project_id": "TCGA-READ"},
            "submitter_id": "TCGA-CASE-001",
            "samples": [
                {
                    "sample_id": "sample-uuid-1",
                    "submitter_id": "TCGA-SAMPLE-001",
                    "sample_type": "Primary Tumor",
                }
            ],
        }
    ]

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchall.return_value = []

    with pytest.raises(
        ValueError,
        match="Case not found for sample: sample-uuid-1",
    ):
        catalog.import_samples(cursor, 10)

    assert cursor.execute.call_count == 1


def test_import_samples_rejects_conflicting_sample_metadata(tmp_path, monkeypatch):
    import json
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_catalog as catalog

    sample1 = {
        "sample_id": "sample-uuid-1",
        "submitter_id": "TCGA-SAMPLE-001",
        "sample_type": "Primary Tumor",
        "tissue_type": "Tumor",
        "tumor_descriptor": "Primary",
    }
    sample2 = {
        **sample1,
        "sample_type": "Recurrent Tumor",
    }

    record = valid_record()
    record["cases"] = [
        {
            "case_id": "case-uuid-1",
            "project": {"project_id": "TCGA-READ"},
            "submitter_id": "TCGA-CASE-001",
            "samples": [sample1, sample2],
        }
    ]

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchall.return_value = [("case-uuid-1", 101)]

    with pytest.raises(
        ValueError,
        match="Conflicting sample metadata: sample-uuid-1",
    ):
        catalog.import_samples(cursor, 10)

    assert cursor.execute.call_count == 1


def test_import_files_inserts_file_and_relationships(tmp_path, monkeypatch):
    import json
    from unittest.mock import MagicMock

    from psycopg.types.json import Jsonb

    from ingestion.src import import_gdc_catalog as catalog

    record = valid_record()
    record["id"] = "file-uuid-1"
    record["file_id"] = "file-uuid-1"
    record["cases"] = [
        {
            "case_id": "case-uuid-1",
            "project": {"project_id": "TCGA-READ"},
            "submitter_id": "TCGA-CASE-001",
            "samples": [
                {
                    "sample_id": "sample-uuid-1",
                    "submitter_id": "TCGA-SAMPLE-001",
                    "sample_type": "Primary Tumor",
                }
            ],
        }
    ]

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchall.side_effect = [
        [("case-uuid-1", 101)],
        [("sample-uuid-1", 201)],
    ]
    cursor.fetchone.return_value = (301,)

    result = catalog.import_files(cursor, 10)

    assert result == (1, 1, 1)
    assert cursor.execute.call_count == 5

    file_query, file_params = cursor.execute.call_args_list[2].args
    assert "INSERT INTO research.files" in file_query
    assert "ON CONFLICT (external_file_id)" in file_query
    assert file_params[0] == "file-uuid-1"
    assert file_params[1] == "sample.txt"
    assert file_params[2] == "TXT"
    assert file_params[3] == 1024
    assert file_params[4] == "abc123"
    assert file_params[5] == "open"
    assert isinstance(file_params[6], Jsonb)
    assert file_params[6].obj["data_category"] == "Clinical"

    case_query, case_params = cursor.execute.call_args_list[3].args
    assert "INSERT INTO research.file_cases" in case_query
    assert "ON CONFLICT (file_id, case_id) DO NOTHING" in case_query
    assert case_params == (301, 101)

    sample_query, sample_params = cursor.execute.call_args_list[4].args
    assert "INSERT INTO research.file_samples" in sample_query
    assert "ON CONFLICT (file_id, sample_id) DO NOTHING" in sample_query
    assert sample_params == (301, 201)


def test_import_files_inserts_multiple_case_and_sample_relationships(
    tmp_path, monkeypatch
):
    import json
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_catalog as catalog

    record = valid_record()
    record["id"] = record["file_id"]
    record["cases"] = [
        {
            "case_id": "case-uuid-1",
            "project": {"project_id": "TCGA-READ"},
            "submitter_id": "TCGA-CASE-001",
            "samples": [
                {
                    "sample_id": "sample-uuid-1",
                    "submitter_id": "TCGA-SAMPLE-001",
                    "sample_type": "Primary Tumor",
                },
                {
                    "sample_id": "sample-uuid-2",
                    "submitter_id": "TCGA-SAMPLE-002",
                    "sample_type": "Solid Tissue Normal",
                },
            ],
        },
        {
            "case_id": "case-uuid-2",
            "project": {"project_id": "TCGA-READ"},
            "submitter_id": "TCGA-CASE-002",
            "samples": [
                {
                    "sample_id": "sample-uuid-3",
                    "submitter_id": "TCGA-SAMPLE-003",
                    "sample_type": "Primary Tumor",
                }
            ],
        },
    ]

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchall.side_effect = [
        [
            ("case-uuid-1", 101),
            ("case-uuid-2", 102),
        ],
        [
            ("sample-uuid-1", 201),
            ("sample-uuid-2", 202),
            ("sample-uuid-3", 203),
        ],
    ]
    cursor.fetchone.return_value = (301,)

    result = catalog.import_files(cursor, 10)

    assert result == (1, 2, 3)
    assert cursor.execute.call_count == 8

    case_links = [
        call.args[1]
        for call in cursor.execute.call_args_list
        if "INSERT INTO research.file_cases" in call.args[0]
    ]
    sample_links = [
        call.args[1]
        for call in cursor.execute.call_args_list
        if "INSERT INTO research.file_samples" in call.args[0]
    ]

    assert case_links == [
        (301, 101),
        (301, 102),
    ]
    assert sample_links == [
        (301, 201),
        (301, 202),
        (301, 203),
    ]


def test_import_files_is_idempotent_on_repeated_import(tmp_path, monkeypatch):
    import json
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_catalog as catalog

    record = valid_record()
    record["id"] = record["file_id"]
    record["cases"] = [
        {
            "case_id": "case-uuid-1",
            "project": {"project_id": "TCGA-READ"},
            "submitter_id": "TCGA-CASE-001",
            "samples": [
                {
                    "sample_id": "sample-uuid-1",
                    "submitter_id": "TCGA-SAMPLE-001",
                    "sample_type": "Primary Tumor",
                }
            ],
        }
    ]

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchall.side_effect = [
        [("case-uuid-1", 101)],
        [("sample-uuid-1", 201)],
        [("case-uuid-1", 101)],
        [("sample-uuid-1", 201)],
    ]
    cursor.fetchone.side_effect = [(301,), (301,)]

    first_result = catalog.import_files(cursor, 10)
    second_result = catalog.import_files(cursor, 10)

    assert first_result == (1, 1, 1)
    assert second_result == (1, 1, 1)
    assert cursor.execute.call_count == 10

    calls = cursor.execute.call_args_list

    file_queries = [
        call.args[0] for call in calls if "INSERT INTO research.files" in call.args[0]
    ]
    case_queries = [
        call.args[0]
        for call in calls
        if "INSERT INTO research.file_cases" in call.args[0]
    ]
    sample_queries = [
        call.args[0]
        for call in calls
        if "INSERT INTO research.file_samples" in call.args[0]
    ]

    assert len(file_queries) == 2
    assert len(case_queries) == 2
    assert len(sample_queries) == 2

    assert all("ON CONFLICT (external_file_id)" in q for q in file_queries)
    assert all("DO UPDATE SET" in q for q in file_queries)
    assert all("ON CONFLICT (file_id, case_id) DO NOTHING" in q for q in case_queries)
    assert all(
        "ON CONFLICT (file_id, sample_id) DO NOTHING" in q for q in sample_queries
    )


def test_import_files_rejects_file_id_mismatch(tmp_path, monkeypatch):
    import json
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_catalog as catalog

    record = valid_record()
    record["id"] = "different-file-uuid"
    record["cases"] = []

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchall.side_effect = [[], []]

    with pytest.raises(ValueError, match="id does not match file_id"):
        catalog.import_files(cursor, 10)

    assert cursor.execute.call_count == 2


def test_import_files_rejects_unknown_case_uuid(tmp_path, monkeypatch):
    import json
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_catalog as catalog

    record = valid_record()
    record["id"] = record["file_id"]
    record["cases"] = [
        {
            "case_id": "unknown-case-uuid",
            "project": {"project_id": "TCGA-READ"},
            "submitter_id": "TCGA-CASE-001",
            "samples": [],
        }
    ]

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchall.side_effect = [[], []]
    cursor.fetchone.return_value = (301,)

    with pytest.raises(
        ValueError,
        match="Unknown case UUID: unknown-case-uuid",
    ):
        catalog.import_files(cursor, 10)

    assert cursor.execute.call_count == 2
    cursor.fetchone.assert_not_called()
    assert not any(
        "INSERT INTO research.files" in call.args[0]
        for call in cursor.execute.call_args_list
    )


def test_import_files_rejects_unknown_sample_uuid(tmp_path, monkeypatch):
    import json
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_catalog as catalog

    record = valid_record()
    record["id"] = record["file_id"]
    record["cases"] = [
        {
            "case_id": "case-uuid-1",
            "project": {"project_id": "TCGA-READ"},
            "submitter_id": "TCGA-CASE-001",
            "samples": [
                {
                    "sample_id": "unknown-sample-uuid",
                    "submitter_id": "TCGA-SAMPLE-001",
                    "sample_type": "Primary Tumor",
                }
            ],
        }
    ]

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchall.side_effect = [
        [("case-uuid-1", 101)],
        [],
    ]
    cursor.fetchone.return_value = (301,)

    with pytest.raises(
        ValueError,
        match="Unknown sample UUID: unknown-sample-uuid",
    ):
        catalog.import_files(cursor, 10)

    assert cursor.execute.call_count == 2
    cursor.fetchone.assert_not_called()
    assert not any(
        "INSERT INTO research.files" in call.args[0]
        or "INSERT INTO research.file_cases" in call.args[0]
        or "INSERT INTO research.file_samples" in call.args[0]
        for call in cursor.execute.call_args_list
    )


def _valid_manifest_fixture(tmp_path, monkeypatch):
    import hashlib
    import json
    from collections import Counter

    from ingestion.src import import_gdc_catalog as catalog

    required_fields = [
        "file_id",
        "file_name",
        "data_category",
        "data_type",
        "data_format",
        "access",
        "file_size",
        "md5sum",
        "state",
        "experimental_strategy",
        "platform",
        "cases.case_id",
        "cases.project.project_id",
        "cases.submitter_id",
        "cases.samples.sample_id",
        "cases.samples.submitter_id",
        "cases.samples.sample_type",
        "cases.samples.tissue_type",
        "cases.samples.tumor_descriptor",
    ]

    input_file = tmp_path / "files_enriched.jsonl"
    jsonl_content = b'{"fixture": true}\n'
    input_file.write_bytes(jsonl_content)

    manifest = {
        "project_id": "TCGA-READ",
        "sha256_algorithm": "sha256",
        "sha256": hashlib.sha256(jsonl_content).hexdigest(),
        "api_endpoint": "https://api.gdc.cancer.gov/files",
        "total_files_reported_by_gdc": 2,
        "files_processed": 2,
        "unique_file_ids": 2,
        "page_size": 1000,
        "fields": required_fields,
        "access_levels": {"Unknown": 2},
        "data_categories": {"Unknown": 2},
        "data_types": {"Unknown": 2},
        "data_formats": {"Unknown": 2},
        "states": {"Unknown": 2},
        "experimental_strategies": {"Unknown": 2},
        "platforms": {"Unknown": 2},
        "output_file": "data/raw/gdc/tcga-read/files_enriched.jsonl",
    }

    counters = {
        name: Counter({"Unknown": 2})
        for name in (
            "access",
            "data_category",
            "data_type",
            "data_format",
            "state",
            "experimental_strategy",
            "platform",
        )
    }

    manifest_file = tmp_path / "manifest_enriched.json"
    manifest_file.write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(catalog, "MANIFEST_FILE", manifest_file)
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    return catalog, manifest, counters, manifest_file


def test_validate_manifest_accepts_consistent_manifest(tmp_path, monkeypatch):
    catalog, _, counters, _ = _valid_manifest_fixture(tmp_path, monkeypatch)

    catalog.validate_manifest(2, counters)


def test_validate_manifest_rejects_wrong_project(tmp_path, monkeypatch):
    catalog, manifest, counters, manifest_file = _valid_manifest_fixture(
        tmp_path, monkeypatch
    )
    manifest["project_id"] = "TCGA-COAD"
    manifest_file.write_text(__import__("json").dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="Manifest project mismatch"):
        catalog.validate_manifest(2, counters)


def test_validate_manifest_rejects_file_count_mismatch(tmp_path, monkeypatch):
    catalog, manifest, counters, manifest_file = _valid_manifest_fixture(
        tmp_path, monkeypatch
    )
    manifest["files_processed"] = 1
    manifest_file.write_text(__import__("json").dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="files_processed mismatch"):
        catalog.validate_manifest(2, counters)


def test_validate_manifest_rejects_missing_required_field(tmp_path, monkeypatch):
    catalog, manifest, counters, manifest_file = _valid_manifest_fixture(
        tmp_path, monkeypatch
    )
    manifest["fields"].remove("cases.samples.sample_id")
    manifest_file.write_text(__import__("json").dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="Manifest is missing requested fields"):
        catalog.validate_manifest(2, counters)


def test_validate_manifest_rejects_counter_mismatch(tmp_path, monkeypatch):
    catalog, manifest, counters, manifest_file = _valid_manifest_fixture(
        tmp_path, monkeypatch
    )
    manifest["access_levels"] = {"open": 2}
    manifest_file.write_text(__import__("json").dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="Manifest counter mismatch for access_levels"):
        catalog.validate_manifest(2, counters)


def test_validate_manifest_rejects_unsupported_hash_algorithm(tmp_path, monkeypatch):
    catalog, manifest, counters, manifest_file = _valid_manifest_fixture(
        tmp_path, monkeypatch
    )
    manifest["sha256_algorithm"] = "md5"
    manifest_file.write_text(__import__("json").dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="sha256_algorithm must be 'sha256'"):
        catalog.validate_manifest(2, counters)


def test_validate_manifest_rejects_malformed_sha256(tmp_path, monkeypatch):
    catalog, manifest, counters, manifest_file = _valid_manifest_fixture(
        tmp_path, monkeypatch
    )
    manifest["sha256"] = "not-a-valid-hash"
    manifest_file.write_text(__import__("json").dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="sha256 must be 64 lowercase hexadecimal"):
        catalog.validate_manifest(2, counters)


def test_validate_manifest_rejects_incorrect_sha256(tmp_path, monkeypatch):
    catalog, manifest, counters, manifest_file = _valid_manifest_fixture(
        tmp_path, monkeypatch
    )
    manifest["sha256"] = "0" * 64
    manifest_file.write_text(__import__("json").dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="Manifest SHA-256 mismatch"):
        catalog.validate_manifest(2, counters)


def test_validate_manifest_detects_modified_jsonl(tmp_path, monkeypatch):
    catalog, _, counters, _ = _valid_manifest_fixture(tmp_path, monkeypatch)
    catalog.INPUT_FILE.write_bytes(b'{"fixture": false}\n')

    with pytest.raises(ValueError, match="Manifest SHA-256 mismatch"):
        catalog.validate_manifest(2, counters)


def test_validate_record_rejects_non_object_record():
    with pytest.raises(TypeError, match="record must be an object"):
        validate_record([], 1)


@pytest.mark.parametrize("value", ["", "   ", 123])
def test_validate_record_rejects_invalid_required_string(value):
    record = valid_record()
    record["file_name"] = value

    with pytest.raises(ValueError, match="file_name must be a non-empty string"):
        validate_record(record, 1)


@pytest.mark.parametrize("file_size", [True, -1, 1.5, "1024"])
def test_validate_record_rejects_invalid_file_size(file_size):
    record = valid_record()
    record["file_size"] = file_size

    with pytest.raises(ValueError, match="file_size must be a non-negative integer"):
        validate_record(record, 1)


def test_validate_record_rejects_mismatched_file_id():
    record = valid_record()
    record["id"] = "another-file-uuid"

    with pytest.raises(ValueError, match="id does not match file_id"):
        validate_record(record, 1)


def test_validate_record_rejects_non_object_case():
    record = valid_record()
    record["cases"] = ["invalid-case"]

    with pytest.raises(TypeError, match="case at index 0 must be an object"):
        validate_record(record, 1)


def test_validate_record_rejects_non_object_project():
    record = valid_record()
    record["cases"] = [
        {
            "case_id": "case-uuid",
            "project": "TCGA-READ",
            "samples": [],
        }
    ]

    with pytest.raises(TypeError, match="project in case at index 0 must be an object"):
        validate_record(record, 1)


def test_validate_record_rejects_non_list_samples():
    record = valid_record()
    record["cases"] = [
        {
            "case_id": "case-uuid",
            "project": {"project_id": "TCGA-READ"},
            "samples": {},
        }
    ]

    with pytest.raises(TypeError, match="samples in case at index 0 must be a list"):
        validate_record(record, 1)


def test_validate_record_rejects_non_object_sample():
    record = valid_record()
    record["cases"] = [
        {
            "case_id": "case-uuid",
            "project": {"project_id": "TCGA-READ"},
            "samples": ["invalid-sample"],
        }
    ]

    with pytest.raises(TypeError, match="sample at index 0"):
        validate_record(record, 1)


def test_validate_manifest_rejects_missing_manifest(tmp_path, monkeypatch):
    catalog, _, counters, manifest_file = _valid_manifest_fixture(tmp_path, monkeypatch)
    manifest_file.unlink()

    with pytest.raises(FileNotFoundError):
        catalog.validate_manifest(2, counters)


def test_validate_manifest_rejects_non_object_manifest(tmp_path, monkeypatch):
    catalog, _, counters, manifest_file = _valid_manifest_fixture(tmp_path, monkeypatch)
    manifest_file.write_text("[]", encoding="utf-8")

    with pytest.raises(TypeError, match="must be a JSON object"):
        catalog.validate_manifest(2, counters)


def test_validate_manifest_rejects_unexpected_api_endpoint(tmp_path, monkeypatch):
    catalog, manifest, counters, manifest_file = _valid_manifest_fixture(
        tmp_path, monkeypatch
    )
    manifest["api_endpoint"] = "https://example.com"
    manifest_file.write_text(__import__("json").dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="unexpected GDC API endpoint"):
        catalog.validate_manifest(2, counters)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("total_files_reported_by_gdc", True),
        ("files_processed", -1),
        ("unique_file_ids", "2"),
    ],
)
def test_validate_manifest_rejects_invalid_file_counts(
    tmp_path, monkeypatch, field, value
):
    catalog, manifest, counters, manifest_file = _valid_manifest_fixture(
        tmp_path, monkeypatch
    )
    manifest[field] = value
    manifest_file.write_text(__import__("json").dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match=f"Manifest field {field}"):
        catalog.validate_manifest(2, counters)


@pytest.mark.parametrize("page_size", [True, 0, -1, "1000"])
def test_validate_manifest_rejects_invalid_page_size(tmp_path, monkeypatch, page_size):
    catalog, manifest, counters, manifest_file = _valid_manifest_fixture(
        tmp_path, monkeypatch
    )
    manifest["page_size"] = page_size
    manifest_file.write_text(__import__("json").dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="page_size must be a positive integer"):
        catalog.validate_manifest(2, counters)


@pytest.mark.parametrize("fields", [None, "file_id", ["file_id", ""], ["file_id", 1]])
def test_validate_manifest_rejects_invalid_fields(tmp_path, monkeypatch, fields):
    catalog, manifest, counters, manifest_file = _valid_manifest_fixture(
        tmp_path, monkeypatch
    )
    manifest["fields"] = fields
    manifest_file.write_text(__import__("json").dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="Manifest fields must be a list"):
        catalog.validate_manifest(2, counters)


def test_validate_manifest_rejects_wrong_output_file(tmp_path, monkeypatch):
    catalog, manifest, counters, manifest_file = _valid_manifest_fixture(
        tmp_path, monkeypatch
    )
    manifest["output_file"] = "unexpected.jsonl"
    manifest_file.write_text(__import__("json").dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="output_file mismatch"):
        catalog.validate_manifest(2, counters)


def test_validate_manifest_rejects_missing_input_file(tmp_path, monkeypatch):
    catalog, _, counters, _ = _valid_manifest_fixture(tmp_path, monkeypatch)
    catalog.INPUT_FILE.unlink()

    with pytest.raises(FileNotFoundError):
        catalog.validate_manifest(2, counters)


def test_validate_manifest_rejects_non_object_counters(tmp_path, monkeypatch):
    catalog, manifest, counters, manifest_file = _valid_manifest_fixture(
        tmp_path, monkeypatch
    )
    manifest["access_levels"] = []
    manifest_file.write_text(__import__("json").dumps(manifest), encoding="utf-8")

    with pytest.raises(TypeError, match="access_levels must be an object"):
        catalog.validate_manifest(2, counters)


@pytest.mark.parametrize(
    "reported",
    [
        {"open": True},
        {"open": -1},
        {"open": "2"},
    ],
)
def test_validate_manifest_rejects_invalid_counter_values(
    tmp_path, monkeypatch, reported
):
    catalog, manifest, counters, manifest_file = _valid_manifest_fixture(
        tmp_path, monkeypatch
    )
    manifest["access_levels"] = reported
    manifest_file.write_text(__import__("json").dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="contains invalid counters"):
        catalog.validate_manifest(2, counters)


def test_validate_manifest_rejects_counter_total_mismatch(tmp_path, monkeypatch):
    import json
    from collections import Counter

    catalog, manifest, counters, manifest_file = _valid_manifest_fixture(
        tmp_path, monkeypatch
    )
    counters["access"] = Counter({"Unknown": 1})
    manifest["access_levels"] = {"Unknown": 1}
    manifest_file.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="Manifest counter total mismatch"):
        catalog.validate_manifest(2, counters)


def test_import_files_rejects_missing_id_before_database_writes(tmp_path, monkeypatch):
    import json
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_catalog as catalog

    record = valid_record()
    record.pop("id", None)
    record["cases"] = []

    input_file = tmp_path / "files_enriched.jsonl"
    input_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "INPUT_FILE", input_file)

    cursor = MagicMock()
    cursor.fetchall.side_effect = [[], []]

    with pytest.raises(ValueError, match="File ID mismatch at line 1"):
        catalog.import_files(cursor, 10)

    assert cursor.execute.call_count == 2
    cursor.fetchone.assert_not_called()
