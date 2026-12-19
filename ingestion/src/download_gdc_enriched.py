import hashlib
import json
import os
import shutil
import tempfile
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# ============================================================
# Configuration
# ============================================================

PROJECT_ID = "TCGA-READ"
URL = "https://api.gdc.cancer.gov/files"

PAGE_SIZE = 500
REQUEST_TIMEOUT = 180
REQUEST_DELAY = 0.2

OUTPUT_DIR = Path("data/raw/gdc/tcga-read")
OUTPUT_FILE = OUTPUT_DIR / "files_enriched.jsonl"
PARTIAL_FILE = OUTPUT_DIR / "files_enriched.jsonl.partial"
MANIFEST_FILE = OUTPUT_DIR / "manifest_enriched.json"

FIELDS = (
    "file_id,file_name,"
    "data_category,data_type,data_format,access,"
    "file_size,md5sum,state,"
    "experimental_strategy,platform,"
    "created_datetime,updated_datetime,"
    "cases.case_id,cases.project.project_id,cases.submitter_id,"
    "cases.samples.sample_id,"
    "cases.samples.submitter_id,"
    "cases.samples.sample_type,"
    "cases.samples.tissue_type,"
    "cases.samples.tumor_descriptor"
)

PAYLOAD = {
    "filters": {
        "op": "in",
        "content": {"field": "cases.project.project_id", "value": [PROJECT_ID]},
    },
    "format": "JSON",
    "size": PAGE_SIZE,
    "fields": FIELDS,
}


# ============================================================
# HTTP session with retry
# ============================================================


def create_session():
    retry_strategy = Retry(
        total=5,
        connect=5,
        read=5,
        status=5,
        backoff_factor=2,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=frozenset(["POST"]),
        respect_retry_after_header=True,
    )

    adapter = HTTPAdapter(max_retries=retry_strategy)

    session = requests.Session()
    session.mount("https://", adapter)

    return session


# ============================================================
# API validation
# ============================================================


def validate_api_response(item):
    if not isinstance(item, dict):
        raise TypeError("GDC file response must be an object")

    required_fields = [
        "file_id",
        "file_name",
        "data_format",
        "access",
        "data_category",
        "data_type",
    ]

    missing = [
        field for field in required_fields if field not in item or item[field] is None
    ]

    if missing:
        raise TypeError(
            f"File {item.get('file_id', 'UNKNOWN')} "
            f"is missing required fields: {missing}"
        )

    for field in required_fields:
        value = item[field]
        if not isinstance(value, str) or not value.strip():
            raise TypeError(
                f"Invalid {field} in GDC file response: "
                f"{item.get('file_id', 'UNKNOWN')}"
            )

    file_id = item["file_id"]

    if not isinstance(item.get("cases"), list):
        raise TypeError(f"Invalid cases structure for file {file_id}")

    for case in item["cases"]:
        if not isinstance(case, dict):
            raise TypeError(f"Invalid case: case must be an object in file {file_id}")

        case_id = case.get("case_id")
        if not isinstance(case_id, str) or not case_id.strip():
            raise TypeError(f"Case without case_id in file {file_id}")

        project = case.get("project")
        if not isinstance(project, dict):
            raise TypeError(
                f"Invalid project structure for case {case_id} in file {file_id}"
            )

        project_id = project.get("project_id")
        if project_id != PROJECT_ID:
            raise ValueError(
                f"Case {case_id} in file {file_id} does not belong "
                f"to expected project {PROJECT_ID}: {project_id!r}"
            )

        samples = case.get("samples", [])
        if not isinstance(samples, list):
            raise TypeError(f"Invalid samples structure in file {file_id}")

        for sample in samples:
            if not isinstance(sample, dict):
                raise TypeError(
                    f"Invalid sample: sample must be an object in file {file_id}"
                )

            sample_id = sample.get("sample_id")
            if not isinstance(sample_id, str) or not sample_id.strip():
                raise TypeError(f"Sample without sample_id in file {file_id}")


