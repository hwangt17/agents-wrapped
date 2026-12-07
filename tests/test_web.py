"""Tests for the web edition's Save video (web/video.js timing, run in node) and how the page wires it up
(templates/viewer.html, scripts/build_web.py), the story (the cut it shares with Save video, the Start screen and the
ending: templates/viewer.html awStory in node), the AI-picked songs (web/sound.js allowlist and matcher in node),
and the landing page's "Open <app> with the prompt" links (web/landing.js URL builder in node, web/landing.html wiring).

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
        self.assertEqual(P["frames"], (n - 1) * 105 + 135)  # with no hold table: 3.5 s a card, 4.5 s for the last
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
            mid = (P["slots"][b["card"]]["f0"] - P["transF"] / 2) / P["fps"]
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

    def test_per_card_holds(self):
        holds = [4, 8, 5, 6.5]
        P, F = node_plan(["cover", "roast", "hours", "summary"], {"holds": holds})
        lens = [s["f1"] - s["f0"] for s in P["slots"]]
        self.assertEqual(lens, [120, 240, 150, 195], "each card keeps its own hold (the last at least 4.5 s)")
        self.assertEqual(P["frames"], sum(lens))
        for i, s in enumerate(P["slots"]):
            shown = [f for f, x in enumerate(F) if x["a"] == i]
            self.assertEqual((shown[0], shown[-1] + 1), (s["f0"], s["f1"]))
            self.assertTrue(F[s["f0"]]["key"])
            solo = sum(1 for x in F if x["a"] == i and x["b"] == -1)
            self.assertEqual(solo, lens[i] - (15 if i < 3 else 0), "a card is alone on screen for its hold minus the cross-fade")


def node(js, *args):
    r = subprocess.run([NODE, "-e", js] + [a if isinstance(a, str) else json.dumps(a) for a in args], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def node_pick(keys):
    return node("const V=require(process.argv[1]);const k=JSON.parse(process.argv[2]);console.log(JSON.stringify(V.pick(k).map(i=>k[i])));", VIDEO_JS, keys)


def node_video_secs(keys):
    """Save video's per-card seconds for these (already picked) keys: the hold table, fitted under a minute."""
    return node("const V=require(process.argv[1]);const k=JSON.parse(process.argv[2]);const h=V.fit(k.map(V.hold));"
                "const P=V.plan(k,null,{holds:h});console.log(JSON.stringify({holds:h,story:k.map(V.hold),dur:P.dur,cap:V.CAP,floor:V.FLOOR}));", VIDEO_JS, keys)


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
    """The story cut (Story mode and Save video): up to 14 cards in story order; the video under a minute."""

    def check(self, keys):
        got = node_pick(keys)
        self.assertLessEqual(len(got), 14)
        self.assertEqual(got, [k for k in keys if k in got], "story order")
        self.assertNotIn("more", got, "never the get-the-full-stats card")
        for k in ("cover", "roast", "summary"):
            if k in keys:
                self.assertIn(k, got)
        v = node_video_secs(got)
        self.assertLess(v["dur"], 60, "the video stays under a minute")
        self.assertTrue(all(h >= v["floor"] - 1e-9 for h in v["holds"]), "no card shorter than the floor")
        # one hold table: the video keeps the story's proportions (a dense card never gets less than a light one)
        for (a, sa), (b, sb) in zip(zip(v["holds"], v["story"]), zip(v["holds"][1:], v["story"][1:])):
            if sa > sb:
                self.assertGreaterEqual(a, b - 1e-9)
        return got

    def test_full_edition(self):
        full, _, _ = card_lists()
        keys = [k for k in full if k != "more"]
        got = self.check(full)
        self.assertEqual(len(got), 14)
        for k in ("hours", "3am", "esc", "models", "phrases", "type"):
            self.assertIn(k, got)
        self.assertEqual(got[0], "cover")
        self.assertLess(len(got), len(keys))

    def test_chat_editions_keep_what_exists(self):
        _, quick, lst = card_lists()
        q = self.check(quick)
        self.assertEqual(q, [k for k in quick if k != "more"], "a short edition keeps every card but the last")
        lst_got = self.check(lst)
        self.assertEqual(lst_got, [k for k in lst if k != "more"], "the chat-list edition fits whole (14 cards)")
        self.assertEqual(lst_got[-2:], ["roast", "summary"])
        self.assertEqual(q[-2:], ["roast", "summary"], "the quick edition ends on its share card too")

    def test_hold_table(self):
        h = node("const V=require(process.argv[1]);console.log(JSON.stringify(['cover','roast','summary','clock','titles','hours','zzz'].map(V.hold)));", VIDEO_JS)
        cover, roast, summary, clock, titles, hours, other = h
        self.assertGreater(roast, hours, "dense cards hold longer")
        self.assertGreater(clock, hours)
        self.assertGreater(titles, hours)
        self.assertGreaterEqual(summary, 6)
        self.assertLess(cover, hours)
        self.assertEqual(other, hours, "anything not listed holds the default")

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
        self.assertIn("https://itunes.apple.com", csp["connect-src"].split(), "AI-picked songs are looked up with fetch")
        self.assertEqual(csp["script-src"], "'self'", "no JSONP: scripts only from this site")
        self.assertNotIn("https://itunes.apple.com", csp["media-src"].split())
        html, _, _ = bw.page(bw.load_build())
        self.assertLess(html.index('src="vendor/mp4-muxer.js"'), html.index('src="video.js"'))
        self.assertLess(html.index('src="video.js"'), html.index('src="app.js"'))
        for f in ("mp4-muxer.js", "mp4-muxer.LICENSE"):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "web", "vendor", f)))


SOUND_JS = os.path.join(ROOT, "web", "sound.js")
CARDS_JS = os.path.join(ROOT, "templates", "cards.js")
VIEWER = os.path.join(ROOT, "templates", "viewer.html")


def viewer_html():
    with open(VIEWER, encoding="utf-8") as fh:
        return fh.read()


def story_js():
    """templates/viewer.html's awStory (the story's position, no DOM), for node."""
    h = viewer_html()
    return h[h.index("/*aw:story*/"):h.index("/*aw:story-end*/")] + "\nmodule.exports=awStory;"


def node_story(n, cut, opts, actions):
    """Run actions (['next'], ['open', i], ...) on awStory(n, cut, opts); returns the state after each, with what it said."""
    path = os.path.join(ROOT, "tests", ".story_tmp.js")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(story_js())
    try:
        return node("const S=require(process.argv[1])(+process.argv[2],JSON.parse(process.argv[3]),JSON.parse(process.argv[4]));"
                    "const st=()=>({seq:S.seq.slice(),pos:S.pos,cur:S.cur,gated:S.gated,ended:S.ended});const out=[st()];"
                    "for(const a of JSON.parse(process.argv[5])){const r=S[a[0]].apply(null,a.slice(1));out.push(Object.assign(st(),{r:typeof r==='object'?null:r}));}"
                    "console.log(JSON.stringify(out));", path, str(n), cut, opts or {}, actions)
    finally:
        os.remove(path)


