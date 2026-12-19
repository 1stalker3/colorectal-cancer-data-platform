import pytest

from ingestion.src.import_gdc_clinical import validate_integer


@pytest.mark.parametrize("value", [None, 0, 1, 2026, -1])
def test_validate_integer_accepts_integer_or_none(value):
    validate_integer(value, "age_at_diagnosis", "test context")


@pytest.mark.parametrize("value", ["42", 42.5, True, False, [], {}])
def test_validate_integer_rejects_non_integer_values(value):
    with pytest.raises(ValueError, match="must be an integer or null"):
        validate_integer(value, "age_at_diagnosis", "test context")


def valid_clinical_record():
    return {
        "case_id": "11111111-1111-4111-8111-111111111111",
        "diagnoses": [
            {
                "diagnosis_id": "22222222-2222-4222-8222-222222222222",
                "submitter_id": "diagnosis-001",
                "age_at_diagnosis": 65,
                "year_of_diagnosis": 2020,
                "diagnosis_is_primary_disease": True,
            }
        ],
    }


def write_clinical_records(path, records):
    import json

    path.write_text(
        "\n".join(json.dumps(record) for record in records) + "\n",
        encoding="utf-8",
    )


def test_inspect_clinical_data_accepts_valid_record(monkeypatch, tmp_path, capsys):
    from ingestion.src import import_gdc_clinical as clinical

    input_file = tmp_path / "clinical_cases.jsonl"
    write_clinical_records(input_file, [valid_clinical_record()])

    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)
    monkeypatch.setattr(clinical, "EXPECTED_CASES", 1)
    monkeypatch.setattr(clinical, "EXPECTED_DIAGNOSES", 1)

    clinical.inspect_clinical_data()

    output = capsys.readouterr().out
    assert "Cases: 1" in output
    assert "Diagnoses: 1" in output
    assert "PASS: clinical data validation completed" in output


def test_inspect_clinical_data_rejects_missing_file(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_clinical as clinical

    monkeypatch.setattr(clinical, "INPUT_FILE", tmp_path / "missing.jsonl")

    with pytest.raises(FileNotFoundError):
        clinical.inspect_clinical_data()


def test_inspect_clinical_data_rejects_malformed_json(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_clinical as clinical

    input_file = tmp_path / "clinical_cases.jsonl"
    input_file.write_text("{invalid json}\n", encoding="utf-8")
    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)

    with pytest.raises(ValueError):
        clinical.inspect_clinical_data()


def test_inspect_clinical_data_rejects_missing_case_id(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_clinical as clinical

    input_file = tmp_path / "clinical_cases.jsonl"
    write_clinical_records(input_file, [{"diagnoses": []}])
    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match="missing case_id"):
        clinical.inspect_clinical_data()


def test_inspect_clinical_data_rejects_invalid_case_uuid(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_clinical as clinical

    input_file = tmp_path / "clinical_cases.jsonl"
    write_clinical_records(
        input_file,
        [{"case_id": "invalid-uuid", "diagnoses": []}],
    )
    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match="invalid case UUID"):
        clinical.inspect_clinical_data()


def test_inspect_clinical_data_rejects_non_list_diagnoses(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_clinical as clinical

    input_file = tmp_path / "clinical_cases.jsonl"
    write_clinical_records(
        input_file,
        [{"case_id": "11111111-1111-4111-8111-111111111111", "diagnoses": {}}],
    )
    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)

    with pytest.raises(TypeError, match="diagnoses must be a list"):
        clinical.inspect_clinical_data()


@pytest.mark.parametrize(
    "diagnosis",
    [
        {"submitter_id": "diagnosis-001"},
        {"diagnosis_id": "22222222-2222-4222-8222-222222222222"},
    ],
)
def test_inspect_clinical_data_rejects_missing_diagnosis_fields(
    monkeypatch, tmp_path, diagnosis
):
    from ingestion.src import import_gdc_clinical as clinical

    input_file = tmp_path / "clinical_cases.jsonl"
    write_clinical_records(
        input_file,
        [
            {
                "case_id": "11111111-1111-4111-8111-111111111111",
                "diagnoses": [diagnosis],
            }
        ],
    )
    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match="missing diagnosis_id or submitter_id"):
        clinical.inspect_clinical_data()


