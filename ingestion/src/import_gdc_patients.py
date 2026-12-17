#!/usr/bin/env python3

import argparse
import json
import os
import sys
import uuid
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.types.json import Jsonb


ROOT_DIR = Path(__file__).resolve().parents[2]

INPUT_FILE = (
    ROOT_DIR
    / "data/raw/gdc/tcga-read/clinical_cases.jsonl"
)

PROJECT_ID = "TCGA-READ"
EXPECTED_CASES = 172
EXPECTED_PATIENTS = 172

load_dotenv(dotenv_path=ROOT_DIR / ".env")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Import GDC TCGA-READ patient demographics."
    )

    parser.add_argument(
        "--database",
        default="crc_schema_test",
        help="Target PostgreSQL database.",
    )

    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate JSONL without database changes.",
    )

    return parser.parse_args()


def validate_demographic(record, line_number):
    context = f"Line {line_number}"

    case_id = record.get("case_id")
    case_submitter_id = record.get("submitter_id")
    demographic = record.get("demographic")

    if not case_id or not case_submitter_id:
        raise ValueError(
            f"{context}: missing case_id or submitter_id"
        )

    try:
        external_case_id = str(uuid.UUID(case_id))
    except (ValueError, TypeError):
        raise ValueError(
            f"{context}: invalid case UUID"
        )

    if not isinstance(demographic, dict):
        raise ValueError(
            f"{context}: demographic must be an object"
        )

    demographic_submitter_id = demographic.get("submitter_id")

    expected_demographic_id = (
        f"{case_submitter_id}_demographic"
    )

    if demographic_submitter_id != expected_demographic_id:
        raise ValueError(
            f"{context}: demographic submitter_id mismatch"
        )

    demographic_id = demographic.get("demographic_id")

    if not demographic_id:
        raise ValueError(
            f"{context}: missing demographic_id"
        )

    try:
        uuid.UUID(demographic_id)
    except (ValueError, TypeError):
        raise ValueError(
            f"{context}: invalid demographic UUID"
        )

    sex = demographic.get("sex_at_birth")

    if not isinstance(sex, str) or not sex:
        raise ValueError(
            f"{context}: invalid sex_at_birth"
        )

    vital_status = demographic.get("vital_status")

    if not isinstance(vital_status, str) or not vital_status:
        raise ValueError(
            f"{context}: invalid vital_status"
        )

    age = demographic.get("age_at_index")

    if age is not None:
        if (
            not isinstance(age, int)
            or isinstance(age, bool)
            or not 0 <= age <= 120
        ):
            raise ValueError(
                f"{context}: invalid age_at_index"
            )

    return external_case_id, case_submitter_id, demographic


def inspect_data():
    if not INPUT_FILE.is_file():
        raise FileNotFoundError(INPUT_FILE)

    cases = set()
    patients = set()
    missing_age = 0

    with INPUT_FILE.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            record = json.loads(line)

            external_case_id, patient_id, demographic = (
                validate_demographic(record, line_number)
            )

            if external_case_id in cases:
                raise ValueError(
                    f"Line {line_number}: duplicate case UUID"
                )

            if patient_id in patients:
                raise ValueError(
                    f"Line {line_number}: duplicate patient ID "
                    f"{patient_id}"
                )

            cases.add(external_case_id)
            patients.add(patient_id)

            if demographic.get("age_at_index") is None:
                missing_age += 1

    print("=== GDC PATIENT VALIDATION ===")
    print(f"Cases: {len(cases)}")
    print(f"Unique patient IDs: {len(patients)}")
    print(f"Missing age_at_index: {missing_age}")

    if len(cases) != EXPECTED_CASES:
        raise ValueError(
            f"Expected {EXPECTED_CASES} cases, found {len(cases)}"
        )

    if len(patients) != EXPECTED_PATIENTS:
        raise ValueError(
            f"Expected {EXPECTED_PATIENTS} patients, "
            f"found {len(patients)}"
        )

    print("PASS: patient demographic validation completed")


def get_connection(database):
    required_env = [
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
    ]

    missing = [
        key for key in required_env
        if not os.getenv(key)
    ]

    if missing:
        raise RuntimeError(
            f"Missing environment variables: {missing}"
        )

    return psycopg.connect(
        host="127.0.0.1",
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname=database,
        user=os.getenv("POSTGRES_USER"),
        password=os.getenv("POSTGRES_PASSWORD"),
    )


def load_patients():
    patients = {}

    with INPUT_FILE.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            record = json.loads(line)

            external_case_id, external_patient_id, demographic = (
                validate_demographic(record, line_number)
            )

            patients[external_patient_id] = {
                "external_case_id": external_case_id,
                "sex": demographic.get("sex_at_birth"),
                "vital_status": demographic.get("vital_status"),
                "metadata": demographic,
            }

    return patients


