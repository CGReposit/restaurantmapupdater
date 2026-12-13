"""Shared configuration, Markdown formatting and error handling."""

import html
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import quote

import requests
import yaml

PLACE_ID = re.compile(r"[a-zA-Z0-9_-]+")


def norm(text):
    folded = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in folded if c.isalnum())


def load_config(path="restaurants.yml"):
    try:
        cfg = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        line = f" on line {mark.line + 1}" if mark else ""
        raise ValueError(f"Invalid YAML{line}. Check indentation and quotes.") from exc

    if not isinstance(cfg, dict) or not isinstance(cfg.get("city"), str) or not cfg["city"].strip():
        raise ValueError("Set city to a non-empty string.")
    if not isinstance(cfg.get("criteria", ""), str):
        raise ValueError("Use text for criteria.")
    if "restaurants" not in cfg:
        raise ValueError("Add a restaurants list, even if it is empty.")
    if cfg["restaurants"] is None:
        cfg["restaurants"] = []
    if not isinstance(cfg["restaurants"], list):
        raise ValueError("restaurants must be a list of entries starting with '- name'.")

    ids, locations = set(), set()
    for i, entry in enumerate(cfg["restaurants"], 1):
        if not isinstance(entry, dict):
            raise ValueError(f"Entry {i} must start with '- name'.")
        for field in ("name", "address", "place_id"):
            value = entry.get(field, "")
            if not isinstance(value, str):
                raise ValueError(f"Entry {i} needs text for {field}. Quote the value.")
            entry[field] = value.strip()
        if not entry["name"]:
            raise ValueError(f"Entry {i} needs a name.")
        pid = entry["place_id"]
        if pid and not PLACE_ID.fullmatch(pid):
            raise ValueError(f"Entry {i} needs a Google place ID, without a URL.")
        location = (norm(entry["name"]), norm(entry["address"]))
        if (pid and pid in ids) or location in locations:
            raise ValueError(f"Entry {i} duplicates a restaurant. Check its address and place_id.")
        if pid:
            ids.add(pid)
        locations.add(location)
    return cfg


def markdown(text):
    """Keep external text on one line, outside of Markdown links and mentions."""
    text = html.escape(" ".join(text.split()), quote=False).replace("@", "&#64;")
    return re.sub(r"([\\`*_\[\]~|])", r"\\\1", text)


def maps(name, address, city):
    if norm(city.split(",")[0]) in {norm(part) for part in address.split(",")}:
        city = ""
    query = ", ".join(part for part in (name, address, city) if part)
    return f"[Apple Maps](https://maps.apple.com/search?query={quote(query, safe='')})"


def failure(exc):
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        return f"HTTP {exc.response.status_code}"
    if isinstance(exc, requests.Timeout):
        return "request timed out"
    if isinstance(exc, requests.RequestException):
        return "request failed"
    return "unexpected response format"


def run(generate, filename):
    """Write the report even if a provider fails. Signal incomplete checks to CI."""
    destination = Path(filename)
    destination.unlink(missing_ok=True)
    try:
        cfg = load_config()
    except (OSError, ValueError) as exc:
        sys.exit(f"restaurants.yml — {exc}")
    body, failed = generate(cfg)
    destination.write_text(body + "\n", encoding="utf-8")
    print(body)
    sys.exit(1 if failed else 0)
