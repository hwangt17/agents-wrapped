"""Tests for scripts/collect.py, run on the fake fixture in tests/fixtures.

Run: python3 -m unittest discover -s tests
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "collect.py")
FIX = os.path.join(ROOT, "tests", "fixtures")
SAMPLE = os.path.join(ROOT, "examples", "sample-stats.json")

# Dicts whose keys are data, not schema.
FREEFORM = {"heat.days"}
# Dicts where the reader may add keys beyond the sample's.
SUPERSET = {"sources", "sources.claude_code", "sources.codex", "sources.chatgpt_export",
            "sources.claude_export"}
TEXT_FIELDS = {"text", "sample", "after", "shortest", "sample_secondary"}


def run_collect(home, out, extra=()):
    env = dict(os.environ)
    env["TZ"] = "UTC"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    cmd = [sys.executable, "-B", SCRIPT, "--out", out, "--year", "2026", "--home", home,
           "--quiet"] + list(extra)
    subprocess.run(cmd, check=True, env=env, cwd=ROOT, timeout=120)
    with open(os.path.join(out, "stats.json"), encoding="utf-8") as fh:
        stats = json.load(fh)
    with open(os.path.join(out, "digest.json"), encoding="utf-8") as fh:
        digest = json.load(fh)
    return stats, digest


def same_kind(a, b):
    if isinstance(b, bool):
        return isinstance(a, bool)
    if isinstance(b, (int, float)):
        return isinstance(a, (int, float)) and not isinstance(a, bool)
    return isinstance(a, type(b))


class ShapeMixin(object):
    def check_shape(self, got, want, path):
        if got is None or want is None:
            return
        self.assertTrue(same_kind(got, want), "%s: %r vs sample %r" % (path, type(got), type(want)))
        if isinstance(want, dict):
            if path in FREEFORM:
                return
            if path in SUPERSET:
                missing = set(want) - set(got)
                self.assertFalse(missing, "%s missing %s" % (path, sorted(missing)))
            else:
                self.assertEqual(sorted(got), sorted(want), path)
            for k in want:
                if k in got:
                    self.check_shape(got[k], want[k], "%s.%s" % (path, k) if path else k)
        elif isinstance(want, list) and want and got:
            for item in got:
                self.check_shape(item, want[0], path + "[]")


class CollectFixtureTest(unittest.TestCase, ShapeMixin):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.stats, cls.digest = run_collect(
            os.path.join(FIX, "home"), cls.tmp.name,
            ["--chatgpt", os.path.join(FIX, "chatgpt"),
             "--claude-export", os.path.join(FIX, "claude-export")])
        with open(SAMPLE, encoding="utf-8") as fh:
            cls.sample = json.load(fh)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_top_level_keys_match_sample(self):
        self.assertEqual(list(self.stats.keys()), list(self.sample.keys()))

    def test_shape_matches_sample(self):
        for k, v in self.sample.items():
            self.check_shape(self.stats[k], v, k)

    def test_keys_filled_from_fixture(self):
        must = ["range", "tools", "first", "totals", "clock", "heat", "night", "projects", "skills",
                "mcp", "models", "army", "rig", "level", "limits", "receipt", "wasted", "trust",
                "patience", "esc", "ghost", "paste", "words", "hits", "counters", "lazy", "lang",
                "phrases", "caught", "session_titles", "type", "place", "accounts", "context"]
        empty = [k for k in must if self.stats.get(k) is None]
        self.assertEqual(empty, [])
        self.assertIsNone(self.stats["voice"])

    def test_counts(self):
        s = self.stats
        self.assertEqual(s["tools"], ["Claude Code", "Codex", "ChatGPT", "Claude.ai"])
        src = s["sources"]
        self.assertEqual(src["claude_code"]["prompts"], 54)   # 55 lines, one bare /clear
        self.assertEqual(src["claude_code"]["commands"], 1)
        self.assertEqual(src["codex"]["prompts"], 4)          # 3 in a rollout, 1 from history
        self.assertEqual(src["chatgpt_export"]["prompts"], 1)
        self.assertEqual(src["claude_export"]["prompts"], 1)
        self.assertEqual(s["totals"]["prompts"], 60)
        # Human time: 11 gaps of 4 min plus a 30 s last reply; the agent-started
        # turn after it adds nothing.
        self.assertEqual(s["heat"]["longest_session"], {"minutes": 44, "date": "2026-03-05"})
        self.assertEqual(s["accounts"], {"count": 2, "swaps": 1})
        self.assertEqual(s["context"]["count"], 1)
        self.assertEqual(src["claude_code"]["oldest_transcript"], "2026-03-05")
        self.assertEqual(s["first"]["date"], "2026-01-01")
        self.assertEqual(s["first"]["time"], "00:47")
        self.assertEqual(s["limits"]["count"], 1)
        self.assertEqual(s["esc"]["count"], 2)
        self.assertEqual(s["esc"]["fastest_seconds"], 1.5)
        self.assertEqual(s["army"]["subagents"], 1)
        self.assertEqual(s["mcp"][0], {"name": "github", "calls": 1})
        self.assertEqual(s["skills"]["installed"], 1)
        self.assertEqual(s["skills"]["top"][0]["name"], "tidy")
        self.assertEqual(s["rig"]["hooks"], 2)
        self.assertEqual(s["patience"]["agent_words"], 8)
        self.assertEqual(len(s["totals"]["hours_by_month"]), 12)
        self.assertEqual(s["sources"]["coverage"]["transcript_since"], "2026-03-05")
        self.assertEqual(s["rig"]["mcp_servers"], 3)
        self.assertEqual(s["models"]["switches"], 1)
        self.assertEqual([p["name"] for p in s["projects"]], ["side-quest", "api-v2"])
        self.assertEqual(s["projects"][0]["prs"], 1)
        self.assertGreater(s["receipt"]["cost"]["total"], 0)
        self.assertEqual(s["night"]["by_hour"], [1, 2, 2, 3])
        self.assertEqual(s["hits"]["top"][0], {"text": "continue", "n": 10})
        self.assertEqual(s["counters"]["wtf"], 1)
        self.assertEqual(s["counters"]["all_caps"], 1)
        self.assertEqual(s["caught"]["count"], 2)
        self.assertEqual(s["lang"]["secondary"], "KO")
        self.assertEqual(s["level"]["features"]["Subagents"], "2026-03")
        self.assertEqual(sum(s["wasted"][k] for k in ("kept", "interrupted", "ghosted")), 100)
        ax = s["type"]["axes"]
        want = (("W" if ax["swarm"] >= 50 else "S") + ("N" if ax["night"] >= 50 else "D")
                + ("T" if ax["trusts"] >= 50 else "C") + ("B" if ax["brief"] >= 50 else "E"))
        self.assertEqual(s["type"]["code"], want)

    def test_zip_export(self):
        import zipfile
        with tempfile.TemporaryDirectory() as tmp:
            z = os.path.join(tmp, "export.zip")
            with zipfile.ZipFile(z, "w") as zf:
                zf.write(os.path.join(FIX, "chatgpt", "conversations.json"),
                         "export-2026/conversations.json")
            out = os.path.join(tmp, "out")
            stats, _ = run_collect(os.path.join(tmp, "nohome"), out, ["--chatgpt", z])
        self.assertEqual(stats["sources"]["chatgpt_export"]["prompts"], 1)
        self.assertEqual(stats["tools"], ["ChatGPT"])

    def test_redaction(self):
        blob = json.dumps(self.stats) + json.dumps(self.digest)
        self.assertNotIn("someone@example.com", blob)
        self.assertNotIn("sk-abcdefghijklmnop123", blob)
        self.assertNotIn("/home/demo", blob)

        def walk(o, key=None):
            if isinstance(o, dict):
                for k, v in o.items():
                    walk(v, k)
            elif isinstance(o, list):
                for v in o:
                    walk(v, key)
            elif isinstance(o, str) and key in TEXT_FIELDS | {"session_titles"}:
                self.assertLessEqual(len(o), 60, key)
        walk(self.stats)
        walk(self.digest)

    def test_digest(self):
        for k in ("night_prompts", "repeated_prompts", "session_titles", "repeated_bug_candidates",
                  "earliest_prompts", "latest_prompts", "complaints", "projects", "monthly_samples"):
            self.assertIn(k, self.digest)
        self.assertEqual(len(self.digest["night_prompts"]), 8)
        terms = [b["term"] for b in self.digest["repeated_bug_candidates"]]
        self.assertIn("login test", terms)


class CollectEmptyHomeTest(unittest.TestCase, ShapeMixin):
    def test_empty_home(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as out:
            stats, digest = run_collect(home, out)
        with open(SAMPLE, encoding="utf-8") as fh:
            sample = json.load(fh)
        self.assertEqual(list(stats.keys()), list(sample.keys()))
        filled = [k for k, v in stats.items()
                  if v not in (None, [], {}) and k not in ("schema", "year", "digest_note", "sources")]
        self.assertEqual(filled, [])
        self.assertEqual(digest["counts"]["prompts"], 0)


class SharedNamesTest(unittest.TestCase):
    """The collector, the cards and the media manifest agree on the place kinds."""

    def test_place_kinds(self):
        import re
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        try:
            from collect.metrics import PLACE_KINDS
        finally:
            sys.path.pop(0)
        with open(os.path.join(ROOT, "templates", "cards.js"), encoding="utf-8") as fh:
            js = fh.read()
        block = re.search(r"var PLACES = \{(.*?)\n\};", js, re.S).group(1)
        cards = set(re.findall(r"'([a-z]+-[a-z]+)':", block))
        with open(os.path.join(ROOT, "media", "manifest.json"), encoding="utf-8") as fh:
            photos = json.load(fh)["photos"]
        self.assertEqual(set(PLACE_KINDS.values()), cards)
        for kind in cards:
            self.assertIn("place-" + kind, photos)
            self.assertTrue(photos["place-" + kind]["credit"])


if __name__ == "__main__":
    unittest.main()
