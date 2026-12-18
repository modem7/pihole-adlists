#!/usr/bin/env python3
"""Check that every list is alive, and measure what each one adds.

Exit status 1 means a list is unreachable or empty. Lists with no update in a
year, or whose upstream repository is archived, are reported but do not fail.
"""

import argparse
import concurrent.futures
import datetime
import email.utils
import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.request
from urllib.parse import quote, urlsplit

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import sync  # noqa: E402

STALE_DAYS = 365
AGENT = {"User-Agent": "pihole-adlists-health-check"}
DOMAIN = re.compile(r"^(?=.{1,253}$)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.)+[a-z0-9-]{2,63}$")
ADDRESS = re.compile(r"^(?:\d{1,3}(?:\.\d{1,3}){3}|[0-9a-f]*:[0-9a-f:]*(?:%\w+)?)$")
HOSTS_NOISE = {"localhost.localdomain", "broadcasthost"}
STATS_START, STATS_END = "<!-- stats:start -->", "<!-- stats:end -->"


def parse_domains(text):
    """Domains in a hosts file, a plain domain list or ||domain^ rules."""
    found = set()
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip().lower()
        if not line or line[0] in "!;[":
            continue
        if line.startswith("||"):
            names = [line[2:].split("^", 1)[0]]
        else:
            names = line.split()
            if len(names) > 1:
                names = names[1:] if ADDRESS.match(names[0]) else []
        for name in names:
            name = name.rstrip(".")
            if DOMAIN.match(name) and not ADDRESS.match(name) and name not in HOSTS_NOISE:
                found.add(name)
    return found


def stats(domains):
    """{url: (domains in list, domains in no other list)} for {url: set}."""
    seen = {}
    for url, names in domains.items():
        for name in names:
            seen[name] = None if name in seen else url
    unique = dict.fromkeys(domains, 0)
    for url in seen.values():
        if url is not None:
            unique[url] += 1
    return {url: (len(names), unique[url]) for url, names in domains.items()}


def fetch(url, headers=None):
    request = urllib.request.Request(url, headers={**AGENT, **(headers or {})})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read(), response.headers


def github(path):
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return json.loads(fetch("https://api.github.com/" + path, headers)[0])


def last_update(url, headers):
    """When the list last changed, or None if the source does not say."""
    parts = urlsplit(url)
    try:
        if parts.netloc == "raw.githubusercontent.com":
            owner, repo, branch, path = parts.path.lstrip("/").split("/", 3)
            commits = github(f"repos/{owner}/{repo}/commits?sha={branch}&per_page=1&path={quote(path)}")
            return parse_date(commits[0]["commit"]["committer"]["date"])
        if parts.netloc == "gitlab.com":
            project, path = parts.path.lstrip("/").split("/raw/", 1)
            branch, path = path.split("/", 1)
            commits = json.loads(fetch(
                f"https://gitlab.com/api/v4/projects/{quote(project, safe='')}/repository/commits"
                f"?ref_name={branch}&per_page=1&path={quote(path)}")[0])
            return parse_date(commits[0]["committed_date"])
        stamp = headers.get("Last-Modified")
        return email.utils.parsedate_to_datetime(stamp) if stamp else None
    except (OSError, ValueError, KeyError, IndexError):
        return None


def parse_date(text):
    return datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))


def archived(upstream):
    parts = urlsplit(upstream)
    if parts.netloc != "github.com":
        return False
    try:
        return bool(github("repos/" + parts.path.strip("/")).get("archived"))
    except (OSError, ValueError):
        return False


def reviewed_recently(entry, now):
    """A person has looked at this list's staleness warnings within the last year."""
    try:
        reviewed = datetime.date.fromisoformat(entry.get("reviewed", ""))
    except ValueError:
        return False
    return (now.date() - reviewed).days <= STALE_DAYS


def check(entry, now):
    """Returns (problems, warnings, domains)."""
    url = entry["url"]
    for attempt in (1, 2, 3):
        try:
            body, headers = fetch(url)
            break
        except (OSError, ValueError) as error:
            if attempt == 3:
                return [f"unreachable: {getattr(error, 'reason', error)}"], [], set()
    domains = parse_domains(body.decode("utf-8", "replace"))
    if not domains:
        return ["empty: no domains found"], [], domains
    if reviewed_recently(entry, now):
        return [], [], domains
    warnings = []
    updated = last_update(url, headers)
    if updated is None:
        warnings.append("last update unknown")
    elif (now - updated).days > STALE_DAYS:
        warnings.append(f"no update since {updated:%Y-%m-%d}")
    if archived(entry.get("upstream", "")):
        warnings.append("upstream repository is archived")
    return [], warnings, domains


def check_all(entries):
    now = datetime.datetime.now(datetime.timezone.utc)
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        results = pool.map(lambda e: check(e, now), entries)
        return {entry["url"]: result for entry, result in zip(entries, results)}


def report(results):
    """Markdown report, empty when there is nothing to say."""
    sections = []
    for index, title in ((0, "Broken (unreachable or empty)"), (1, "Warnings")):
        lines = [f"- {url}: {'; '.join(found[index])}" for url, found in results.items() if found[index]]
        if lines:
            sections.append(f"## {title}\n\n" + "\n".join(lines) + "\n")
    return "\n".join(sections)


def stats_table(entries, results):
    standard = [e for e in entries if "standard" in e["profiles"]]
    domains = {e["url"]: results[e["url"]][2] for e in standard}
    counts = stats(domains)
    total = len(set().union(*domains.values()))
    today = datetime.date.today().isoformat()
    lines = [f"Measured {today}: {len(standard)} lists, {total:,} distinct domains in the standard profile. "
             "*Only here* counts domains that no other list in the profile has.", "",
             "| List | Category | Domains | Only here | False positive risk |",
             "|---|---|---:|---:|---|"]
    for e in sorted(standard, key=lambda e: (sync.CATEGORIES.index(e["category"]), e["name"].lower())):
        size, unique = counts[e["url"]]
        lines.append(f"| [{e['name']}]({e['url']}) | {e['category']} | {size:,} | {unique:,} | {e['fp_risk']} |")
    return "\n".join(lines) + "\n"


def replace_between_markers(text, table):
    start, end = text.find(STATS_START), text.find(STATS_END)
    if start < 0 or end < start:
        raise SystemExit(f"README needs {STATS_START} and {STATS_END}")
    return f"{text[:start]}{STATS_START}\n{table}{text[end:]}"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--report", type=pathlib.Path, help="write the Markdown report here")
    parser.add_argument("--update-readme", action="store_true", help="rewrite the stats table in README.md")
    args = parser.parse_args(argv)
    entries = sync.load_catalogue(ROOT)
    results = check_all(entries)
    text = report(results)
    print(text or "All lists are healthy.")
    if args.report:
        args.report.write_text(text, encoding="utf-8")
    broken = any(problems for problems, _, _ in results.values())
    if args.update_readme:
        if broken:
            print("README not updated: a list is broken, so the numbers would be wrong.", file=sys.stderr)
        else:
            readme = ROOT / "README.md"
            readme.write_text(replace_between_markers(readme.read_text(encoding="utf-8"),
                                                      stats_table(entries, results)),
                              encoding="utf-8", newline="\n")
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
