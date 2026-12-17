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
EXPECTED_DIAGNOSES = 230

MAPPED_FIELDS = {
    "diagnosis_id",
    "submitter_id",
    "primary_diagnosis",
    "tissue_or_organ_of_origin",
    "site_of_resection_or_biopsy",
    "icd_10_code",
    "morphology",
    "classification_of_tumor",
    "diagnosis_is_primary_disease",
    "ajcc_pathologic_stage",
    "ajcc_pathologic_t",
    "ajcc_pathologic_n",
    "ajcc_pathologic_m",
    "age_at_diagnosis",
    "year_of_diagnosis",
    "tumor_grade",
    "last_known_disease_status",
}

load_dotenv(dotenv_path=ROOT_DIR / ".env")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Import GDC TCGA-READ clinical diagnoses."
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


def validate_integer(value, field, context):
    if value is not None and (
        not isinstance(value, int) or isinstance(value, bool)
    ):
        raise ValueError(
            f"{context}: {field} must be an integer or null"
        )


def inspect_clinical_data():
    if not INPUT_FILE.is_file():
        raise FileNotFoundError(INPUT_FILE)

    cases = set()
    diagnosis_ids = set()
    total_diagnoses = 0

    with INPUT_FILE.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            record = json.loads(line)

            external_case_id = record.get("case_id")

            if not external_case_id:
                raise ValueError(
                    f"Line {line_number}: missing case_id"
                )

            try:
                uuid.UUID(external_case_id)
            except (ValueError, TypeError):
                raise ValueError(
                    f"Line {line_number}: invalid case UUID"
                )

            cases.add(external_case_id)

            diagnoses = record.get("diagnoses")

            if not isinstance(diagnoses, list):
                raise ValueError(
                    f"Line {line_number}: diagnoses must be a list"
                )

            for diagnosis_number, diagnosis in enumerate(
                diagnoses, start=1
            ):
                context = (
                    f"Line {line_number}, "
                    f"diagnosis {diagnosis_number}"
                )

                diagnosis_id = diagnosis.get("diagnosis_id")
                submitter_id = diagnosis.get("submitter_id")

                if not diagnosis_id or not submitter_id:
                    raise ValueError(
                        f"{context}: missing diagnosis_id or submitter_id"
                    )

                try:
                    parsed_id = str(uuid.UUID(diagnosis_id))
                except (ValueError, TypeError):
                    raise ValueError(
                        f"{context}: invalid diagnosis UUID"
                    )

                if parsed_id in diagnosis_ids:
                    raise ValueError(
                        f"{context}: duplicate diagnosis UUID {parsed_id}"
                    )

                diagnosis_ids.add(parsed_id)

                validate_integer(
                    diagnosis.get("age_at_diagnosis"),
                    "age_at_diagnosis",
                    context,
                )

                validate_integer(
                    diagnosis.get("year_of_diagnosis"),
                    "year_of_diagnosis",
                    context,
                )

                primary_flag = diagnosis.get(
                    "diagnosis_is_primary_disease"
                )

                if primary_flag is not None and not isinstance(
                    primary_flag, bool
                ):
                    raise ValueError(
                        f"{context}: diagnosis_is_primary_disease "
                        "must be boolean or null"
                    )

                total_diagnoses += 1

    print("=== GDC CLINICAL VALIDATION ===")
    print(f"Cases: {len(cases)}")
    print(f"Diagnoses: {total_diagnoses}")
    print(f"Unique diagnosis UUIDs: {len(diagnosis_ids)}")

    if len(cases) != EXPECTED_CASES:
        raise ValueError(
            f"Expected {EXPECTED_CASES} cases, found {len(cases)}"
        )

    if total_diagnoses != EXPECTED_DIAGNOSES:
        raise ValueError(
            f"Expected {EXPECTED_DIAGNOSES} diagnoses, "
            f"found {total_diagnoses}"
        )

    if len(diagnosis_ids) != total_diagnoses:
        raise ValueError("Diagnosis UUID uniqueness check failed")

    print("PASS: clinical data validation completed")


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