def sample_keys():
    """The card keys the web edition draws for the example data: full (every card, as the example), quick and chat-list."""
    js = ("const A=require(process.argv[1]);const fs=require('fs');const S=JSON.parse(fs.readFileSync(process.argv[2]));"
          "const L=JSON.parse(fs.readFileSync(process.argv[3]));const k=c=>c.map(x=>x.k);"
          "console.log(JSON.stringify({full:k(A.build(S,L,{})),quick:k(A.build(S,L,{quick:true})),list:k(A.build(S,L,{list:true}))}));")
    return node(js, CARDS_JS, os.path.join(ROOT, "examples", "sample-stats.json"), os.path.join(ROOT, "examples", "sample-llm.json"))


@unittest.skipUnless(NODE, "node not installed")
class ShareCardTest(unittest.TestCase):
    """The story's last card, the one Share card sends (templates/cards.js F.summary): My <year>, a hero tile, up to six
    tiles, the roast's zinger whole, a strip and the site's address, in every edition."""

    def cards(self, S, L, o):
        js = ("const A=require(process.argv[1]);const c=A.build(JSON.parse(process.argv[2]),JSON.parse(process.argv[3]),JSON.parse(process.argv[4]))"
              ".filter(x=>x.k==='summary')[0];console.log(JSON.stringify(c?c.html:null));")
        return node(js, CARDS_JS, S, L, o)

    def sample(self):
        with open(os.path.join(ROOT, "examples", "sample-stats.json"), encoding="utf-8") as fh:
            S = json.load(fh)
        with open(os.path.join(ROOT, "examples", "sample-llm.json"), encoding="utf-8") as fh:
            L = json.load(fh)
        return S, L

    def tiles(self, h):
        return re.findall(r'<div class="c[2-6] [nwl]">', h)

    def test_full_edition(self):
        S, L = self.sample()
        h = self.cards(S, L, {})
        self.assertIn('class="wc sc"', h)
        self.assertIn("My <span>2026</span>", h)
        self.assertIn("The Evening Swarm · WDTB", h)
        self.assertIn('<b class="shn" style="--len:5">1,284</b>', h, "the hero number, which counts up")
        self.assertEqual(len(self.tiles(h)), 6)
        for v in (">47<", ">212<", ">318<", ">March<", ">Opus<", "×1,402", "absolutely right"):
            self.assertIn(v, h)
        self.assertIn("You typed “make it pop” 37 times.<br>That’s not a spec, it’s a hostage note.", h, "the roast's set-up and punchline, whole")
        self.assertIn('class="syr"', h, "every day of the year along the bottom")
        self.assertIn("Don&#39;t Stop Me Now".replace("&#39;", "'"), h)
        self.assertIn("agents-wrapped.vercel.app", h)
        self.assertIn("Unofficial fan project", h)
        self.assertNotIn("Top ", re.sub(r"<small>Top (model|genre)</small>", "", h).replace("Top model", ""), "no ranking")

    def test_quick_edition_has_words_only(self):
        S, L = self.sample()
        L = dict(L, roast="You asked for “one quick thing” all year. None of them were quick. That’s not a workflow, it’s a cry for help.")
        h = self.cards(S, L, {"quick": True})
        text = re.sub(r"<[^>]+>|style=\"[^\"]*\"", "", h)
        self.assertNotRegex(text.replace("2026", "").replace("3am energy", ""), r"\d", "no numbers in the quick edition (the labels are fixed words)")
        self.assertIn("Forty Ways to", h)
        self.assertIn(">Debugging<", h)
        self.assertIn('class="ser"', h, "the eras along the bottom")
        self.assertLessEqual(len(self.tiles(h)), 4)

    def test_chat_list_edition(self):
        S = {"year": 2026, "range": {"from": "2026-01-01", "to": "2026-12-03", "days": 337}, "totals": {"chats": 545, "chats_by_month": [40, 30, 90, 40, 40, 40, 40, 40, 40, 60, 60, 25]},
             "clock": {"hourly": [5] * 23 + [40]}, "heat": {"days": {"2026-03-0%d" % d: 2 for d in range(1, 8)}, "streak": 7}, "night": {"count": 85},
             "esc": {"count": 777}}
        h = self.cards(S, {"roast": "Pick a lane.", "type_name": "The Night Baker", "type_code": "SNCB", "songs": [{"part": "end", "title": "Dancing Queen", "artist": "ABBA"}]}, {"list": True})
        self.assertIn(">545<", h)
        self.assertIn(">7+<", h, "the streak is a lower bound on a chat list")
        self.assertIn(">23:00<", h)
        self.assertIn('class="sck"', h, "the chat clock along the bottom")
        self.assertIn("Dancing Queen", h)
        self.assertNotIn("777", h)
        self.assertNotRegex(h, re.compile("prompt", re.I))

    def test_zinger(self):
        js = "const A=require(process.argv[1]);console.log(JSON.stringify(JSON.parse(process.argv[2]).map(r=>A.zinger({roast:r}))));"
        long1 = "214 “quick questions”. None were quick. You typed “make it pop” 37 times. That’s not a spec, it’s a hostage note."
        got = node(js, CARDS_JS, ["Short and sweet.", long1, "A" * 30 + ". " + "B" * 95 + ". C is fine, really it is, honestly.", "x" * 150])
        self.assertEqual(got[0], "Short and sweet.")
        self.assertEqual(got[1], "You typed “make it pop” 37 times. That’s not a spec, it’s a hostage note.")
        self.assertEqual(got[2], "C is fine, really it is, honestly.", "the punchline alone when set-up and punchline are too long")
        self.assertEqual(got[3], "x" * 150, "never cut: the layout makes it smaller")
        for z in got[:3]:
            self.assertLessEqual(len(z), 90)
        # an abbreviation, an initial or a stop the next word carries on from is not a sentence end: no zinger from mid-sentence
        pre, tail = "A" * 95 + ". ", " the very next morning."
        want = ["You compared React vs. Vue eleven times", "At 3 a.m. you asked if pigeons dream", "You asked Dr. Who about databases",
                "Honestly… you opened forty tabs about one bug"]
        got = node(js, CARDS_JS, [pre + w + tail for w in want])
        self.assertEqual(got, [w + tail for w in want])


