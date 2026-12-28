"""Draw the activity and stack cards of the profile README from live GitHub data.

Needs the gh CLI (with GH_TOKEN) and Chrome. Writes activity.png and stack.png to the given folder.
"""
import datetime, json, os, pathlib, shutil, subprocess, sys, tempfile

LOGIN = "DevModee"
HERE = pathlib.Path(__file__).parent.resolve()
OUT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "out").resolve()
CHROME = os.environ.get("CHROME") or shutil.which("google-chrome") or r"C:\Program Files\Google\Chrome\Application\chrome.exe"

QUERY = """{
 user(login:"%(login)s"){
  contributionsCollection{contributionCalendar{totalContributions weeks{contributionDays{date contributionCount contributionLevel}}}}
  repositories(ownerAffiliations:OWNER,privacy:PUBLIC,isFork:false,first:100){nodes{stargazerCount languages(first:10){edges{size node{name}}}}}
 }
 merged: search(query:"author:%(login)s is:pr is:merged is:public",type:ISSUE){issueCount}
}""" % {"login": LOGIN}

BASE = """<!doctype html><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600&family=Geist+Mono:wght@400;500&display=block" rel="stylesheet">
<style>
html,body{margin:0;background:transparent}
*{box-sizing:border-box}
.card{margin:6px;position:relative;width:1188px;height:%dpx;overflow:hidden;background:#0c0c0e;border-radius:22px;color:#f4f4f5;font-family:Geist,sans-serif}
.card::after{content:'';position:absolute;inset:0;border:1.5px solid #27272e;border-radius:22px;z-index:9}
p{margin:0;color:#9d9da6}
</style>"""

LEVEL = {"NONE": "#19191d", "FIRST_QUARTILE": "#3f3f47", "SECOND_QUARTILE": "#6c6c76",
         "THIRD_QUARTILE": "#a6a6b0", "FOURTH_QUARTILE": "#f4f4f5"}
SHADES = ["#f4f4f5", "#b9b9c2", "#86868f", "#5f5f68", "#46464e", "#303036"]


def fetch():
    raw = subprocess.run(["gh", "api", "graphql", "-f", "query=" + QUERY],
                         capture_output=True, check=True, encoding="utf-8").stdout
    data = json.loads(raw)["data"]
    repos = data["user"]["repositories"]["nodes"]
    langs = {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            langs[edge["node"]["name"]] = langs.get(edge["node"]["name"], 0) + edge["size"]
    calendar = data["user"]["contributionsCollection"]["contributionCalendar"]
    return {"total": calendar["totalContributions"], "weeks": calendar["weeks"],
            "merged": data["merged"]["issueCount"], "stars": sum(r["stargazerCount"] for r in repos),
            "langs": sorted(langs.items(), key=lambda kv: -kv[1])}


def longest_streak(weeks):
    best = run = 0
    for week in weeks:
        for day in week["contributionDays"]:
            run = run + 1 if day["contributionCount"] else 0
            best = max(best, run)
    return best


def activity(data):
    weeks = data["weeks"]
    figures = [(f'{data["total"]:,}', "contributions in a year"), (data["merged"], "public pull requests merged"),
               (f"{longest_streak(weeks)} days", "longest streak"), (data["stars"], "stars on public repos")]
    heads = "".join(f'<div><div style="font-size:46px;font-weight:600;letter-spacing:-.03em">{value}</div>'
                    f'<p style="font-size:19px;margin-top:2px">{label}</p></div>' for value, label in figures)
    cells, months, last = [], [], None
    for x, week in enumerate(weeks):
        first = datetime.date.fromisoformat(week["contributionDays"][0]["date"])
        if first.month != last and first.day <= 14 and x < len(weeks) - 2:
            months.append(f'<text x="{x * 21}" y="14">{first:%b}</text>')
            last = first.month
        for day in week["contributionDays"]:
            y = datetime.date.fromisoformat(day["date"]).isoweekday() % 7
            cells.append(f'<rect x="{x * 21}" y="{26 + y * 21}" width="17" height="17" rx="4" fill="{LEVEL[day["contributionLevel"]]}"/>')
    width = len(weeks) * 21 - 4
    return f"""<div class="card">
<div style="position:absolute;left:40px;right:40px;top:34px;display:flex;justify-content:space-between">{heads}</div>
<svg style="position:absolute;left:{(1188 - width) // 2}px;top:154px" width="{width}" height="170" font-family="Geist Mono" font-size="15" fill="#71717a">{''.join(months)}{''.join(cells)}</svg>
</div>"""


def stack(data):
    total = sum(size for _, size in data["langs"])
    parts = [(name, size * 100 / total) for name, size in data["langs"][:5]]
    parts.append(("Other", 100 - sum(share for _, share in parts)))
    bar = "".join(f'<div style="width:{share}%;background:{SHADES[i]}"></div>' for i, (_, share) in enumerate(parts))
    legend = "".join(f'<div style="display:flex;align-items:center;gap:9px"><i style="width:11px;height:11px;border-radius:3px;background:{SHADES[i]}"></i>'
                     f'{name} <span style="color:#71717a">{share:.0f}%</span></div>' for i, (name, share) in enumerate(parts))
    icons = json.loads((HERE / "icons.json").read_text(encoding="utf-8"))
    tools = "".join(f'<div style="display:flex;align-items:center;gap:14px">'
                    f'<svg width="28" height="28" viewBox="0 0 24 24" fill="#e4e4e7"><path d="{path}"/></svg><span>{name}</span></div>'
                    for name, path in icons)
    return f"""<div class="card"><div style="position:absolute;left:40px;right:40px;top:34px">
<p style="font-size:19px">Languages across public repositories</p>
<div style="display:flex;gap:3px;height:14px;border-radius:7px;overflow:hidden;margin-top:18px">{bar}</div>
<div style="display:flex;justify-content:space-between;margin-top:18px;font-size:19px">{legend}</div>
<div style="height:1px;background:#27272e;margin:30px 0"></div>
<div style="display:grid;grid-template-columns:repeat(5,1fr);row-gap:28px;font-size:21px">{tools}</div>
</div></div>"""


def render(name, height, body):
    png = OUT / f"{name}.png"
    png.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as work:
        page = pathlib.Path(work) / f"{name}.html"
        page.write_text(BASE % height + body, encoding="utf-8")
        flags = ["--no-sandbox"] if os.environ.get("CI") else []
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", *flags,
                        "--force-device-scale-factor=2", "--default-background-color=00000000",
                        "--virtual-time-budget=8000", f"--user-data-dir={work}/profile",
                        f"--window-size=1200,{height + 12}", f"--screenshot={png}", page.as_uri()],
                       check=True, capture_output=True, timeout=120)
    print(name, png.stat().st_size)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    data = fetch()
    if not data["total"] or not data["langs"]:
        sys.exit("GitHub returned no activity, keeping the previous images")
    print({k: data[k] for k in ("total", "merged", "stars")}, "streak", longest_streak(data["weeks"]))
    render("activity", 340, activity(data))
    render("stack", 350, stack(data))