def load_diagnoses():
    diagnoses = {}

    with INPUT_FILE.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            record = json.loads(line)
            external_case_id = str(uuid.UUID(record["case_id"]))

            for diagnosis in record["diagnoses"]:
                external_diagnosis_id = str(
                    uuid.UUID(diagnosis["diagnosis_id"])
                )

                data = {
                    "case_external_id": external_case_id,
                    "external_diagnosis_id": external_diagnosis_id,
                    "submitter_id": diagnosis["submitter_id"],
                    "primary_diagnosis": diagnosis.get("primary_diagnosis"),
                    "tissue_or_organ_of_origin": diagnosis.get(
                        "tissue_or_organ_of_origin"
                    ),
                    "site_of_resection_or_biopsy": diagnosis.get(
                        "site_of_resection_or_biopsy"
                    ),
                    "icd_10_code": diagnosis.get("icd_10_code"),
                    "morphology": diagnosis.get("morphology"),
                    "classification_of_tumor": diagnosis.get(
                        "classification_of_tumor"
                    ),
                    "diagnosis_is_primary_disease": diagnosis.get(
                        "diagnosis_is_primary_disease"
                    ),
                    "ajcc_pathologic_stage": diagnosis.get(
                        "ajcc_pathologic_stage"
                    ),
                    "ajcc_pathologic_t": diagnosis.get(
                        "ajcc_pathologic_t"
                    ),
                    "ajcc_pathologic_n": diagnosis.get(
                        "ajcc_pathologic_n"
                    ),
                    "ajcc_pathologic_m": diagnosis.get(
                        "ajcc_pathologic_m"
                    ),
                    "age_at_diagnosis": diagnosis.get(
                        "age_at_diagnosis"
                    ),
                    "year_of_diagnosis": diagnosis.get(
                        "year_of_diagnosis"
                    ),
                    "tumor_grade": diagnosis.get("tumor_grade"),
                    "last_known_disease_status": diagnosis.get(
                        "last_known_disease_status"
                    ),
                    "metadata": {
                        key: value
                        for key, value in diagnosis.items()
                        if key not in MAPPED_FIELDS
                    },
                }

                previous = diagnoses.get(external_diagnosis_id)

                if previous is not None and previous != data:
                    raise ValueError(
                        "Conflicting diagnosis record: "
                        f"{external_diagnosis_id}"
                    )

                diagnoses[external_diagnosis_id] = data

    return diagnoses


def import_diagnoses(cursor, diagnoses):
    cursor.execute(
        """
        SELECT c.external_case_id, c.case_id
        FROM research.cases c
        JOIN research.studies s ON s.study_id = c.study_id
        WHERE s.source = 'GDC'
          AND s.accession = %s
        """,
        (PROJECT_ID,),
    )

    case_id_map = {
        str(external_id): internal_id
        for external_id, internal_id in cursor.fetchall()
    }

    if len(case_id_map) != EXPECTED_CASES:
        raise RuntimeError(
            f"Expected {EXPECTED_CASES} database cases, "
            f"found {len(case_id_map)}"
        )

    imported = 0

    for external_diagnosis_id, diagnosis in diagnoses.items():
        external_case_id = diagnosis["case_external_id"]

        if external_case_id not in case_id_map:
            raise ValueError(
                "Case UUID not found in database: "
                f"{external_case_id}"
            )

        cursor.execute(
            """
            INSERT INTO research.diagnoses (
                case_id,
                external_diagnosis_id,
                submitter_id,
                primary_diagnosis,
                tissue_or_organ_of_origin,
                site_of_resection_or_biopsy,
                icd_10_code,
                morphology,
                classification_of_tumor,
                diagnosis_is_primary_disease,
                ajcc_pathologic_stage,
                ajcc_pathologic_t,
                ajcc_pathologic_n,
                ajcc_pathologic_m,
                age_at_diagnosis,
                year_of_diagnosis,
                tumor_grade,
                last_known_disease_status,
                metadata
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT (external_diagnosis_id)
            DO UPDATE SET
                case_id = EXCLUDED.case_id,
                submitter_id = EXCLUDED.submitter_id,
                primary_diagnosis = EXCLUDED.primary_diagnosis,
                tissue_or_organ_of_origin =
                    EXCLUDED.tissue_or_organ_of_origin,
                site_of_resection_or_biopsy =
                    EXCLUDED.site_of_resection_or_biopsy,
                icd_10_code = EXCLUDED.icd_10_code,
                morphology = EXCLUDED.morphology,
                classification_of_tumor =
                    EXCLUDED.classification_of_tumor,
                diagnosis_is_primary_disease =
                    EXCLUDED.diagnosis_is_primary_disease,
                ajcc_pathologic_stage = EXCLUDED.ajcc_pathologic_stage,
                ajcc_pathologic_t = EXCLUDED.ajcc_pathologic_t,
                ajcc_pathologic_n = EXCLUDED.ajcc_pathologic_n,
                ajcc_pathologic_m = EXCLUDED.ajcc_pathologic_m,
                age_at_diagnosis = EXCLUDED.age_at_diagnosis,
                year_of_diagnosis = EXCLUDED.year_of_diagnosis,
                tumor_grade = EXCLUDED.tumor_grade,
                last_known_disease_status =
                    EXCLUDED.last_known_disease_status,
                metadata = EXCLUDED.metadata,
                updated_at = NOW()
            """,
            (
                case_id_map[external_case_id],
                external_diagnosis_id,
                diagnosis["submitter_id"],
                diagnosis["primary_diagnosis"],
                diagnosis["tissue_or_organ_of_origin"],
                diagnosis["site_of_resection_or_biopsy"],
                diagnosis["icd_10_code"],
                diagnosis["morphology"],
                diagnosis["classification_of_tumor"],
                diagnosis["diagnosis_is_primary_disease"],
                diagnosis["ajcc_pathologic_stage"],
                diagnosis["ajcc_pathologic_t"],
                diagnosis["ajcc_pathologic_n"],
                diagnosis["ajcc_pathologic_m"],
                diagnosis["age_at_diagnosis"],
                diagnosis["year_of_diagnosis"],
                diagnosis["tumor_grade"],
                diagnosis["last_known_disease_status"],
                Jsonb(diagnosis["metadata"]),
            ),
        )

        imported += 1

    print(f"Diagnoses processed: {imported}")
    return imported


