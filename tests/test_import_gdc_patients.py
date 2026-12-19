import pytest

from ingestion.src.import_gdc_patients import validate_demographic


def valid_record():
    return {
        "case_id": "123e4567-e89b-12d3-a456-426614174000",
        "submitter_id": "TCGA-READ-0001",
        "demographic": {
            "demographic_id": "123e4567-e89b-12d3-a456-426614174001",
            "submitter_id": "TCGA-READ-0001_demographic",
            "sex_at_birth": "female",
            "vital_status": "Alive",
            "age_at_index": 65,
        },
    }


def test_validate_demographic_accepts_valid_record():
    case_id, patient_id, demographic = validate_demographic(valid_record(), 1)

    assert case_id == "123e4567-e89b-12d3-a456-426614174000"
    assert patient_id == "TCGA-READ-0001"
    assert demographic["age_at_index"] == 65


@pytest.mark.parametrize(
    ("field", "message"),
    [
        ("case_id", "missing case_id or submitter_id"),
        ("submitter_id", "missing case_id or submitter_id"),
    ],
)
def test_validate_demographic_rejects_missing_case_identifiers(field, message):
    record = valid_record()
    record[field] = None

    with pytest.raises(ValueError, match=message):
        validate_demographic(record, 1)


def test_validate_demographic_rejects_invalid_case_uuid():
    record = valid_record()
    record["case_id"] = "invalid-uuid"

    with pytest.raises(ValueError, match="invalid case UUID"):
        validate_demographic(record, 1)


def test_validate_demographic_rejects_non_dict_demographic():
    record = valid_record()
    record["demographic"] = []

    with pytest.raises(TypeError, match="demographic must be an object"):
        validate_demographic(record, 1)


def test_validate_demographic_rejects_mismatched_submitter_id():
    record = valid_record()
    record["demographic"]["submitter_id"] = "WRONG-ID"

    with pytest.raises(ValueError, match="submitter_id mismatch"):
        validate_demographic(record, 1)


def test_validate_demographic_rejects_missing_demographic_id():
    record = valid_record()
    record["demographic"]["demographic_id"] = None

    with pytest.raises(ValueError, match="missing demographic_id"):
        validate_demographic(record, 1)


def test_validate_demographic_rejects_invalid_demographic_uuid():
    record = valid_record()
    record["demographic"]["demographic_id"] = "invalid-uuid"

    with pytest.raises(ValueError, match="invalid demographic UUID"):
        validate_demographic(record, 1)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("sex_at_birth", None),
        ("sex_at_birth", ""),
        ("sex_at_birth", 65),
        ("vital_status", None),
        ("vital_status", ""),
        ("vital_status", 65),
    ],
)
def test_validate_demographic_rejects_invalid_text_fields(field, value):
    record = valid_record()
    record["demographic"][field] = value

    with pytest.raises(ValueError, match=f"invalid {field}"):
        validate_demographic(record, 1)


@pytest.mark.parametrize("age", [None, 0, 1, 65, 120])
def test_validate_demographic_accepts_valid_age(age):
    record = valid_record()
    record["demographic"]["age_at_index"] = age

    validate_demographic(record, 1)


@pytest.mark.parametrize("age", [-1, 121, 65.5, "65", True, False])
def test_validate_demographic_rejects_invalid_age(age):
    record = valid_record()
    record["demographic"]["age_at_index"] = age

    with pytest.raises(ValueError, match="invalid age_at_index"):
        validate_demographic(record, 1)


def test_parse_args_defaults(monkeypatch):
    import sys

    from ingestion.src import import_gdc_patients as patients

    monkeypatch.setattr(sys, "argv", ["import_gdc_patients.py"])

    args = patients.parse_args()

    assert args.database == "crc_schema_test"
    assert args.validate_only is False


def test_parse_args_custom_database_and_validate_only(monkeypatch):
    import sys

    from ingestion.src import import_gdc_patients as patients

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "import_gdc_patients.py",
            "--database",
            "test_database",
            "--validate-only",
        ],
    )

    args = patients.parse_args()

    assert args.database == "test_database"
    assert args.validate_only is True


