#!/usr/bin/env python3
"""Generate a contribution heatmap from GitHub's public profile calendar.

No API token is used. Only the anonymized contribution counts exposed on the
public profile are read; private repository names and activity are never fetched.
"""
import datetime as dt
from html.parser import HTMLParser
import os
import re
from pathlib import Path
import urllib.error
import urllib.request

LOGIN = os.environ.get("GITHUB_LOGIN", "ciph0x01")
OUT = Path("assets/github-activity.svg")
today = dt.datetime.now(dt.timezone.utc).date()
start = today - dt.timedelta(days=364)


class ContributionParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.days = {}
        self.cell_count = None

    def handle_starttag(self, tag, attrs):
        item = dict(attrs)
        tag = tag.lower()
        if tag == "td":
            label = item.get("aria-label", "")
            match = re.search(r"(\\d[\\d,]*)\\s+contributions?", label)
            self.cell_count = int(match.group(1).replace(",", "")) if match else None
            return
        if tag != "rect":
            return
        date_text = item.get("data-date")
        count_text = item.get("data-count")
        if count_text is None:
            count_text = self.cell_count
        if not date_text or count_text is None:
            return
        try:
            day = dt.date.fromisoformat(date_text)
            count = int(count_text)
        except (TypeError, ValueError):
            return
        self.days[day] = max(0, count)

    def handle_endtag(self, tag):
        if tag.lower() == "td":
            self.cell_count = None


url = (
    f"https://github.com/users/{LOGIN}/contributions"
    f"?from={start.isoformat()}&to={today.isoformat()}"
)
request = urllib.request.Request(
    url,
    headers={
        "User-Agent": "Mozilla/5.0 (compatible; profile-activity-graph/1.0)",
        "Accept": "text/html",
    },
)
try:
    with urllib.request.urlopen(request, timeout=30) as response:
        html = response.read().decode("utf-8", errors="replace")
except (urllib.error.URLError, TimeoutError) as exc:
    raise SystemExit(f"Could not retrieve the public GitHub contribution calendar: {exc}")

parser = ContributionParser()
parser.feed(html)
if not parser.days:
    raise SystemExit(
        "GitHub's public contribution calendar did not contain the expected "
        "data-date/data-count elements; refusing to publish an empty graph."
    )

# Lay out complete Sunday-to-Saturday columns around the requested 365-day range.
first_sunday = start - dt.timedelta(days=(start.weekday() + 1) % 7)
last_saturday = today + dt.timedelta(days=(5 - today.weekday()) % 7 + 1)
weeks = []
cursor = first_sunday
while cursor <= last_saturday:
    weeks.append([cursor + dt.timedelta(days=i) for i in range(7)])
    cursor += dt.timedelta(days=7)

counts = {day: parser.days.get(day, 0) for week in weeks for day in week}
total = sum(parser.days.values())

current_streak = 0
cursor = today if counts.get(today, 0) else today - dt.timedelta(days=1)
while counts.get(cursor, 0) > 0:
    current_streak += 1
    cursor -= dt.timedelta(days=1)

longest_streak = 0
run = 0
for day in sorted(counts):
    if counts[day] > 0:
        run += 1
        longest_streak = max(longest_streak, run)
    else:
        run = 0

cell, gap = 11, 3
left, top = 38, 34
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
    f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="Public GitHub contribution activity for {LOGIN} over the last year">',
    '<rect width="100%" height="100%" rx="10" fill="#0d1117"/>',
    f'<text x="{left}" y="19" fill="#e6edf3" font-family="Arial, sans-serif" font-size="12" font-weight="600">{LOGIN} · CONTRIBUTION ACTIVITY</text>',
]
for label, weekday in [("Mon", 1), ("Wed", 3), ("Fri", 5)]:
    y = top + weekday * (cell + gap) + 9
    parts.append(
        f'<text x="3" y="{y}" fill="#8b949e" font-family="Arial, sans-serif" font-size="9">{label}</text>'
    )

for x, week in enumerate(weeks):
    for day in week:
        value = counts.get(day, 0)
        y_pos = top + day.weekday() * (cell + gap)
        x_pos = left + x * (cell + gap)
        # Keep cells outside the requested 365-day window visually empty.
        in_range = start <= day <= today
        fill = palette[level(value)] if in_range else "#0d1117"
        parts.append(
            f'<rect x="{x_pos}" y="{y_pos}" width="{cell}" height="{cell}" rx="2" fill="{fill}">'
            f'<title>{day.isoformat()}: {value if in_range else 0} contributions</title></rect>'
        )

stats_y = top + 7 * (cell + gap) + 21
parts.append(
    f'<text x="{left}" y="{stats_y}" fill="#e6edf3" font-family="Arial, sans-serif" font-size="11">'
    f'<tspan font-weight="700">{total:,}</tspan><tspan fill="#8b949e"> public contributions in the last year</tspan>'
    f'<tspan dx="18" font-weight="700">{current_streak}</tspan><tspan fill="#8b949e"> day current streak</tspan>'
    f'<tspan dx="18" font-weight="700">{longest_streak}</tspan><tspan fill="#8b949e"> day longest streak</tspan></text>'
)
parts.append("</svg>")

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text("\n".join(parts), encoding="utf-8")
print(
    f"Wrote {OUT}: {total} public contributions; "
    f"current streak {current_streak}; longest streak {longest_streak}"
)
