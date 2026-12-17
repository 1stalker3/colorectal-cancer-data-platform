import json
import os
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


# ============================================================
# Configuration
# ============================================================

PROJECT_ID = "TCGA-READ"
URL = "https://api.gdc.cancer.gov/files"

PAGE_SIZE = 1000
REQUEST_TIMEOUT = 90
REQUEST_DELAY = 0.2

OUTPUT_DIR = Path("data/raw/gdc/tcga-read")
OUTPUT_FILE = OUTPUT_DIR / "files.jsonl"
PARTIAL_FILE = OUTPUT_DIR / "files.jsonl.partial"
MANIFEST_FILE = OUTPUT_DIR / "manifest.json"

FIELDS = (
    "file_id,file_name,data_category,data_type,"
    "data_format,access,"
    "cases.case_id,cases.submitter_id,"
    "cases.samples.sample_id,"
    "cases.samples.submitter_id,"
    "cases.samples.sample_type"
)

PAYLOAD = {
    "filters": {
        "op": "in",
        "content": {
            "field": "cases.project.project_id",
            "value": [PROJECT_ID]
        }
    },
    "format": "JSON",
    "size": PAGE_SIZE,
    "fields": FIELDS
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
        respect_retry_after_header=True
    )

    adapter = HTTPAdapter(max_retries=retry_strategy)

    session = requests.Session()
    session.mount("https://", adapter)

    return session


# ============================================================
# Main download procedure
# ============================================================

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

    print("=" * 65)
    print("GDC CATALOG DOWNLOAD")
    print("Project:", PROJECT_ID)
    print("Page size:", PAGE_SIZE)
    print("Output:", OUTPUT_FILE)
    print("=" * 65)

    try:
        with PARTIAL_FILE.open(
            "w",
            encoding="utf-8",
            buffering=1024 * 1024
        ) as output:

            while total is None or offset < total:
                print(f"\nRequesting files from offset {offset}...")

                response = session.post(
                    URL,
                    params={"from": offset},
                    json=PAYLOAD,
                    timeout=REQUEST_TIMEOUT
                )

                response.raise_for_status()

                result = response.json().get("data")

                if not isinstance(result, dict):
                    raise RuntimeError(
                        "GDC response does not contain a valid data object."
                    )

                pagination = result.get("pagination", {})
                hits = result.get("hits", [])

                if total is None:
                    total = pagination.get("total")

                    if not isinstance(total, int) or total < 0:
                        raise RuntimeError(
                            "GDC returned an invalid total file count."
                        )

                    print("Total files reported by GDC:", total)

                if not hits:
                    break

                for item in hits:
                    file_id = item.get("file_id")

                    if not file_id:
                        raise RuntimeError(
                            "A file record does not contain file_id."
                        )

                    if file_id in seen_file_ids:
                        raise RuntimeError(
                            f"Duplicate GDC file UUID detected: {file_id}"
                        )

                    seen_file_ids.add(file_id)

                    output.write(
                        json.dumps(
                            item,
                            ensure_ascii=False,
                            separators=(",", ":")
                        ) + "\n"
                    )

                    access_levels.update([
                        item.get("access") or "Unknown"
                    ])

                    categories.update([
                        item.get("data_category") or "Unknown"
                    ])

                    data_types.update([
                        item.get("data_type") or "Unknown"
                    ])

                    formats.update([
                        item.get("data_format") or "Unknown"
                    ])

                processed += len(hits)
                offset += len(hits)

                output.flush()

                print(f"Downloaded: {processed}/{total}")

                if processed > total:
                    raise RuntimeError(
                        "Processed file count exceeds GDC total."
                    )

                time.sleep(REQUEST_DELAY)

        if processed != total:
            raise RuntimeError(
                f"Incomplete download: expected {total}, got {processed}."
            )

        if len(seen_file_ids) != processed:
            raise RuntimeError(
                "Unique UUID count does not match processed file count."
            )

        # Publish the completed catalog only after all checks pass.
        os.replace(PARTIAL_FILE, OUTPUT_FILE)

        manifest = {
            "project_id": PROJECT_ID,
            "source": "NCI Genomic Data Commons",
            "api_endpoint": URL,
            "downloaded_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "total_files_reported_by_gdc": total,
            "files_processed": processed,
            "unique_file_ids": len(seen_file_ids),
            "page_size": PAGE_SIZE,
            "fields": FIELDS.split(","),
            "access_levels": dict(access_levels),
            "data_categories": dict(categories),
            "data_types": dict(data_types),
            "data_formats": dict(formats),
            "output_file": str(OUTPUT_FILE)
        }

        MANIFEST_FILE.write_text(
            json.dumps(
                manifest,
                indent=2,
                ensure_ascii=False
            ) + "\n",
            encoding="utf-8"
        )

        print("\n" + "=" * 65)
        print("DOWNLOAD COMPLETED SUCCESSFULLY")
        print("=" * 65)

        print("Files reported by GDC:", total)
        print("Files downloaded:", processed)
        print("Unique UUIDs:", len(seen_file_ids))
        print("JSONL file:", OUTPUT_FILE)
        print("Manifest:", MANIFEST_FILE)

        print("\nACCESS LEVELS")
        for name, count in access_levels.most_common():
            print(f"{name}: {count}")

        print("\nDATA CATEGORIES")
        for name, count in categories.most_common():
            print(f"{name}: {count}")

        print("\nDATA FORMATS")
        for name, count in formats.most_common():
            print(f"{name}: {count}")

    except Exception:
        print("\nDOWNLOAD FAILED.")
        print("Incomplete data, if any, remains in:", PARTIAL_FILE)
        raise

    finally:
        session.close()


if __name__ == "__main__":
    main()
