#!/usr/bin/env python3

import argparse
import hashlib
import json
import os
import sys
import uuid
from collections import Counter
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.types.json import Jsonb

PROJECT_ID = "TCGA-READ"
PROJECT_NAME = "Rectum Adenocarcinoma"

PROJECT_URL = "https://portal.gdc.cancer.gov/projects/TCGA-READ"

PROJECT_METADATA = {
    "project_id": "TCGA-READ",
    "name": "Rectum Adenocarcinoma",
    "state": "open",
    "program": {"name": "TCGA"},
    "primary_site": [
        "Colon",
        "Unknown",
        "Rectum",
        "Rectosigmoid junction",
        "Connective, subcutaneous and other soft tissues",
    ],
    "disease_type": [
        "Adenomas and Adenocarcinomas",
        "Cystic, Mucinous and Serous Neoplasms",
    ],
}

ROOT_DIR = Path(__file__).resolve().parents[2]

INPUT_FILE = ROOT_DIR / "data/raw/gdc/tcga-read/files_enriched.jsonl"
MANIFEST_FILE = ROOT_DIR / "data/raw/gdc/tcga-read/manifest_enriched.json"

EXPECTED_CATALOG_STATS = (10387, 172, 545)

load_dotenv(dotenv_path=ROOT_DIR / ".env")


def parse_args():
    parser = argparse.ArgumentParser(description="Import GDC TCGA-READ catalog.")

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


def validate_record(record, line_number):
    if not isinstance(record, dict):
        raise TypeError(f"Line {line_number}: record must be an object")

    required_string_fields = [
        "file_id",
        "file_name",
        "data_format",
        "access",
        "data_category",
        "data_type",
        "md5sum",
    ]

    missing = [
        field
        for field in required_string_fields + ["file_size"]
        if record.get(field) is None
    ]

    if missing:
        raise ValueError(f"Line {line_number}: missing fields: {missing}")

    for field in required_string_fields:
        value = record[field]
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Line {line_number}: {field} must be a non-empty string")

    file_size = record["file_size"]
    if isinstance(file_size, bool) or not isinstance(file_size, int) or file_size < 0:
        raise ValueError(
            f"Line {line_number}: file_size must be a non-negative integer"
        )

    if "id" in record and record["id"] != record["file_id"]:
        raise ValueError(
            f"Line {line_number}: id does not match file_id "
            f"({record['id']} != {record['file_id']})"
        )

    if not isinstance(record.get("cases"), list):
        raise TypeError(f"Line {line_number}: cases must be a list")

    for case_index, case in enumerate(record["cases"]):
        if not isinstance(case, dict):
            raise TypeError(
                f"Line {line_number}: case at index {case_index} must be an object"
            )

        case_id = case.get("case_id")
        if case_id is None:
            raise ValueError(
                f"Line {line_number}: Missing case UUID (case_id) at index {case_index}"
            )
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError(
                f"Line {line_number}: case_id in case at index "
                f"{case_index} must be a non-empty string"
            )

        project = case.get("project")
        if project is None:
            raise ValueError(
                f"Line {line_number}: project_id is missing in case "
                f"at index {case_index}"
            )
        if not isinstance(project, dict):
            raise TypeError(
                f"Line {line_number}: project in case at index "
                f"{case_index} must be an object"
            )

        project_id = project.get("project_id")
        if not isinstance(project_id, str) or not project_id.strip():
            raise ValueError(
                f"Line {line_number}: project_id in case at index "
                f"{case_index} must be a non-empty string"
            )
        if project_id != PROJECT_ID:
            raise ValueError(
                f"Line {line_number}: case at index {case_index} belongs to "
                f"{project_id}, expected {PROJECT_ID}"
            )

        samples = case.get("samples", [])
        if not isinstance(samples, list):
            raise TypeError(
                f"Line {line_number}: samples in case at index "
                f"{case_index} must be a list"
            )

        for sample_index, sample in enumerate(samples):
            if not isinstance(sample, dict):
                raise TypeError(
                    f"Line {line_number}: sample at index {sample_index} "
                    f"in case {case_index} must be an object"
                )

            sample_id = sample.get("sample_id")
            if sample_id is None:
                raise ValueError(
                    f"Line {line_number}: Missing sample UUID (sample_id) "
                    f"at index {sample_index} in case {case_index}"
                )
            if not isinstance(sample_id, str) or not sample_id.strip():
                raise ValueError(
                    f"Line {line_number}: sample_id at index {sample_index} "
                    f"in case {case_index} must be a non-empty string"
                )