def import_patients(cursor, patients):
    cursor.execute(
        """
        SELECT study_id
        FROM research.studies
        WHERE source = 'GDC'
          AND accession = %s
        """,
        (PROJECT_ID,),
    )

    study_rows = cursor.fetchall()

    if len(study_rows) != 1:
        raise RuntimeError(
            f"Expected one GDC study, found {len(study_rows)}"
        )

    study_id = study_rows[0][0]

    cursor.execute(
        """
        SELECT c.external_case_id, c.case_id, c.submitter_id
        FROM research.cases c
        WHERE c.study_id = %s
        """,
        (study_id,),
    )

    case_rows = cursor.fetchall()

    case_map = {
        str(external_id): {
            "case_id": internal_id,
            "submitter_id": submitter_id,
        }
        for external_id, internal_id, submitter_id in case_rows
    }

    if len(case_map) != EXPECTED_CASES:
        raise RuntimeError(
            f"Expected {EXPECTED_CASES} database cases, "
            f"found {len(case_map)}"
        )

    patient_map = {}
    imported = 0

    for external_patient_id, patient in patients.items():
        external_case_id = patient["external_case_id"]

        if external_case_id not in case_map:
            raise ValueError(
                f"Case UUID not found in database: {external_case_id}"
            )

        case = case_map[external_case_id]

        if case["submitter_id"] != external_patient_id:
            raise ValueError(
                "Database case submitter_id mismatch: "
                f"{external_patient_id}"
            )

        cursor.execute(
            """
            INSERT INTO research.patients (
                study_id,
                external_patient_id,
                sex,
                vital_status,
                metadata
            )
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (study_id, external_patient_id)
            DO UPDATE SET
                sex = EXCLUDED.sex,
                vital_status = EXCLUDED.vital_status,
                metadata = EXCLUDED.metadata,
                updated_at = NOW()
            RETURNING patient_id
            """,
            (
                study_id,
                external_patient_id,
                patient["sex"],
                patient["vital_status"],
                Jsonb(patient["metadata"]),
            ),
        )

        internal_patient_id = cursor.fetchone()[0]

        patient_map[external_case_id] = internal_patient_id
        imported += 1

    if imported != EXPECTED_PATIENTS:
        raise RuntimeError(
            f"Expected {EXPECTED_PATIENTS} patients processed, "
            f"found {imported}"
        )

    for external_case_id, internal_patient_id in patient_map.items():
        case_id = case_map[external_case_id]["case_id"]

        cursor.execute(
            """
            UPDATE research.cases
            SET patient_id = %s
            WHERE case_id = %s
            """,
            (internal_patient_id, case_id),
        )

        if cursor.rowcount != 1:
            raise RuntimeError(
                f"Expected one updated case, got {cursor.rowcount}"
            )

    print(f"Patients processed: {imported}")
    print(f"Case relationships updated: {len(patient_map)}")

    return imported, len(patient_map)


def verify_import(cursor):
    cursor.execute(
        """
        SELECT
            COUNT(*) AS patients,
            COUNT(DISTINCT p.external_patient_id) AS unique_ids
        FROM research.patients p
        JOIN research.studies s ON s.study_id = p.study_id
        WHERE s.source = 'GDC'
          AND s.accession = %s
        """,
        (PROJECT_ID,),
    )

    patient_count, unique_ids = cursor.fetchone()

    cursor.execute(
        """
        SELECT
            COUNT(*) AS total_cases,
            COUNT(c.patient_id) AS linked_cases,
            COUNT(*) FILTER (
                WHERE c.patient_id IS NULL
            ) AS unlinked_cases
        FROM research.cases c
        JOIN research.studies s ON s.study_id = c.study_id
        WHERE s.source = 'GDC'
          AND s.accession = %s
        """,
        (PROJECT_ID,),
    )

    total_cases, linked_cases, unlinked_cases = cursor.fetchone()

    cursor.execute(
        """
        SELECT COUNT(*)
        FROM research.cases c
        JOIN research.patients p ON p.patient_id = c.patient_id
        JOIN research.studies s ON s.study_id = p.study_id
        WHERE s.source = 'GDC'
          AND s.accession = %s
          AND c.study_id <> p.study_id
        """,
        (PROJECT_ID,),
    )

    cross_study_links = cursor.fetchone()[0]

    print("\n=== DATABASE TRANSACTION CHECK ===")
    print(f"Expected patients: {EXPECTED_PATIENTS}")
    print(f"Database patients: {patient_count}")
    print(f"Unique patient IDs: {unique_ids}")
    print(f"Total cases: {total_cases}")
    print(f"Cases linked to patients: {linked_cases}")
    print(f"Cases without patients: {unlinked_cases}")
    print(f"Cross-study relationships: {cross_study_links}")

    if patient_count != EXPECTED_PATIENTS:
        raise RuntimeError("Patient count verification failed")

    if unique_ids != EXPECTED_PATIENTS:
        raise RuntimeError("Patient uniqueness verification failed")

    if total_cases != EXPECTED_CASES:
        raise RuntimeError("Case count verification failed")

    if linked_cases != EXPECTED_CASES or unlinked_cases != 0:
        raise RuntimeError("Case-patient relationship verification failed")

    if cross_study_links != 0:
        raise RuntimeError("Cross-study patient relationship detected")


def main():
    args = parse_args()

    print("=== GDC PATIENT IMPORT ===")
    print(f"Target database: {args.database}")

    inspect_data()

    if args.validate_only:
        print("PASS: validation-only mode; database unchanged")
        return

    patients = load_patients()

    with get_connection(args.database) as conn:
        with conn.transaction():
            with conn.cursor() as cursor:
                import_patients(cursor, patients)
                verify_import(cursor)

    print(
        "\nPASS: GDC patient demographics committed successfully"
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
