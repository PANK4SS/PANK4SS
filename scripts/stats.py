#!/usr/bin/env python3
"""Draw the profile cards (stats/*.svg) from the GitHub API.

Run every day by .github/workflows/stats.yml. By hand:
    GITHUB_TOKEN=$(gh auth token) python3 scripts/stats.py
The colour is the accent of the active theme, read from README.md.
If GitHub does not answer, nothing is written: the previous cards stay.
"""
import datetime as dt
import json
import os
import pathlib
import re
import urllib.request
from html import escape

ROOT = pathlib.Path(__file__).resolve().parent.parent
USER = "PANK4SS"
FONT = "font-family=\"'Segoe UI', Ubuntu, 'Helvetica Neue', sans-serif\""


def query(text, **variables):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": text, "variables": {"user": USER, **variables}}).encode(),
        {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "User-Agent": "profile-stats"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        answer = json.load(response)
    if answer.get("errors"):
        raise SystemExit(f"GitHub API: {answer['errors']}")
    return answer["data"]["user"]


def fetch():
    user = query("""query($user: String!) { user(login: $user) {
      followers { totalCount }
      contributionsCollection { contributionYears contributionCalendar { totalContributions } }
      repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
        totalCount
        nodes { stargazerCount languages(first: 20) { edges { size node { name color } } } }
      } } }""")
    days = {}
    for year in user["contributionsCollection"]["contributionYears"]:
        part = query("""query($user: String!, $from: DateTime!, $to: DateTime!) { user(login: $user) {
          contributionsCollection(from: $from, to: $to) { contributionCalendar {
            weeks { contributionDays { date contributionCount } } } } } }""",
                     **{"from": f"{year}-01-01T00:00:00Z", "to": f"{year}-12-31T23:59:59Z"})
        for week in part["contributionsCollection"]["contributionCalendar"]["weeks"]:
            for day in week["contributionDays"]:
                days[day["date"]] = day["contributionCount"]
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    return user, sorted((dt.date.fromisoformat(d), n) for d, n in days.items() if d <= today)


def streaks(days):
    """(current, longest), each (length, first day, last day). A day that is not over breaks nothing."""
    longest = run = (0, None, None)
    for index, (day, count) in enumerate(days):
        if count:
            run = (run[0] + 1, run[1] or day, day)
            longest = max(longest, run, key=lambda r: r[0])
        elif index < len(days) - 1:
            run = (0, None, None)
    return run, longest


def text(x, y, content, size, weight=400, anchor="start", opacity=1):
    return (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
            f'text-anchor="{anchor}" opacity="{opacity}">{escape(str(content))}</text>')


def card(name, width, height, title, body, accent):
    (ROOT / "stats").mkdir(exist_ok=True)
    (ROOT / "stats" / f"{name}.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}" fill="#{accent}" {FONT}>\n'
        + "\n".join(body) + "\n</svg>\n", encoding="utf-8")


def period(streak):
    if not streak[0]:
        return "no streak yet"
    first, last = (f"{d:%b} {d.day}" for d in streak[1:])
    return first if first == last else f"{first} - {last}"


def draw_streak(days, accent):
    current, longest = streaks(days)
    active = next((d for d, n in days if n), days[0][0])
    body = [
        f'<path d="M165 30V165M330 30V165" stroke="#{accent}" opacity=".35"/>',
        text(82, 90, f"{sum(n for _, n in days):,}", 28, 700, "middle"),
        text(82, 122, "Total Contributions", 14, 400, "middle"),
        text(82, 146, f"since {active:%b} {active.year}", 12, 400, "middle", .75),
        f'<circle cx="247" cy="80" r="40" fill="none" stroke="#{accent}" stroke-width="5"/>',
        text(247, 90, current[0], 28, 700, "middle"),
        text(247, 146, "Current Streak", 14, 700, "middle"),
        text(247, 168, period(current), 12, 400, "middle", .75),
        text(412, 90, longest[0], 28, 700, "middle"),
        text(412, 122, "Longest Streak", 14, 400, "middle"),
        text(412, 146, period(longest), 12, 400, "middle", .75),
    ]
    card("streak", 495, 195, "GitHub Streak", body, accent)


def draw_overview(user, days, accent):
    repositories = user["repositories"]
    year = user["contributionsCollection"]["contributionCalendar"]["totalContributions"]
    best = max(n for _, n in days)
    rows = [
        ("Contributions (last 12 months)", year),
        ("Active days", sum(1 for _, n in days if n)),
        ("Best day", best),
        ("Public repositories", repositories["totalCount"]),
        ("Stars earned", sum(r["stargazerCount"] for r in repositories["nodes"])),
        ("Followers", user["followers"]["totalCount"]),
    ]
    body = [text(25, 35, "GitHub Stats", 18, 700)]
    for index, (label, value) in enumerate(rows):
        y = 65 + index * 23
        body += [f'<circle cx="30" cy="{y - 5}" r="3"/>', text(44, y, label, 14),
                 text(470, y, f"{value:,}", 14, 700, "end")]
    card("overview", 495, 195, "GitHub Stats", body, accent)


def draw_languages(user, accent):
    sizes, colors = {}, {}
    for repository in user["repositories"]["nodes"]:
        for edge in repository["languages"]["edges"]:
            name = edge["node"]["name"]
            sizes[name] = sizes.get(name, 0) + edge["size"]
            colors[name] = edge["node"]["color"] or f"#{accent}"
    top = sorted(sizes.items(), key=lambda item: -item[1])[:8]
    total = sum(size for _, size in top) or 1
    body = [text(25, 35, "Top Languages", 18, 700),
            '<clipPath id="bar"><rect x="25" y="52" width="445" height="10" rx="5"/></clipPath>',
            '<g clip-path="url(#bar)">']
    x = 25.0
    for name, size in top:
        width = 445 * size / total
        body.append(f'<rect x="{x:.2f}" y="52" width="{width + .5:.2f}" height="10" fill="{colors[name]}"/>')
        x += width
    body.append("</g>")
    for index, (name, size) in enumerate(top):
        left, y = 25 + (index % 2) * 230, 92 + (index // 2) * 25
        body += [f'<circle cx="{left + 5}" cy="{y - 5}" r="5" fill="{colors[name]}"/>',
                 text(left + 18, y, f"{name} {100 * size / total:.1f}%", 14)]
    card("languages", 495, 195, "Top Languages", body, accent)


def draw_activity(days, accent):
    last = days[-31:]
    top = max(max(n for _, n in last), 1)
    left, right, high, low = 60, 1170, 70, 350
    points = [(left + i * (right - left) / (len(last) - 1), low - (low - high) * n / top)
              for i, (_, n) in enumerate(last)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    body = [text(600, 36, "Contribution Evolution", 20, 700, "middle")]
    for part in range(5):
        y = low - (low - high) * part / 4
        body += [f'<path d="M{left} {y}H{right}" stroke="#{accent}" opacity=".2" stroke-dasharray="3 5"/>',
                 text(left - 12, y + 4, round(top * part / 4), 13, 400, "end")]
    body += [f'<polygon points="{left},{low} {line} {right},{low}" opacity=".15"/>',
             f'<polyline points="{line}" fill="none" stroke="#{accent}" stroke-width="3" stroke-linejoin="round"/>']
    for index, ((x, y), (day, _)) in enumerate(zip(points, last)):
        body.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4"/>')
        if index % 3 == 0:
            body.append(text(f"{x:.1f}", low + 28, f"{day:%b} {day.day}", 13, 400, "middle"))
    card("activity", 1200, 400, "Contribution Evolution", body, accent)


def main():
    accent = re.search(r"accent #([0-9A-Fa-f]{6})", (ROOT / "README.md").read_text(encoding="utf-8")).group(1)
    user, days = fetch()
    draw_streak(days, accent)
    draw_overview(user, days, accent)
    draw_languages(user, accent)
    draw_activity(days, accent)


if __name__ == "__main__":
    main()
