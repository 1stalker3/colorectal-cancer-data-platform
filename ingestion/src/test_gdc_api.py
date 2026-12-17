import requests

URL = "https://api.gdc.cancer.gov/projects/TCGA-READ"

try:
    response = requests.get(URL, timeout=20)
    response.raise_for_status()

    data = response.json()["data"]

    print("GDC API connection: OK")
    print("Project ID:", data["project_id"])
    print("Name:", data["name"])
    print("Disease Type:", data.get("disease_type"))
    print("Primary Site:", data.get("primary_site"))

except requests.RequestException as error:
    print("GDC API connection failed:", error)

except (KeyError, ValueError) as error:
    print("Unexpected API response:", error)
