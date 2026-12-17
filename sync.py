#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Keep a Pi-hole v6 in step with the lists in this repository.

The default is a dry run. --apply makes the changes and --export writes the
repository files from a Pi-hole. Only entries whose comment carries a marker
are ever disabled or removed, so anything you added yourself is left alone.
"""

import argparse
import ipaddress
import json
import os
import pathlib
import re
import ssl
import sys
import tomllib
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from urllib.parse import quote, urlsplit

ROOT = pathlib.Path(__file__).resolve().parent
MARKER = "[pihole-adlists]"
# Entries from the local file get their own marker, so that a run without that
# file (another machine, say) does not remove them.
LOCAL_MARKER = "[pihole-adlists:local]"
PROFILES = ("light", "standard", "strict")
CATEGORIES = ("ads", "tracking", "malware", "phishing-scam")
# Files generated from lists.toml, and the profile each one holds.
GENERATED = {"Blocklist.txt": "standard", "light.txt": "light"}
DOMAIN_KINDS = {"allow": ("allow", "exact"), "regex_deny": ("deny", "regex")}
LIST_HEADER = """# Source of truth for the lists. Blocklist.txt and light.txt are generated from this file:
#   python3 tools/build.py
# Entries are sorted by url. fp_risk is a judgement of how likely a list is to block something you want.
"""


class SyncError(Exception):
    """A problem to report to the user without a traceback."""


# --- repository files ---------------------------------------------------------


def load_catalogue(root=ROOT):
    with open(pathlib.Path(root) / "lists.toml", "rb") as handle:
        return tomllib.load(handle).get("list", [])


def dump_catalogue(entries):
    blocks = []
    for entry in sorted(entries, key=lambda e: e["url"]):
        lines = [f"{key} = {json.dumps(value, ensure_ascii=False)}" for key, value in entry.items()]
        blocks.append("\n".join(["[[list]]", *lines]) + "\n")
    return LIST_HEADER + "\n" + "\n".join(blocks)


def profile_urls(entries, profile):
    return sorted(e["url"] for e in entries if profile in e["profiles"])


def render_generated(entries):
    return {name: "".join(url + "\n" for url in profile_urls(entries, profile))
            for name, profile in GENERATED.items()}


def read_domain_file(path, inline_comments):
    """One entry per line. Lines starting with # are comments."""
    path = pathlib.Path(path)
    if not path.exists():
        return []
    entries = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if inline_comments:
            line = line.split("#", 1)[0]
        line = line.strip()
        if line and not line.startswith("#"):
            entries.append(line)
    return entries


def load_local(path):
    """The private overlay: block, allow and regex_deny arrays. None if unused."""
    if not path:
        return None
    path = pathlib.Path(path)
    if not path.is_file():
        raise SyncError(f"local file not found: {path}")
    with open(path, "rb") as handle:
        data = tomllib.load(handle)
    unknown = set(data) - {"block", "allow", "regex_deny"}
    if unknown:
        raise SyncError(f"unknown key in {path}: {', '.join(sorted(unknown))}")
    for key, value in data.items():
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise SyncError(f"{key} in {path} must be a list of strings")
    return data


def exact_domain(name):
    """The form Pi-hole stores: lower case, with international names in punycode."""
    name = name.lower()
    try:
        return name.encode("idna").decode("ascii")
    except UnicodeError:
        return name


@dataclass
class Desired:
    """What the repository (plus the local file) says a Pi-hole should hold."""

    blocks: dict  # url -> (name, marker), for the chosen profile
    known_blocks: set  # every url in the repository or local file, any profile
    domains: dict  # "allow"/"regex_deny" -> {domain: marker}
    has_local: bool = False