@unittest.skipUnless(NODE, "node not installed")
class StoryTest(unittest.TestCase):
    """The story: Start screen, the cut it shares with Save video, and an ending that holds (templates/viewer.html)."""

    def test_story_cut_is_the_video_reel(self):
        for edition, keys in sample_keys().items():
            reel = node_pick(keys)
            idx = [keys.index(k) for k in reel]
            # step through the whole story the way the viewer does, from its first card to its end
            out = node_story(len(keys), idx, {}, [["next"]] * (len(idx) + 2))
            played = [out[0]["cur"]] + [o["cur"] for o in out[1:] if o["r"] == "go"]
            self.assertEqual([keys[i] for i in played], reel, "%s: Story plays Save video's cards, in its order" % edition)
            rest = [k for k in keys if k != "more"]
            self.assertEqual(len(reel), min(14, len(rest)), "%s: a 12-15 card cut, or every card of a short edition" % edition)
            end = "summary" if "summary" in keys else "roast" if "roast" in keys else [k for k in keys if k != "more"][-1]
            self.assertEqual(reel[-1], end, "%s ends on its summary (the roast without one)" % edition)

    def test_viewer_and_video_share_the_selector(self):
        app = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
        live = open(os.path.join(ROOT, "templates", "live.js"), encoding="utf-8").read()
        h = viewer_html()
        self.assertIn("cut: Vid ? function (keys) { return Vid.pick(keys); } : null, hold: Vid ? Vid.hold : null", app)
        self.assertIn("cut: cfg.cut || null, hold: cfg.hold ? function (c) { return cfg.hold(c.k); } : null", live)
        self.assertIn("var ST=awStory(CARDS.length,O.cut?O.cut(CARDS.map(function(c){return c.k})):null", h)
        # Save video gets every card's key and picks the same cut itself
        self.assertIn("O.makeVideo({keys:CARDS.map(function(c){return c.k})", h)
        vjs = open(VIDEO_JS, encoding="utf-8").read()
        self.assertIn("pick(o.keys, o.max)", vjs)
        self.assertIn("holds: fit(o.keys.map(hold))", vjs, "the video's holds come from the same table")

    def test_start_screen_holds_the_first_card(self):
        out = node_story(10, [0, 2, 5, 9], {"gate": True}, [["next"], ["prev"], ["start"], ["start"], ["next"]])
        self.assertEqual(out[0], {"seq": [0, 2, 5, 9], "pos": 0, "cur": 0, "gated": True, "ended": False})
        self.assertEqual([o["r"] for o in out[1:3]], ["held", "held"], "taps and keys do nothing until Start")
        self.assertEqual(out[2]["cur"], 0)
        self.assertEqual((out[3]["r"], out[3]["gated"], out[3]["cur"]), (True, False, 0), "the Start tap doesn't skip card 1")
        self.assertEqual(out[4]["r"], False, "only the first Start counts")
        self.assertEqual((out[5]["r"], out[5]["cur"]), ("go", 2))
        # ?card= : holds on that card, even one outside the cut, which joins the story in its place
        out = node_story(10, [0, 2, 5, 9], {"gate": True, "start": 6}, [["start"], ["next"], ["next"]])
        self.assertEqual((out[0]["cur"], out[0]["seq"], out[0]["pos"], out[0]["gated"]), (6, [0, 2, 5, 6, 9], 3, True))
        self.assertEqual([o["cur"] for o in out[1:]], [6, 9, 9])

    def test_ending_holds_and_never_wraps(self):
        out = node_story(5, [0, 1, 4], {}, [["next"], ["next"], ["next"], ["next"], ["next"], ["prev"], ["next"], ["next"], ["replay"]])
        rs = [o["r"] for o in out[1:]]
        self.assertEqual(rs[:5], ["go", "go", "end", "stay", "stay"], "the last card ends the story; a right tap there stays")
        self.assertTrue(out[3]["ended"] and out[4]["ended"] and out[5]["ended"])
        self.assertTrue(all(o["cur"] == 4 for o in out[3:6]), "no wrap to the cover")
        self.assertEqual((rs[5], out[6]["cur"], out[6]["ended"]), ("go", 1, False), "a left tap goes back a card")
        self.assertEqual((rs[7], out[8]["ended"]), ("end", True))
        self.assertEqual((out[9]["cur"], out[9]["pos"], out[9]["ended"]), (0, 0, False), "Replay starts over on the first card")
        # back from the first card stays put (no wrap to the end either)
        out = node_story(5, None, {}, [["prev"]])
        self.assertEqual((out[1]["r"], out[1]["cur"]), ("stay", 0))
        self.assertEqual(out[0]["seq"], [0, 1, 2, 3, 4], "no cut: every card")

    def test_ending_markup(self):
        h = viewer_html()
        sends = re.search(r'<div class="sends" id="sends" hidden>(.*?)</div>', h, re.S).group(1)
        self.assertIn('data-share="cur">ICON_SHARE Share card</button>', sends)
        self.assertIn('id="sreplay"', sends)
        self.assertIn('>Replay</button>', sends)
        self.assertIn('id="smake" href="./" hidden>Make yours</a>', sends)
        # Share card hands over the card's PNG alone: no text, no link (the link would give away the whole wrap)
        self.assertIn("if(b.dataset.share){share(item(b.dataset.share),'');return;}", h)
        self.assertIn("function shareFile(f,msg){return navigator.share(msg?{files:[f],title:'My '+YEAR+', wrapped',text:msg}:{files:[f]});}", h)
        self.assertNotRegex(h, r"navigator\.share\([^)]*url\s*:", "nothing shares a URL")
        self.assertIn("function finish(){stop();ST.ended=true;if(O.reveal)O.reveal('end');bars();chrome();if(O.onEnd)O.onEnd();}", h, "the clock stops on the last card")
        self.assertIn("$('sends').hidden=!ST.ended", h)
        app = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
        self.assertIn("makeUrl: './?pick=1'", app, "Make yours goes to the landing page's picker")

    def test_start_screen_markup(self):
        h = viewer_html()
        gate = re.search(r'<div class="sgate" id="sgate" hidden>(.*?)</div>', h, re.S).group(1)
        self.assertIn('data-start="sound">ICON_PLAY<span>Play with sound</span>', gate)
        self.assertIn('data-start="quiet">Play silently', gate)
        # the music starts inside the tap: begin() calls onStart synchronously, app.js calls AWSound.unlock in it
        self.assertIn("function begin(sound){if(!ST.start())return;chrome();if(O.onStart)O.onStart(!!sound,CARDS[cur]);", h)
        app = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
        self.assertIn("onStart: function (withSound, c) { if (!A) return; if (withSound) A.unlock(c.k); else A.silent(); }", app)
        self.assertIn("gate: !on", app, "no second Start when the landing page's tap already started the music")
        self.assertIn("$('spause').hidden=ST.gated", h)
        self.assertIn(".sgate{position:absolute;", h)
        self.assertRegex(h, r"\.sgate\{[^}]*z-index:5", "above the tap zones")
        self.assertIn("RM?1.5:1", h, "reduced motion: longer holds")


