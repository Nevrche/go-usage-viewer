# OpenCode Go - buyer usage dashboard

A static GitHub Pages dashboard that shows **only the buyer's** weekly OpenCode Go usage.

A scheduled GitHub Action runs every 15 minutes, calls the OpenCode usage export API for the
buyer service account, converts list cost into the weighted weekly Go meter, writes
`docs/usage.json`, and deploys `docs/` to GitHub Pages.

```
GitHub Actions (every 15 min)
  -> GET /console/api/v2/usage/export?range=7d&user_id=svcacct_463997fe-...
     (Bearer token from encrypted secret OC_MONITOR_KEY)
  -> scripts/update_usage.py -> docs/usage.json
  -> actions/deploy-pages -> https://<owner>.github.io/<repo>/
```

- The monitor key lives only in the repository's encrypted Actions secret.
- The published page contains only the buyer's aggregated usage, not tokens or costs of the owner.
- The page is `noindex`; treat the URL as private-ish (anyone with the link can view buyer usage).

## Setup (already done for this repo)

1. Create the repository and push this folder.
2. Add the secret:
   `gh secret set OC_MONITOR_KEY --repo <owner>/<repo>` and paste the monitor key.
3. Enable Pages with GitHub Actions as the source:
   `gh api --method POST repos/<owner>/<repo>/pages -f build_type=workflow`
4. Run the workflow once:
   `gh workflow run update-usage.yml --repo <owner>/<repo>`

Local test (writes `docs/usage.json`):

```powershell
$env:OC_MONITOR_KEY = (Get-Content C:\Users\Server\funpay\monitor-api-key.txt | Where-Object {$_ -match '^oc_sk_'}).Trim()
python scripts\update_usage.py
```

## How the percentage is calculated

OpenCode Go meters usage in "meter dollars" weighted by model. The export's `cost_usd` is list
cost, not meter dollars.

```
monthly_fraction = cost_usd / model_go_monthly_limit
weekly_percent   = monthly_fraction * 200
```

because the weekly limit is 50% of the monthly allowance. The model limits are in
`scripts/update_usage.py` (Console -> Go -> Included models, captured 2026-12-14). Update the
table if OpenCode changes limits or adds models.

Status thresholds: <= 50% OK, 50-55% one-time grace, > 55% violation.

## Creating an API key

### Buyer key (what this dashboard tracks)

The dashboard is tied to the **buyer** service account:

`svcacct_463997fe-7190-4a01-a0c3-777cfafe0ab9`

Only the workspace owner/admin can open service accounts:

1. Sign in at https://opencode.ai/console
2. **Settings -> Service accounts -> buyer**
3. **Add credential** (or Add API Key)
4. Permissions: **Models only**
5. Expiration: **30 days** (or 1/7/30/custom)
6. Create and copy the key once. It starts with `oc_sk_...`
7. Use that key in your coding client. Do not put it in a browser page or share it.

Use the Go base URL `https://opencode.ai/inference/go`.
OpenAI-compatible base: `https://opencode.ai/inference/go/openai/v1`.
Anthropic-compatible base: `https://opencode.ai/inference/go/anthropic`.

### Personal API key (owner only)

1. Open https://opencode.ai/console/account
2. **Personal API keys -> Add API key**
3. Pick workspace, name, expiration, permissions (Models: Request; add Usage: Read only if needed)
4. Copy the key once.

**Important:** a personal API key acts as the member and its usage merges with the owner's
member usage. It is **not** separated on this dashboard. Only a **service account** key gets its
own usage rows.

## Files

- `docs/index.html` - dashboard page
- `docs/usage.json` - generated snapshot (placeholder in git until first workflow run)
- `scripts/update_usage.py` - export fetch + weighted meter calculation
- `.github/workflows/update-usage.yml` - scheduled refresh + Pages deploy