def test_inspect_clinical_data_rejects_invalid_diagnosis_uuid(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_clinical as clinical

    record = valid_clinical_record()
    record["diagnoses"][0]["diagnosis_id"] = "invalid-uuid"

    input_file = tmp_path / "clinical_cases.jsonl"
    write_clinical_records(input_file, [record])
    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match="invalid diagnosis UUID"):
        clinical.inspect_clinical_data()


def test_inspect_clinical_data_rejects_duplicate_diagnosis_uuid(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_clinical as clinical

    record = valid_clinical_record()
    record["diagnoses"].append(
        {
            **record["diagnoses"][0],
            "submitter_id": "diagnosis-002",
        }
    )

    input_file = tmp_path / "clinical_cases.jsonl"
    write_clinical_records(input_file, [record])
    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match="duplicate diagnosis UUID"):
        clinical.inspect_clinical_data()


@pytest.mark.parametrize("value", ["yes", 1, 0, [], {}])
def test_inspect_clinical_data_rejects_non_boolean_primary_flag(
    monkeypatch, tmp_path, value
):
    from ingestion.src import import_gdc_clinical as clinical

    record = valid_clinical_record()
    record["diagnoses"][0]["diagnosis_is_primary_disease"] = value

    input_file = tmp_path / "clinical_cases.jsonl"
    write_clinical_records(input_file, [record])
    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match="must be boolean or null"):
        clinical.inspect_clinical_data()


def test_inspect_clinical_data_rejects_unexpected_case_count(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_clinical as clinical

    input_file = tmp_path / "clinical_cases.jsonl"
    write_clinical_records(input_file, [valid_clinical_record()])

    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)
    monkeypatch.setattr(clinical, "EXPECTED_CASES", 2)
    monkeypatch.setattr(clinical, "EXPECTED_DIAGNOSES", 1)

    with pytest.raises(ValueError, match="Expected 2 cases, found 1"):
        clinical.inspect_clinical_data()


def test_inspect_clinical_data_rejects_unexpected_diagnosis_count(
    monkeypatch, tmp_path
):
    from ingestion.src import import_gdc_clinical as clinical

    input_file = tmp_path / "clinical_cases.jsonl"
    write_clinical_records(input_file, [valid_clinical_record()])

    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)
    monkeypatch.setattr(clinical, "EXPECTED_CASES", 1)
    monkeypatch.setattr(clinical, "EXPECTED_DIAGNOSES", 2)

    with pytest.raises(ValueError, match="Expected 2 diagnoses, found 1"):
        clinical.inspect_clinical_data()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("age_at_diagnosis", "65"),
        ("age_at_diagnosis", True),
        ("year_of_diagnosis", 2020.5),
        ("year_of_diagnosis", False),
    ],
)
def test_inspect_clinical_data_rejects_invalid_integer_fields(
    monkeypatch, tmp_path, field, value
):
    from ingestion.src import import_gdc_clinical as clinical

    record = valid_clinical_record()
    record["diagnoses"][0][field] = value

    input_file = tmp_path / "clinical_cases.jsonl"
    write_clinical_records(input_file, [record])
    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match=f"{field} must be an integer or null"):
        clinical.inspect_clinical_data()


def test_load_diagnoses_maps_fields_and_preserves_metadata(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_clinical as clinical

    record = valid_clinical_record()
    record["diagnoses"][0]["custom_field"] = "custom-value"

    input_file = tmp_path / "clinical_cases.jsonl"
    write_clinical_records(input_file, [record])
    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)

    diagnoses = clinical.load_diagnoses()

    diagnosis_id = "22222222-2222-4222-8222-222222222222"
    assert list(diagnoses) == [diagnosis_id]

    diagnosis = diagnoses[diagnosis_id]
    assert diagnosis["case_external_id"] == record["case_id"]
    assert diagnosis["external_diagnosis_id"] == diagnosis_id
    assert diagnosis["submitter_id"] == "diagnosis-001"
    assert diagnosis["age_at_diagnosis"] == 65
    assert diagnosis["year_of_diagnosis"] == 2020
    assert diagnosis["diagnosis_is_primary_disease"] is True
    assert diagnosis["metadata"] == {"custom_field": "custom-value"}