def write_patient_records(path, records):
    import json

    path.write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8",
    )


def test_inspect_data_accepts_valid_records(monkeypatch, tmp_path, capsys):
    from ingestion.src import import_gdc_patients as patients

    input_file = tmp_path / "clinical_cases.jsonl"
    records = [
        valid_record(),
        {
            **valid_record(),
            "case_id": "223e4567-e89b-12d3-a456-426614174000",
            "submitter_id": "TCGA-READ-0002",
            "demographic": {
                **valid_record()["demographic"],
                "demographic_id": "223e4567-e89b-12d3-a456-426614174001",
                "submitter_id": "TCGA-READ-0002_demographic",
                "age_at_index": None,
            },
        },
    ]

    write_patient_records(input_file, records)

    monkeypatch.setattr(patients, "INPUT_FILE", input_file)
    monkeypatch.setattr(patients, "EXPECTED_CASES", 2)
    monkeypatch.setattr(patients, "EXPECTED_PATIENTS", 2)

    patients.inspect_data()

    output = capsys.readouterr().out
    assert "Cases: 2" in output
    assert "Unique patient IDs: 2" in output
    assert "Missing age_at_index: 1" in output
    assert "PASS: patient demographic validation completed" in output


def test_inspect_data_rejects_missing_file(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_patients as patients

    monkeypatch.setattr(
        patients,
        "INPUT_FILE",
        tmp_path / "missing.jsonl",
    )

    with pytest.raises(FileNotFoundError):
        patients.inspect_data()


def test_inspect_data_rejects_malformed_json(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_patients as patients

    input_file = tmp_path / "clinical_cases.jsonl"
    input_file.write_text("{invalid json}\n", encoding="utf-8")

    monkeypatch.setattr(patients, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match="Expecting property name"):
        patients.inspect_data()


def test_inspect_data_rejects_duplicate_case_uuid(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_patients as patients

    input_file = tmp_path / "clinical_cases.jsonl"
    write_patient_records(input_file, [valid_record(), valid_record()])

    monkeypatch.setattr(patients, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match="duplicate case UUID"):
        patients.inspect_data()


def test_inspect_data_rejects_duplicate_patient_id(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_patients as patients

    input_file = tmp_path / "clinical_cases.jsonl"
    second = valid_record()
    second["case_id"] = "223e4567-e89b-12d3-a456-426614174000"

    write_patient_records(input_file, [valid_record(), second])

    monkeypatch.setattr(patients, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match="duplicate patient ID"):
        patients.inspect_data()


def test_inspect_data_rejects_unexpected_case_count(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_patients as patients

    input_file = tmp_path / "clinical_cases.jsonl"
    write_patient_records(input_file, [valid_record()])

    monkeypatch.setattr(patients, "INPUT_FILE", input_file)
    monkeypatch.setattr(patients, "EXPECTED_CASES", 2)
    monkeypatch.setattr(patients, "EXPECTED_PATIENTS", 1)

    with pytest.raises(ValueError, match="Expected 2 cases, found 1"):
        patients.inspect_data()


def test_inspect_data_rejects_unexpected_patient_count(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_patients as patients

    input_file = tmp_path / "clinical_cases.jsonl"
    write_patient_records(input_file, [valid_record()])

    monkeypatch.setattr(patients, "INPUT_FILE", input_file)
    monkeypatch.setattr(patients, "EXPECTED_CASES", 1)
    monkeypatch.setattr(patients, "EXPECTED_PATIENTS", 2)

    with pytest.raises(ValueError, match="Expected 2 patients, found 1"):
        patients.inspect_data()


def test_get_connection_rejects_missing_environment_variables(monkeypatch):
    from ingestion.src import import_gdc_patients as patients

    monkeypatch.delenv("POSTGRES_USER", raising=False)
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)

    with pytest.raises(RuntimeError, match="Missing environment variables"):
        patients.get_connection("crc_schema_test")


def test_get_connection_passes_environment_parameters(monkeypatch):
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_patients as patients

    connect_mock = MagicMock(return_value="connection")

    monkeypatch.setattr(patients.psycopg, "connect", connect_mock)
    monkeypatch.setenv("POSTGRES_USER", "test_user")
    monkeypatch.setenv("POSTGRES_PASSWORD", "test_password")
    monkeypatch.setenv("POSTGRES_PORT", "5433")

    result = patients.get_connection("crc_schema_test")

    assert result == "connection"
    connect_mock.assert_called_once_with(
        host="127.0.0.1",
        port="5433",
        dbname="crc_schema_test",
        user="test_user",
        password="test_password",
    )


def test_load_patients_maps_demographic_fields(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_patients as patients

    input_file = tmp_path / "clinical_cases.jsonl"
    record = valid_record()
    write_patient_records(input_file, [record])

    monkeypatch.setattr(patients, "INPUT_FILE", input_file)

    result = patients.load_patients()

    assert list(result) == ["TCGA-READ-0001"]
    patient = result["TCGA-READ-0001"]

    assert patient["external_case_id"] == record["case_id"]
    assert patient["sex"] == "female"
    assert patient["vital_status"] == "Alive"
    assert patient["metadata"] == record["demographic"]


def test_load_patients_rejects_invalid_record(monkeypatch, tmp_path):
    from ingestion.src import import_gdc_patients as patients

    input_file = tmp_path / "clinical_cases.jsonl"
    record = valid_record()
    record["case_id"] = "invalid-uuid"
    write_patient_records(input_file, [record])

    monkeypatch.setattr(patients, "INPUT_FILE", input_file)

    with pytest.raises(ValueError, match="invalid case UUID"):
        patients.load_patients()


def test_import_patients_inserts_patient_and_links_case(monkeypatch, capsys):
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_patients as patients

    monkeypatch.setattr(patients, "EXPECTED_CASES", 1)
    monkeypatch.setattr(patients, "EXPECTED_PATIENTS", 1)

    cursor = MagicMock()
    cursor.fetchall.side_effect = [
        [(10,)],
        [
            (
                "123e4567-e89b-12d3-a456-426614174000",
                20,
                "TCGA-READ-0001",
            )
        ],
    ]
    cursor.fetchone.return_value = (30,)
    cursor.rowcount = 1

    patient_data = {
        "TCGA-READ-0001": {
            "external_case_id": "123e4567-e89b-12d3-a456-426614174000",
            "sex": "female",
            "vital_status": "Alive",
            "metadata": {"sex_at_birth": "female"},
        }
    }

    result = patients.import_patients(cursor, patient_data)

    assert result == (1, 1)
    assert cursor.execute.call_count == 4

    output = capsys.readouterr().out
    assert "Patients processed: 1" in output
    assert "Case relationships updated: 1" in output


def test_import_patients_rejects_missing_study(monkeypatch):
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_patients as patients

    cursor = MagicMock()
    cursor.fetchall.return_value = []

    with pytest.raises(RuntimeError, match="Expected one GDC study, found 0"):
        patients.import_patients(cursor, {})


def test_import_patients_rejects_unexpected_database_case_count(monkeypatch):
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_patients as patients

    monkeypatch.setattr(patients, "EXPECTED_CASES", 2)

    cursor = MagicMock()
    cursor.fetchall.side_effect = [[(10,)], []]

    with pytest.raises(
        RuntimeError,
        match="Expected 2 database cases, found 0",
    ):
        patients.import_patients(cursor, {})


def test_import_patients_rejects_unknown_case_uuid(monkeypatch):
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_patients as patients

    monkeypatch.setattr(patients, "EXPECTED_CASES", 0)

    cursor = MagicMock()
    cursor.fetchall.side_effect = [[(10,)], []]

    patient_data = {
        "TCGA-READ-0001": {
            "external_case_id": "123e4567-e89b-12d3-a456-426614174000",
            "sex": "female",
            "vital_status": "Alive",
            "metadata": {},
        }
    }

    with pytest.raises(ValueError, match="Case UUID not found in database"):
        patients.import_patients(cursor, patient_data)


def test_import_patients_rejects_submitter_id_mismatch(monkeypatch):
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_patients as patients

    monkeypatch.setattr(patients, "EXPECTED_CASES", 1)

    cursor = MagicMock()
    cursor.fetchall.side_effect = [
        [(10,)],
        [
            (
                "123e4567-e89b-12d3-a456-426614174000",
                20,
                "TCGA-READ-WRONG",
            )
        ],
    ]

    patient_data = {
        "TCGA-READ-0001": {
            "external_case_id": "123e4567-e89b-12d3-a456-426614174000",
            "sex": "female",
            "vital_status": "Alive",
            "metadata": {},
        }
    }

    with pytest.raises(ValueError, match="submitter_id mismatch"):
        patients.import_patients(cursor, patient_data)


def test_import_patients_rejects_unexpected_processed_count(monkeypatch):
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_patients as patients

    monkeypatch.setattr(patients, "EXPECTED_CASES", 1)
    monkeypatch.setattr(patients, "EXPECTED_PATIENTS", 2)

    cursor = MagicMock()
    cursor.fetchall.side_effect = [
        [(10,)],
        [
            (
                "123e4567-e89b-12d3-a456-426614174000",
                20,
                "TCGA-READ-0001",
            )
        ],
    ]
    cursor.fetchone.return_value = (30,)

    patient_data = {
        "TCGA-READ-0001": {
            "external_case_id": "123e4567-e89b-12d3-a456-426614174000",
            "sex": "female",
            "vital_status": "Alive",
            "metadata": {},
        }
    }

    with pytest.raises(
        RuntimeError,
        match="Expected 2 patients processed, found 1",
    ):
        patients.import_patients(cursor, patient_data)


def test_import_patients_rejects_failed_case_update(monkeypatch):
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_patients as patients

    monkeypatch.setattr(patients, "EXPECTED_CASES", 1)
    monkeypatch.setattr(patients, "EXPECTED_PATIENTS", 1)

    cursor = MagicMock()
    cursor.fetchall.side_effect = [
        [(10,)],
        [
            (
                "123e4567-e89b-12d3-a456-426614174000",
                20,
                "TCGA-READ-0001",
            )
        ],
    ]
    cursor.fetchone.return_value = (30,)
    cursor.rowcount = 0

    patient_data = {
        "TCGA-READ-0001": {
            "external_case_id": "123e4567-e89b-12d3-a456-426614174000",
            "sex": "female",
            "vital_status": "Alive",
            "metadata": {},
        }
    }

    with pytest.raises(RuntimeError, match="Expected one updated case, got 0"):
        patients.import_patients(cursor, patient_data)


def test_verify_import_accepts_valid_database_state(monkeypatch, capsys):
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_patients as patients

    monkeypatch.setattr(patients, "EXPECTED_PATIENTS", 1)
    monkeypatch.setattr(patients, "EXPECTED_CASES", 1)

    cursor = MagicMock()
    cursor.fetchone.side_effect = [
        (1, 1),
        (1, 1, 0),
        (0,),
    ]

    patients.verify_import(cursor)

    assert cursor.execute.call_count == 3

    output = capsys.readouterr().out
    assert "Database patients: 1" in output
    assert "Cases linked to patients: 1" in output
    assert "Cross-study relationships: 0" in output


@pytest.mark.parametrize(
    ("results", "error"),
    [
        (
            [(0, 0), (1, 1, 0), (0,)],
            "Patient count verification failed",
        ),
        (
            [(1, 0), (1, 1, 0), (0,)],
            "Patient uniqueness verification failed",
        ),
        (
            [(1, 1), (0, 0, 0), (0,)],
            "Case count verification failed",
        ),
        (
            [(1, 1), (1, 0, 1), (0,)],
            "Case-patient relationship verification failed",
        ),
        (
            [(1, 1), (1, 1, 0), (1,)],
            "Cross-study patient relationship detected",
        ),
    ],
)
def test_verify_import_rejects_invalid_database_state(monkeypatch, results, error):
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_patients as patients

    monkeypatch.setattr(patients, "EXPECTED_PATIENTS", 1)
    monkeypatch.setattr(patients, "EXPECTED_CASES", 1)

    cursor = MagicMock()
    cursor.fetchone.side_effect = results

    with pytest.raises(RuntimeError, match=error):
        patients.verify_import(cursor)

    assert cursor.execute.call_count == 3


def test_main_validate_only(monkeypatch, capsys):
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_patients as patients

    monkeypatch.setattr(
        patients,
        "parse_args",
        lambda: SimpleNamespace(database="crc_schema_test", validate_only=True),
    )

    inspect_data = MagicMock()
    get_connection = MagicMock()

    monkeypatch.setattr(patients, "inspect_data", inspect_data)
    monkeypatch.setattr(patients, "get_connection", get_connection)

    patients.main()

    inspect_data.assert_called_once_with()
    get_connection.assert_not_called()

    assert "validation-only mode" in capsys.readouterr().out


def test_main_performs_full_import(monkeypatch, capsys):
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_patients as patients

    monkeypatch.setattr(
        patients,
        "parse_args",
        lambda: SimpleNamespace(database="crc_schema_test", validate_only=False),
    )

    inspect_data = MagicMock()
    load_patients = MagicMock(return_value={"TCGA-READ-0001": {}})
    import_patients = MagicMock(return_value=(1, 1))
    verify_import = MagicMock()

    conn = MagicMock()
    cursor = MagicMock()
    conn.cursor.return_value.__enter__.return_value = cursor

    get_connection = MagicMock()
    get_connection.return_value.__enter__.return_value = conn

    monkeypatch.setattr(patients, "inspect_data", inspect_data)
    monkeypatch.setattr(patients, "load_patients", load_patients)
    monkeypatch.setattr(patients, "get_connection", get_connection)
    monkeypatch.setattr(patients, "import_patients", import_patients)
    monkeypatch.setattr(patients, "verify_import", verify_import)

    patients.main()

    inspect_data.assert_called_once_with()
    load_patients.assert_called_once_with()
    get_connection.assert_called_once_with("crc_schema_test")
    import_patients.assert_called_once_with(cursor, {"TCGA-READ-0001": {}})
    verify_import.assert_called_once_with(cursor)

    assert "committed successfully" in capsys.readouterr().out


def test_cli_reports_error_and_exits_with_code_one(monkeypatch, capsys):
    import runpy
    import sys
    from pathlib import Path

    from ingestion.src import import_gdc_patients as patients

    original_is_file = Path.is_file

    def fake_is_file(path):
        if path.name == "clinical_cases.jsonl":
            return False
        return original_is_file(path)

    monkeypatch.setattr(Path, "is_file", fake_is_file)
    monkeypatch.setattr(sys, "argv", [patients.__file__, "--validate-only"])

    with pytest.raises(SystemExit) as exc_info:
        runpy.run_path(patients.__file__, run_name="__main__")

    assert exc_info.value.code == 1
    assert "ERROR:" in capsys.readouterr().err


def test_import_patients_executes_expected_upsert_and_case_link(monkeypatch):
    from unittest.mock import MagicMock

    from psycopg.types.json import Jsonb

    from ingestion.src import import_gdc_patients as patients

    monkeypatch.setattr(patients, "EXPECTED_CASES", 1)
    monkeypatch.setattr(patients, "EXPECTED_PATIENTS", 1)

    cursor = MagicMock()
    cursor.fetchall.side_effect = [
        [(10,)],
        [
            (
                "123e4567-e89b-12d3-a456-426614174000",
                20,
                "TCGA-READ-0001",
            )
        ],
    ]
    cursor.fetchone.return_value = (30,)
    cursor.rowcount = 1

    metadata = {
        "sex_at_birth": "female",
        "vital_status": "Alive",
        "age_at_index": 65,
    }
    patient_data = {
        "TCGA-READ-0001": {
            "external_case_id": "123e4567-e89b-12d3-a456-426614174000",
            "sex": "female",
            "vital_status": "Alive",
            "metadata": metadata,
        }
    }

    patients.import_patients(cursor, patient_data)

    upsert_sql = " ".join(cursor.execute.call_args_list[2].args[0].split())
    upsert_params = cursor.execute.call_args_list[2].args[1]

    assert "INSERT INTO research.patients" in upsert_sql
    assert "ON CONFLICT (study_id, external_patient_id) DO UPDATE SET" in upsert_sql
    assert "sex = EXCLUDED.sex" in upsert_sql
    assert "vital_status = EXCLUDED.vital_status" in upsert_sql
    assert "metadata = EXCLUDED.metadata" in upsert_sql
    assert "updated_at = NOW()" in upsert_sql
    assert "RETURNING patient_id" in upsert_sql

    assert upsert_params[:4] == (
        10,
        "TCGA-READ-0001",
        "female",
        "Alive",
    )
    assert isinstance(upsert_params[4], Jsonb)
    assert upsert_params[4].obj == metadata

    link_sql = " ".join(cursor.execute.call_args_list[3].args[0].split())
    link_params = cursor.execute.call_args_list[3].args[1]

    assert link_sql == ("UPDATE research.cases SET patient_id = %s WHERE case_id = %s")
    assert link_params == (30, 20)


def test_import_patients_reuses_returned_patient_id_on_repeated_import(monkeypatch):
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_patients as patients

    monkeypatch.setattr(patients, "EXPECTED_CASES", 1)
    monkeypatch.setattr(patients, "EXPECTED_PATIENTS", 1)

    cursor = MagicMock()
    case_rows = [
        (
            "123e4567-e89b-12d3-a456-426614174000",
            20,
            "TCGA-READ-0001",
        )
    ]
    cursor.fetchall.side_effect = [
        [(10,)],
        case_rows,
        [(10,)],
        case_rows,
    ]
    cursor.fetchone.side_effect = [(30,), (30,)]
    cursor.rowcount = 1

    patient_data = {
        "TCGA-READ-0001": {
            "external_case_id": "123e4567-e89b-12d3-a456-426614174000",
            "sex": "female",
            "vital_status": "Alive",
            "metadata": {"sex_at_birth": "female"},
        }
    }

    first_result = patients.import_patients(cursor, patient_data)
    second_result = patients.import_patients(cursor, patient_data)

    assert first_result == (1, 1)
    assert second_result == (1, 1)

    first_upsert = cursor.execute.call_args_list[2]
    second_upsert = cursor.execute.call_args_list[6]

    assert first_upsert.args[1][:2] == second_upsert.args[1][:2]
    assert first_upsert.args[1][0] == 10
    assert first_upsert.args[1][1] == "TCGA-READ-0001"

    first_link = cursor.execute.call_args_list[3]
    second_link = cursor.execute.call_args_list[7]

    assert first_link.args[1] == (30, 20)
    assert second_link.args[1] == (30, 20)


def test_verify_import_checks_cross_study_links_from_case_study(monkeypatch):
    from unittest.mock import MagicMock

    from ingestion.src import import_gdc_patients as patients

    monkeypatch.setattr(patients, "EXPECTED_PATIENTS", 1)
    monkeypatch.setattr(patients, "EXPECTED_CASES", 1)

    cursor = MagicMock()
    cursor.fetchone.side_effect = [
        (1, 1),
        (1, 1, 0),
        (0,),
    ]

    patients.verify_import(cursor)

    cross_study_sql = " ".join(cursor.execute.call_args_list[2].args[0].split())

    assert "JOIN research.studies s ON s.study_id = c.study_id" in cross_study_sql
    assert "s.accession = %s" in cross_study_sql
    assert "c.study_id <> p.study_id" in cross_study_sql
