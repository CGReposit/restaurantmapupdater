"""Build the combined Guide review, or preview the list without network access."""

import argparse
from datetime import date

import check_places
import find_new
from common import maps, markdown, run


def preview(cfg):
    out = [f"## {markdown(cfg['city'])} · Guide preview", "",
           "No API calls made. Open each search to check the location.", ""]
    for entry in cfg["restaurants"]:
        name, address = entry["name"], entry["address"]
        location = f" ({markdown(address)})" if address else ""
        out.append(f"- [ ] **{markdown(name)}**{location} — {maps(name, address, cfg['city'])}")
    if not cfg["restaurants"]:
        out.append("Your list is empty. Add a restaurant to `restaurants.yml` to see its map link.")
    return "\n".join(out), False


def generate(cfg):
    saved, saved_failed = check_places.generate(cfg)
    openings, search_failed = find_new.generate(cfg)
    failed = saved_failed or search_failed
    heading = f"# {markdown(cfg['city'])} · Guide review · {date.today()}"
    if failed:
        heading += "\n\n**Incomplete report.** Retry failed checks before changing your Guide."
    return "\n\n".join((heading, saved, openings)), failed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", action="store_true", help="Validate the list and build map links offline.")
    args = parser.parse_args()
    run(preview if args.preview else generate, "report.md")