def test_load_diagnoses_deduplicates_identical_records(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_clinical as clinical

    record = valid_clinical_record()

    input_file = tmp_path / "clinical_cases.jsonl"
    write_clinical_records(input_file, [record, record])
    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)

    diagnoses = clinical.load_diagnoses()

    assert len(diagnoses) == 1


def test_load_diagnoses_rejects_conflicting_duplicate_records(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_clinical as clinical

    first_record = valid_clinical_record()
    second_record = valid_clinical_record()
    second_record["diagnoses"][0]["age_at_diagnosis"] = 70

    input_file = tmp_path / "clinical_cases.jsonl"
    write_clinical_records(input_file, [first_record, second_record])
    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match="Conflicting diagnosis record"):
        clinical.load_diagnoses()


def test_get_connection_rejects_missing_environment_variables(monkeypatch):
    from ingestion.src import import_gdc_clinical as clinical

    monkeypatch.delenv("POSTGRES_USER", raising=False)
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)

    with pytest.raises(RuntimeError, match="Missing environment variables"):
        clinical.get_connection("crc_schema_test")


def test_get_connection_passes_environment_parameters(monkeypatch):
    from unittest.mock import Mock

    from ingestion.src import import_gdc_clinical as clinical

    connect = Mock(return_value="connection")
    monkeypatch.setattr(clinical.psycopg, "connect", connect)
    monkeypatch.setenv("POSTGRES_USER", "test_user")
    monkeypatch.setenv("POSTGRES_PASSWORD", "test_password")
    monkeypatch.setenv("POSTGRES_PORT", "5433")

    result = clinical.get_connection("crc_schema_test")

    assert result == "connection"
    connect.assert_called_once_with(
        host="127.0.0.1",
        port="5433",
        dbname="crc_schema_test",
        user="test_user",
        password="test_password",
    )


def test_import_diagnoses_inserts_diagnosis():
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_clinical as clinical

    cursor = MagicMock()
    cursor.fetchall.return_value = [
        ("11111111-1111-4111-8111-111111111111", 101),
        *[
            (f"00000000-0000-4000-8000-{number:012d}", number + 101)
            for number in range(1, clinical.EXPECTED_CASES)
        ],
    ]

    diagnosis_id = "22222222-2222-4222-8222-222222222222"
    case_id = "11111111-1111-4111-8111-111111111111"

    diagnoses = {
        diagnosis_id: {
            "case_external_id": case_id,
            "external_diagnosis_id": diagnosis_id,
            "submitter_id": "diagnosis-001",
            "primary_diagnosis": "Adenocarcinoma",
            "tissue_or_organ_of_origin": "Rectum",
            "site_of_resection_or_biopsy": "Rectum",
            "icd_10_code": "C20",
            "morphology": "8140/3",
            "classification_of_tumor": "Primary",
            "diagnosis_is_primary_disease": True,
            "ajcc_pathologic_stage": "Stage II",
            "ajcc_pathologic_t": "T3",
            "ajcc_pathologic_n": "N0",
            "ajcc_pathologic_m": "M0",
            "age_at_diagnosis": 65,
            "year_of_diagnosis": 2020,
            "tumor_grade": "G2",
            "last_known_disease_status": "Tumor Free",
            "metadata": {"custom_field": "custom-value"},
        }
    }

    imported = clinical.import_diagnoses(cursor, diagnoses)

    assert imported == 1
    assert cursor.execute.call_count == 2

    mapping_query, mapping_params = cursor.execute.call_args_list[0].args
    insert_query, insert_params = cursor.execute.call_args_list[1].args

    assert "SELECT c.external_case_id, c.case_id" in mapping_query
    assert "research.studies" in mapping_query
    assert mapping_params == (clinical.PROJECT_ID,)

    assert "INSERT INTO research.diagnoses" in insert_query
    assert "ON CONFLICT (external_diagnosis_id)" in insert_query
    assert "DO UPDATE SET" in insert_query

    assert insert_params[:3] == (
        101,
        diagnosis_id,
        "diagnosis-001",
    )
    assert insert_params[14:16] == (65, 2020)
    assert insert_params[18].obj == {"custom_field": "custom-value"}

    cursor.fetchall.assert_called_once_with()