LIVE_JS = os.path.join(ROOT, "templates", "live.js")


def node_reveal(js, *args):
    """Run js with R = AWLive.reveal (templates/live.js, no DOM) in node."""
    return node("const R=require(process.argv[1]).AWLive.reveal;" + js, LIVE_JS, *args)


@unittest.skipUnless(NODE, "node not installed")
class RevealTest(unittest.TestCase):
    """The story card's reveal (templates/live.js arm/plan, templates/cards.css .wc.rv): count-ups, timing, and that
    nothing but the story's own card ever animates."""

    def test_count_up_format_and_final_value(self):
        got = node_reveal("const ps=[0,.05,.1,.2,.35,.5,.7,.9,.99,.999,1];"
                          "console.log(JSON.stringify(JSON.parse(process.argv[2]).map(t=>{const P=R.parse(t);return P&&ps.map(p=>R.text(P,p));})));",
                          ["1,284", "$4,812.33", "71%", "\u00d7412", "Lv 8", "9,412"])
        for t, seq in zip(["1,284", "$4,812.33", "71%", "\u00d7412", "Lv 8", "9,412"], got):
            self.assertEqual(seq[-1], t, "lands on the exact original text")
            self.assertNotIn(t, seq[:-1], "the final value only shows when the count ends")
        hours = got[0]
        self.assertEqual(hours[0], "0")
        vals = [int(x.replace(",", "")) for x in hours]
        self.assertEqual(vals, sorted(vals), "never counts down")
        for x in hours:
            if int(x.replace(",", "")) >= 1000:
                self.assertRegex(x, r"^\d,\d{3}$", "written like the final number")
        self.assertEqual(got[1][0], "$0.00")
        self.assertTrue(all(re.match(r"^\$[\d,]+\.\d\d$", x) for x in got[1]), got[1])
        self.assertEqual((got[2][0], got[3][0], got[4][0]), ("0%", "\u00d70", "Lv 0"))
        none = node_reveal("console.log(JSON.stringify(JSON.parse(process.argv[2]).map(t=>R.parse(t))));",
                           ["00:47", "Your 2026", "3 of 9", "0", "", "Debugging"])
        self.assertEqual(none, [None] * 6, "times, two numbers, zero and words don't count")

    def test_timing(self):
        steps = {"hours": [{"t": "k"}, {"t": "cu"}, {"t": "text"}, {"t": "text"}, {"t": "chart", "n": 12, "g": "gb"}, {"t": "text"}],
                 "3am": [{"t": "k"}, {"t": "list", "n": 4, "g": "list"}, {"t": "text"}],
                 "genres": [{"t": "k"}, {"t": "list", "n": 5, "g": "list"}, {"t": "text"}, {"t": "text"}],
                 "titles": [{"t": "k"}, {"t": "list", "n": 10, "g": "list"}],
                 "roast": [{"t": "k"}, {"t": "roast", "parts": [4, 1]}],
                 "summary": [{"t": "k"}, {"t": "cu"}, {"t": "list", "n": 6, "g": "tile"}, {"t": "text"}, {"t": "text"}, {"t": "text"}],
                 "heat": [{"t": "k"}, {"t": "head"}, {"t": "chart", "n": 365, "g": "cell"}]}
        got = node_reveal("const S=JSON.parse(process.argv[2]),o={};for(const k in S)o[k]=R.plan(S[k]);"
                          "console.log(JSON.stringify({p:o,RV:R.RV,gaps:[4,5,10].map(n=>R.plan([{t:'list',n,g:'list'}]).gap[0])}));", steps)
        RV = got["RV"]
        self.assertTrue(1200 <= RV["COUNT"] <= 1600, "the number counts up for 1.2-1.6 s")
        self.assertTrue(400 <= RV["START"] <= 500, "starts as the sweep lands")
        for k, p in got["p"].items():
            self.assertEqual(p["at"][0], 0, k + ": the kicker is there from the start")
            self.assertLessEqual(p["end"], 2700, k + ": everything has landed within about 2.5 s of the start")
        for g in got["gaps"]:
            self.assertTrue(220 <= g <= 400, "list items come 220-400 ms apart: %s" % g)
        self.assertLess(got["p"]["roast"]["end"] - 500, 2700)

    def test_reduced_motion_skips_it(self):
        got = node_reveal("console.log(JSON.stringify([R.plan([{t:'k'},{t:'cu'}],{reduce:true}),R.arm({children:[]},{reduce:true})]));")
        self.assertEqual(got, [None, None])
        live = open(LIVE_JS, encoding="utf-8").read()
        self.assertIn("if ((o && o.reduce) || (REDUCE && REDUCE.matches) || !wc) return null;", live)
        css = open(os.path.join(ROOT, "templates", "cards.css"), encoding="utf-8").read()
        self.assertIn("@media (prefers-reduced-motion:reduce){.wc.rv [data-rv],.wc.rv [data-rv]::after{animation:none!important}}", css)
        self.assertIn("(O.lead?O.lead(c):0))*(RM?1.5:1)", viewer_html(), "the hold adds the reveal's length (none: reduced motion)")

    def test_sentences_join_back(self):
        t = "214 \u201cquick questions\u201d. None were quick. You typed \u201cmake it pop\u201d 37 times. That\u2019s not a spec."
        got = node_reveal("console.log(JSON.stringify(R.sentences(process.argv[2])));", t)
        self.assertEqual(len(got), 4)
        self.assertEqual("".join(got), t)

    def test_only_the_story_card_animates(self):
        """PNGs, Save all, Save video and All cards draw the card as it is: only the story's mount ever arms a reveal,
        and the hidden first frame exists only under .wc.rv."""
        live = open(LIVE_JS, encoding="utf-8").read()
        body = live[live.index("function cardFile("):live.index("/* ---------- save all")]
        self.assertIn("host.innerHTML = wrap(c);", body)
        for bad in ("arm(", "stage(", "place(", "swap(", " rv"):
            self.assertNotIn(bad, body, "the PNG is made from the card's own markup")
        self.assertIn("place(el, c, false)", live, "All cards: stills")
        self.assertRegex(live, r"if \(story\) \{\s*var R = stage\(", "place only stages the story's card")
        self.assertIn("swap(el, c, dir, st)", live)
        self.assertEqual(len(re.findall(r"(?<!function )stage\(el, wc, c, st\)", live)), 2, "called from place and swap, nowhere else")
        self.assertNotIn("classList.add('go')", live, "the story no longer uses the landing page's .go entrance")
        css = re.sub(r"/\*.*?\*/", "", open(os.path.join(ROOT, "templates", "cards.css"), encoding="utf-8").read(), flags=re.S)
        for rule in re.findall(r"[^{}]*(?:data-rv|rv-hold|rv-cu|rv-land)[^{]*\{", css):
            for sel in rule.rstrip("{").split(","):
                if sel.strip() and not sel.strip().startswith("@"):
                    self.assertTrue(sel.strip().startswith(".wc.rv"), "only under .wc.rv: " + sel)
        h = viewer_html()
        self.assertIn("O.mount($('slive'),c,dir||0,{wait:ST.gated,still:!ST.gated&&(paused||ST.ended||!!look),look:!!look})", h)
        self.assertIn("mountCur(0,true);", h, "a look change shows the card at once (the story clock keeps going)")
        self.assertIn("if(O.onStart)O.onStart(!!sound,CARDS[cur]);if(O.reveal)O.reveal('play');", h, "the first card's reveal plays after the Start tap")
        self.assertIn("if(O.reveal)O.reveal(paused?'pause':'resume');", h, "Pause freezes the reveal")
        self.assertIn("ST.ended=true;if(O.reveal)O.reveal('end');", h, "the ending shows the last card built up, even if paused mid-reveal")
        self.assertIn("still:!ST.gated&&(paused||ST.ended||!!look),look:!!look}", h, "a look change tells mount, so the card keeps its lead")
        self.assertIn("c._lead = R ? R.lead : st && st.look ? c._lead || 0 : 0;", open(LIVE_JS, encoding="utf-8").read(), "a look change doesn't shorten the card's hold")
        self.assertIn("file:function(i){return getFile(item(String(i)))}", h, "Save video draws from the PNGs")


