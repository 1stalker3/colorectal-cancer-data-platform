import requests
from collections import Counter

URL = "https://api.gdc.cancer.gov/files"

payload = {
    "filters": {
        "op": "in",
        "content": {
            "field": "cases.project.project_id",
            "value": ["TCGA-READ"]
        }
    },
    "format": "JSON",
    "size": "1000",
    "fields": "data_category,data_type,data_format,access"
}

response = requests.post(URL, json=payload, timeout=60)
response.raise_for_status()

data = response.json()["data"]
hits = data["hits"]

categories = Counter()
data_types = Counter()
formats = Counter()
access_levels = Counter()

for item in hits:
    categories.update([item.get("data_category", "Unknown")])
    data_types.update([item.get("data_type", "Unknown")])
    formats.update([item.get("data_format", "Unknown")])
    access_levels.update([item.get("access", "Unknown")])

print("Total files in project:", data["pagination"]["total"])
print("Files inspected:", len(hits))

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
