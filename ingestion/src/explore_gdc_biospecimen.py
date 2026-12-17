import requests
import json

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
    "size": "5",
    "fields": (
        "file_id,file_name,data_category,data_type,"
        "data_format,access,"
        "cases.case_id,cases.submitter_id,"
        "cases.samples.sample_id,"
        "cases.samples.submitter_id,"
        "cases.samples.sample_type"
    )
}

response = requests.post(URL, json=payload, timeout=30)

print("HTTP status:", response.status_code)

if not response.ok:
    print(response.text[:3000])
    response.raise_for_status()

data = response.json()["data"]

print("Total matching files:", data["pagination"]["total"])
print("Files returned:", len(data["hits"]))

for index, file in enumerate(data["hits"], start=1):
    print(f"\n--- FILE {index} ---")
    print(json.dumps(file, indent=2, ensure_ascii=False))