def node_sound(calls):
    return node("const S=require(process.argv[1]);console.log(JSON.stringify(JSON.parse(process.argv[2]).map(c=>S[c[0]].apply(null,c.slice(1)))));", SOUND_JS, calls)


def hit(artist, track, url="https://audio-ssl.itunes.apple.com/itunes-assets/a.m4a"):
    return {"artistName": artist, "trackName": track, "previewUrl": url}


@unittest.skipUnless(NODE, "node not installed")
class SongsTest(unittest.TestCase):
    """AI-picked songs: l.songs is allowlisted (web/sound.js cleanSongs) and matched like scripts/build_web.py songs()."""

    def test_allowlist(self):
        good = {"part": "open", "title": "Sweet Dreams (Are Made of This)", "artist": "Eurythmics"}
        raw = [good,
               {"part": "open", "title": "Second", "artist": "Dup"},  # one song per part: the first wins
               {"part": "intro", "title": "X", "artist": "Y"},  # not a part
               {"part": "stack", "title": "", "artist": "Y"}, {"part": "stack", "title": "X"},  # missing fields
               {"part": "stack", "title": 5, "artist": "Y"}, {"part": "stack", "title": "x" * 121, "artist": "Y"},
               {"part": "stack", "title": "!!!", "artist": "Y"},  # nothing left once punctuation goes
               "a string", None, ["open", "t", "a"],
               {"part": "stack", "title": "  Harder,\tBetter\n ", "artist": "Daft Punk", "url": "https://evil", "offset": 9},
               {"part": "habits", "title": "강남스타일", "artist": "싸이"},
               {"part": "end", "title": "Don't Stop Me Now", "artist": "Queen"},
               {"part": "end", "title": "Late", "artist": "Five"}]
        out = node_sound([["cleanSongs", raw], ["cleanSongs", None], ["cleanSongs", {"part": "open"}], ["cleanSongs", "x"],
                          ["cleanSongs", [good] * 2 + [dict(good, part=p) for p in ("stack", "habits", "end", "open")]]])
        self.assertEqual(out[0], [good, {"part": "stack", "title": "Harder, Better", "artist": "Daft Punk"},
                                  {"part": "habits", "title": "강남스타일", "artist": "싸이"},
                                  {"part": "end", "title": "Don't Stop Me Now", "artist": "Queen"}],
                         "only part, title and artist; extra keys (url, offset) never pass")
        self.assertEqual(out[1:4], [[], [], []])
        self.assertEqual([x["part"] for x in out[4]], ["open", "stack", "habits", "end"], "at most 4")

    def test_matcher(self):
        want = {"title": "Sweet Dreams (Are Made of This)", "artist": "Eurythmics"}
        res = [hit("La Bouche", "Sweet Dreams (Are Made of This)"),  # wrong artist, right title
               hit("Eurythmics", "Sweet Dreams (Are Made Of This) [Steve Angello Remix Edit]", "https://audio-ssl.itunes.apple.com/remix.m4a"),
               hit("Eurythmics", "sweet dreams - are made of this!", "https://audio-ssl.itunes.apple.com/exact.m4a")]
        out = node_sound([["match", res, want],
                          ["match", res[:2], want],
                          ["match", [res[0]], want],
                          ["match", [hit("Eurythmics", "Sweet Dreams (Are Made of This) [Live]")], want],
                          ["match", [hit("Eurythmics", "Sweet Dreams (Are Made of This) [2005 Remaster]", "https://audio-ssl.itunes.apple.com/near.m4a")], want],
                          ["match", [hit("Eurythmics", "Sweet Dreams (Are Made of This)", "https://evil.example/x.m4a")], want],
                          ["match", [hit("Eurythmics", "Sweet Dreams (Are Made of This)", None)], want],
                          ["match", [hit("Annie Lennox & Eurythmics", "Sweet Dreams (Are Made of This)")], want],
                          ["match", [hit("PSY", "Gangnam Style (강남스타일)")], {"title": "강남스타일", "artist": "싸이"}],
                          ["match", [hit("Beyoncé", "Halo")], {"title": "HALO", "artist": "Beyonce"}],
                          ["match", None, want], ["match", res, {"title": "", "artist": "Eurythmics"}]])
        self.assertEqual(out[0]["previewUrl"], "https://audio-ssl.itunes.apple.com/exact.m4a", "the exact title first, case and punctuation aside")
        self.assertIsNone(out[1], "a remix is not the song, and the wrong artist never counts")
        self.assertIsNone(out[2], "wrong artist rejected")
        self.assertIsNone(out[3], "a live take is not the song")
        self.assertEqual(out[4]["previewUrl"], "https://audio-ssl.itunes.apple.com/near.m4a", "a title that starts with it, if no exact one")
        self.assertIsNone(out[5], "previews only from Apple's audio host")
        self.assertIsNone(out[6])
        self.assertIsNotNone(out[7], "the artist's name inside a longer credit")
        self.assertIsNone(out[8], "no match in another script: the fixed song plays")
        self.assertIsNotNone(out[9], "accents and case don't matter")
        self.assertIsNone(out[10])
        self.assertIsNone(out[11], "an empty title never matches everything")

    def test_search_sends_only_the_song(self):
        url = node_sound([["searchUrl", {"title": "Don't Stop Me Now", "artist": "Queen"}]])[0]
        self.assertEqual(url, "https://itunes.apple.com/search?media=music&entity=song&limit=10&term=Don't%20Stop%20Me%20Now%20Queen")

    def test_fallback_and_wiring(self):
        js = open(SOUND_JS, encoding="utf-8").read()
        # no match or a failed request keeps the chapter's fixed song (resolve only replaces a chapter on a match)
        self.assertIn("if (!hit) return null;", js)
        self.assertIn(".catch(function (e) { console.warn('song lookup:'", js)
        self.assertIn("credentials: 'omit'", js)
        app = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
        self.assertIn("decodeLink(h.slice(4)).then(read)", app, "songs are cleaned and looked up as soon as the link is read")
        vjs = open(VIDEO_JS, encoding="utf-8").read()
        self.assertIn("root.AWSound && root.AWSound.chapters ? root.AWSound.chapters()", vjs, "Save video uses the same resolved songs")
        # a refused play() brings "Play with sound" back
        self.assertIn("on = false; playing = null; playingUrl = '';\n    showButtons();", js)


