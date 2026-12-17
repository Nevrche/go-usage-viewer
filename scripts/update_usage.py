#!/usr/bin/env python3
"""Fetch one OpenCode service account's usage and write docs/usage.json.

Runs in GitHub Actions with OC_MONITOR_KEY set as an encrypted repository secret.
The key is never written to disk or printed.
"""

import csv
import io
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

BUYER_ID = os.environ.get(
    "BUYER_ID", "svcacct_463997fe-7190-4a01-a0c3-777cfafe0ab9"
).strip()
TOKEN = os.environ.get("OC_MONITOR_KEY", "").strip()

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_PATH = os.path.join(os.path.dirname(HERE), "docs", "usage.json")

WEEKLY_LIMIT_USD = 30.0  # Go: weekly meter = 50% of the $60 monthly meter
CAP_PERCENT = 50.0
GRACE_PERCENT = 55.0

# Console -> Go -> Included models -> Go monthly usage limit (captured 2026-12-14).
GO_LIMITS = {
    "kimi-k3": 15,
    "gemini-4-argon": 15,
    "qwen3.8-max": 15,
    "grok-4.7": 15,
    "glm-5.4": 15,
    "qwen4-max": 15,
    "kimi-k3.1-pro": 60,
    "minimax-m4": 15,
    "deepseek-v4-pro": 15,
    "step-5": 60,
    "gpt-5.6-luna": 15,
    "glm-5.3": 200,
    "hy4": 60,
    "minimax-m3": 60,
    "mimo-v2.6-pro": 15,
    "claude-haiku-5-5": 15,
    "minimax-m3.1-flash": 20,
    "gpt-6-luna": 15,
    "qwen3.7-plus": 60,
    "qwen3.8-flash": 30,
    "glm-5.3-flash": 60,
    "longcat-2.5": 60,
    "mimo-v2.6-flash": 60,
    "deepseek-v4.1-flash": 100,
    "deepseek-v4.1-flash-fast": 20,
    "muse-spark-1.2-contributor": 60,
    "muse-spark-1.3-contributor": 60,
    "hy4-flash": 100,
    # Decision and embedding models: on Go their monthly limit matches the plan price.
    "gemini-decision-1": 10,
    "gpt-6-luna-decision": 10,
    "jev-1.14": 10,
    "gemini-embedding-2": 10,
    "qwen3-embedding-8b": 10,
    "text-embedding-3-small": 10,
}
FREE_MODELS = {
    "beam-contributor",
    "iceman-contributor-free",
    "muse-ember-1.1-free",
    "subq-savant-1.4-free",
}


def iso_z(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def fetch_export() -> str:
    if not TOKEN:
        raise RuntimeError("OC_MONITOR_KEY is not set")
    query = urllib.parse.urlencode({"range": "7d", "user_id": BUYER_ID})
    url = f"https://opencode.ai/console/api/v2/usage/export?{query}"
    request = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "text/csv",
            "User-Agent": "opencode-go-usage-dashboard/1.0",
        },
    )
    with urllib.request.urlopen(request, timeout=45) as response:
        return response.read().decode("utf-8-sig")


def main() -> int:
    now = datetime.now(timezone.utc)
    today = now.date()
    week_start_date = today - timedelta(days=today.weekday())
    week_start = datetime.combine(week_start_date, datetime.min.time(), tzinfo=timezone.utc)
    reset_at = week_start + timedelta(days=7)

    raw = fetch_export()
    if not raw.startswith("day,"):
        raise RuntimeError("Unexpected response from usage export (not CSV)")

    daily = {}
    models = {}
    unknown = set()
    total_fraction = 0.0
    total_requests = 0
    total_list_cost = 0.0

    for row in csv.DictReader(io.StringIO(raw)):
        day = (row.get("day") or "").strip()
        if not day or day < week_start_date.isoformat():
            continue
        if (row.get("provider") or "").strip() != "opencode-go":
            continue
        model = (row.get("model") or "").strip()
        if model in FREE_MODELS:
            continue
        try:
            cost = float(row.get("cost_usd") or 0)
            requests = int(float(row.get("requests") or 0))
        except ValueError:
            continue
        limit = GO_LIMITS.get(model)
        if limit is None:
            if cost > 0:
                unknown.add(model)
            continue

        fraction = cost / limit
        total_fraction += fraction
        total_requests += requests
        total_list_cost += cost

        d = daily.setdefault(day, {"fraction": 0.0, "requests": 0, "list_cost": 0.0})
        d["fraction"] += fraction
        d["requests"] += requests
        d["list_cost"] += cost

        m = models.setdefault(model, {"percent": 0.0, "requests": 0, "list_cost": 0.0})
        m["percent"] += fraction * 200.0
        m["requests"] += requests
        m["list_cost"] += cost

    weekly_percent = total_fraction * 200.0
    if weekly_percent <= CAP_PERCENT:
        status = "ok"
    elif weekly_percent <= GRACE_PERCENT:
        status = "grace"
    else:
        status = "violation"

    daily_out = []
    for i in range(7):
        d = week_start_date + timedelta(days=i)
        key = d.isoformat()
        rec = daily.get(key)
        daily_out.append(
            {
                "day": key,
                "future": d > today,
                "percent": round((rec["fraction"] * 200.0) if rec else 0.0, 3),
                "requests": rec["requests"] if rec else 0,
                "list_cost": round(rec["list_cost"] if rec else 0.0, 6),
            }
        )

    models_out = [
        {
            "model": name,
            "percent": round(value["percent"], 3),
            "requests": value["requests"],
            "list_cost": round(value["list_cost"], 6),
        }
        for name, value in sorted(
            models.items(), key=lambda item: item[1]["percent"], reverse=True
        )
    ]

    data = {
        "generated_at": iso_z(now),
        "buyer_label": "Your buyer API key",
        "week_start": week_start_date.isoformat(),
        "weekly_reset_at": iso_z(reset_at),
        "weekly_percent": round(weekly_percent, 2),
        "cap_percent": CAP_PERCENT,
        "grace_percent": GRACE_PERCENT,
        "status": status,
        "requests": total_requests,
        "list_cost_week": round(total_list_cost, 6),
        "weekly_limit_usd": WEEKLY_LIMIT_USD,
        "meter_used_usd": round(weekly_percent / 100.0 * WEEKLY_LIMIT_USD, 4),
        "daily": daily_out,
        "models": models_out,
        "warnings": (
            [f"Model not in the limit table, not counted: {m}" for m in sorted(unknown)]
            if unknown
            else []
        ),
    }

    # Keep the previous timestamp when nothing changed, so the publisher does not
    # commit an identical snapshot every 15 minutes.
    try:
        with open(OUT_PATH, "r", encoding="utf-8") as fh:
            previous = json.load(fh)
        if isinstance(previous, dict):
            previous_sig = {k: v for k, v in previous.items() if k != "generated_at"}
            current_sig = {k: v for k, v in data.items() if k != "generated_at"}
            if previous_sig == current_sig and previous.get("generated_at"):
                data["generated_at"] = previous["generated_at"]
    except (FileNotFoundError, json.JSONDecodeError):
        pass

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    tmp = OUT_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")
    os.replace(tmp, OUT_PATH)

    print(
        f"Wrote {OUT_PATH}: {weekly_percent:.2f}% of weekly meter, "
        f"{total_requests} requests since {week_start_date} UTC, status={status}"
    )
    if unknown:
        print("Unknown models skipped: " + ", ".join(sorted(unknown)), file=sys.stderr)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"update_usage.py failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
