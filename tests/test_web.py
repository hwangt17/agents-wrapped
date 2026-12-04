"""Tests for the web edition's Save video (web/video.js timing, run in node) and how the page wires it up
(templates/viewer.html, scripts/build_web.py).

Run: python3 -m unittest discover -s tests
"""

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
NODE = shutil.which("node")
VIDEO_JS = os.path.join(ROOT, "web", "video.js")

# the act -> chapter map of media/manifest.json, on made-up keys
CHAPTER = {"cover": "open", "first": "open", "hours": "open", "skills": "stack", "models": "stack", "esc": "habits",
           "rage": "habits", "roast": "end", "summary": "end", "more": "end"}


def node_plan(keys, opts=None):
    """plan() plus frameAt() for every frame, from web/video.js in node."""
    js = ("const V=require(process.argv[1]);const keys=JSON.parse(process.argv[2]),ch=JSON.parse(process.argv[3]),o=JSON.parse(process.argv[4]);"
          "const P=V.plan(keys,k=>ch[k]||'',o);const F=[];for(let f=0;f<P.frames;f++)F.push(V.frameAt(P,f));"
          "console.log(JSON.stringify({P:P,F:F}));")
    r = subprocess.run([NODE, "-e", js, VIDEO_JS, json.dumps(keys), json.dumps(CHAPTER), json.dumps(opts or {})],
                       capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise AssertionError(r.stderr)
    out = json.loads(r.stdout)
    return out["P"], out["F"]


@unittest.skipUnless(NODE, "node not installed")
class VideoPlanTest(unittest.TestCase):
    KEYS = list(CHAPTER)

    def test_length_and_holds(self):
        P, F = node_plan(self.KEYS)
        n = len(self.KEYS)
        self.assertEqual(P["fps"], 30)
        self.assertEqual(P["frames"], (n - 1) * 105 + 135)  # 3.5 s a card, 4.5 s for the last
        self.assertAlmostEqual(P["dur"], P["frames"] / 30)
        self.assertEqual(len(F), P["frames"])
        for i in range(n):
            # every card is fully on screen (no cross-fade) for at least 3 s: readable holds, no rapid cuts
            solo = sum(1 for x in F if x["a"] == i and x["b"] == -1)
            self.assertGreaterEqual(solo, 90, "card %d" % i)
        self.assertEqual(F[-1], {"a": n - 1, "b": -1, "mix": 0, "key": False})

    def test_order_keyframes_and_cross_fades(self):
        P, F = node_plan(self.KEYS)
        shown = [x["a"] for x in F]
        self.assertEqual(shown, sorted(shown), "cards play in order")
        self.assertEqual(sorted(set(shown)), list(range(len(self.KEYS))))
        keys = [f for f, x in enumerate(F) if x["key"]]
        self.assertEqual(keys, [s["f0"] for s in P["slots"]], "a keyframe where each card starts")
        for i in range(len(self.KEYS) - 1):
            fade = [x for x in F if x["a"] == i and x["b"] == i + 1]
            self.assertEqual(len(fade), 15)  # 0.5 s
            mixes = [x["mix"] for x in fade]
            self.assertEqual(mixes, sorted(mixes))
            self.assertTrue(0 < mixes[0] and mixes[-1] < 1)
            self.assertTrue(all(x["b"] in (-1, x["a"] + 1) for x in F))

    def test_audio_follows_chapters(self):
        P, _ = node_plan(self.KEYS)
        runs = P["audio"]
        self.assertEqual([r["ch"] for r in runs], ["open", "stack", "habits", "end"], "one run per chapter, in a row")
        self.assertEqual(runs[0]["start"], 0)
        self.assertAlmostEqual(runs[-1]["end"], P["dur"], msg="the music lasts exactly as long as the video")
        for a, b in zip(runs, runs[1:]):
            self.assertLess(b["start"], a["end"], "chapters cross-fade")
            # the cross-fade sits on the picture's cross-fade into the chapter's first card
            mid = (b["card"] * P["holdF"] - P["transF"] / 2) / P["fps"]
            self.assertAlmostEqual((a["end"] + b["start"]) / 2, mid)
        for r in runs:
            self.assertLessEqual(r["fadeIn"] + r["fadeOut"], r["end"] - r["start"] + 1e-9)

    def test_same_chapter_again_is_a_new_run(self):
        P, _ = node_plan(["cover", "skills", "first"])
        self.assertEqual([r["ch"] for r in P["audio"]], ["open", "stack", "open"])

    def test_one_card_and_options(self):
        P, F = node_plan(["cover"])
        self.assertEqual(P["frames"], 135)
        self.assertTrue(F[0]["key"])
        self.assertTrue(all(x["b"] == -1 for x in F))
        P, F = node_plan(["cover", "hours"], {"hold": 4, "trans": 0.4, "last": 4, "fps": 25})
        self.assertEqual(P["frames"], 200)
        self.assertEqual(sum(1 for x in F if x["b"] == 1), 10)


def node_pick(keys):
    js = "const V=require(process.argv[1]);const k=JSON.parse(process.argv[2]);console.log(JSON.stringify(V.pick(k).map(i=>k[i])));"
    r = subprocess.run([NODE, "-e", js, VIDEO_JS, json.dumps(keys)], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def card_lists():
    """CARDS (story order), QUICK and LIST from templates/cards.js."""
    with open(os.path.join(ROOT, "templates", "cards.js"), encoding="utf-8") as fh:
        js = fh.read()
    block = re.search(r"^var CARDS = \[(.*?)^\];", js, re.S | re.M).group(1)
    full = re.findall(r"\['([^']+)', '[a-z]+', \d", block)
    lists = {name: re.findall(r"'([^']+)'", re.search(r"^var %s = \[(.*?)\];" % name, js, re.M).group(1)) for name in ("QUICK", "LIST")}
    return full, lists["QUICK"], lists["LIST"]


@unittest.skipUnless(NODE, "node not installed")
class HighlightPickTest(unittest.TestCase):
    """Save video makes a highlight reel under a minute: about 10-12 cards in story order."""

    def check(self, keys):
        got = node_pick(keys)
        self.assertLessEqual(len(got), 12)
        self.assertEqual(got, [k for k in keys if k in got], "story order")
        self.assertNotIn("more", got, "never the get-the-full-stats card")
        for k in ("cover", "roast", "summary"):
            if k in keys:
                self.assertIn(k, got)
        self.assertLess((len(got) - 1) * 3.5 + 4.5, 60)
        return got

    def test_full_edition(self):
        full, _, _ = card_lists()
        keys = [k for k in full if k != "more"]
        got = self.check(full)
        self.assertEqual(len(got), 12)
        for k in ("hours", "3am", "esc", "models", "phrases", "type"):
            self.assertIn(k, got)
        self.assertEqual(got[0], "cover")
        self.assertLess(len(got), len(keys))

    def test_chat_editions_keep_what_exists(self):
        _, quick, lst = card_lists()
        q = self.check(quick)
        self.assertEqual(q, [k for k in quick if k != "more"], "a short edition keeps every card but the last")
        lst_got = self.check(lst)
        self.assertGreaterEqual(len(lst_got), 10)
        self.assertEqual(lst_got[-2:], ["roast", "summary"])

    def test_missing_cards_and_tiny_decks(self):
        self.assertEqual(node_pick(["cover", "more"]), ["cover"])
        self.assertEqual(node_pick(["cover", "zzz", "hours", "more"]), ["cover", "zzz", "hours"])
        self.check(["cover"] + ["x%d" % i for i in range(30)] + ["roast"])


class WebWiringTest(unittest.TestCase):
    def test_viewer_has_the_button_and_shares_files(self):
        with open(os.path.join(ROOT, "templates", "viewer.html"), encoding="utf-8") as fh:
            h = fh.read()
        self.assertEqual(h.count("data-vid hidden"), 2, "Save video by Save all cards and in the story's actions")
        self.assertIn("if(O.makeVideo)", h)
        # Share hands over the card file alone (no link, no text); Send adds a message
        self.assertIn("share(item(b.dataset.share),'')", h)

    def test_build_ships_video_and_allows_the_songs(self):
        spec = importlib.util.spec_from_file_location("aw_build_web", os.path.join(ROOT, "scripts", "build_web.py"))
        bw = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bw)
        man = json.load(open(os.path.join(ROOT, "media", "manifest.json"), encoding="utf-8"))
        csp = dict(x.split(" ", 1) for x in bw.csp(man).split("; "))
        for h in bw.AUDIO_HOSTS:
            self.assertIn(h, csp["connect-src"], "Save video fetches the previews to decode them")
            self.assertIn(h, csp["media-src"])
        html, _, _ = bw.page(bw.load_build())
        self.assertLess(html.index('src="vendor/mp4-muxer.js"'), html.index('src="video.js"'))
        self.assertLess(html.index('src="video.js"'), html.index('src="app.js"'))
        for f in ("mp4-muxer.js", "mp4-muxer.LICENSE"):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "web", "vendor", f)))


if __name__ == "__main__":
    unittest.main()
