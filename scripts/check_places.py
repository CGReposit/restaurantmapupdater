"""Check every restaurant in restaurants.yml for closures / moves / missing listings.

Uses the Google Places API (New). Needs env var GOOGLE_MAPS_API_KEY.
Writes findings to report_places.md. Exits 0 always (the report is the output).
"""
import os
import sys
import requests
import yaml

KEY = os.environ.get("GOOGLE_MAPS_API_KEY")
BASE = "https://places.googleapis.com/v1"
FIELDS = "id,displayName,formattedAddress,businessStatus"


def search(name, city, address=""):
    r = requests.post(
        f"{BASE}/places:searchText",
        headers={
            "X-Goog-Api-Key": KEY,
            "X-Goog-FieldMask": "places." + FIELDS.replace(",", ",places."),
        },
        json={"textQuery": f"{name} {address} {city}".strip(), "maxResultCount": 1},
        timeout=30,
    )
    r.raise_for_status()
    places = r.json().get("places", [])
    return places[0] if places else None


def details(place_id):
    r = requests.get(
        f"{BASE}/places/{place_id}",
        headers={"X-Goog-Api-Key": KEY, "X-Goog-FieldMask": FIELDS},
        timeout=30,
    )
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()


def norm(s):
    return "".join(c for c in (s or "").lower() if c.isalnum())


def main():
    if not KEY:
        sys.exit("GOOGLE_MAPS_API_KEY is not set")
    with open("restaurants.yml") as f:
        cfg = yaml.safe_load(f)
    city = cfg.get("city", "")
    lines = []
    ok = 0

    for r in cfg.get("restaurants") or []:
        name = r["name"]
        try:
            place = details(r["place_id"]) if r.get("place_id") else None
            looked_up = False
            if place is None:
                place = search(name, city, r.get("address", ""))
                looked_up = True
            if place is None:
                lines.append(f"- ❓ **{name}**: no listing found (closed, renamed or moved?)")
                continue

            status = place.get("businessStatus", "UNKNOWN")
            addr = place.get("formattedAddress", "")
            pid = place.get("id", "")
            problems = []
            if status == "CLOSED_PERMANENTLY":
                problems.append("🔴 permanently closed")
            elif status == "CLOSED_TEMPORARILY":
                problems.append("🟡 temporarily closed")
            if r.get("address") and norm(r["address"]) not in norm(addr) and norm(addr) not in norm(r["address"]):
                problems.append(f"📍 address differs: now `{addr}`")
            if looked_up and r.get("place_id"):
                problems.append(f"🔁 old place_id no longer valid, new id `{pid}`")
            if problems:
                lines.append(f"- **{name}**: " + "; ".join(problems))
            else:
                ok += 1
                if looked_up and not r.get("place_id"):
                    lines.append(f"- ℹ️ **{name}**: OK. Pin it by adding `place_id: {pid}`")
        except Exception as e:  # keep going on API errors
            lines.append(f"- ⚠️ **{name}**: check failed ({e})")

    out = ["## Existing places", ""]
    out += lines or ["No problems found."]
    out += ["", f"{ok} place(s) checked and fine."]
    with open("report_places.md", "w") as f:
        f.write("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
