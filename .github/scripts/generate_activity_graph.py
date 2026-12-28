#!/usr/bin/env python3
"""Build a GitHub contribution heatmap SVG from the authenticated user's calendar."""
import datetime as dt
import json
import os
import urllib.request
from pathlib import Path

TOKEN = os.environ["GH_ACTIVITY_TOKEN"]
LOGIN = os.environ.get("GITHUB_LOGIN", "ciph0x01")
OUT = Path("assets/github-activity.svg")

today = dt.date.today()
start = today - dt.timedelta(days=364)
query = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            weekday
          }
        }
      }
    }
  }
}
"""
payload = {
    "query": query,
    "variables": {
        "login": LOGIN,
        "from": f"{start.isoformat()}T00:00:00Z",
        "to": f"{today.isoformat()}T23:59:59Z",
    },
}
request = urllib.request.Request(
    "https://api.github.com/graphql",
    data=json.dumps(payload).encode(),
    headers={
        "Authorization": f"Bearer {TOKEN}",
        "Content-Type": "application/json",
        "User-Agent": "github-profile-activity-graph",
    },
)
with urllib.request.urlopen(request, timeout=30) as response:
    result = json.load(response)

if result.get("errors"):
    raise RuntimeError("GitHub GraphQL error: " + json.dumps(result["errors"]))
user = result.get("data", {}).get("user")
if not user:
    raise RuntimeError(f"GitHub user {LOGIN!r} was not returned")

calendar = user["contributionsCollection"]["contributionCalendar"]
days = [
    day
    for week in calendar["weeks"]
    for day in week["contributionDays"]
]
counts = {dt.date.fromisoformat(day["date"]): day["contributionCount"] for day in days}

# GitHub-style streak semantics: if today is empty, a streak may continue from yesterday.
current = 0
cursor = today if counts.get(today, 0) else today - dt.timedelta(days=1)
while counts.get(cursor, 0) > 0:
    current += 1
    cursor -= dt.timedelta(days=1)

longest = 0
run = 0
for day in sorted(counts):
    if counts[day] > 0:
        run += 1
        longest = max(longest, run)
    else:
        run = 0

weeks = calendar["weeks"]
cell = 11
gap = 3
left = 38
top = 34
width = left + len(weeks) * (cell + gap) + 10
height = top + 7 * (cell + gap) + 36
palette = ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"]

def level(value):
    if value <= 0:
        return 0
    if value == 1:
        return 1
    if value <= 3:
        return 2
    if value <= 6:
        return 3
    return 4

parts = [
    f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="GitHub contribution activity for {LOGIN} over the last year">',
    '<rect width="100%" height="100%" rx="10" fill="#0d1117"/>',
    f'<text x="{left}" y="19" fill="#e6edf3" font-family="Arial, sans-serif" font-size="12" font-weight="600">{LOGIN} · CONTRIBUTION ACTIVITY</text>',
]
for label, weekday in [("Mon", 1), ("Wed", 3), ("Fri", 5)]:
    y = top + weekday * (cell + gap) + 9
    parts.append(f'<text x="3" y="{y}" fill="#8b949e" font-family="Arial, sans-serif" font-size="9">{label}</text>')

for x, week in enumerate(weeks):
    for day in week["contributionDays"]:
        date = dt.date.fromisoformat(day["date"])
        weekday = date.weekday()
        value = day["contributionCount"]
        x_pos = left + x * (cell + gap)
        y_pos = top + weekday * (cell + gap)
        fill = palette[level(value)]
        parts.append(
            f'<rect x="{x_pos}" y="{y_pos}" width="{cell}" height="{cell}" rx="2" fill="{fill}">'
            f'<title>{date.isoformat()}: {value} contributions</title></rect>'
        )

stats_y = top + 7 * (cell + gap) + 21
total = calendar["totalContributions"]
parts.append(
    f'<text x="{left}" y="{stats_y}" fill="#e6edf3" font-family="Arial, sans-serif" font-size="11">'
    f'<tspan font-weight="700">{total:,}</tspan><tspan fill="#8b949e"> contributions in the last year</tspan>'
    f'<tspan dx="18" font-weight="700">{current}</tspan><tspan fill="#8b949e"> day current streak</tspan>'
    f'<tspan dx="18" font-weight="700">{longest}</tspan><tspan fill="#8b949e"> day longest streak</tspan></text>'
)
parts.append('</svg>')
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text("\n".join(parts), encoding="utf-8")
print(f"Wrote {OUT} ({total} contributions, current streak {current}, longest streak {longest})")
