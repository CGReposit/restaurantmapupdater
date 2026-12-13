"""Check saved listings with Google Places (New). Never change the Guide."""

import os
import re

import requests

from common import PLACE_ID, failure, maps, markdown, norm, run

BASE = "https://places.googleapis.com/v1"
FIELDS = "id,displayName,formattedAddress,businessStatus,movedPlaceId"


def search(name, city, address):
    response = requests.post(
        f"{BASE}/places:searchText",
        headers={
            "X-Goog-Api-Key": os.environ["GOOGLE_MAPS_API_KEY"],
            "X-Goog-FieldMask": ",".join(f"places.{field}" for field in FIELDS.split(",")),
        },
        json={"textQuery": " ".join(filter(None, (name, address, city))), "pageSize": 1},
        timeout=30,
    )
    response.raise_for_status()
    places = response.json().get("places", [])
    if not isinstance(places, list):
        raise ValueError("Invalid search response")
    return places[0] if places else None


def details(place_id):
    response = requests.get(
        f"{BASE}/places/{place_id}",
        headers={"X-Goog-Api-Key": os.environ["GOOGLE_MAPS_API_KEY"], "X-Goog-FieldMask": FIELDS},
        timeout=30,
    )
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()


def address_matches(saved, listed):
    # Allow inserted postal codes, but never confuse house numbers 1 and 10.
    words = iter(norm(w) for w in re.findall(r"\w+", listed))
    return all(norm(w) in words for w in re.findall(r"\w+", saved))


def review(entry, city):
    name, address, pid = entry["name"], entry["address"], entry["place_id"]
    place = details(pid) if pid else None
    searched = place is None
    notes = []
    if searched:
        if pid:
            notes.append("Saved ID no longer found.")
        place = search(name, city, address)
        if place is None:
            notes.append("No listing found. Check for a move or a name change.")
            return " ".join(notes), address

    # Google marks the old listing permanently closed even when a business moved.
    moved = place.get("movedPlaceId")
    if moved:
        if not PLACE_ID.fullmatch(moved):
            raise ValueError("Invalid relocation ID")
        subject = "Possible match" if searched else "Listing"
        notes.append(f"{subject} moved.")
        # Limit extra calls to one per relocation, even for chains of moves.
        place = details(moved)
        if not place or place.get("movedPlaceId"):
            notes.append(f"Check the relocation history starting with ID `{moved}`.")
            return " ".join(notes), ""

    listed_name = place.get("displayName", {}).get("text", "")
    listed_address = place.get("formattedAddress", "")
    candidate = place.get("id", "")
    if searched or moved or candidate != pid:
        notes.append(f"Verify match — {markdown(listed_name or 'name unavailable')}, "
                     f"{markdown(listed_address or 'address unavailable')}.")
        if PLACE_ID.fullmatch(candidate):
            notes.append(f"If correct, save `place_id: {candidate}`.")
    elif norm(name) != norm(listed_name):
        notes.append(f"Check listing name — {markdown(listed_name or 'unavailable')}.")

    if address and not (searched or moved) and not address_matches(address, listed_address):
        notes.append(f"Check address — saved {markdown(address)}, "
                     f"listed {markdown(listed_address or 'address unavailable')}.")
    status = place.get("businessStatus")
    if status == "CLOSED_PERMANENTLY":
        notes.append("Listed as permanently closed. Confirm before removing.")
    elif status == "CLOSED_TEMPORARILY":
        notes.append("Listed as temporarily closed. Check again later.")
    elif status != "OPERATIONAL":
        notes.append("Operating status unconfirmed.")
    return " ".join(notes), listed_address if moved else address


def generate(cfg):
    entries = cfg["restaurants"]
    out = ["## Saved places", ""]
    if not entries:
        return "\n".join(out + ["No saved places yet. Add entries to `restaurants.yml`."]), False
    if not os.getenv("GOOGLE_MAPS_API_KEY"):
        return "\n".join(out + ["**Check failed.** Set `GOOGLE_MAPS_API_KEY` to check saved places."]), True

    tasks = []
    errors = 0
    for entry in entries:
        try:
            reason, address = review(entry, cfg["city"])
        except (requests.RequestException, ValueError, TypeError, KeyError, AttributeError) as exc:
            reason = f"Check failed ({failure(exc)}). Retry this listing."
            address = entry["address"]
            errors += 1
        if reason:
            link = maps(entry["name"], address, cfg["city"])
            tasks.append(f"- [ ] **{markdown(entry['name'])}** — {reason} {link}")

    out += [f"{len(entries)} saved · {len(entries) - len(tasks)} unchanged · "
            f"{len(tasks) - errors} to review · {errors} failed", ""]
    out += tasks or ["All saved listings are operational and match your records."]
    out += ["", "Listing data from Google Maps."]
    return "\n".join(out), bool(errors)


if __name__ == "__main__":
    run(generate, "report_places.md")
