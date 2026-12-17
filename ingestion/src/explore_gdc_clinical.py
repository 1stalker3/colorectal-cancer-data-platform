#!/usr/bin/env python3

import json
import sys
import time
from collections import Counter
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


ROOT_DIR = Path(__file__).resolve().parents[2]

OUTPUT_DIR = ROOT_DIR / "data" / "raw" / "gdc" / "tcga-read"
OUTPUT_FILE = OUTPUT_DIR / "clinical_cases.jsonl"
SUMMARY_FILE = (
    ROOT_DIR
    / "data"
    / "metadata"
    / "gdc_tcga_read_clinical_audit.json"
)

API_URL = "https://api.gdc.cancer.gov/cases"
PROJECT_ID = "TCGA-READ"
PAGE_SIZE = 100


FIELDS = [
    "case_id",
    "submitter_id",
    "primary_site",
    "disease_type",
    "demographic.age_at_index",
    "demographic.age_is_obfuscated",
    "demographic.sex_at_birth",
    "demographic.vital_status",
    "diagnoses.diagnosis_id",
    "diagnoses.primary_diagnosis",
    "diagnoses.tissue_or_organ_of_origin",
    "diagnoses.site_of_resection_or_biopsy",
    "diagnoses.icd_10_code",
    "diagnoses.ajcc_pathologic_stage",
    "diagnoses.ajcc_pathologic_t",
    "diagnoses.ajcc_pathologic_n",
    "diagnoses.ajcc_pathologic_m",
    "diagnoses.age_at_diagnosis",
    "diagnoses.year_of_diagnosis",
    "diagnoses.morphology",
    "diagnoses.tumor_grade",
    "diagnoses.classification_of_tumor",
    "diagnoses.diagnosis_is_primary_disease",
    "diagnoses.last_known_disease_status",
    "diagnoses.days_to_last_follow_up",
]


def create_session():
    session = requests.Session()

    retry = Retry(
        total=5,
        connect=5,
        read=5,
        backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "POST"],
    )

    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)

    return session


def fetch_cases(session):
    filters = {
        "op": "in",
        "content": {
            "field": "project.project_id",
            "value": [PROJECT_ID],
        },
    }

    all_cases = []
    offset = 0

    while True:
        params = {
            "filters": json.dumps(filters),
            "fields": ",".join(FIELDS),
            "expand": "demographic,diagnoses,project",
            "format": "JSON",
            "size": PAGE_SIZE,
            "from": offset,
        }

        response = session.get(
            API_URL,
            params=params,
            timeout=90,
        )

        response.raise_for_status()

        payload = response.json()
        data = payload.get("data", {})
        hits = data.get("hits", [])
        pagination = data.get("pagination", {})

        all_cases.extend(hits)

        print(
            f"Retrieved: {len(all_cases)} / "
            f"{pagination.get('total', '?')}"
        )

        if not hits or len(all_cases) >= pagination.get(
            "total", len(all_cases)
        ):
            break

        offset += len(hits)
        time.sleep(0.2)

    return all_cases


def value_or_missing(value):
    if value is None or value == "":
        return "MISSING"
    return str(value)