def build_desired(entries, profile, allow, regex_deny, local):
    blocks = {e["url"]: (e["name"], MARKER) for e in entries if profile in e["profiles"]}
    names = {e["url"]: e["name"] for e in entries}
    known = set(names)
    domains = {
        "allow": {exact_domain(d): MARKER for d in allow},
        "regex_deny": {d: MARKER for d in regex_deny},
    }
    if local is not None:
        for url in local.get("block", []):
            # A repository list named here is wanted whatever the profile says.
            blocks.setdefault(url, (names[url], MARKER) if url in names else ("Local list", LOCAL_MARKER))
            known.add(url)
        for domain in local.get("allow", []):
            domains["allow"].setdefault(exact_domain(domain), LOCAL_MARKER)
        for regex in local.get("regex_deny", []):
            domains["regex_deny"].setdefault(regex, LOCAL_MARKER)
    if not blocks:
        raise SyncError(f"the {profile} profile is empty; refusing to continue")
    return Desired(blocks, known, domains, local is not None)


# --- working out the changes --------------------------------------------------


@dataclass
class Change:
    target: str  # "list", "allow" or "regex_deny"
    item: str  # list address or domain
    verbs: tuple  # ("add",), ("remove",) or any of adopt/mark/enable/disable
    comment: str = ""
    enabled: bool = True
    groups: list = field(default_factory=lambda: [0])


def is_managed(comment):
    return MARKER in comment or LOCAL_MARKER in comment


def _diff(target, live, wanted, known, has_local, adopt):
    """live: {item: API record}. wanted: {item: (name, marker)}."""
    changes, unmanaged = [], 0
    for item, record in sorted(live.items()):
        comment = record.get("comment") or ""
        verbs = []
        if not is_managed(comment):
            if not (adopt and item in known):
                unmanaged += item in wanted
                continue
            marker = wanted[item][1] if item in wanted else MARKER
            comment = f"{comment} {marker}".strip()
            verbs.append("adopt")
        enabled = bool(record.get("enabled"))
        if item in wanted:
            want_enabled = True
        elif item in known:  # in the repository, but not in this profile
            want_enabled = False
        elif LOCAL_MARKER in comment and not has_local:
            continue
        else:
            changes.append(Change(target, item, ("remove",)))
            continue
        if item in wanted and not verbs and wanted[item][1] not in comment:
            # Moved between the repository and the local file.
            plain = comment.replace(MARKER, "").replace(LOCAL_MARKER, "").strip()
            comment = f"{plain} {wanted[item][1]}".strip()
            verbs.append("mark")
        if want_enabled != enabled:
            verbs.append("enable" if want_enabled else "disable")
        if verbs:
            changes.append(Change(target, item, tuple(verbs), comment, want_enabled,
                                  record.get("groups", [0])))
    for item, (name, marker) in sorted(wanted.items()):
        if item not in live:
            changes.append(Change(target, item, ("add",), f"{name} {marker}".strip()))
    return changes, unmanaged


def plan(desired, lists, domains, adopt=False):
    """Compare the desired state with a Pi-hole's. Returns (changes, unmanaged).

    lists are the API's block lists; domains are all of its domain entries.
    unmanaged counts wanted entries that exist without the marker.
    """
    live = {r["address"]: r for r in lists}
    changes, unmanaged = _diff("list", live, desired.blocks, desired.known_blocks, desired.has_local, adopt)
    for target, (kind_type, kind) in DOMAIN_KINDS.items():
        live = {}
        for record in domains:
            if record.get("type") == kind_type and record.get("kind") == kind:
                key = exact_domain(record["domain"]) if kind == "exact" else record["domain"]
                live[key] = record
        wanted = {d: ("", m) for d, m in desired.domains[target].items()}
        more, count = _diff(target, live, wanted, set(wanted), desired.has_local, adopt)
        changes += more
        unmanaged += count
    return changes, unmanaged


def needs_gravity(changes, lists):
    """Gravity is needed when the set of active lists changes, or one was never fetched."""
    if any(c.target == "list" and set(c.verbs) - {"adopt", "mark"} for c in changes):
        return True
    return any(r.get("enabled") and r.get("status") == 0 and is_managed(r.get("comment") or "")
               for r in lists)


