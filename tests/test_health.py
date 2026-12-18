import datetime
import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import health  # noqa: E402
import lint  # noqa: E402

NOW = datetime.datetime(2026, 12, 17, tzinfo=datetime.timezone.utc)
ENTRY = {"url": "https://a.example.com/l", "name": "A", "category": "ads", "upstream": "https://a.example.com",
         "licence": "MIT", "profiles": ["standard", "strict"], "fp_risk": "low", "description": "d"}


class ParseTests(unittest.TestCase):
    def test_reads_hosts_plain_and_adblock_formats(self):
        text = """# comment
        ! comment
        0.0.0.0 One.example.com two.example.com  # trailing
        127.0.0.1 localhost
        ::1 localhost ip6-localhost
        three.example.com
        ||four.example.com^$third-party
        0.0.0.0 0.0.0.0
        <html> not a list </html>
        """
        self.assertEqual(health.parse_domains(text),
                         {f"{n}.example.com" for n in ("one", "two", "three", "four")})

    def test_unique_contribution(self):
        self.assertEqual(health.stats({"x": {"a", "b"}, "y": {"b"}, "z": {"b", "c"}}),
                         {"x": (2, 1), "y": (1, 0), "z": (2, 1)})


class CheckTests(unittest.TestCase):
    def run_check(self, body=b"a.example.com\n", modified="Wed, 01 Jul 2026 00:00:00 GMT", error=None):
        with mock.patch.object(health, "fetch", side_effect=error,
                               return_value=(body, {"Last-Modified": modified})):
            return health.check(ENTRY, NOW)[:2]

    def test_healthy_stale_empty_and_unreachable(self):
        self.assertEqual(self.run_check(), ([], []))
        self.assertEqual(self.run_check(modified="Mon, 01 Jan 2024 00:00:00 GMT"),
                         ([], ["no update since 2024-01-01"]))
        self.assertEqual(self.run_check(modified=None), ([], ["last update unknown"]))
        self.assertEqual(self.run_check(body=b"<html></html>")[0], ["empty: no domains found"])
        self.assertIn("unreachable", self.run_check(error=OSError("boom"))[0][0])

    def test_a_recent_review_silences_warnings_but_not_failures(self):
        stale = "Mon, 01 Jan 2024 00:00:00 GMT"
        entry = {**ENTRY, "reviewed": "2026-12-01", "review_note": "ok"}
        with mock.patch.object(health, "fetch", return_value=(b"0.0.0.0 ads.example.com\n", {"Last-Modified": stale})):
            self.assertEqual(health.check(entry, NOW)[:2], ([], []))
            old = {**entry, "reviewed": "2025-01-01"}
            self.assertEqual(health.check(old, NOW)[1], ["no update since 2024-01-01"])
        with mock.patch.object(health, "fetch", return_value=(b"", {})):
            self.assertEqual(health.check(entry, NOW)[0], ["empty: no domains found"])

    def test_stats_table_is_replaced_between_markers(self):
        text = f"a\n{health.STATS_START}\nold\n{health.STATS_END}\nb\n"
        self.assertEqual(health.replace_between_markers(text, "new\n"),
                         f"a\n{health.STATS_START}\nnew\n{health.STATS_END}\nb\n")


class LintTests(unittest.TestCase):
    def test_repository_is_clean(self):
        self.assertEqual(lint.lint(), [])

    def test_reports_bad_entries(self):
        bad = {**ENTRY, "url": "http://192.168.0.1/l", "category": "uncategorised", "profiles": ["light"]}
        errors = "\n".join(lint.lint_entries([ENTRY, ENTRY, bad]))
        for part in ("duplicate", "not sorted", "invalid URL", "unknown category", "must nest"):
            self.assertIn(part, errors)

    def test_a_review_needs_a_date_and_a_note(self):
        self.assertEqual(lint.lint_entries([{**ENTRY, "reviewed": "2026-12-18", "review_note": "why"}]), [])
        errors = "\n".join(lint.lint_entries([{**ENTRY, "reviewed": "soon"}]))
        self.assertIn("reviewed must be a date", errors)
        self.assertIn("review_note must say why", errors)


if __name__ == "__main__":
    unittest.main()
