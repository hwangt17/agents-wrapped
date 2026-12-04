"""Tests for the in-chat cards: scripts/collect/chat_cards.py, its copy in chat/CHAT.md section C, and --cards.

Run: python3 -m unittest discover -s tests
"""

import ast
import contextlib
import datetime
import io
import json
import os
import re
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from collect import chat, chat_cards as cc  # noqa: E402

CHAT_MD = os.path.join(ROOT, "chat", "CHAT.md")
HANGUL = re.compile("[\u1100-\u11ff\u3130-\u318f\uac00-\ud7af]")
try:
    from PIL import Image
except ImportError:
    Image = None


def run(*a, **k):
    """cc.cards without its printed paths in the test output; returns (files, boxes)."""
    with contextlib.redirect_stdout(io.StringIO()):
        files = cc.cards(*a, **k)
    return files, list(cc.BOXES)


def md():
    with open(CHAT_MD, encoding="utf-8") as fh:
        return fh.read()


def section(letter):
    m = re.search(r"^## %s\. .*?(?=^## |\Z)" % letter, md(), re.S | re.M)
    assert m, "CHAT.md has no section " + letter
    return m.group(0)


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as fh:
        return json.load(fh) if p[-1].endswith(".json") else fh.read()


def links():
    """One link per edition, from made-up data: full (the sample), chat list (Claude.ai), chat list (ChatGPT, Korean
    titles), quick and interview."""
    S, L = read("examples", "sample-stats.json"), dict(read("examples", "sample-llm.json"), handle="sam")
    rows = [["u%d" % i, "2026-%02d-%02dT%02d:%02d:00+00:00" % (3 + i % 9, 1 + i % 27, (i * 7) % 24, i % 60), "Chat %d" % i,
             ["Coding", "Trip planning", "Writing", "Recipes"][i % 4]] for i in range(60)]
    today = datetime.date(2026, 12, 4)
    LL = {"handle": "sam", "titles": ["Fix the Figma plugin", "Rent prices in Lisbon", "Birthday toast draft", "Why is my build slow"],
          "three_am": [{"time": "02:40", "text": "Is bread alive"}, {"time": "03:12", "text": "Tide tables for the weekend"}, {"time": "01:05", "text": "Why cats knock things over"}],
          "type_code": "SNCB", "type_name": "The Night Baker", "type_why": ["One tab at a time.", "", "You ask for sources.", "Short asks."],
          "roast": "You asked whether bread is alive. Twice. At three in the morning.", "toast": "You keep showing up.",
          "book": {"title": "Forty Ways to Proof", "blurb": "A novel in too many chats."}, "genre_surprise": "Bread science"}
    ko = [["", "202611%02dT%02d:%02d" % (1 + i % 28, (i * 5) % 24, i % 60), "Chat %d" % i, ["메뉴 번역", "Race pacing math", "여행 계획"][i % 3]] for i in range(39)]
    KS = chat.list_stats(ko, 2026, "Asia/Seoul", src="chatgpt", today=today)
    KL = dict(LL, titles=["주말 러닝 코스 추천", "엑셀 함수 질문", "Fix the Figma plugin", "제주도 여행 일정 짜기", "Menu translation help"],
              three_am=[{"time": "02:10", "text": "잠이 안 올 때 뭐 하지"}, {"time": "03:30", "text": "고양이가 포도 먹어도 돼?"}, {"text": "Is cereal soup"}],
              type_name="새벽 러너", genres=chat.list_genres(ko, 2026))
    Q = {"handle": "sam", "roast": "You ask AI to pick lunch, then ignore it.", "toast": "Curious about everything.", "type_name": "The Night Owl",
         "type_code": "SNCE", "type_why": ["You finish one thing first.", "", "You ask for sources.", "Your prompts read like briefs."],
         "eras": [{"months": "Jan–Mar", "name": "The Setup Era"}, {"name": "The Sourdough Phase"}, {"name": "Q3 Era"}],
         "diary": ["They asked me to rename everything. Again.", "Day 3 was rough."], "book": {"title": "Forty Ways to Say Fix It", "blurb": "A novel."},
         "titles": ["Fix the flaky login", "Rent prices", "Birthday toast", "Top 5 snacks"], "genres": [{"name": "Flaky test hunts", "share": 40}, {"name": "Toast writing"}],
         "three_am": ["Can cats eat grapes", "Is it too late to learn piano", "What if the moon had 2 moons"]}
    LS = chat.list_stats(rows, 2026, "America/New_York", end=True, today=today)
    return {"full": chat.link(S, L)[1], "list-claude": chat.list_link(LS, dict(LL, genres=chat.list_genres(rows, 2026)))[1],
            "list-chatgpt-ko": chat.list_link(KS, KL, src="chatgpt")[1], "quick": chat.quick_link(Q, 2026)[1],
            "interview": chat.quick_link(dict(Q, via="answers", handle=""), 2026)[1]}