# --- export -------------------------------------------------------------------

PRIVATE_SUFFIXES = (".local", ".lan", ".home", ".internal", ".home.arpa", ".localdomain", ".test",
                    ".corp", ".intranet", ".private", ".localnet", ".fritz.box", ".ts.net",
                    ".localhost", ".hole", ".nip.io", ".sslip.io")
# Long hex runs and UUIDs in a path are usually access keys.
KEY_LIKE = re.compile(r"[0-9a-fA-F]{32,}|[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")


def private_reason(url):
    """Why a list address should not be published, or None if it looks public."""
    parts = urlsplit(url)
    host = (parts.hostname or "").rstrip(".")
    if parts.scheme not in ("http", "https") or not host:
        return "not a web address"
    if parts.username or parts.password:
        return "contains credentials"
    if parts.query or parts.fragment:
        return "has a query string or fragment, which may hold a key"
    if KEY_LIKE.search(parts.path):
        return "path looks like it holds a key"
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        if "." not in host or host.endswith(PRIVATE_SUFFIXES):
            return "local host name"
    else:
        if not address.is_global:
            return "private address"
    return None


def export_catalogue(entries, lists, local):
    """Make the standard profile match the enabled block lists on a Pi-hole.

    Returns (entries, added, dropped, skipped). Live comments are never copied.
    A list that is not enabled leaves the standard profile but keeps its entry.
    """
    hidden = set((local or {}).get("block", []))
    hidden |= {r["address"] for r in lists if LOCAL_MARKER in (r.get("comment") or "")}
    live, skipped = [], []
    for record in lists:
        url = record["address"]
        if not record.get("enabled") or url in hidden:
            continue
        reason = private_reason(url)
        if reason:
            skipped.append((url, reason))
        else:
            live.append(url)
    if not live:
        raise SyncError("nothing to export: no enabled public block lists on this Pi-hole")
    by_url = {e["url"]: e for e in entries}
    result, added, dropped = [], [], []
    for url, entry in by_url.items():
        # Private entries say nothing about what the repository should hold.
        if "standard" in entry["profiles"] and url not in live and url not in hidden:
            dropped.append(url)
            entry = {**entry, "profiles": ["strict"]}
        result.append(entry)
    for url in live:
        entry = by_url.get(url)
        if entry is None:
            added.append(url)
            result.append({"url": url, "name": url.rstrip("/").rsplit("/", 1)[-1], "category": "uncategorised",
                           "upstream": "", "licence": "see upstream", "profiles": ["standard", "strict"],
                           "fp_risk": "medium", "description": ""})
        elif "standard" not in entry["profiles"]:
            added.append(url)
            entry["profiles"] = [p for p in PROFILES if p in {*entry["profiles"], "standard"}]
    return result, sorted(added), sorted(dropped), skipped


# --- Pi-hole API --------------------------------------------------------------