def audit_cases(cases):
    summary = {
        "project_id": PROJECT_ID,
        "total_cases": len(cases),
        "cases_with_demographic": 0,
        "cases_without_demographic": 0,
        "cases_with_diagnoses": 0,
        "cases_without_diagnoses": 0,
        "diagnosis_records": 0,
        "primary_diagnosis_records": 0,
        "missing_fields": {},
        "distributions": {},
    }

    fields_to_check = [
        "primary_site",
        "demographic.age_at_index",
        "demographic.sex_at_birth",
        "demographic.vital_status",
    ]

    distributions = {
        "primary_site": Counter(),
        "sex_at_birth": Counter(),
        "vital_status": Counter(),
        "age_at_index": Counter(),
        "primary_diagnosis": Counter(),
        "icd_10_code": Counter(),
        "pathologic_stage": Counter(),
        "pathologic_t": Counter(),
        "pathologic_n": Counter(),
        "pathologic_m": Counter(),
        "tumor_grade": Counter(),
        "classification_of_tumor": Counter(),
        "diagnosis_year": Counter(),
    }

    missing = Counter()

    for case in cases:
        demographic = case.get("demographic") or {}
        diagnoses = case.get("diagnoses") or []

        if demographic:
            summary["cases_with_demographic"] += 1
        else:
            summary["cases_without_demographic"] += 1

        if diagnoses:
            summary["cases_with_diagnoses"] += 1
        else:
            summary["cases_without_diagnoses"] += 1

        for field in fields_to_check:
            if field == "primary_site":
                value = case.get(field)
            else:
                value = demographic.get(field.split(".")[-1])

            if value is None or value == "":
                missing[field] += 1

        distributions["primary_site"][
            value_or_missing(case.get("primary_site"))
        ] += 1

        for field in [
            "sex_at_birth",
            "vital_status",
            "age_at_index",
        ]:
            distributions[field][
                value_or_missing(demographic.get(field))
            ] += 1

        for diagnosis in diagnoses:
            summary["diagnosis_records"] += 1

            if diagnosis.get("diagnosis_is_primary_disease") is True:
                summary["primary_diagnosis_records"] += 1

            mapping = {
                "primary_diagnosis": "primary_diagnosis",
                "icd_10_code": "icd_10_code",
                "pathologic_stage": "ajcc_pathologic_stage",
                "pathologic_t": "ajcc_pathologic_t",
                "pathologic_n": "ajcc_pathologic_n",
                "pathologic_m": "ajcc_pathologic_m",
                "tumor_grade": "tumor_grade",
                "classification_of_tumor": "classification_of_tumor",
                "diagnosis_year": "year_of_diagnosis",
            }

            for output_field, source_field in mapping.items():
                distributions[output_field][
                    value_or_missing(diagnosis.get(source_field))
                ] += 1

    summary["missing_fields"] = dict(missing)

    summary["distributions"] = {
        name: dict(counter.most_common())
        for name, counter in distributions.items()
    }

    return summary


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    SUMMARY_FILE.parent.mkdir(parents=True, exist_ok=True)

    session = create_session()

    print("=== GDC CLINICAL DATA AUDIT ===")
    print("Project:", PROJECT_ID)
    print("API:", API_URL)
    print()

    try:
        cases = fetch_cases(session)
    except requests.RequestException as error:
        print("ERROR: GDC API request failed:", error)
        sys.exit(1)

    if not cases:
        print("ERROR: GDC returned zero cases.")
        sys.exit(1)

    case_ids = [
        case.get("case_id")
        for case in cases
        if case.get("case_id")
    ]

    if len(case_ids) != len(set(case_ids)):
        print("ERROR: Duplicate case UUIDs detected.")
        sys.exit(1)

    with OUTPUT_FILE.open("w", encoding="utf-8") as file:
        for case in cases:
            file.write(
                json.dumps(case, ensure_ascii=False) + "\n"
            )

    summary = audit_cases(cases)

    summary["unique_case_uuids"] = len(set(case_ids))
    summary["raw_jsonl_file"] = str(OUTPUT_FILE)

    with SUMMARY_FILE.open("w", encoding="utf-8") as file:
        json.dump(
            summary,
            file,
            indent=2,
            ensure_ascii=False,
        )

    print()
    print("=== CLINICAL AUDIT SUMMARY ===")
    print(json.dumps(summary, indent=2, ensure_ascii=False))

    print()
    print("=== OUTPUT FILES ===")
    print("Raw clinical JSONL:", OUTPUT_FILE)
    print("Audit summary:", SUMMARY_FILE)

    print()
    if len(cases) == 172 and len(set(case_ids)) == 172:
        print("PASS: All 172 TCGA-READ cases retrieved.")
    else:
        print(
            "WARNING: Expected 172 cases, received",
            len(cases),
        )


if __name__ == "__main__":
    main()
