import contextlib
import io
import pathlib
import sys
import tempfile
import tomllib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import build  # noqa: E402
import sync  # noqa: E402

A, B, C = "https://a.example.com/list", "https://b.example.com/list", "https://c.example.com/list"
MINE = "https://mine.example.org/list"


def entry(url, *profiles):
    return {"url": url, "name": url.split("/")[2], "category": "ads", "upstream": url, "licence": "MIT",
            "profiles": list(profiles or ("standard", "strict")), "fp_risk": "low", "description": "d"}


def record(url, comment="", enabled=True, **extra):
    return {"address": url, "comment": comment, "enabled": enabled, "groups": [0], "status": 1, **extra}


def desired(entries=None, profile="standard", allow=(), regex=(), local=None):
    return sync.build_desired(entries or [entry(A), entry(B)], profile, list(allow), list(regex), local)


def plan(wanted, lists=(), domains=(), adopt=False):
    changes, unmanaged = sync.plan(wanted, list(lists), list(domains), adopt)
    return {c.item: c.verbs for c in changes}, changes, unmanaged


class PlanTests(unittest.TestCase):
    def test_adds_missing_lists_with_marker(self):
        verbs, changes, _ = plan(desired())
        self.assertEqual(verbs, {A: ("add",), B: ("add",)})
        self.assertTrue(all(sync.MARKER in c.comment for c in changes))

    def test_unmarked_lists_are_never_touched(self):
        lists = [record(MINE), record(A, "hand added", enabled=False), record(B)]
        verbs, _, unmanaged = plan(desired(), lists)
        self.assertEqual(verbs, {})
        self.assertEqual(unmanaged, 2)

    def test_marked_list_not_in_repository_is_removed(self):
        verbs, _, _ = plan(desired(), [record(A, sync.MARKER), record(B, sync.MARKER), record(C, sync.MARKER)])
        self.assertEqual(verbs, {C: ("remove",)})

    def test_marked_list_outside_profile_is_disabled_then_stays(self):
        entries = [entry(A, "light", "standard"), entry(B)]
        live = [record(A, sync.MARKER), record(B, sync.MARKER)]
        verbs, _, _ = plan(desired(entries, "light"), live)
        self.assertEqual(verbs, {B: ("disable",)})
        live[1]["enabled"] = False
        self.assertEqual(plan(desired(entries, "light"), live)[0], {})

    def test_reenables_marked_list_and_keeps_comment_and_groups(self):
        live = [record(A, "note " + sync.MARKER, enabled=False, groups=[0, 3]), record(B, sync.MARKER)]
        verbs, changes, _ = plan(desired(), live)
        self.assertEqual(verbs, {A: ("enable",)})
        self.assertEqual((changes[0].comment, changes[0].groups), ("note " + sync.MARKER, [0, 3]))

    def test_adopt_marks_repository_urls_only_and_keeps_comment(self):
        live = [record(A, "my note"), record(B, "", enabled=False), record(MINE, "keep")]
        verbs, changes, _ = plan(desired(), live, adopt=True)
        self.assertEqual(verbs, {A: ("adopt",), B: ("adopt", "enable")})
        self.assertEqual(changes[0].comment, "my note " + sync.MARKER)

    def test_local_entries_survive_a_run_without_the_local_file(self):
        local = {"block": [MINE], "allow": ["x.example.com"]}
        _, changes, _ = plan(desired(local=local))
        live = [record(c.item, c.comment) for c in changes if c.target == "list"]
        allowed = [{"type": "allow", "kind": "exact", "domain": "x.example.com", "enabled": True,
                    "comment": sync.LOCAL_MARKER}]
        self.assertEqual(plan(desired(), live, allowed)[0], {})
        self.assertEqual(plan(desired(local={}), live, allowed)[0],
                         {MINE: ("remove",), "x.example.com": ("remove",)})

    def test_domains_follow_the_same_ownership_rule(self):
        domains = [
            {"type": "allow", "kind": "exact", "domain": "ok.example.com", "comment": "mine", "enabled": True},
            {"type": "allow", "kind": "exact", "domain": "old.example.com", "comment": sync.MARKER,
             "enabled": True},
            {"type": "deny", "kind": "exact", "domain": "blocked.example.com", "comment": sync.MARKER,
             "enabled": True},
        ]
        live = [record(A, sync.MARKER), record(B, sync.MARKER)]
        verbs, _, _ = plan(desired(allow=["OK.example.com", "new.example.com"], regex=[r"^ads\."]), live, domains)
        self.assertEqual(verbs, {"new.example.com": ("add",), r"^ads\.": ("add",),
                                 "old.example.com": ("remove",)})

    def test_international_domains_match_what_pihole_stores(self):
        stored = [{"type": "allow", "kind": "exact", "domain": "xn--bcher-kva.example.com", "enabled": True,
                   "comment": sync.MARKER}]
        live = [record(A, sync.MARKER), record(B, sync.MARKER)]
        self.assertEqual(plan(desired(allow=["B\u00fccher.example.com"]), live, stored)[0], {})

    def test_local_file_overrides_profile_and_moves_the_marker(self):
        entries = [entry(A, "light", "standard"), entry(B)]
        live = [record(A, sync.MARKER), record(B, sync.MARKER)]
        self.assertEqual(plan(desired(entries, "light", local={"block": [B]}), live)[0], {})
        verbs, changes, _ = plan(desired([entry(A)], local={"block": [B]}), live)
        self.assertEqual((verbs, changes[0].comment), ({B: ("mark",)}, sync.LOCAL_MARKER))

    def test_empty_profile_is_refused(self):
        with self.assertRaises(sync.SyncError):
            desired([entry(A)], "light")

    def test_gravity_only_when_lists_change_or_were_never_fetched(self):
        adopt = sync.Change("list", A, ("adopt",))
        self.assertFalse(sync.needs_gravity([adopt, sync.Change("allow", "a.com", ("add",))], []))
        self.assertTrue(sync.needs_gravity([sync.Change("list", A, ("add",))], []))
        self.assertTrue(sync.needs_gravity([], [record(A, sync.MARKER, status=0)]))
        self.assertFalse(sync.needs_gravity([], [record(A, "", status=0)]))