class PiHole:
    def __init__(self, url, password, insecure=False):
        self.base = url.rstrip("/").removesuffix("/admin").removesuffix("/api") + "/api"
        self.password = password
        self.sid = None
        self.context = ssl._create_unverified_context() if insecure else ssl.create_default_context()

    def request(self, method, path, body=None, timeout=60):
        headers = {"Content-Type": "application/json"}
        if self.sid:
            headers["X-FTL-SID"] = self.sid
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=timeout, context=self.context) as response:
                return response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as error:
            try:
                detail = json.loads(error.read())["error"]
                message = " - ".join(str(v) for v in (detail.get("message"), detail.get("hint")) if v)
            except (ValueError, KeyError, TypeError):
                message = error.reason
            raise SyncError(f"{method} {path}: HTTP {error.code}: {message}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise SyncError(f"{method} {path}: {getattr(error, 'reason', error)}") from None

    def json(self, method, path, body=None):
        text = self.request(method, path, body)
        if not text:
            return {}
        try:
            data = json.loads(text)
        except ValueError:
            raise SyncError(f"{method} {path}: not a Pi-hole v6 API response") from None
        errors = (data.get("processed") or {}).get("errors")
        if errors:
            raise SyncError(f"{method} {path}: {errors}")
        return data

    def __enter__(self):
        session = self.json("POST", "/auth", {"password": self.password}).get("session", {})
        if not session.get("valid"):
            raise SyncError("login failed: check PIHOLE_APP_PASSWORD")
        self.sid = session.get("sid")
        return self

    def __exit__(self, *exc):
        if self.sid:
            try:
                self.request("DELETE", "/auth")
            except SyncError as error:
                print(f"warning: could not log out: {error}", file=sys.stderr)
            self.sid = None

    def lists(self):
        return self.json("GET", "/lists?type=block")["lists"]

    def domains(self):
        return self.json("GET", "/domains")["domains"]

    def apply(self, changes):
        removals = [c for c in changes if c.verbs == ("remove",)]
        for change in changes:
            if change.verbs == ("remove",):
                continue
            body = {"comment": change.comment, "enabled": change.enabled, "groups": change.groups}
            if change.target == "list":
                if change.verbs == ("add",):
                    self.json("POST", "/lists?type=block", {"address": change.item, **body})
                else:
                    self.json("PUT", f"/lists/{quote(change.item, safe='')}?type=block", body)
            else:
                kind_type, kind = DOMAIN_KINDS[change.target]
                if change.verbs == ("add",):
                    self.json("POST", f"/domains/{kind_type}/{kind}", {"domain": change.item, **body})
                else:
                    self.json("PUT", f"/domains/{kind_type}/{kind}/{quote(change.item, safe='')}", body)
        lists = [{"item": c.item, "type": "block"} for c in removals if c.target == "list"]
        if lists:
            self.json("POST", "/lists:batchDelete", lists)
        domains = [{"item": c.item, "type": DOMAIN_KINDS[c.target][0], "kind": DOMAIN_KINDS[c.target][1]}
                   for c in removals if c.target != "list"]
        if domains:
            self.json("POST", "/domains:batchDelete", domains)

    def gravity(self):
        output = self.request("POST", "/action/gravity", timeout=1800)
        output = re.sub(r"\x1b\[[0-9;]*[A-Za-z]|\x1b\[K", "", output).replace("\r", "\n")
        if "Number of gravity domains" not in output:
            tail = "\n".join([line for line in output.splitlines() if line.strip()][-15:])
            raise SyncError(f"gravity did not complete:\n{tail}")
        return output


# --- command line -------------------------------------------------------------


def read_env_file(path):
    values = {}
    path = pathlib.Path(path)
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.strip().partition("=")
            if sep and not key.startswith("#"):
                value = value.strip()
                if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                values[key.removeprefix("export ").strip()] = value
    return values


def targets(env):
    """Pair each URL with its password: one for all, or one each, in order."""
    urls = [u for u in re.split(r"[,\s]+", env.get("PIHOLE_URL", "")) if u]
    if not urls:
        raise SyncError("set PIHOLE_URL (environment or .env)")
    password = env.get("PIHOLE_APP_PASSWORD", "")
    if not password:
        raise SyncError("set PIHOLE_APP_PASSWORD (environment or .env)")
    passwords = [p.strip() for p in password.split(",")]
    if len(passwords) == 1:
        passwords *= len(urls)
    if len(passwords) != len(urls):
        raise SyncError(f"{len(urls)} Pi-hole URLs but {len(passwords)} passwords")
    bad = [u for u in urls if urlsplit(u).scheme not in ("http", "https")]
    if bad:
        raise SyncError(f"PIHOLE_URL needs http:// or https://: {bad[0]}")
    return list(zip(urls, passwords))


def describe(change):
    label = "" if change.target == "list" else f" ({change.target.replace('_', ' ')})"
    return f"  {'+'.join(change.verbs):<13} {change.item}{label}"


def sync_one(pihole, desired, args):
    lists, domains = pihole.lists(), pihole.domains()
    changes, unmanaged = plan(desired, lists, domains, adopt=args.adopt)
    for change in changes:
        print(describe(change))
    if unmanaged:
        hint = "" if args.adopt else " (--adopt to manage them)"
        print(f"  {unmanaged} wanted entries are already there without the marker{hint}")
    if not args.apply:
        print(f"  {len(changes)} changes (dry run, use --apply)" if changes else "  No changes.")
        return
    try:
        pihole.apply(changes)
    except SyncError:
        print("  Some changes may have been made. Run again with --apply --gravity.", file=sys.stderr)
        raise
    print(f"  Applied {len(changes)} changes." if changes else "  No changes.")
    if needs_gravity(changes, pihole.lists()) or args.gravity:
        print("  Updating gravity, this can take several minutes...")
        output = pihole.gravity()
        for line in output.splitlines():
            if "Number of" in line or "[✗]" in line:
                print("  " + line.strip())


def export(pihole, args, local, root=ROOT):
    entries, added, dropped, skipped = export_catalogue(load_catalogue(root), pihole.lists(), local)
    for url in added:
        print(f"  added    {url}")
    for url in dropped:
        print(f"  dropped  {url} (from standard; its entry is kept under strict)")
    for url, reason in skipped:
        print(f"  skipped  {url} ({reason})")
    (root / "lists.toml").write_text(dump_catalogue(entries), encoding="utf-8", newline="\n")
    for name, text in render_generated(entries).items():
        (root / name).write_text(text, encoding="utf-8", newline="\n")
    print("Written. Review 'git diff' before committing; new entries need a category, upstream, licence and description.")


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0],
                                     epilog="Reads PIHOLE_URL and PIHOLE_APP_PASSWORD from the environment or .env.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="make the changes, then update gravity")
    mode.add_argument("--export", action="store_true", help="write lists.toml, Blocklist.txt and light.txt from the Pi-hole")
    parser.add_argument("--adopt", action="store_true", help="mark existing entries that are also in the repository, and manage them")
    parser.add_argument("--profile", choices=PROFILES, default="standard")
    parser.add_argument("--local", default=None, metavar="FILE", help="private overlay file (default: PIHOLE_LOCAL, else local.toml if present)")
    parser.add_argument("--insecure", action="store_true", help="accept a self-signed certificate")
    parser.add_argument("--gravity", action="store_true", help="with --apply, update gravity even if nothing changed")
    parser.add_argument("--env-file", default=ROOT / ".env", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.export and (args.profile != "standard" or args.adopt):
        parser.error("--export only works on the standard profile, without --adopt")
    return args


def main(argv=None):
    args = parse_args(argv)
    try:
        env = {**read_env_file(args.env_file), **os.environ}
        hosts = targets(env)
        default = ROOT / "local.toml"
        local = load_local(args.local or env.get("PIHOLE_LOCAL") or (default if default.is_file() else None))
        if args.export:
            if len(hosts) != 1:
                raise SyncError("--export needs exactly one PIHOLE_URL")
            desired = None
        else:
            desired = build_desired(load_catalogue(), args.profile, read_domain_file(ROOT / "allowlist.txt", True),
                                    read_domain_file(ROOT / "regex-deny.txt", False), local)
    except (SyncError, tomllib.TOMLDecodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    failed = False
    for url, password in hosts:
        print(f"== {url}")
        try:
            with PiHole(url, password, args.insecure) as pihole:
                if args.export:
                    export(pihole, args, local)
                else:
                    sync_one(pihole, desired, args)
        except SyncError as error:
            print(f"error: {error}", file=sys.stderr)
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