class BlockTest(unittest.TestCase):
    def test_chat_md_block_equals_module(self):
        blocks = [b for b in re.findall(r"```python\n(.*?)```", md(), re.S) if b.startswith("# Agents Wrapped in-chat cards")]
        self.assertEqual(len(blocks), 1, "CHAT.md should have exactly one cards block")
        self.assertEqual(blocks[0], read("scripts", "collect", "chat_cards.py"))
        self.assertTrue(blocks[0].isascii(), "keep the block ASCII (\\u escapes) so it copies cleanly")
        self.assertLess(len(blocks[0].splitlines()), 230)

    def test_no_shared_names_with_other_blocks(self):
        """Chat sandboxes share one namespace: re-running a link block after the cards block must not overwrite its names."""
        def names(src):
            out = set()
            for node in ast.parse(src).body:
                for x in ast.walk(node):
                    if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store) and x.col_offset == getattr(node, "col_offset", -1) or \
                            isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store) and node is not x and not isinstance(node, (ast.FunctionDef, ast.Lambda)):
                        out.add(x.id)
                    if isinstance(x, ast.FunctionDef) and (x is node or isinstance(node, (ast.If, ast.Try))):
                        out.add(x.name)
            return out
        blocks = re.findall(r"```python\n(.*?)```", md(), re.S)
        cards = [b for b in blocks if b.startswith("# Agents Wrapped in-chat cards")][0]
        mine = names(cards)
        self.assertIn("cards", mine)
        for b in blocks:
            if b is not cards:
                self.assertFalse(mine & names(b), b[:40])

    def test_reply_step_shows_the_cards(self):
        five, c = section("5"), section("C")
        for must in ("00-all-cards.png", "agents-wrapped-cards.zip", "never just mention", "Want the video, music and 10 looks? [Open your Agents Wrapped](<the link>)",
                     "ChatGPT", "Claude.ai", "/mnt/user-data/outputs/agents-wrapped/", "can't show images", "Pillow is missing"):
            self.assertIn(must, five, must)
        self.assertNotIn("whole result", md())
        self.assertNotIn("There is no video in the chat edition", md())
        self.assertIn("cards(link)", c)
        for letter in ("Q", "L"):
            self.assertIn("cards(link)", section(letter), letter)
        self.assertIn("draw the cards (section C)", section("I"))
        self.assertIn("--cards", section("4"))