class FakePiHole(sync.PiHole):
    """Records calls and applies them to in-memory state."""

    def __init__(self, lists=()):
        super().__init__("http://pi.hole", "x")
        self.live = {r["address"]: r for r in lists}
        self.entries = {}

    def json(self, method, path, body=None):
        url = sync.urllib.request.unquote(path.split("?")[0].split("/", 2)[-1])
        if path.startswith("/lists:"):
            for item in body:
                del self.live[item["item"]]
        elif path.startswith("/domains:"):
            for item in body:
                del self.entries[item["item"]]
        elif path.startswith("/domains/"):
            kind_type, kind, *name = path.split("/")[2:]
            key = body["domain"] if method == "POST" else sync.urllib.request.unquote(name[0])
            self.entries[key] = {**body, "domain": key, "type": kind_type, "kind": kind}
        elif method == "POST":
            self.live[body["address"]] = {**body, "status": 1}
        else:
            self.live[url] = {**self.live[url], **body}
        return {}


class ApplyTests(unittest.TestCase):
    def test_second_run_has_no_changes_and_hand_added_list_survives(self):
        pihole = FakePiHole([record(MINE, "hand"), record(C, sync.MARKER), record(A, sync.MARKER, enabled=False)])
        wanted = desired(allow=["a.example.com"], regex=[r"(^|\.)x\.example\.com$"])
        changes, _ = sync.plan(wanted, pihole.live.values(), [])
        pihole.apply(changes)
        self.assertEqual(sync.plan(wanted, pihole.live.values(), pihole.entries.values())[0], [])
        self.assertEqual(sorted(pihole.live), [A, B, MINE])
        self.assertEqual(pihole.live[MINE]["comment"], "hand")