def validate_manifest(total_files, counters):
    if not MANIFEST_FILE.is_file():
        raise FileNotFoundError(MANIFEST_FILE)

    with MANIFEST_FILE.open("r", encoding="utf-8") as file:
        manifest = json.load(file)

    if not isinstance(manifest, dict):
        raise TypeError("GDC manifest must be a JSON object")

    if manifest.get("project_id") != PROJECT_ID:
        raise ValueError(
            f"Manifest project mismatch: expected {PROJECT_ID}, "
            f"found {manifest.get('project_id')!r}"
        )

    if manifest.get("api_endpoint") != "https://api.gdc.cancer.gov/files":
        raise ValueError("Manifest contains an unexpected GDC API endpoint")

    count_fields = (
        "total_files_reported_by_gdc",
        "files_processed",
        "unique_file_ids",
    )

    for field in count_fields:
        value = manifest.get(field)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"Manifest field {field} must be a non-negative integer")
        if value != total_files:
            raise ValueError(
                f"Manifest {field} mismatch: expected {total_files}, found {value}"
            )

    page_size = manifest.get("page_size")
    if isinstance(page_size, bool) or not isinstance(page_size, int) or page_size <= 0:
        raise ValueError("Manifest page_size must be a positive integer")

    required_fields = {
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
    }

    fields = manifest.get("fields")
    if not isinstance(fields, list) or any(
        not isinstance(field, str) or not field.strip() for field in fields
    ):
        raise ValueError("Manifest fields must be a list of non-empty strings")

    missing_fields = required_fields - set(fields)
    if missing_fields:
        raise ValueError(
            f"Manifest is missing requested fields: {sorted(missing_fields)}"
        )

    expected_output = "data/raw/gdc/tcga-read/files_enriched.jsonl"
    if manifest.get("output_file") != expected_output:
        raise ValueError(
            f"Manifest output_file mismatch: expected {expected_output!r}, "
            f"found {manifest.get('output_file')!r}"
        )

    if manifest.get("sha256_algorithm") != "sha256":
        raise ValueError("Manifest sha256_algorithm must be 'sha256'")

    expected_sha256 = manifest.get("sha256")
    if (
        not isinstance(expected_sha256, str)
        or len(expected_sha256) != 64
        or any(char not in "0123456789abcdef" for char in expected_sha256)
    ):
        raise ValueError("Manifest sha256 must be 64 lowercase hexadecimal characters")

    if not INPUT_FILE.is_file():
        raise FileNotFoundError(INPUT_FILE)

    digest = hashlib.sha256()
    with INPUT_FILE.open("rb") as input_file:
        for chunk in iter(lambda: input_file.read(1024 * 1024), b""):
            digest.update(chunk)

    actual_sha256 = digest.hexdigest()
    if actual_sha256 != expected_sha256:
        raise ValueError(
            "Manifest SHA-256 mismatch: "
            f"expected {expected_sha256}, found {actual_sha256}"
        )

    manifest_counter_fields = {
        "access_levels": "access",
        "data_categories": "data_category",
        "data_types": "data_type",
        "data_formats": "data_format",
        "states": "state",
        "experimental_strategies": "experimental_strategy",
        "platforms": "platform",
    }

    for manifest_field, counter_name in manifest_counter_fields.items():
        actual = dict(counters[counter_name])
        reported = manifest.get(manifest_field)

        if not isinstance(reported, dict):
            raise TypeError(f"Manifest field {manifest_field} must be an object")

        for name, count in reported.items():
            if (
                not isinstance(name, str)
                or isinstance(count, bool)
                or not isinstance(count, int)
                or count < 0
            ):
                raise ValueError(
                    f"Manifest field {manifest_field} contains invalid counters"
                )

        if reported != actual:
            raise ValueError(
                f"Manifest counter mismatch for {manifest_field}: "
                f"expected {actual}, found {reported}"
            )

        if sum(reported.values()) != total_files:
            raise ValueError(f"Manifest counter total mismatch for {manifest_field}")


