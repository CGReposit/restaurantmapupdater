"""Ask Claude (with web search) for new restaurant openings that fit your criteria.

Optional. Needs env var ANTHROPIC_API_KEY. Skips quietly if it is not set.
Writes findings to report_new.md.
"""
import json
import os
import re
import requests
import yaml

KEY = os.environ.get("ANTHROPIC_API_KEY")
MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5")


def main():
    if not KEY:
        open("report_new.md", "w").write("## New openings\n\nSkipped (no ANTHROPIC_API_KEY set).\n")
        return
    cfg = yaml.safe_load(open("restaurants.yml"))
    known = [r["name"] for r in cfg.get("restaurants") or []]
    prompt = (
        f"Search the web for restaurants in {cfg['city']} that opened in the last 6 months, "
        f"or are about to open, and fit these criteria: {cfg['criteria']}\n"
        f"Already on my list (skip these): {', '.join(known) or 'none'}.\n"
        "Only include places you found a source for. Reply with ONLY a JSON array, "
        'each item: {"name":..., "address":..., "why":..., "source_url":...}. '
        "Return [] if nothing solid turns up."
    )
    r = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": MODEL,
            "max_tokens": 2000,
            "tools": [{"type": "web_search_20250305", "name": "web_search", "max_uses": 6}],
            "messages": [{"role": "user", "content": prompt}],
        },
        timeout=180,
    )
    r.raise_for_status()
    text = "".join(b.get("text", "") for b in r.json()["content"] if b["type"] == "text")
    items = []
    m = re.search(r"\[.*\]", text, re.S)
    if m:
        try:
            items = json.loads(m.group(0))
        except json.JSONDecodeError:
            pass
    out = ["## New openings (candidates, please verify)", ""]
    if items:
        for i in items:
            out.append(f"- **{i.get('name')}** ({i.get('address', '?')}): {i.get('why', '')} [{i.get('source_url', 'source')}]({i.get('source_url', '')})")
    else:
        out.append("Nothing new found this round.")
    open("report_new.md", "w").write("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