def test_import_diagnoses_rejects_unexpected_case_count():
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_clinical as clinical

    cursor = MagicMock()
    cursor.fetchall.return_value = [("case-uuid", 101)]

    with pytest.raises(
        RuntimeError,
        match=f"Expected {clinical.EXPECTED_CASES} database cases, found 1",
    ):
        clinical.import_diagnoses(cursor, {})

    cursor.execute.assert_called_once()
    cursor.fetchall.assert_called_once_with()


def test_import_diagnoses_rejects_unknown_case_uuid():
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_clinical as clinical

    cursor = MagicMock()
    cursor.fetchall.return_value = [
        ("11111111-1111-4111-8111-111111111111", 101),
        *[
            (f"00000000-0000-4000-8000-{number:012d}", number + 101)
            for number in range(1, clinical.EXPECTED_CASES)
        ],
    ]

    diagnoses = {
        "22222222-2222-4222-8222-222222222222": {
            "case_external_id": "99999999-9999-4999-8999-999999999999",
        }
    }

    with pytest.raises(
        ValueError,
        match="Case UUID not found in database",
    ):
        clinical.import_diagnoses(cursor, diagnoses)

    cursor.execute.assert_called_once()
    cursor.fetchall.assert_called_once_with()


def test_parse_args_defaults(monkeypatch):
    import sys

    from ingestion.src import import_gdc_clinical as clinical

    monkeypatch.setattr(sys, "argv", ["import_gdc_clinical.py"])

    args = clinical.parse_args()

    assert args.database == "crc_schema_test"
    assert args.validate_only is False


def test_parse_args_custom_database_and_validate_only(monkeypatch):
    import sys

    from ingestion.src import import_gdc_clinical as clinical

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "import_gdc_clinical.py",
            "--database",
            "test_database",
            "--validate-only",
        ],
    )

    args = clinical.parse_args()

    assert args.database == "test_database"
    assert args.validate_only is True


def test_main_validate_only(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from ingestion.src import import_gdc_clinical as clinical

    input_file = tmp_path / "clinical_cases.jsonl"
    input_file.write_text("", encoding="utf-8")

    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)
    monkeypatch.setattr(
        clinical,
        "parse_args",
        lambda: SimpleNamespace(
            database="crc_schema_test",
            validate_only=True,
        ),
    )

    monkeypatch.setattr(
        clinical,
        "inspect_clinical_data",
        lambda: None,
    )

    monkeypatch.setattr(
        clinical,
        "load_diagnoses",
        lambda: pytest.fail("load_diagnoses must not be called"),
    )

    monkeypatch.setattr(
        clinical,
        "get_connection",
        lambda database: pytest.fail("get_connection must not be called"),
    )

    clinical.main()