def inspect_catalog():
    if not INPUT_FILE.is_file():
        raise FileNotFoundError(INPUT_FILE)

    total_files = 0
    file_ids = set()
    case_metadata = {}
    sample_metadata = {}
    counters = {
        "access": Counter(),
        "data_category": Counter(),
        "data_type": Counter(),
        "data_format": Counter(),
        "state": Counter(),
        "experimental_strategy": Counter(),
        "platform": Counter(),
    }

    def validate_uuid(value, field, line_number):
        if not isinstance(value, str):
            raise TypeError(f"Line {line_number}: {field} must be a UUID string")

        try:
            uuid.UUID(value)
        except (ValueError, AttributeError) as error:
            raise ValueError(
                f"Line {line_number}: invalid {field}: {value!r}"
            ) from error

    with INPUT_FILE.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            record = json.loads(line)
            validate_record(record, line_number)

            file_id = record["file_id"]
            validate_uuid(file_id, "file_id", line_number)

            if file_id in file_ids:
                raise ValueError(f"Duplicate file UUID: {file_id}")

            file_ids.add(file_id)
            total_files += 1

            for field, counter in counters.items():
                counter.update([record.get(field) or "Unknown"])

            for case in record["cases"]:
                case_id = case.get("case_id")

                if not case_id:
                    raise ValueError(f"Missing case UUID at line {line_number}")

                validate_uuid(case_id, "case_id", line_number)

                current_case_metadata = case.get("submitter_id")
                if (
                    case_id in case_metadata
                    and case_metadata[case_id] != current_case_metadata
                ):
                    raise ValueError(
                        f"Conflicting metadata for case UUID {case_id} "
                        f"at line {line_number}"
                    )

                case_metadata[case_id] = current_case_metadata

                for sample in case.get("samples", []):
                    sample_id = sample.get("sample_id")

                    if not sample_id:
                        raise ValueError(f"Missing sample UUID at line {line_number}")

                    validate_uuid(sample_id, "sample_id", line_number)

                    current_sample_metadata = (
                        case_id,
                        sample.get("submitter_id"),
                        sample.get("sample_type"),
                        sample.get("tissue_type"),
                        sample.get("tumor_descriptor"),
                    )

                    if (
                        sample_id in sample_metadata
                        and sample_metadata[sample_id] != current_sample_metadata
                    ):
                        raise ValueError(
                            f"Conflicting metadata for sample UUID {sample_id} "
                            f"at line {line_number}"
                        )

                    sample_metadata[sample_id] = current_sample_metadata

    total_cases = len(case_metadata)
    total_samples = len(sample_metadata)

    print("=== GDC CATALOG VALIDATION ===")
    print(f"Files: {total_files}")
    print(f"Cases: {total_cases}")
    print(f"Samples: {total_samples}")

    actual_stats = (total_files, total_cases, total_samples)
    if actual_stats != EXPECTED_CATALOG_STATS:
        raise ValueError(
            f"Unexpected catalog statistics: {actual_stats} != {EXPECTED_CATALOG_STATS}"
        )

    validate_manifest(total_files, counters)

    print("PASS: catalog and manifest validation completed")


