# OpenCode Go - buyer usage dashboard

A GitHub Pages dashboard that shows **only the buyer's** weekly OpenCode Go usage.

Live page: https://nevrche.github.io/go-usage-viewer/

## How it works

GitHub Pages is static, and the OpenCode API only allows browser CORS from
`https://opencode.ai`. So a web page cannot safely call OpenCode with an API key directly.
Instead:

```
Windows scheduled task (every 15 min)
  -> scripts/update_usage.py
     -> GET /console/api/v2/usage/export?range=7d&user_id=svcacct_463997fe-...
        (Bearer token from C:\Users\Server\funpay\monitor-api-key.txt)
     -> weighted weekly meter calculation
     -> docs/usage.json
  -> git commit + push to main
  -> GitHub Pages rebuilds https://nevrche.github.io/go-usage-viewer/
```

- The monitor key stays on the Windows host and is never committed to the repository.
- The published page contains only the buyer's aggregated usage, not the owner's usage.
- The page is `noindex`; treat the URL as private-ish (anyone with the link can view buyer usage).
- Updates happen only when the numbers change; the page auto-refreshes every 60 seconds.

## Setup

1. The repo is already connected to GitHub Pages (branch `main`, folder `/docs`).
2. The publisher is already installed on this host as the scheduled task
   **OpenCodeGoUsageDashboard** (every 15 minutes, runs `publish.ps1`).
3. Test it manually:
   `C:\Users\Server\funpay\usage-site\publish.ps1`
4. Check the log:
   `C:\Users\Server\funpay\usage-site\publish.log`

The task runs as the logged-in `Server` account. If the host reboots into a logged-out
session, the task will not run until that user logs on again.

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
7. Use that key in the coding client. Do not put it in a browser page or share it.

Go base URL: `https://opencode.ai/inference/go`
OpenAI-compatible: `https://opencode.ai/inference/go/openai/v1`
Anthropic-compatible: `https://opencode.ai/inference/go/anthropic`

### Personal API key (owner only)

1. Open https://opencode.ai/console/account
2. **Personal API keys -> Add API key**
3. Pick workspace, name, expiration, permissions (Models: Request; add Usage: Read only if needed)
4. Copy the key once.

**Important:** a personal API key acts as the member and its usage merges with the owner's
member usage. It is **not** separated on this dashboard. Only a **service account** key gets
its own usage rows.

## Why the page does not ask for the buyer's key

The buyer's key can call models, but it cannot read the workspace usage export. Only a key with
`Usage: Read` (owner/admin or a service account with that scope) can. Putting such a key in a
static page would expose it to every visitor. The publisher keeps it on the server and exposes
only the already-aggregated buyer row.

## Files

- `docs/index.html` - dashboard page
- `docs/usage.json` - generated snapshot
- `scripts/update_usage.py` - export fetch + weighted meter calculation
- `publish.ps1` - refresh, commit, push