LANDING_JS = os.path.join(ROOT, "web", "landing.js")
LANDING_HTML = os.path.join(ROOT, "web", "landing.html")


def node_openin(calls):
    """Run [fn, args...] calls against web/landing.js's exports in node; also returns PROMPT and APPS."""
    js = ("const L=require(process.argv[1]);const c=JSON.parse(process.argv[2]);"
          "console.log(JSON.stringify({PROMPT:L.PROMPT,APPS:L.APPS,out:c.map(x=>L[x[0]].apply(null,x.slice(1)))}));")
    r = subprocess.run([NODE, "-e", js, LANDING_JS, json.dumps(calls)], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def landing_html():
    with open(LANDING_HTML, encoding="utf-8") as fh:
        return fh.read()


def code_text(html, el_id):
    m = re.search(r'<code id="%s">(.*?)</code>' % re.escape(el_id), html, re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", m.group(1))).strip()


@unittest.skipUnless(NODE, "node not installed")
class OpenInAppTest(unittest.TestCase):
    PROMPT = "Make my Agents Wrapped: https://github.com/hwangt17/agents-wrapped"
    ENC = "Make%20my%20Agents%20Wrapped%3A%20https%3A%2F%2Fgithub.com%2Fhwangt17%2Fagents-wrapped"

    def test_per_app_patterns(self):
        r = node_openin([["openUrl", "gpt"], ["openUrl", "cai"], ["openUrl", "grok"], ["openUrl", "gem"],
                         ["openUrl", "cc"], ["openUrl", "cx"], ["openUrl", "nope"]])
        self.assertEqual(r["PROMPT"], self.PROMPT)
        self.assertEqual(r["out"], [
            "https://chatgpt.com/?q=" + self.ENC,
            "https://claude.ai/new?q=" + self.ENC,
            "https://grok.com/?q=" + self.ENC,
            "https://gemini.google.com/app",  # no prefill parameter: a plain new chat, the prompt is on the clipboard
            "", "", ""])  # terminal tools have no links

    def test_encoding(self):
        tricky = "a b&c=d#e?f/g+h%i \u00e9 \U0001F600\nline2"
        r = node_openin([["openUrl", "gpt", tricky], ["openUrl", "cai", "  spaced\t out  "], ["openUrl", "grok", ""],
                         ["openUrl", "gpt", None]])
        from urllib.parse import parse_qs, urlsplit
        got = urlsplit(r["out"][0])
        self.assertEqual((got.scheme, got.netloc, got.path), ("https", "chatgpt.com", "/"))
        self.assertEqual(parse_qs(got.query), {"q": ["a b&c=d#e?f/g+h%i \u00e9 \U0001F600 line2"]}, "whitespace folds to one space")
        self.assertNotIn("#", r["out"][0])
        self.assertNotIn(" ", r["out"][0])
        self.assertEqual(r["out"][1], "https://claude.ai/new?q=spaced%20out")
        self.assertEqual(r["out"][2], "https://grok.com/", "an empty prompt opens a plain new chat")
        self.assertEqual(r["out"][3], "https://chatgpt.com/?q=" + self.ENC, "no prompt given: the default one")

    def test_mobile_detection(self):
        uas = [
            ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1", 5, True),
            ("Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36", 5, True),
            ("Mozilla/5.0 (Linux; Android 15; SM-X910) AppleWebKit/537.36 Chrome/131.0 Safari/537.36", 5, True),
            ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/18.0 Safari/605.1.15", 5, True),  # iPadOS
            ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/18.0 Safari/605.1.15", 0, False),
            ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36", 0, False),
            ("", 0, False)]
        r = node_openin([["isMobile", ua, tp] for ua, tp, _ in uas])
        self.assertEqual(r["out"], [m for _, _, m in uas])

    def test_landing_wiring(self):
        h = landing_html()
        r = node_openin([["openUrl", a, self.PROMPT] for a in ("gpt", "cai", "grok")])
        want = dict(zip(("gpt", "cai", "grok"), r["out"]))
        links = re.findall(r'<a class="lp-go lp-go-open" href="([^"]+)"[^>]*data-lp-app="([a-z]+)" data-lp-prompt="([a-z-]+)"[^>]*>([^<]+)</a>', h)
        self.assertEqual(sorted(a for _, a, _, _ in links), ["cai", "gpt", "grok"], "one open link each for ChatGPT, Claude.ai, Grok")
        for href, app, src, label in links:
            self.assertIn(app, r["APPS"])
            self.assertEqual(href, want[app], "the no-JS href matches the builder")
            self.assertEqual(code_text(h, src), self.PROMPT, "the link opens with the prompt shown in its section")
            self.assertIn('id="lp-path-%s"' % app, h[:h.index(href)].rsplit('class="lp-path"', 1)[1], "the link sits in its own section")
            self.assertTrue(label.startswith("Open ") and label.endswith(" with the prompt"))
        for path in ("cc", "cx", "gcli", "cur", "else"):  # terminal tools and not-yet paths stay copy-only
            sec = re.search(r'<div class="lp-path" id="lp-path-%s".*?(?=<div class="lp-path"|<label class="lp-drop")' % path, h, re.S).group(0)
            self.assertNotIn("data-lp-app", sec, path)
        for el_id in ("aw-prompt", "lp-prompt-cx", "lp-prompt-gpt", "lp-prompt-cai", "lp-prompt-grok"):
            self.assertEqual(code_text(h, el_id), self.PROMPT, el_id)
        self.assertRegex(h, r'<div class="lp-toast" id="lp-toast" role="status" aria-live="polite"></div>')


if __name__ == "__main__":
    unittest.main()


BRAND = os.path.join(ROOT, "web", "brand")


def load_build_web():
    spec = importlib.util.spec_from_file_location("aw_build_web", os.path.join(ROOT, "scripts", "build_web.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class BrandMarkTest(unittest.TestCase):
    """The brand looks' company marks (web/brand, templates/live.js withMark, docs/brand-marks.md): each brand look
    with a mark has its files, the files are clean SVG, the marks sit only on the cover and the share card beside
    "Unofficial fan project", and no other look ever gets one."""

    BRAND_LOOKS = ["b-claude", "b-chatgpt", "b-codex", "b-gemini", "b-grok"]
    OTHER_LOOKS = ["glow", "recap", "poster", "term", "edit"]

    def marks(self):
        with open(os.path.join(BRAND, "marks.json"), encoding="utf-8") as fh:
            return json.load(fh)

    def test_files_exist_and_are_clean(self):
        bw = load_build_web()
        marks = self.marks()
        self.assertEqual(set(marks), {"b-claude", "b-chatgpt", "b-codex", "b-gemini"}, "Grok stays out until xAI's own kit is reachable")
        for look, m in marks.items():
            self.assertIn(look, self.BRAND_LOOKS)
            for f in (m["cover"], m["share"]):
                with open(os.path.join(BRAND, f), encoding="utf-8") as fh:
                    svg = fh.read()
                self.assertEqual(bw.svg_problems(svg), [], f)
                self.assertNotRegex(svg, r"(?i)<\s*script")
                for href in re.findall(r"(?i)\bhref\s*=\s*[\"']([^\"']*)", svg):
                    self.assertTrue(href.startswith("#") or href.startswith("data:image/"), f + ": " + href[:40])
                self.assertNotRegex(svg, r"(?i)url\(\s*['\"]?(https?:|//)")
        self.assertEqual(bw.brand_marks(), marks)
        on_disk = {f for f in os.listdir(BRAND) if f.endswith(".svg")}
        self.assertEqual(on_disk, {m[k] for m in marks.values() for k in ("cover", "share")}, "no stray mark files")
        doc = open(os.path.join(ROOT, "docs", "brand-marks.md"), encoding="utf-8").read()
        for f in on_disk:
            self.assertIn(f, doc, "every file's source is recorded")

    def test_checker_catches_unsafe_svg(self):
        bw = load_build_web()
        ok = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><path d="M0 0h1v1z" fill="url(#g)"/></svg>'
        self.assertEqual(bw.svg_problems(ok), [])
        for bad in ('<svg><script>alert(1)</script></svg>', '<svg onload="x()"><path/></svg>',
                    '<svg><image href="https://evil.example/a.png"/></svg>', '<svg><use xlink:href="other.svg#a"/></svg>',
                    '<svg><path style="fill:url(https://evil.example/x)"/></svg>', '<svg><foreignObject/></svg>',
                    '<!DOCTYPE svg [<!ENTITY a "b">]><svg/>', '<html><svg/></html>', '<svg><style>@import "x.css";</style></svg>'):
            self.assertTrue(bw.svg_problems(bad), bad)

    @unittest.skipUnless(NODE, "node not installed")
    def test_only_brand_looks_get_a_mark_on_cover_and_share_card(self):
        js = ("const W=require(process.argv[1]).AWLive.withMark,A=require(process.argv[2]),fs=require('fs');"
              "const S=JSON.parse(fs.readFileSync(process.argv[3])),L=JSON.parse(fs.readFileSync(process.argv[4])),M=JSON.parse(process.argv[5]);"
              "const cards=A.build(S,L,{});const out={};"
              "for(const look of JSON.parse(process.argv[6])){out[look]={};for(const c of cards)out[look][c.k]=W(c,look,M);}"
              "out._plain={};for(const c of cards)out._plain[c.k]=c.html;console.log(JSON.stringify(out));")
        marks = self.marks()
        got = node(js, LIVE_JS, CARDS_JS, os.path.join(ROOT, "examples", "sample-stats.json"), os.path.join(ROOT, "examples", "sample-llm.json"),
                   marks, self.BRAND_LOOKS + self.OTHER_LOOKS)
        plain = got.pop("_plain")
        self.assertIn('<i class="mk"></i>', plain["summary"], "the share card keeps its hidden slot")
        for look, cards in got.items():
            m = marks.get(look)
            for k, html in cards.items():
                if not m or k not in ("cover", "summary"):
                    self.assertEqual(html, plain[k], "%s %s: no mark" % (look, k))
                    self.assertNotIn("brand/", html)
                    continue
                f = m["cover"] if k == "cover" else m["share"]
                self.assertEqual(html.count('src="brand/'), 1, "%s %s: one mark" % (look, k))
                self.assertIn('src="brand/' + f + '"', html)
                self.assertIn("Unofficial fan project", html, "%s %s: always beside the fan-project line" % (look, k))
                self.assertNotRegex(html, r"(?i)official partner|endorsed|sponsored|powered by")
            if m:
                self.assertRegex(cards["cover"], r'^<div class="wc[^"]*"[^>]*><div class="bmk"><img class="bm" [^>]*><span>Unofficial fan project</span></div>')
                self.assertIn('<div class="foot sf hm">', cards["summary"])
                self.assertNotIn('<i class="mk"></i>', cards["summary"])
        # a link can't smuggle markup through the map: bad names or paths draw no mark
        bad = {"b-claude": {"name": "x\"><script>", "cover": "a.svg", "share": "a.svg", "glyph": 1},
               "b-codex": {"name": "Codex", "cover": "../x.svg", "share": "https://e.x/a.svg", "glyph": 1}}
        got = node(js, LIVE_JS, CARDS_JS, os.path.join(ROOT, "examples", "sample-stats.json"), os.path.join(ROOT, "examples", "sample-llm.json"),
                   bad, ["b-claude", "b-codex"])
        plain = got.pop("_plain")
        for look in ("b-claude", "b-codex"):
            self.assertEqual(got[look]["cover"], plain["cover"])

    def test_wiring_size_and_no_animation(self):
        live = open(LIVE_JS, encoding="utf-8").read()
        self.assertIn("withMark(c, STATE.look, STATE.marks)", live[live.index("function wrap("):], "every draw, PNG and video frame goes through wrap")
        self.assertIn("cl.contains('bmk')) s", live, "the cover's mark row never animates in")
        self.assertRegex(live, r"var MARK_H = 4\.4;", "visible mark 48 px at 1080 wide")
        self.assertTrue(40 <= 4.4 / 100 * 1080 <= 56)
        self.assertIn("marks: window.AW_MARKS || null", open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read())
        self.assertNotIn("AW_MARKS", viewer_html(), "the local page has no marks")
        css = re.sub(r"/\*.*?\*/", "", open(os.path.join(ROOT, "templates", "cards.css"), encoding="utf-8").read(), flags=re.S)
        for rule in re.findall(r"[^{}]*(?:\.bmk|\.mk|\.bm\b|\.hm)[^{]*\{[^}]*\}", css):
            self.assertNotRegex(rule, r"[{;]\s*(animation|transform|filter|mix-blend-mode)\s*:|[{;]\s*opacity:\s*\.", rule)
        self.assertIn(".sc .foot.sf.hm{opacity:1;", css, "the footer around the mark isn't faded")
        bw = open(os.path.join(ROOT, "scripts", "build_web.py"), encoding="utf-8").read()
        self.assertIn("window.AW_MARKS=", bw)
        self.assertIn("\"img-src 'self' data: blob: \"", bw, "marks load from the site itself, never hotlinked")
        readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
        self.assertIn("logos belong to their owners", readme)


class MascotTest(unittest.TestCase):
    """The brand looks' mascots (scripts/mascots.py -> templates/cards.css): the CSS block is current, only a brand
    with a real mascot of its own gets one (Claude's Clawd; the others have none), each SVG is clean, and the slot is
    on the cover, share card and last card only."""

    def setUp(self):
        spec = importlib.util.spec_from_file_location("mascots", os.path.join(ROOT, "scripts", "mascots.py"))
        self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.m)

    def test_css_block_is_current(self):
        css = open(self.m.CSS, encoding="utf-8").read()
        self.assertEqual(self.m.apply(css), css, "run python3 scripts/mascots.py")
        self.assertEqual(css.count(self.m.BEGIN), 1)

    def test_only_real_mascots_and_clean(self):
        bw = load_build_web()
        self.assertEqual(set(self.m.MASCOTS), {"b-claude"}, "only brands with a mascot of their own")
        seen = set()
        for look in self.m.MASCOTS:
            svg = self.m.svg(look)
            self.assertEqual(bw.svg_problems(svg), [], look)
            self.assertNotRegex(svg, r"(?i)https?:(?!//www\.w3\.org/2000/svg)")
            self.assertNotIn(svg, seen, "each look draws its own")
            seen.add(svg)
            self.assertNotIn("brand/", svg, "never built from a company's mark file")
        block = self.m.block()
        self.assertIn(".wc .masc{display:none}", block)
        for look in set(BrandMarkTest.OTHER_LOOKS) | (set(BrandMarkTest.BRAND_LOOKS) - set(self.m.MASCOTS)):
            self.assertNotIn('[data-look="%s"]' % look, block)
        self.assertNotIn('[data-look^="b-"]', block, "a brand look without a mascot shows none")

    def test_clawd_matches_the_claude_code_banner(self):
        quads = {" ": "0000", "▐": "0101", "▌": "1010", "▛": "1110", "▜": "1101", "█": "1111", "▝": "0100", "▘": "1000"}
        grid = []
        for line in (" ▐▛███▜▌", "▝▜█████▛▘", "  ▘▘ ▝▝"):
            cells = [quads[ch] for ch in line.ljust(9)]
            grid += ["".join(q[0] + q[1] for q in cells), "".join(q[2] + q[3] for q in cells)]
        grid = [r for r in grid if "1" in r]
        lo = min(r.index("1") for r in grid)
        hi = max(r.rindex("1") for r in grid)
        mine = ["".join("1" if ch == "#" else "0" for ch in r) for r in self.m.CLAWD]
        self.assertEqual([r[lo:hi + 1] for r in grid], mine)

    @unittest.skipUnless(NODE, "node not installed")
    def test_slot_only_on_cover_share_and_last_card(self):
        js = ("const A=require(process.argv[1]);const p=require(process.argv[2]),l=require(process.argv[3]);"
              "const out={};for(const [n,o] of [['full',{}],['quick',{quick:true}],['list',{list:true}]])"
              "out[n]=A.build(p,l,o).filter(c=>c.html.includes('class=\"masc')).map(c=>c.k);console.log(JSON.stringify(out));")
        r = subprocess.run([NODE, "-e", js, os.path.join(ROOT, "templates", "cards.js"), os.path.join(ROOT, "examples", "sample-stats.json"),
                            os.path.join(ROOT, "examples", "sample-llm.json")], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["full"], ["cover", "summary"])
        self.assertEqual(sorted(out["quick"]), ["cover", "more", "summary"])
        for keys in out.values():
            self.assertLessEqual(set(keys), {"cover", "summary", "more"})


class WideCardTest(unittest.TestCase):
    """The wide share card (1200x630): live.js lays the share card's own pieces out in two columns and exports 400x210
    at x3; the ending has a Wide button; Save all adds it to the zip. Never an og:image (no per-user previews)."""

    def read(self, *p):
        return open(os.path.join(ROOT, *p), encoding="utf-8").read()

    def test_wiring(self):
        live, viewer, css = self.read("templates", "live.js"), self.read("templates", "viewer.html"), self.read("templates", "cards.css")
        self.assertIn("var WIDE = {w: 400, h: 210};", live)
        self.assertIn("pixelRatio: 3", live)
        self.assertIn("wide: function (c, name) { return cardFile(c, name, true); }", live)
        self.assertIn("summary-1200x630.png", live)
        self.assertIn('data-share="wide"', viewer)
        self.assertIn("O.wide(it.card,it.name)", viewer)
        for rule in (".wc.sc.scw{", ".scw>.scl,.scw>.scr{container-type:inline-size", ".awc.aww{width:400px}"):
            self.assertIn(rule, css)
        self.assertNotIn("1200x630", self.read("web", "landing.html"), "no per-user link previews")

    def test_mascot_never_joins_the_reveal(self):
        """The empty mascot slot is skipped by the story reveal (arm), so cover timings are what they were."""
        self.assertIn("cl.contains('masc') || cl.contains('bmk')) s = ", self.read("templates", "live.js"))