def get_connection(database):
    required_env = [
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
    ]

    missing = [key for key in required_env if not os.getenv(key)]

    if missing:
        raise RuntimeError(f"Missing environment variables: {missing}")

    return psycopg.connect(
        host="127.0.0.1",
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname=database,
        user=os.getenv("POSTGRES_USER"),
        password=os.getenv("POSTGRES_PASSWORD"),
    )


def import_study(cursor):
    cursor.execute(
        """
        INSERT INTO research.studies (
            source,
            accession,
            title,
            disease,
            data_type,
            organism,
            description,
            source_url,
            release_version,
            metadata
        )
        VALUES (
            %s, %s, %s, %s, NULL, %s, NULL, %s, NULL, %s
        )
        ON CONFLICT (source, accession)
        DO UPDATE SET
            title = EXCLUDED.title,
            disease = EXCLUDED.disease,
            organism = EXCLUDED.organism,
            source_url = EXCLUDED.source_url,
            metadata = EXCLUDED.metadata,
            updated_at = NOW()
        RETURNING study_id
        """,
        (
            "GDC",
            PROJECT_ID,
            PROJECT_NAME,
            PROJECT_NAME,
            "Homo sapiens",
            PROJECT_URL,
            Jsonb(PROJECT_METADATA),
        ),
    )

    study_id = cursor.fetchone()[0]

    print(f"Study imported: {PROJECT_ID}")
    print(f"Internal study_id: {study_id}")

    return study_id


def import_cases(cursor, study_id):
    cases = {}

    with INPUT_FILE.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            record = json.loads(line)
            validate_record(record, line_number)

            for case in record["cases"]:
                external_case_id = case["case_id"]

                metadata = {
                    key: value
                    for key, value in case.items()
                    if key not in ("case_id", "submitter_id", "samples")
                }

                submitter_id = case.get("submitter_id")

                if external_case_id in cases:
                    previous = cases[external_case_id]

                    if previous["submitter_id"] != submitter_id:
                        raise ValueError(
                            f"Conflicting case submitter_id: {external_case_id}"
                        )
                else:
                    cases[external_case_id] = {
                        "submitter_id": submitter_id,
                        "metadata": metadata,
                    }

    imported = 0

    for external_case_id, case in cases.items():
        cursor.execute(
            """
            INSERT INTO research.cases (
                study_id,
                external_case_id,
                submitter_id,
                metadata
            )
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (study_id, external_case_id)
            DO UPDATE SET
                submitter_id = EXCLUDED.submitter_id,
                metadata = EXCLUDED.metadata,
                updated_at = NOW()
            RETURNING case_id
            """,
            (
                study_id,
                external_case_id,
                case["submitter_id"],
                Jsonb(case["metadata"]),
            ),
        )

        cursor.fetchone()
        imported += 1

    print(f"Cases imported: {imported}")

    return imported


def import_samples(cursor, study_id):
    samples = {}

    cursor.execute(
        """
        SELECT external_case_id, case_id
        FROM research.cases
        WHERE study_id = %s
        """,
        (study_id,),
    )

    case_id_map = {
        str(external_id): internal_id for external_id, internal_id in cursor.fetchall()
    }

    with INPUT_FILE.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            record = json.loads(line)
            validate_record(record, line_number)

            for case in record["cases"]:
                for sample in case.get("samples", []):
                    sample_id = sample["sample_id"]

                    data = {
                        "case_external_id": case["case_id"],
                        "submitter_id": sample.get("submitter_id"),
                        "sample_type": sample.get("sample_type"),
                        "tissue_type": sample.get("tissue_type"),
                        "tumor_descriptor": sample.get("tumor_descriptor"),
                    }

                    if not data["submitter_id"] or not data["sample_type"]:
                        raise ValueError(f"Incomplete sample metadata: {sample_id}")

                    if sample_id in samples and samples[sample_id] != data:
                        raise ValueError(f"Conflicting sample metadata: {sample_id}")

                    samples[sample_id] = data

    imported = 0

    for external_sample_id, sample in samples.items():
        external_case_id = sample["case_external_id"]

        if external_case_id not in case_id_map:
            raise ValueError(f"Case not found for sample: {external_sample_id}")

        metadata = {
            "submitter_id": sample["submitter_id"],
            "tumor_descriptor": sample["tumor_descriptor"],
        }

        cursor.execute(
            """
            INSERT INTO research.samples (
                case_id,
                external_sample_id,
                sample_type,
                tissue_type,
                tumor_status,
                metadata
            )
            VALUES (%s, %s, %s, %s, NULL, %s)
            ON CONFLICT (case_id, external_sample_id)
            WHERE case_id IS NOT NULL
            DO UPDATE SET
                sample_type = EXCLUDED.sample_type,
                tissue_type = EXCLUDED.tissue_type,
                metadata = EXCLUDED.metadata,
                updated_at = NOW()
            RETURNING sample_id
            """,
            (
                case_id_map[external_case_id],
                external_sample_id,
                sample["sample_type"],
                sample["tissue_type"],
                Jsonb(metadata),
            ),
        )

        cursor.fetchone()
        imported += 1

    print(f"Samples imported: {imported}")
    return imported


