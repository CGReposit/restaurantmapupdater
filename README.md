# Apple Map updater app

Every 3 months a GitHub Action checks the restaurants in `restaurants.yml`
(closed? moved? gone?) and scans for new openings, then opens a GitHub Issue
with what to change in your Apple Maps Guide.

Apple has no public API to edit Guides, so the last step (editing the Guide in
the Maps app) is manual; it should take a few minutes.

## Setup
1. Put your places in `restaurants.yml`.
2. In the repo go to Settings > Secrets and variables > Actions and add:
   - `GOOGLE_MAPS_API_KEY` (Places API (New) enabled) - required
   - `ANTHROPIC_API_KEY` - optional, enables the new-openings scan
3. Run it once from the Actions tab (workflow_dispatch) to test.
4. Turn on GitHub notifications for issues to get the quarterly report.
