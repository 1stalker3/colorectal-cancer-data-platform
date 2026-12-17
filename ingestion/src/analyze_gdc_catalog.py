import requests
import time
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
    "fields": "data_category,data_type,data_format,access"
}

session = requests.Session()

categories = Counter()
data_types = Counter()
formats = Counter()
access_levels = Counter()

offset = 0
total = None
processed = 0

while total is None or offset < total:
    params = {"from": offset}

    response = session.post(
        URL,
        params=params,
        json=payload,
        timeout=60
    )
    response.raise_for_status()

    result = response.json()["data"]

    if total is None:
        total = result["pagination"]["total"]
        print("Total files in project:", total)

    hits = result["hits"]

    if not hits:
        break

    for item in hits:
        categories.update([item.get("data_category", "Unknown")])
        data_types.update([item.get("data_type", "Unknown")])
        formats.update([item.get("data_format", "Unknown")])
        access_levels.update([item.get("access", "Unknown")])

    processed += len(hits)
    offset += len(hits)

    print(f"Processed: {processed}/{total}")

    time.sleep(0.2)

print("\n=== FINAL STATISTICS ===")
print("Total files:", total)
print("Files processed:", processed)

print("\n=== DATA CATEGORIES ===")
for name, count in categories.most_common():
    print(f"{name}: {count}")

print("\n=== DATA TYPES ===")
for name, count in data_types.most_common():
    print(f"{name}: {count}")

print("\n=== FILE FORMATS ===")
for name, count in formats.most_common():
    print(f"{name}: {count}")

print("\n=== ACCESS LEVELS ===")
for name, count in access_levels.most_common():
    print(f"{name}: {count}")

print("\nCatalog analysis completed.")
