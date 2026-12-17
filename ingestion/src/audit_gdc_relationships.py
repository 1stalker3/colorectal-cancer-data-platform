import time
import requests

from collections import Counter

URL = "https://api.gdc.cancer.gov/files"
PAGE_SIZE = 1000

payload = {
    "filters": {
        "op": "in",
        "content": {
            "field": "cases.project.project_id",
            "value": ["TCGA-READ"]
        }
    },
    "format": "JSON",
    "size": PAGE_SIZE,
    "fields": (
        "file_id,data_category,data_type,data_format,access,"
        "cases.case_id,cases.submitter_id,"
        "cases.samples.sample_id,"
        "cases.samples.submitter_id,"
        "cases.samples.sample_type"
    )
}

session = requests.Session()

case_ids = set()
sample_ids = set()

files_without_cases = 0
files_without_samples = 0
files_with_multiple_cases = 0
files_with_multiple_samples = 0

sample_types = Counter()
access_levels = Counter()
categories = Counter()

offset = 0
total = None
processed = 0

print("Starting GDC relationship audit...")

while total is None or offset < total:
    response = session.post(
        URL,
        params={"from": offset},
        json=payload,
        timeout=90
    )
    response.raise_for_status()

    result = response.json()["data"]

    if total is None:
        total = result["pagination"]["total"]
        print("Total files:", total)

    hits = result["hits"]

    if not hits:
        break

    for item in hits:
        access_levels.update([item.get("access", "Unknown")])
        categories.update([item.get("data_category", "Unknown")])

        cases = item.get("cases") or []

        if not cases:
            files_without_cases += 1

        file_case_ids = set()
        file_sample_ids = set()

        for case in cases:
            case_id = case.get("case_id")

            if case_id:
                case_ids.add(case_id)
                file_case_ids.add(case_id)

            for sample in case.get("samples") or []:
                sample_id = sample.get("sample_id")

                if sample_id:
                    sample_ids.add(sample_id)
                    file_sample_ids.add(sample_id)

                sample_types.update([
                    sample.get("sample_type") or "Unknown"
                ])

        if len(file_case_ids) > 1:
            files_with_multiple_cases += 1

        if not file_sample_ids:
            files_without_samples += 1

        if len(file_sample_ids) > 1:
            files_with_multiple_samples += 1

    processed += len(hits)
    offset += len(hits)

    print(f"Processed: {processed}/{total}")
    time.sleep(0.2)

print("\n=== GDC RELATIONSHIP AUDIT ===")
print("Files processed:", processed)
print("Unique cases:", len(case_ids))
print("Unique samples:", len(sample_ids))

print("\n=== FILE RELATIONSHIPS ===")
print("Files without cases:", files_without_cases)
print("Files without samples:", files_without_samples)
print("Files linked to multiple cases:", files_with_multiple_cases)
print("Files linked to multiple samples:", files_with_multiple_samples)

print("\n=== SAMPLE TYPES ===")
for name, count in sample_types.most_common():
    print(f"{name}: {count}")

print("\n=== ACCESS LEVELS ===")
for name, count in access_levels.most_common():
    print(f"{name}: {count}")

print("\n=== DATA CATEGORIES ===")
for name, count in categories.most_common():
    print(f"{name}: {count}")

print("\nRelationship audit completed.")