def test_main_rejects_missing_input_file(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from ingestion.src import import_gdc_clinical as clinical

    missing_file = tmp_path / "missing.jsonl"

    monkeypatch.setattr(clinical, "INPUT_FILE", missing_file)
    monkeypatch.setattr(
        clinical,
        "parse_args",
        lambda: SimpleNamespace(
            database="crc_schema_test",
            validate_only=True,
        ),
    )

    with pytest.raises(FileNotFoundError):
        clinical.main()


def test_main_imports_diagnoses_and_verifies_database_counts(monkeypatch, tmp_path):
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_clinical as clinical

    input_file = tmp_path / "clinical_cases.jsonl"
    input_file.touch()

    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)
    monkeypatch.setattr(
        clinical,
        "parse_args",
        lambda: SimpleNamespace(
            database="crc_schema_test",
            validate_only=False,
        ),
    )
    monkeypatch.setattr(clinical, "inspect_clinical_data", MagicMock())
    monkeypatch.setattr(clinical, "load_diagnoses", MagicMock(return_value={}))

    connection_mock = MagicMock()
    cursor_mock = MagicMock()

    connection_mock.__enter__.return_value = connection_mock
    connection_mock.transaction.return_value.__enter__.return_value = None
    connection_mock.cursor.return_value.__enter__.return_value = cursor_mock

    cursor_mock.fetchone.side_effect = [
        (clinical.EXPECTED_DIAGNOSES,),
        (0,),
    ]

    get_connection_mock = MagicMock(return_value=connection_mock)
    import_mock = MagicMock(return_value=clinical.EXPECTED_DIAGNOSES)

    monkeypatch.setattr(clinical, "get_connection", get_connection_mock)
    monkeypatch.setattr(clinical, "import_diagnoses", import_mock)

    clinical.main()

    get_connection_mock.assert_called_once_with("crc_schema_test")
    import_mock.assert_called_once_with(cursor_mock, {})
    assert cursor_mock.execute.call_count == 2
    assert cursor_mock.fetchone.call_count == 2


def configure_main_import_mocks(
    monkeypatch,
    tmp_path,
    *,
    imported,
    database_count,
    missing_ids=0,
):
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_clinical as clinical

    input_file = tmp_path / "clinical_cases.jsonl"
    input_file.touch()

    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)
    monkeypatch.setattr(
        clinical,
        "parse_args",
        lambda: SimpleNamespace(
            database="crc_schema_test",
            validate_only=False,
        ),
    )
    monkeypatch.setattr(clinical, "inspect_clinical_data", MagicMock())
    monkeypatch.setattr(
        clinical,
        "load_diagnoses",
        MagicMock(return_value={}),
    )

    connection_mock = MagicMock()
    cursor_mock = MagicMock()

    connection_mock.__enter__.return_value = connection_mock
    connection_mock.transaction.return_value.__enter__.return_value = None
    connection_mock.cursor.return_value.__enter__.return_value = cursor_mock

    cursor_mock.fetchone.side_effect = [
        (database_count,),
        (missing_ids,),
    ]

    monkeypatch.setattr(
        clinical,
        "get_connection",
        MagicMock(return_value=connection_mock),
    )
    monkeypatch.setattr(
        clinical,
        "import_diagnoses",
        MagicMock(return_value=imported),
    )

    return clinical