@unittest.skipUnless(Image, "Pillow needed")
class RenderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.fonts = cc.find_fonts()
        cls.links = links()
        cls.out = {}
        for name, url in cls.links.items():
            cls.out[name] = run(url, out=os.path.join(cls.tmp.name, name), fonts=cls.fonts, show=False)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def check_boxes(self, boxes, files):
        """Every text sits inside the margins, and nothing but the footer comes near the bottom."""
        self.assertTrue(boxes)
        for card, text, (x0, y0, x1, y1) in boxes:
            where = "%s: %r %s" % (card, text, (x0, y0, x1, y1))
            self.assertGreaterEqual(x0, cc.M - 2, where)
            self.assertLessEqual(x1, cc.W - cc.M + 2, where)
            self.assertGreaterEqual(y0, cc.M - 2, where)
            self.assertLessEqual(y1, cc.H - cc.M + 14, where)
            if not text.startswith(("AGENTS WRAPPED", "@")):
                self.assertLessEqual(y1, cc.H - cc.M - 50, where)
        for f in files[1:-1]:  # the margins are empty: only the background (the cover's disc bleeds off the right edge)
            im = Image.open(f).convert("RGB")
            strips = [(0, 0, cc.M - 4, cc.H), (0, 0, cc.W, cc.M - 4), (0, cc.H - cc.M + 24, cc.W, cc.H)]
            if not f.endswith("cover.png"):
                strips.append((cc.W - cc.M + 4, 0, cc.W, cc.H))
            for s in strips:
                self.assertEqual(im.crop(s).getcolors(), [((s[2] - s[0]) * (s[3] - s[1]), cc.BG)], (f, s))

    def test_every_edition(self):
        for name, (files, boxes) in self.out.items():
            with self.subTest(name):
                self.assertTrue(files[0].endswith("00-all-cards.png") and files[-1].endswith("agents-wrapped-cards.zip"))
                pngs = files[1:-1]
                self.assertTrue(6 <= len(pngs) <= 9, (name, pngs))
                for f in pngs:
                    with Image.open(f) as im:
                        self.assertEqual(im.size, (1080, 1920), f)
                with Image.open(files[0]) as im:
                    self.assertLess(im.size[0], 1300)
                with zipfile.ZipFile(files[-1]) as z:
                    self.assertEqual(sorted(z.namelist()), sorted(os.path.basename(f) for f in files[:-1]))
                self.check_boxes(boxes, files)
                texts = " ".join(t for _, t, _ in boxes)
                self.assertIn("AGENTS WRAPPED ’26", texts.replace("'", "’"))

    def test_editions_pick_their_cards(self):
        keys = {n: [re.sub(r"^\d+-|\.png$", "", os.path.basename(f)) for f in files[1:-1]] for n, (files, _) in self.out.items()}
        self.assertEqual(keys["full"][:3], ["cover", "hours", "clock"])
        self.assertEqual(keys["full"][-1], "summary")
        for k in ("3am", "genres", "type", "roast"):
            self.assertIn(k, keys["full"])
        for n in ("quick", "interview"):
            self.assertFalse({"hours", "clock", "summary"} & set(keys[n]), n)
            for k in ("roast", "type", "eras", "diary", "book"):
                self.assertIn(k, keys[n], (n, k))
        self.assertIn("titles", keys["list-claude"])

    def test_labels_like_the_site(self):
        t = {n: [x[1] for x in boxes] for n, (_, boxes) in self.out.items()}
        full, lc, lk, quick, inter = (" | ".join(t[n]) for n in ("full", "list-claude", "list-chatgpt-ko", "quick", "interview"))
        self.assertIn("1,284", full)
        self.assertIn("hours together", full)
        self.assertIn("(local time)", full)
        self.assertIn("@sam", full)
        self.assertIn("From your Claude.ai chat list (chats in Projects not included)", lc)
        self.assertIn("This year you were in", lc)
        self.assertIn("Your last 39 chats, since 1 Nov", lk)                  # the coverage line, on the counted cards
        self.assertIn("Since 1 Nov you were in", lk)
        self.assertIn("From your recent ChatGPT history", lk)
        self.assertIn("Counted from the times ChatGPT shows for your recent chats.", lk.replace(" | ", " "))
        self.assertIn("Counted by when each chat was last active.", lc.replace(" | ", " "))
        self.assertIn("Your top chat genres |", lc + " |")                    # counted shares: no "(our guess)", as on the site
        self.assertIn("Your agent type (our guess)", lc)
        self.assertNotIn("this year", lk.lower())
        self.assertIn("(our guess)", quick)
        self.assertIn("(from your answers)", inter)
        self.assertIn("@you", inter)                                           # no handle: @you, as on the site

    def test_no_digits_in_quick_text(self):
        for n in ("quick", "interview"):
            for card, text, _ in self.out[n][1]:
                if text.startswith(("AGENTS WRAPPED", "@")):
                    continue
                self.assertNotRegex(re.sub(r"\b2026\b|\b3am\b", "", text), r"\d", (n, card, text))   # the year and "3am" labels, as on the site
        q = " ".join(t for _, t, _ in self.out["quick"][1])
        for gone in ("moon", "Q3", "Top 5", "40%"):
            self.assertNotIn(gone, q)

    def test_korean(self):
        texts = " ".join(t for _, t, _ in self.out["list-chatgpt-ko"][1])
        if self.fonts.get("cjk") and cc.covers(self.fonts["cjk"], "가힣"):
            self.assertIn("주말 러닝 코스 추천", texts)
            self.assertIn("새벽 러너", texts)
        latin = self.fonts.get("bold")
        if not latin or cc.covers(latin, "가"):
            self.skipTest("no Latin-only font here to simulate a sandbox without Korean")
        with tempfile.TemporaryDirectory() as d:
            files, boxes = run(self.links["list-chatgpt-ko"], out=d, fonts={"bold": latin, "reg": self.fonts.get("reg"), "cjk": None}, show=False)
            self.assertFalse([t for _, t, _ in boxes if HANGUL.search(t)])     # dropped, never drawn as boxes
            texts = " ".join(t for _, t, _ in boxes)
            for keep in ("Is cereal soup", "Race pacing math", "Your last 39 chats", "Type SNCB"):   # the type name was Korean: the code stands in
                self.assertIn(keep, texts)
            self.assertFalse([f for f in files if f.endswith("titles.png")])      # two drawable titles are too few for the card
            self.assertTrue(6 <= len(files) - 2 <= 9)
            self.check_boxes(boxes, files)

    def test_glyph_check(self):
        latin = self.fonts.get("bold")
        if not latin:
            self.skipTest("no TrueType font")
        cc.FONTS.clear(); cc.FONTS.update({"bold": latin, "reg": None, "cjk": None}); cc._G.clear(); cc._F.clear()
        self.assertTrue(cc.covers(latin, "Night Shift 45%"))
        self.assertEqual(cc.pick("caf\u00e9 \U0001F600")[0], "caf\u00e9")   # emoji dropped, the rest kept
        if not cc.covers(latin, "\uac00"):
            self.assertEqual(cc.pick("\uc548\ub155 hi"), (None, None))       # no font for it: the line is dropped

    def test_long_text_never_overflows(self):
        long = {"handle": "a-very-long-handle-name-indeed", "roast": "You asked again. " * 120, "toast": "Kind. " * 80,
                "type_code": "WNTE", "type_name": "The Extraordinarily Persistent Midnight Refactorer Of Everything",
                "type_why": ["x " * 90, "y " * 90, "z " * 90, "w " * 90], "titles": ["Supercalifragilisticexpialidocious" * 4, "a " * 200, "Why", "Short"],
                "genres": [{"name": "Unbelievablylongsinglewordgenre" * 3, "share": 60}, {"name": "b " * 60, "share": 40}],
                "book": {"title": "A Title That Goes On " * 12, "blurb": "Blurb. " * 50}, "eras": [{"months": "Jan", "name": "Era " * 30}] * 6,
                "diary": ["Day. " * 100] * 3, "three_am": [{"time": "03:00", "text": "Why " * 60}] * 4}
        S = dict(read("examples", "sample-stats.json"))
        for url in (chat.link(S, long)[1], chat.quick_link(long, 2026)[1], chat.quick_link(dict(long, titles=["가나다라마바사아자차카타파하" * 12] * 4), 2026)[1]):
            with tempfile.TemporaryDirectory() as d:
                files, boxes = run(url, out=d, fonts=self.fonts, show=False)
                self.check_boxes(boxes, files)
                self.assertTrue(any(t.endswith(("…", "...")) for _, t, _ in boxes))

    def test_last_resort_font(self):
        """No TrueType font found at all: Pillow's own font still draws every card."""
        with tempfile.TemporaryDirectory() as d:
            files, boxes = run(self.links["full"], out=d, fonts={}, show=False)
            self.assertTrue(6 <= len(files) - 2 <= 9)
            self.assertTrue(boxes)

    def test_cli_cards(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "cards")
            with contextlib.redirect_stdout(io.StringIO()):
                rc = chat.main(["--stats", os.path.join(ROOT, "examples", "sample-stats.json"), "--llm", os.path.join(ROOT, "examples", "sample-llm.json"),
                                "--look", "term", "--cards", out])
            self.assertEqual(rc, 0)
            self.assertTrue(os.path.exists(os.path.join(out, "00-all-cards.png")))
            self.assertTrue(os.path.exists(os.path.join(out, "agents-wrapped-cards.zip")))

    def test_payload_dict_input_keeps_the_rules(self):
        """A payload dict (not a link) gets the same no-digit rule in the quick edition."""
        with tempfile.TemporaryDirectory() as d:
            _, boxes = run({"v": 1, "q": 1, "s": {"year": 2026}, "l": {"roast": "You typed 42 prompts.", "toast": "Kind.", "titles": ["A", "B 2", "C", "D"]}}, out=d, fonts=self.fonts, show=False)
            texts = [t for _, t, _ in boxes]
            self.assertNotIn("You typed 42 prompts.", texts)
            self.assertNotIn("B 2", texts)

    def test_odd_payloads(self):
        """Missing fields, a share out of range and one huge unbroken word: cards still come out, and quickly."""
        import time
        odd = [{}, {"q": 2}, {"q": 1, "l": {"titles": [], "genres": [], "three_am": []}},
               {"l": {"genres": [{"name": "a", "share": 1e30}, {"name": "b", "share": -5}]}},
               {"s": {"year": 2026}, "l": {"roast": "A" * 100000, "titles": ["漢" * 5000] * 4}}]
        for p in odd:
            with tempfile.TemporaryDirectory() as d:
                t = time.time()
                files, boxes = run(p, out=d, fonts=self.fonts, show=False)
                self.assertGreaterEqual(len(files), 3, p)
                self.assertLess(time.time() - t, 20, "too slow")
                self.check_boxes(boxes, files)


if __name__ == "__main__":
    unittest.main()