def import_files(cursor, study_id):
    case_id_map = {}
    sample_id_map = {}

    cursor.execute(
        """
        SELECT external_case_id, case_id
        FROM research.cases
        WHERE study_id = %s
        """,
        (study_id,),
    )

    case_id_map = {
        str(external_id): internal_id for external_id, internal_id in cursor.fetchall()
    }

    cursor.execute(
        """
        SELECT s.external_sample_id, s.sample_id
        FROM research.samples s
        JOIN research.cases c ON c.case_id = s.case_id
        WHERE c.study_id = %s
        """,
        (study_id,),
    )

    sample_id_map = {
        str(external_id): internal_id for external_id, internal_id in cursor.fetchall()
    }

    # Preflight the complete snapshot before modifying any database rows.
    validated_records = []

    with INPUT_FILE.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            record = json.loads(line)
            validate_record(record, line_number)

            external_file_id = record["file_id"]

            if record.get("id") != external_file_id:
                raise ValueError(f"File ID mismatch at line {line_number}")

            for case in record["cases"]:
                external_case_id = case["case_id"]

                if external_case_id not in case_id_map:
                    raise ValueError(f"Unknown case UUID: {external_case_id}")

                for sample in case.get("samples", []):
                    external_sample_id = sample["sample_id"]

                    if external_sample_id not in sample_id_map:
                        raise ValueError(f"Unknown sample UUID: {external_sample_id}")

            validated_records.append((line_number, record))

    imported_files = 0
    imported_case_links = 0
    imported_sample_links = 0

    for _line_number, record in validated_records:
        external_file_id = record["file_id"]

        metadata = {
            key: value
            for key, value in record.items()
            if key
            not in {
                "id",
                "file_id",
                "file_name",
                "data_format",
                "file_size",
                "md5sum",
                "access",
            }
        }

        cursor.execute(
            """
                INSERT INTO research.files (
                    external_file_id,
                    file_name,
                    file_format,
                    file_size_bytes,
                    checksum_algorithm,
                    checksum_value,
                    access_level,
                    metadata
                )
                VALUES (%s, %s, %s, %s, 'MD5', %s, %s, %s)
                ON CONFLICT (external_file_id)
                WHERE external_file_id IS NOT NULL
                DO UPDATE SET
                    file_name = EXCLUDED.file_name,
                    file_format = EXCLUDED.file_format,
                    file_size_bytes = EXCLUDED.file_size_bytes,
                    checksum_algorithm = EXCLUDED.checksum_algorithm,
                    checksum_value = EXCLUDED.checksum_value,
                    access_level = EXCLUDED.access_level,
                    metadata = EXCLUDED.metadata,
                    updated_at = NOW()
                RETURNING file_id
                """,
            (
                external_file_id,
                record["file_name"],
                record["data_format"],
                record["file_size"],
                record["md5sum"],
                record["access"],
                Jsonb(metadata),
            ),
        )

        internal_file_id = cursor.fetchone()[0]
        imported_files += 1

        for case in record["cases"]:
            external_case_id = case["case_id"]

            cursor.execute(
                """
                    INSERT INTO research.file_cases (
                        file_id,
                        case_id
                    )
                    VALUES (%s, %s)
                    ON CONFLICT (file_id, case_id) DO NOTHING
                    """,
                (
                    internal_file_id,
                    case_id_map[external_case_id],
                ),
            )

            imported_case_links += 1

            for sample in case.get("samples", []):
                external_sample_id = sample["sample_id"]

                cursor.execute(
                    """
                        INSERT INTO research.file_samples (
                            file_id,
                            sample_id
                        )
                        VALUES (%s, %s)
                        ON CONFLICT (file_id, sample_id) DO NOTHING
                        """,
                    (
                        internal_file_id,
                        sample_id_map[external_sample_id],
                    ),
                )

                imported_sample_links += 1

    print(f"Files imported: {imported_files}")
    print(f"File-case links processed: {imported_case_links}")
    print(f"File-sample links processed: {imported_sample_links}")

    return imported_files, imported_case_links, imported_sample_links