def test_main_rejects_unexpected_processed_diagnoses(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_clinical as clinical

    clinical = configure_main_import_mocks(
        monkeypatch,
        tmp_path,
        imported=0,
        database_count=clinical.EXPECTED_DIAGNOSES,
    )

    with pytest.raises(
        RuntimeError,
        match="Expected 230 processed diagnoses, found 0",
    ):
        clinical.main()


def test_main_rejects_unexpected_database_diagnoses(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_clinical as clinical

    clinical = configure_main_import_mocks(
        monkeypatch,
        tmp_path,
        imported=clinical.EXPECTED_DIAGNOSES,
        database_count=0,
    )

    with pytest.raises(
        RuntimeError,
        match="Expected 230 database diagnoses, found 0",
    ):
        clinical.main()


def test_main_rejects_diagnoses_with_missing_external_uuid(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_clinical as clinical

    clinical = configure_main_import_mocks(
        monkeypatch,
        tmp_path,
        imported=clinical.EXPECTED_DIAGNOSES,
        database_count=clinical.EXPECTED_DIAGNOSES,
        missing_ids=2,
    )

    with pytest.raises(
        RuntimeError,
        match="Diagnoses with missing external UUID: 2",
    ):
        clinical.main()


def test_inspect_clinical_data_rejects_uuid_uniqueness_mismatch(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_clinical as clinical

    input_file = tmp_path / "clinical_cases.jsonl"
    write_clinical_records(input_file, [valid_clinical_record()])

    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)
    monkeypatch.setattr(clinical, "EXPECTED_CASES", 1)
    monkeypatch.setattr(clinical, "EXPECTED_DIAGNOSES", 1)

    original_set = set
    set_calls = 0

    class InconsistentSet(original_set):
        def __len__(self):
            return 0

    def inconsistent_set(*args):
        nonlocal set_calls
        set_calls += 1
        if set_calls == 2:
            return InconsistentSet(*args)
        return original_set(*args)

    monkeypatch.setattr(clinical, "set", inconsistent_set, raising=False)

    with pytest.raises(
        ValueError,
        match="Diagnosis UUID uniqueness check failed",
    ):
        clinical.inspect_clinical_data()


def test_cli_reports_error_and_exits_with_code_one(monkeypatch, capsys):
    import runpy
    import sys
    from pathlib import Path

    monkeypatch.delitem(
        sys.modules,
        "ingestion.src.import_gdc_clinical",
        raising=False,
    )
    monkeypatch.setattr(sys, "argv", ["import_gdc_clinical.py"])
    monkeypatch.setattr(
        Path,
        "is_file",
        lambda self: False,
    )

    with pytest.raises(SystemExit) as exc_info:
        runpy.run_module(
            "ingestion.src.import_gdc_clinical",
            run_name="__main__",
        )

    assert exc_info.value.code == 1
    assert "ERROR:" in capsys.readouterr().err


@pytest.mark.parametrize("age", [0, 32872, None])
def test_inspect_clinical_data_accepts_valid_age_range(monkeypatch, tmp_path, age):
    from ingestion.src import import_gdc_clinical as clinical

    record = valid_clinical_record()
    record["diagnoses"][0]["age_at_diagnosis"] = age

    input_file = tmp_path / "clinical_cases.jsonl"
    write_clinical_records(input_file, [record])
    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)
    monkeypatch.setattr(clinical, "EXPECTED_CASES", 1)
    monkeypatch.setattr(clinical, "EXPECTED_DIAGNOSES", 1)

    clinical.inspect_clinical_data()


def test_inspect_clinical_data_rejects_negative_age(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_clinical as clinical

    record = valid_clinical_record()
    record["diagnoses"][0]["age_at_diagnosis"] = -1

    input_file = tmp_path / "clinical_cases.jsonl"
    write_clinical_records(input_file, [record])
    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match="age_at_diagnosis must be >= 0"):
        clinical.inspect_clinical_data()


@pytest.mark.parametrize("year", [1800, 1999, 2200, None])
def test_inspect_clinical_data_accepts_valid_year_range(monkeypatch, tmp_path, year):
    from ingestion.src import import_gdc_clinical as clinical

    record = valid_clinical_record()
    record["diagnoses"][0]["year_of_diagnosis"] = year

    input_file = tmp_path / "clinical_cases.jsonl"
    write_clinical_records(input_file, [record])
    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)
    monkeypatch.setattr(clinical, "EXPECTED_CASES", 1)
    monkeypatch.setattr(clinical, "EXPECTED_DIAGNOSES", 1)

    clinical.inspect_clinical_data()


@pytest.mark.parametrize("year", [1799, 2201])
def test_inspect_clinical_data_rejects_year_outside_database_range(
    monkeypatch, tmp_path, year
):
    from ingestion.src import import_gdc_clinical as clinical

    record = valid_clinical_record()
    record["diagnoses"][0]["year_of_diagnosis"] = year

    input_file = tmp_path / "clinical_cases.jsonl"
    write_clinical_records(input_file, [record])
    monkeypatch.setattr(clinical, "INPUT_FILE", input_file)

    with pytest.raises(
        ValueError,
        match="year_of_diagnosis must be between 1800 and 2200",
    ):
        clinical.inspect_clinical_data()