class ExportTests(unittest.TestCase):
    def test_private_addresses_are_recognised(self):
        for url in ["file:///etc/x", "http://192.168.1.2/x", "http://10.0.0.1/x", "http://[::1]/x",
                    "http://nas/x", "http://nas.lan/x", "http://pi.hole.local./x", "https://u:p@example.com/x",
                    "https://example.com/x?key=1", "https://example.com/" + "a1" * 20 + "/x",
                    "https://example.com/1b4e28ba-2fa1-11d2-883f-0016d3cca427/x", "https://example.com/x#k",
                    "http://box.fritz.box/x", "http://pi.hole/x", "http://10.0.0.1.nip.io/x", "http://nas.tail1234.ts.net/x"]:
            self.assertIsNotNone(sync.private_reason(url), url)
        self.assertIsNone(sync.private_reason(A))

    def test_export_never_includes_private_or_local_entries(self):
        live = [record(A, "secret note"), record(C), record(MINE), record("http://192.168.1.2/list"),
                record("https://other.example.org/l", sync.LOCAL_MARKER), record(B, enabled=False)]
        entries, added, dropped, skipped = sync.export_catalogue(
            [entry(A), entry(B)], live, {"block": [MINE]})
        self.assertEqual(sorted(e["url"] for e in entries), [A, B, C])
        self.assertEqual({e["url"]: e["profiles"] for e in entries}[B], ["strict"])
        self.assertEqual((added, dropped), ([C], [B]))
        self.assertEqual([url for url, _ in skipped], ["http://192.168.1.2/list"])
        self.assertNotIn("secret note", sync.dump_catalogue(entries))

    def test_export_keeps_entries_that_are_private_on_this_pihole(self):
        live = [record(A), record(B, sync.LOCAL_MARKER)]
        entries, _, dropped, _ = sync.export_catalogue([entry(A), entry(B), entry(C)], live, {"block": [C]})
        self.assertEqual((sorted(e["url"] for e in entries), dropped), ([A, B, C], []))

    def test_export_with_nothing_enabled_is_refused(self):
        with self.assertRaises(sync.SyncError):
            sync.export_catalogue([entry(A)], [], None)

    def test_catalogue_round_trips(self):
        entries = [{**entry(A), "description": 'quotes " and \\ and é'}]
        self.assertEqual(tomllib.loads(sync.dump_catalogue(entries))["list"], entries)


class ConfigTests(unittest.TestCase):
    def test_env_file_and_password_pairing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp, ".env")
            path.write_text("# c\nPIHOLE_URL=http://a.lan, https://b.lan\nexport PIHOLE_APP_PASSWORD='p1,p2'\n")
            env = sync.read_env_file(path)
        self.assertEqual(sync.targets(env), [("http://a.lan", "p1"), ("https://b.lan", "p2")])
        self.assertEqual([p for _, p in sync.targets({**env, "PIHOLE_APP_PASSWORD": "p"})], ["p", "p"])
        with self.assertRaises(sync.SyncError):
            sync.targets({**env, "PIHOLE_APP_PASSWORD": "a,b,c"})

    def test_api_base_url(self):
        for url in ["http://pi.hole", "http://pi.hole/", "http://pi.hole/admin/", "http://pi.hole/api"]:
            self.assertEqual(sync.PiHole(url, "x").base, "http://pi.hole/api")

    def test_missing_settings_fail_cleanly(self):
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(sync.main(["--env-file", "/nonexistent", "--local", "/nonexistent"]), 1)
        self.assertIn("error:", err.getvalue())


class RepositoryTests(unittest.TestCase):
    def test_generated_files_match_the_catalogue(self):
        self.assertEqual(build.stale(), [])

    def test_standard_profile_is_blocklist_txt(self):
        entries = sync.load_catalogue()
        self.assertEqual((ROOT / "Blocklist.txt").read_text().split(), sync.profile_urls(entries, "standard"))


if __name__ == "__main__":
    unittest.main()
