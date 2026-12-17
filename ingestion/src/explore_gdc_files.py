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
        "data_format,file_size,md5sum,access"
    )
}

try:
    response = requests.post(URL, json=payload, timeout=30)

    print("HTTP status:", response.status_code)

    if not response.ok:
        print("GDC error response:")
        print(response.text[:3000])
        raise SystemExit(1)

    data = response.json()["data"]

    print("GDC API query: OK")
    print("Total matching files:", data["pagination"]["total"])
    print("Files returned:", len(data["hits"]))

    for index, file in enumerate(data["hits"], start=1):
        print(f"\n--- FILE {index} ---")
        print(json.dumps(file, indent=2, ensure_ascii=False))

except requests.RequestException as error:
    print("Connection error:", error)