def main():
    args = parse_args()

    if args.validate_only:
        inspect_catalog()
        return

    # Validate the complete snapshot before opening a database connection.
    inspect_catalog()

    print("=== GDC STUDY, CASE, SAMPLE AND FILE IMPORT ===")
    print(f"Target database: {args.database}")

    with (
        get_connection(args.database) as conn,
        conn.transaction(),
        conn.cursor() as cursor,
    ):
        study_id = import_study(cursor)
        cases_count = import_cases(cursor, study_id)
        samples_count = import_samples(cursor, study_id)

        (
            files_count,
            file_cases_count,
            file_samples_count,
        ) = import_files(cursor, study_id)

        checks = {
            "studies": (
                ("SELECT COUNT(*) FROM research.studies WHERE study_id = %s"),
                (study_id,),
                1,
            ),
            "cases": (
                ("SELECT COUNT(*) FROM research.cases WHERE study_id = %s"),
                (study_id,),
                cases_count,
            ),
            "samples": (
                """
                        SELECT COUNT(*)
                        FROM research.samples s
                        JOIN research.cases c ON c.case_id = s.case_id
                        WHERE c.study_id = %s
                        """,
                (study_id,),
                samples_count,
            ),
            "files": (
                """
                        SELECT COUNT(DISTINCT f.file_id)
                        FROM research.files f
                        JOIN research.file_cases fc ON fc.file_id = f.file_id
                        JOIN research.cases c ON c.case_id = fc.case_id
                        WHERE c.study_id = %s
                        """,
                (study_id,),
                files_count,
            ),
            "file_cases": (
                """
                        SELECT COUNT(*)
                        FROM research.file_cases fc
                        JOIN research.cases c ON c.case_id = fc.case_id
                        WHERE c.study_id = %s
                        """,
                (study_id,),
                file_cases_count,
            ),
            "file_samples": (
                """
                        SELECT COUNT(*)
                        FROM research.file_samples fs
                        JOIN research.samples s ON s.sample_id = fs.sample_id
                        JOIN research.cases c ON c.case_id = s.case_id
                        WHERE c.study_id = %s
                        """,
                (study_id,),
                file_samples_count,
            ),
        }

        print("\n=== DATABASE TRANSACTION CHECK ===")

        for table_name, (query, params, expected) in checks.items():
            cursor.execute(query, params)
            actual = cursor.fetchone()[0]

            print(f"{table_name}: expected={expected}, actual={actual}")

            if actual != expected:
                raise RuntimeError(
                    f"{table_name} count mismatch: expected {expected}, found {actual}"
                )

    print(
        "\nPASS: GDC study, cases, samples, files and relationships "
        "committed successfully"
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 -- CLI boundary: report any failure and exit non-zero.
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