def calculate_sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def publish_snapshot(partial_file, output_file, manifest_file, manifest):
    """Publish a validated JSONL/manifest pair with rollback on errors."""
    temporary_dir = Path(
        tempfile.mkdtemp(
            prefix=".gdc-publish-",
            dir=output_file.parent,
        )
    )
    preserve_backups = False

    try:
        temporary_manifest = temporary_dir / "manifest.json"
        output_backup = temporary_dir / "output.backup"
        manifest_backup = temporary_dir / "manifest.backup"

        with temporary_manifest.open("w", encoding="utf-8") as file:
            json.dump(manifest, file, indent=2, ensure_ascii=False)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())

        prepared_manifest = json.loads(temporary_manifest.read_text(encoding="utf-8"))
        if prepared_manifest.get("sha256_algorithm") != "sha256":
            raise RuntimeError("Prepared manifest has an unsupported hash algorithm.")

        if prepared_manifest.get("sha256") != calculate_sha256(partial_file):
            raise RuntimeError("Prepared manifest SHA-256 does not match JSONL.")

        had_output = output_file.exists()
        had_manifest = manifest_file.exists()

        if had_output:
            shutil.copy2(output_file, output_backup)
        if had_manifest:
            shutil.copy2(manifest_file, manifest_backup)

        output_published = False

        try:
            os.replace(partial_file, output_file)
            output_published = True
            os.replace(temporary_manifest, manifest_file)

        except Exception as publication_error:
            rollback_errors = []

            try:
                if had_output:
                    os.replace(output_backup, output_file)
                elif output_published:
                    output_file.unlink(missing_ok=True)
            except OSError as error:
                rollback_errors.append(error)

            try:
                if had_manifest:
                    os.replace(manifest_backup, manifest_file)
                else:
                    manifest_file.unlink(missing_ok=True)
            except OSError as error:
                rollback_errors.append(error)

            if rollback_errors:
                preserve_backups = True
                recovery_error = RuntimeError(
                    f"Rollback was incomplete. Recovery backups retained at: "
                    f"{temporary_dir}"
                )
                raise ExceptionGroup(
                    "Snapshot publication failed and rollback was incomplete.",
                    [publication_error, *rollback_errors, recovery_error],
                ) from None

            raise

    finally:
        if not preserve_backups:
            shutil.rmtree(temporary_dir, ignore_errors=True)


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    if PARTIAL_FILE.exists():
        PARTIAL_FILE.unlink()
        print("Removed previous incomplete download.")

    session = create_session()

    offset = 0
    total = None
    processed = 0

    seen_file_ids = set()

    access_levels = Counter()
    categories = Counter()
    data_types = Counter()
    formats = Counter()
    states = Counter()
    strategies = Counter()
    platforms = Counter()

    print("=" * 65)
    print("GDC ENRICHED CATALOG DOWNLOAD")
    print("Project:", PROJECT_ID)
    print("Page size:", PAGE_SIZE)
    print("Output:", OUTPUT_FILE)
    print("=" * 65)

    try:
        with PARTIAL_FILE.open("w", encoding="utf-8", buffering=1024 * 1024) as output:
            while total is None or offset < total:
                print(f"\nRequesting files from offset {offset}...")

                response = session.post(
                    URL, params={"from": offset}, json=PAYLOAD, timeout=REQUEST_TIMEOUT
                )

                response.raise_for_status()

                response_data = response.json()

                if not isinstance(response_data, dict):
                    raise TypeError("GDC response must be a top-level JSON object.")

                result = response_data.get("data")

                if not isinstance(result, dict):
                    raise TypeError(
                        "GDC response does not contain a valid data object."
                    )

                pagination = result.get("pagination")
                if not isinstance(pagination, dict):
                    raise TypeError("GDC response pagination must be an object.")

                hits = result.get("hits")
                if not isinstance(hits, list):
                    raise TypeError("GDC response hits must be a list.")

                reported_total = pagination.get("total")
                if (
                    not isinstance(reported_total, int)
                    or isinstance(reported_total, bool)
                    or reported_total < 0
                ):
                    raise RuntimeError("GDC returned an invalid total file count.")

                if total is None:
                    total = reported_total
                    print("Total files reported by GDC:", total)
                elif reported_total != total:
                    raise RuntimeError(
                        "GDC total file count changed during pagination: "
                        f"{total} -> {reported_total}."
                    )

                if not hits:
                    break

                for item in hits:
                    validate_api_response(item)

                    file_id = item["file_id"]

                    if file_id in seen_file_ids:
                        raise RuntimeError(
                            f"Duplicate GDC file UUID detected: {file_id}"
                        )

                    seen_file_ids.add(file_id)

                    output.write(
                        json.dumps(item, ensure_ascii=False, separators=(",", ":"))
                        + "\n"
                    )

                    access_levels.update([item.get("access") or "Unknown"])
                    categories.update([item.get("data_category") or "Unknown"])
                    data_types.update([item.get("data_type") or "Unknown"])
                    formats.update([item.get("data_format") or "Unknown"])
                    states.update([item.get("state") or "Unknown"])
                    strategies.update([item.get("experimental_strategy") or "Unknown"])
                    platforms.update([item.get("platform") or "Unknown"])

                processed += len(hits)
                offset += len(hits)

                output.flush()

                print(f"Downloaded: {processed}/{total}")

                if processed > total:
                    raise RuntimeError("Processed file count exceeds GDC total.")

                time.sleep(REQUEST_DELAY)

        if processed != total:
            raise RuntimeError(
                f"Incomplete download: expected {total}, got {processed}."
            )

        if len(seen_file_ids) != processed:
            raise RuntimeError("Unique UUID count does not match processed file count.")

        sha256 = calculate_sha256(PARTIAL_FILE)

        manifest = {
            "project_id": PROJECT_ID,
            "sha256_algorithm": "sha256",
            "sha256": sha256,
            "source": "NCI Genomic Data Commons",
            "api_endpoint": URL,
            "downloaded_at": datetime.now(UTC).isoformat(),
            "total_files_reported_by_gdc": total,
            "files_processed": processed,
            "unique_file_ids": len(seen_file_ids),
            "page_size": PAGE_SIZE,
            "fields": FIELDS.split(","),
            "access_levels": dict(access_levels),
            "data_categories": dict(categories),
            "data_types": dict(data_types),
            "data_formats": dict(formats),
            "states": dict(states),
            "experimental_strategies": dict(strategies),
            "platforms": dict(platforms),
            "output_file": str(OUTPUT_FILE),
        }

        publish_snapshot(PARTIAL_FILE, OUTPUT_FILE, MANIFEST_FILE, manifest)

        print("\n" + "=" * 65)
        print("ENRICHED DOWNLOAD COMPLETED SUCCESSFULLY")
        print("=" * 65)
        print("Files reported by GDC:", total)
        print("Files downloaded:", processed)
        print("Unique UUIDs:", len(seen_file_ids))
        print("JSONL file:", OUTPUT_FILE)
        print("Manifest:", MANIFEST_FILE)

        for title, counter in [
            ("ACCESS LEVELS", access_levels),
            ("DATA CATEGORIES", categories),
            ("DATA FORMATS", formats),
            ("FILE STATES", states),
            ("EXPERIMENTAL STRATEGIES", strategies),
            ("PLATFORMS", platforms),
        ]:
            print(f"\n{title}")
            for name, count in counter.most_common():
                print(f"{name}: {count}")

    finally:
        try:
            PARTIAL_FILE.unlink(missing_ok=True)
        finally:
            session.close()


if __name__ == "__main__":
    main()
