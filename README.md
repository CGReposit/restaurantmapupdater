# Apple Maps restaurant guide updater

Keep an Amsterdam restaurant Guide up to date. The quarterly review checks your saved places for closures, moves and name changes. An optional web search suggests recent and upcoming openings.

Each item that needs attention has a checkbox and an **Apple Maps** search link. Confirm the location in Maps, edit your Guide there, then update [restaurants.yml](restaurants.yml) so the next check uses your changes.

> **Privacy** · In a public repository, anyone can read your list, Actions summaries and issues. Keep private lists in a private repository or run locally. Store keys in Actions secrets.

## Try it without API keys

1. Edit [restaurants.yml](restaurants.yml). Keep the city and criteria. Replace the commented example under `restaurants:` with your own entries, like the fictional examples below.
2. Open **Actions → Restaurant guide review → Run workflow** on `main`. Leave **preview** selected.
3. Open the run summary to try the links. Preview validates the list without contacting Google or Anthropic.

```yaml
restaurants:
  - name: "Example Café"
    address: "Example Street 1, Amsterdam"
  - name: "Example Kitchen"
```

Only `name` is required per restaurant. Use a distinct address for each branch. The first live check suggests a Google `place_id`. Verify the name and address before copying it into the entry alongside `name`. Unconfirmed matches stay on the checklist.

## Enable live checks

Go to **Settings → Secrets and variables → Actions**. Add the secrets for the checks you want. Both providers can charge for requests.

| Repository secret | Used for |
| --- | --- |
| `GOOGLE_MAPS_API_KEY` | Required for saved places. Enable [Places API (New)](https://developers.google.com/maps/documentation/places/web-service/overview) in Google Cloud. |
| `ANTHROPIC_API_KEY` | Optional [web search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool). Sends the city, criteria and saved names to Claude to look for openings in the last six months or coming soon. |

The default model is `claude-sonnet-5-5`. Override it with the Actions **variable** `CLAUDE_MODEL` if needed.

| Run mode | Uses configured APIs | Where to read the report |
| --- | --- | --- |
| **preview** (default) | No | Actions summary with map links |
| **check** | Yes | Actions summary |
| **publish** | Yes | Actions summary and a GitHub issue |

Use **check** before publishing. The [workflow](.github/workflows/restaurant-review.yml) also runs in publish mode at 07:17 UTC on 1 January, April, July and October. Issue creation requires Issues to be enabled and at least one API key. Watch issues to receive notifications. GitHub can [disable schedules after 60 days of inactivity](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows) in public repositories. Check **Actions** if a report is overdue.

## Read the checklist

- **Saved places** counts unchanged listings, entries needing review and failed checks separately. A move triggers one extra lookup for the next address. Verify a closure before removing a place.
- **New openings** links to sources returned by web search. Check the article and opening date yourself. Existing names and duplicate suggestions are filtered out.
- **Incomplete report** means at least one check failed. The run flags the failure and keeps the available findings. Correct the configuration or retry with **check**.

## Run locally

From the repository root with Python 3.12, run the following commands.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/report.py --preview
python -m unittest discover -s tests -v
```

Set the same keys as environment variables for live checks, then run `python scripts/report.py`. Both modes write `report.md`. The standalone commands `python scripts/check_places.py` and `python scripts/find_new.py` write `report_places.md` and `report_new.md` respectively. The tests use simulated responses.
