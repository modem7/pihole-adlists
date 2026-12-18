#!/usr/bin/env python3
"""Check lists.toml, allowlist.txt and regex-deny.txt: valid, unique and sorted."""

import datetime
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import health  # noqa: E402
import sync  # noqa: E402

FIELDS = ("url", "name", "category", "upstream", "licence", "profiles", "fp_risk", "description")


def lint_order(values, what):
    errors = [f"{what}: duplicate entry {v}" for v in sorted({v for v in values if values.count(v) > 1})]
    if values != sorted(values):
        errors.append(f"{what}: entries are not sorted")
    return errors


def lint_entries(entries):
    errors = []
    for entry in entries:
        url = entry.get("url", "(no url)")
        missing = [f for f in FIELDS if not entry.get(f)]
        if missing:
            errors.append(f"{url}: missing {', '.join(missing)}")
            continue
        if "reviewed" in entry or "review_note" in entry:
            try:
                datetime.date.fromisoformat(entry.get("reviewed", ""))
            except ValueError:
                errors.append(f"{url}: reviewed must be a date such as 2026-12-18")
            if not entry.get("review_note"):
                errors.append(f"{url}: review_note must say why the warning is accepted")
        reason = sync.private_reason(url)
        if reason or re.search(r"\s", url):
            errors.append(f"{url}: invalid URL ({reason or 'contains spaces'})")
        if entry["category"] not in sync.CATEGORIES:
            errors.append(f"{url}: unknown category {entry['category']}")
        if entry["fp_risk"] not in ("low", "medium", "high"):
            errors.append(f"{url}: unknown fp_risk {entry['fp_risk']}")
        profiles = set(entry["profiles"])
        if not profiles <= set(sync.PROFILES):
            errors.append(f"{url}: unknown profile")
        if ("light" in profiles and "standard" not in profiles) or (
                "standard" in profiles and "strict" not in profiles):
            errors.append(f"{url}: profiles must nest: light, standard, strict")
    return errors + lint_order([e.get("url", "") for e in entries], "lists.toml")


def lint(root=ROOT):
    errors = lint_entries(sync.load_catalogue(root))
    allow = sync.read_domain_file(root / "allowlist.txt", True)
    errors += lint_order(allow, "allowlist.txt")
    errors += [f"allowlist.txt: not a domain: {d}" for d in allow if not health.DOMAIN.match(d)]
    regex = sync.read_domain_file(root / "regex-deny.txt", False)
    errors += lint_order(regex, "regex-deny.txt")
    for line in regex:
        try:
            re.compile(line.split(";", 1)[0])
        except re.error as error:
            errors.append(f"regex-deny.txt: invalid regex {line}: {error}")
    return errors


def main():
    errors = lint()
    for error in errors:
        print(error, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