def main():
    args = parse_args()

    if not INPUT_FILE.is_file():
        raise FileNotFoundError(INPUT_FILE)

    print("=== GDC CLINICAL DIAGNOSIS IMPORT ===")
    print(f"Target database: {args.database}")

    inspect_clinical_data()

    if args.validate_only:
        print("PASS: validation-only mode; database unchanged")
        return

    diagnoses = load_diagnoses()

    with get_connection(args.database) as conn:
        with conn.transaction():
            with conn.cursor() as cursor:
                imported = import_diagnoses(cursor, diagnoses)

                cursor.execute(
                    """
                    SELECT COUNT(*)
                    FROM research.diagnoses d
                    JOIN research.cases c ON c.case_id = d.case_id
                    JOIN research.studies s ON s.study_id = c.study_id
                    WHERE s.source = 'GDC'
                      AND s.accession = %s
                    """,
                    (PROJECT_ID,),
                )

                actual = cursor.fetchone()[0]

                print("\n=== DATABASE TRANSACTION CHECK ===")
                print(f"Expected diagnoses: {EXPECTED_DIAGNOSES}")
                print(f"Processed diagnoses: {imported}")
                print(f"Database diagnoses: {actual}")

                if imported != EXPECTED_DIAGNOSES:
                    raise RuntimeError(
                        f"Expected {EXPECTED_DIAGNOSES} processed diagnoses, "
                        f"found {imported}"
                    )

                if actual != EXPECTED_DIAGNOSES:
                    raise RuntimeError(
                        f"Expected {EXPECTED_DIAGNOSES} database diagnoses, "
                        f"found {actual}"
                    )

                cursor.execute(
                    """
                    SELECT COUNT(*)
                    FROM research.diagnoses d
                    JOIN research.cases c ON c.case_id = d.case_id
                    JOIN research.studies s ON s.study_id = c.study_id
                    WHERE s.source = 'GDC'
                      AND s.accession = %s
                      AND d.external_diagnosis_id IS NULL
                    """,
                    (PROJECT_ID,),
                )

                missing_ids = cursor.fetchone()[0]

                if missing_ids:
                    raise RuntimeError(
                        f"Diagnoses with missing external UUID: {missing_ids}"
                    )

    print(
        "\nPASS: GDC clinical diagnoses committed successfully"
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
