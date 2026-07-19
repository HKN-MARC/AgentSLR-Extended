import json
import requests

cfg = json.load(open("config.json", "r", encoding="utf-8"))
api_key = cfg["scopus_api_key"]

url = "https://api.elsevier.com/content/search/sciencedirect"
headers = {"X-ELS-APIKey": api_key, "Accept": "application/json"}

queries = [
    ("Q1", "artificial intelligence"),
    ("Q2", "artificial intelligence AND AI governance"),
    ("Q3", "all(artificial intelligence OR AI) AND all(AI governance OR risk assessment)"),
    ("Q4", "all(artificial intelligence OR AI) AND all(AI governance OR risk assessment) AND all(framework* OR model*)"),
    ("Q5", "all(artificial intelligence OR AI) AND all(AI governance OR risk assessment) AND all(framework* OR model*) AND content-type(JL OR BS OR HB)"),
]

for name, q in queries:
    r = requests.get(
        url,
        params={"query": q, "date": "2016-2026", "count": 25, "start": 0},
        headers=headers,
        timeout=30,
    )
    print(f"{name} HTTP {r.status_code}")
    data = r.json() if "application/json" in r.headers.get("Content-Type", "") else {}
    total = (data.get("search-results") or {}).get("opensearch:totalResults")
    status = (data.get("service-error") or {}).get("status", {}).get("statusText")
    print(f"  total={total} status={status}")
