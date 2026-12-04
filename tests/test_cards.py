"""Tests for the in-chat cards: scripts/collect/chat_cards.py, its copy in chat/CHAT.md blocks C1 and C2, hero(),
--hero and --cards, and what ChatGPT has to type on each path.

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
HANGUL = re.compile("[ᄀ-ᇿ㄰-㆏가-힯]")
try:
    from PIL import Image
except ImportError:
    Image = None

# What ChatGPT types on each path (bytes of the CHAT.md code blocks it copies), measured on 4 Dec 2026, with a little
# headroom. Before this change: B 34,945 (13,709 + 21,176 + the calls), L 30,361 (39,174 with L6's re-run of the count
# block), Q and I 22,606, C 21,176. Keep these from creeping back up.
BUDGET = {"B first look": 17800, "B cards": 25600, "B total": 30500, "L first look": 16000, "L total": 25000, "Q": 17400, "C": 17400}


def run(*a, **k):
    """cc.cards without its printed paths in the test output; returns (files, boxes, printed)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        files = cc.cards(*a, **k)
    return files, list(cc.BOXES), buf.getvalue()


def md():
    with open(CHAT_MD, encoding="utf-8") as fh:
        return fh.read()


def blocks():
    return re.findall(r"```python\n(.*?)```", md(), re.S)


def block(start):
    b = [x for x in blocks() if x.startswith(start)]
    assert len(b) == 1, start
    return b[0]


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
          "book": {"title": "Forty Ways to Proof", "blurb": "A novel in too many chats."}, "genre_surprise": "Bread science",
          "songs": [{"part": "end", "title": "Under Pressure", "artist": "Queen"}]}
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
         "three_am": ["Can cats eat grapes", "Is it too late to learn piano", "What if the moon had 2 moons"],
         "songs": [{"part": "open", "title": "7 Rings", "artist": "Ariana Grande"}, {"part": "end", "title": "Mr. Blue Sky", "artist": "Electric Light Orchestra"}]}
    LS = chat.list_stats(rows, 2026, "America/New_York", end=True, today=today)
    return {"full": chat.link(S, L)[1], "list-claude": chat.list_link(LS, dict(LL, genres=chat.list_genres(rows, 2026)))[1],
            "list-chatgpt-ko": chat.list_link(KS, KL, src="chatgpt")[1], "quick": chat.quick_link(Q, 2026)[1],
            "interview": chat.quick_link(dict(Q, via="answers", handle=""), 2026)[1]}


def keys_of(files):
    return [re.sub(r"^\d+-|\.png$", "", os.path.basename(f)) for f in files if re.match(r"^\d\d-(?!all)", os.path.basename(f))]


class BlockTest(unittest.TestCase):
    def test_chat_md_blocks_equal_module(self):
        c1, c2 = block("# Agents Wrapped in-chat cards, block C1"), block("# Block C2")
        self.assertEqual(c1 + c2, read("scripts", "collect", "chat_cards.py"))
        self.assertTrue((c1 + c2).isascii(), "keep the blocks ASCII (\\u escapes) so they copy cleanly")
        self.assertEqual([b for b in blocks() if "Agents Wrapped in-chat cards" in b], [c1])

    def test_no_shared_names_with_other_blocks(self):
        """Chat sandboxes share one namespace: re-running another block after C1 and C2 must not overwrite their names."""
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
        kit = block("# Agents Wrapped in-chat cards, block C1") + block("# Block C2")
        mine = names(kit)
        for must in ("cards", "hero", "quick_link", "aw_pack"):
            self.assertIn(must, mine)
        for b in blocks():
            if not b.startswith(("# Agents Wrapped in-chat cards", "# Block C2")):
                self.assertFalse(mine & names(b), b[:40])

    def test_byte_budget_per_path(self):
        """What ChatGPT types before the first image, before the cards and in all, per path."""
        n = lambda s: len(s.encode("utf-8"))
        b1, b2 = n(block("ZIP, YEAR, TZ")), n(block("# Agents Wrapped chat fallback, block B2"))
        c1, c2 = n(block("# Agents Wrapped in-chat cards, block C1")), n(block("# Block C2"))
        l3, l4, l6 = n(block("import json, os\nrows = [")), n(block("ROWS, YEAR, TZ, END, SRC")), n(block("def list_link("))
        got = {"B first look": b1 + c1 + len("hero(S)"), "B cards": b1 + c1 + c2 + 50, "B total": b1 + c1 + c2 + b2 + 100,
               "L first look": l3 + l4 + c1 + len("hero(S, SRC)"), "L total": l3 + l4 + c1 + c2 + l6 + 50, "Q": c1 + c2 + 60, "C": c1 + c2}
        for k, v in got.items():
            self.assertLessEqual(v, BUDGET[k], "%s: %d bytes" % (k, v))
        self.assertLess(got["B first look"], 34945 * 0.6)               # the first image comes after less than 60% of the old typing
        self.assertLess(got["L total"], 39174 * 0.7)
        self.assertNotIn("def quick_link", "".join(b for b in blocks() if not b.startswith("# Block C2")))   # one copy of the link code

    def test_flow_has_no_style_question(self):
        one = section("1")
        self.assertIn("Which city's time are you on?", one)
        self.assertNotIn("Which style?", md())
        self.assertNotIn("<style>", md())
        self.assertNotIn("LOOK", md())
        for letter in ("Q", "I", "L"):
            self.assertNotRegex(section(letter), r"ask the style|together with the\s+style", letter)

    def test_first_look_and_reply(self):
        two, five, c = section("2"), section("5"), section("C")
        for must in ("--hero", "hero(S)", "Here's a first look. Writing your roast now", "00-first-look.png"):
            self.assertIn(must, two, must)
        self.assertIn("hero(S, SRC)", section("L"))
        self.assertNotIn("hero(", section("Q"))                                # quick and interview: no counts, no first look
        for must in ("SHOW:", "each one once", "00-all-cards.png", "summary-1200x630.png", "go only in the zip", "agents-wrapped-cards.zip",
                     "Want the video, music and 10 looks? [Open your Agents Wrapped](<the link>)", "/mnt/user-data/outputs/agents-wrapped/",
                     "can't show images", "Pillow is missing", "Don't add them to your reply again"):
            self.assertIn(must, five, must)
        for must in ("Fetch, don't type", "curl -fsSLO https://raw.githubusercontent.com/hwangt17/agents-wrapped/main/scripts/collect/chat_cards.py",
                     "from chat_cards import *", "If the download or the import fails, type C1 and C2"):
            self.assertIn(must, c, must)
        # every fetch is from our repo's main branch, nothing else
        for u in re.findall(r"https://raw\.githubusercontent\.com/\S+", md()):
            self.assertTrue(u.startswith("https://raw.githubusercontent.com/hwangt17/agents-wrapped/main/"), u)
        self.assertIn('cards({"s": S, "l": llm})', section("4"))
        for letter in ("Q", "L"):
            self.assertIn("cards(link)", section(letter), letter)
        self.assertIn("draw the cards (section C)", section("I"))
        self.assertIn("--cards", section("4"))

    def test_songs_documented(self):
        three = section("3")
        for must in ('"songs"', '"part"', "open", "stack", "habits", "end", "60 characters", "Nothing explicit", "sure of"):
            self.assertIn(must, three, must)
        self.assertIn('"songs"', section("Q"))
        self.assertIn("`songs`", section("L"))
        self.assertIn("songs", read("SKILL.md"))


@unittest.skipUnless(Image, "Pillow needed")
class RenderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.fonts = cc.find_fonts()
        cls.links = links()
        cls.out = {name: run(url, out=os.path.join(cls.tmp.name, name), fonts=cls.fonts, display=False) for name, url in cls.links.items()}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def check(self, files, boxes):
        """Every text inside the frame and at least 40 px on a 1080x1920 card (22 px on the 1200x630 one); story cards
        in the chat, then the wide summary, the contact sheet and the zip."""
        self.assertTrue(files[-1].endswith("agents-wrapped-cards.zip") and files[-2].endswith("00-all-cards.png"))
        story = [f for f in files if re.match(r"^\d\d-(?!all)", os.path.basename(f))]
        self.assertTrue(1 <= len(story) <= 5, story)
        for f in story:
            with Image.open(f) as im:
                self.assertEqual(im.size, (1080, 1920), f)
        for f in files:
            if "1200x630" in f:
                with Image.open(f) as im:
                    self.assertEqual(im.size, (1200, 630), f)
        with zipfile.ZipFile(files[-1]) as z:
            self.assertEqual(sorted(z.namelist()), sorted(os.path.basename(f) for f in files[:-1]))
        self.assertTrue(boxes)
        for card, text, (x0, y0, x1, y1), size in boxes:
            wide = "1200x630" in card
            W, H, M = (1200, 630, 40) if wide else (1080, 1920, 60)
            where = "%s: %r %s %d" % (os.path.basename(card), text, (x0, y0, x1, y1), size)
            self.assertGreaterEqual(size, 22 if wide else 40, where)
            self.assertTrue(x0 >= M - 2 and x1 <= W - M + 2 and y0 >= M - 2 and y1 <= H - M + 30, where)
        return story

    def test_every_edition(self):
        for name, (files, boxes, printed) in self.out.items():
            with self.subTest(name):
                story = self.check(files, boxes)
                texts = " ".join(t for _, t, _, _ in boxes)
                self.assertIn("AGENTS WRAPPED '26", texts)
                self.assertIn("SHOW:", printed)
                shown = printed.split("SHOW:")[1].split("ZIP:")[0].split()
                self.assertEqual(shown, story)                               # no first look here: every story card, once
                self.assertNotIn("00-all-cards.png", " ".join(shown))         # the contact sheet only in the zip

    def test_five_cards_and_neighbour_colours(self):
        for name, (files, _, _) in self.out.items():
            with self.subTest(name):
                story = [f for f in files if re.match(r"^\d\d-(?!all)", os.path.basename(f))]
                self.assertEqual(len(story), 5, story)
                bgs = [Image.open(f).convert("RGB").getpixel((4, 4)) for f in story]
                for a, b in zip(bgs, bgs[1:]):
                    self.assertNotEqual(a, b, (name, bgs))

    def test_editions_pick_their_cards(self):
        k = {n: keys_of(files) for n, (files, _, _) in self.out.items()}
        self.assertEqual(k["full"], ["summary", "3am", "genres", "type", "roast"])
        self.assertEqual(k["list-claude"], ["summary", "titles", "3am", "type", "roast"])
        for n in ("quick", "interview"):
            self.assertEqual(k[n], ["summary", "3am", "diary", "type", "roast"], n)

    def test_thin_cards_give_way(self):
        """A 3am card with one line, or a genres card with one genre, looks empty: the next card in the edition's order
        takes its place. Counted after the font check (Korean lines with no Korean font are left out)."""
        today = datetime.date(2026, 12, 4)
        rows = [["u%d" % i, "2026-%02d-%02dT%02d:%02d:00+00:00" % (3 + i % 9, 1 + i % 27, (i * 7) % 24, i % 60), "Chat %d" % i, "Coding"] for i in range(60)]
        LS = chat.list_stats(rows, 2026, "America/New_York", end=True, today=today)
        L = {"handle": "sam", "titles": ["Fix the Figma plugin", "Rent prices in Lisbon", "Birthday toast draft", "Why is my build slow"],
             "three_am": [{"time": "02:40", "text": "Is bread alive"}], "genres": [{"name": "Coding", "share": 100}],
             "type_code": "SNCB", "type_name": "The Night Baker", "diary": ["Day three. Bread again."], "roast": "You asked whether bread is alive."}
        with tempfile.TemporaryDirectory() as d:
            files, _, _ = run(chat.list_link(LS, L, src="chatgpt")[1], out=d, fonts=self.fonts, display=False)
        self.assertEqual(keys_of(files), ["summary", "titles", "type", "diary", "roast"])
        with tempfile.TemporaryDirectory() as d:
            files, _, _ = run(chat.quick_link(dict(L, three_am=["Is bread alive"], genres=[{"name": "Bread science"}], titles=[]), 2026)[1],
                              out=d, fonts=self.fonts, display=False)
        self.assertEqual(keys_of(files), ["summary", "diary", "type", "roast"])

    def test_labels(self):
        t = {n: " | ".join(x[1] for x in boxes) for n, (_, boxes, _) in self.out.items()}
        self.assertIn("1,284", t["full"])
        self.assertIn("HOURS TOGETHER", t["full"])
        self.assertIn("(local time)", t["full"])
        self.assertIn("@sam", t["full"])
        self.assertIn("Your agent type |", t["full"] + " |")                 # the type from the stats: no "(our guess)"
        self.assertIn("Your soundtrack: Mr. Blue Sky by Electric Light Orchestra", t["full"].replace(" | ", " "))
        self.assertIn("From your Claude.ai chat list, by last activity (chats in Projects not included)", t["list-claude"].replace(" | ", " "))
        self.assertIn("You were in 10 chats that late.", t["list-claude"].replace(" | ", " "))
        self.assertNotIn("STREAK", t["list-claude"])                         # a chat list's streak is only a lower bound
        self.assertIn("Your last 39 chats, since 1 Nov.", t["list-chatgpt-ko"].replace(" | ", " "))
        self.assertIn("From your recent ChatGPT history (the last chats ChatGPT shows)", t["list-chatgpt-ko"].replace(" | ", " "))
        self.assertIn("Your agent type (our guess)", t["list-claude"])
        self.assertIn("Under Pressure by Queen", t["list-claude"].replace(" | ", " "))
        self.assertIn("(our guess)", t["quick"])
        self.assertIn("(from your answers)", t["interview"])
        self.assertIn("@you", t["interview"])
        self.assertIn("THE SETUP ERA", t["quick"].upper())                    # the word tiles of the quick summary
        self.assertIn("Forty Ways to Say Fix It", t["quick"].replace(" | ", " "))

    def test_no_digits_in_quick_text(self):
        for n in ("quick", "interview"):
            for card, text, _, _ in self.out[n][1]:
                self.assertNotRegex(re.sub(r"\b2026\b|'26\b|\b3AM\b|\b3am\b", "", text), r"\d", (n, card, text))
        q = " ".join(t for _, t, _, _ in self.out["quick"][1])
        for gone in ("moon", "Q3", "Top 5", "40%", "7 Rings"):
            self.assertNotIn(gone, q)
        self.assertIn("Mr. Blue Sky", q)

    def test_korean(self):
        texts = " ".join(t for _, t, _, _ in self.out["list-chatgpt-ko"][1])
        if self.fonts.get("cjk") and cc.covers(self.fonts["cjk"], "가힣"):
            self.assertIn("새벽 러너", texts)
            self.assertIn("고양이가 포도", texts)
        latin = self.fonts.get("bold")
        if not latin or cc.covers(latin, "가"):
            self.skipTest("no Latin-only font here to simulate a sandbox without Korean")
        with tempfile.TemporaryDirectory() as d:
            files, boxes, _ = run(self.links["list-chatgpt-ko"], out=d, fonts={"bold": latin, "cjk": None}, display=False)
            self.assertFalse([t for _, t, _, _ in boxes if HANGUL.search(t)])     # dropped, never drawn as boxes
            texts = " ".join(t for _, t, _, _ in boxes)
            for keep in ("Your last 39 chats", "Type SNCB"):                       # the type name was Korean: the code stands in
                self.assertIn(keep, texts)
            self.assertFalse([f for f in files if f.endswith("titles.png")])      # two drawable titles are too few for the card
            self.assertEqual(keys_of(files), ["summary", "type", "roast"])         # one 3am line and one genre: too few as well
            self.check(files, boxes)

    def test_glyph_check(self):
        latin = self.fonts.get("bold")
        if not latin:
            self.skipTest("no TrueType font")
        cc.FONTS.clear(); cc.FONTS.update({"bold": latin, "cjk": None})
        self.assertEqual(cc.pick("café \U0001F600")[0], "café")      # emoji dropped, the rest kept
        self.assertEqual(cc.pick("안녕 hi"), (None, None))               # no font for it: the line is dropped
        cc.FONTS.update({"cjk": latin})
        if not cc.covers(latin, "ก"):
            self.assertEqual(cc.pick("กข"), (None, None))              # a "CJK" font without Thai: dropped, not boxes

    def test_long_text_never_overflows(self):
        long = {"handle": "a-very-long-handle-name-indeed", "roast": "You asked again. " * 120, "toast": "Kind. " * 80,
                "type_code": "WNTE", "type_name": "The Extraordinarily Persistent Midnight Refactorer Of Everything",
                "type_why": ["x " * 90, "y " * 90, "z " * 90, "w " * 90], "titles": ["Supercalifragilisticexpialidocious" * 4, "a " * 200, "Why", "Short"],
                "genres": [{"name": "Unbelievablylongsinglewordgenre" * 3, "share": 60}, {"name": "b " * 60, "share": 40}],
                "book": {"title": "A Title That Goes On " * 12, "blurb": "Blurb. " * 50}, "eras": [{"months": "Jan", "name": "Era " * 30}] * 6,
                "diary": ["Day. " * 100] * 3, "three_am": [{"time": "03:00", "text": "Why " * 60}] * 4,
                "songs": [{"part": p, "title": "T" * 60, "artist": "A" * 60} for p in ("open", "stack", "habits", "end")]}
        S = dict(read("examples", "sample-stats.json"))
        for url in (chat.link(S, long)[1], chat.quick_link(long, 2026)[1], chat.quick_link(dict(long, titles=["가나다라마바사아자차카타파하" * 12] * 4), 2026)[1]):
            with tempfile.TemporaryDirectory() as d:
                files, boxes, _ = run(url, out=d, fonts=self.fonts, display=False)
                self.check(files, boxes)
                self.assertTrue(any(t.endswith("…") for _, t, _, _ in boxes))

    def test_last_resort_font(self):
        """No TrueType font found at all: Pillow's own font still draws every card, footer included."""
        with tempfile.TemporaryDirectory() as d:
            files, boxes, _ = run(self.links["full"], out=d, fonts={}, display=False)
            self.assertEqual(len(keys_of(files)), 5)
            texts = [t for _, t, _, _ in boxes]
            self.assertIn("AGENTS WRAPPED '26", texts)
            self.assertIn("1-5AM", texts)

    def test_hero(self):
        """hero(S): the first look from raw counted stats (path A/B and the chat list), and cards() then skips the summary."""
        S = dict(read("examples", "sample-stats.json"), type=None)               # a chat export has no agent type in its counts
        with tempfile.TemporaryDirectory() as d:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                f = cc.hero(S, out=d, fonts=self.fonts, display=False)
            self.assertEqual(os.path.basename(f), "00-first-look.png")
            self.assertIn("SHOW: " + f, buf.getvalue())
            with Image.open(f) as im:
                self.assertEqual(im.size, (1080, 1920))
            texts = " ".join(t for _, t, _, _ in cc.BOXES)
            for must in ("My 2026", "1,284", "BUSIEST MONTH", "STREAK"):
                self.assertIn(must, texts)
            self.assertFalse([b for b in cc.BOXES if b[3] < 40])
            self.assertNotIn("YOUR TYPE", texts)                                  # no llm yet: counts only
            files, _, printed = run(self.links["full"], out=d, fonts=self.fonts, display=False)
            shown = printed.split("SHOW:")[1].split("ZIP:")[0].split()
            self.assertEqual(shown, [x for x in files if re.match(r"^0[2-5]-", os.path.basename(x))])   # the first look stood in for the summary
            self.assertTrue([x for x in files if x.endswith("01-summary.png")])   # but the zip has the full summary
        rows = [["u%d" % i, "2026-%02d-10T02:%02d:00+00:00" % (1 + i % 12, i), "Chat", ""] for i in range(30)]
        LS = chat.list_stats(rows, 2026, "UTC", end=True, today=datetime.date(2026, 12, 4))
        with tempfile.TemporaryDirectory() as d:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertTrue(cc.hero(LS, "claude", out=d, fonts=self.fonts, display=False))
            texts = " ".join(t for _, t, _, _ in cc.BOXES)
            self.assertIn("CHATS", texts)
            self.assertIn("30 chats", texts)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertIsNone(cc.hero({"year": 2026}, out=d, fonts=self.fonts, display=False))   # no counts: no first look

    def test_cli_hero_and_cards(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "cards")
            with contextlib.redirect_stdout(io.StringIO()):
                rc = chat.main(["--stats", os.path.join(ROOT, "examples", "sample-stats.json"), "--llm", os.path.join(ROOT, "examples", "sample-llm.json"),
                                "--cards", out])
            self.assertEqual(rc, 0)
            for f in ("00-all-cards.png", "summary-1200x630.png", "agents-wrapped-cards.zip", "01-summary.png"):
                self.assertTrue(os.path.exists(os.path.join(out, f)), f)
            p = os.path.join(d, "rows.jsonl")
            with open(p, "w") as fh:
                for i in range(20):
                    fh.write(json.dumps(["u%d" % i, "2026-%02d-10T02:00:00+00:00" % (1 + i % 12), "Chat", "Coding"]) + "\n")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                chat.main(["--list", p, "--year", "2026", "--tz", "UTC", "--end", "--hero", os.path.join(d, "fl")])
            self.assertIn("FIRST LOOK:", buf.getvalue())
            self.assertTrue(os.path.exists(os.path.join(d, "fl", "00-first-look.png")))

    def test_payload_dict_input_keeps_the_rules(self):
        """A payload dict (not a link) gets the same no-digit rule in the quick edition."""
        with tempfile.TemporaryDirectory() as d:
            _, boxes, _ = run({"v": 1, "q": 1, "s": {"year": 2026}, "l": {"roast": "You typed 42 prompts.", "toast": "Kind.", "titles": ["A", "B 2", "C", "D"]}},
                              out=d, fonts=self.fonts, display=False)
            texts = [t for _, t, _, _ in boxes]
            self.assertNotIn("You typed 42 prompts.", texts)
            self.assertNotIn("B 2", texts)

    def test_odd_payloads(self):
        """Missing fields, a share out of range, odd types and one huge unbroken word: cards still come out, and quickly."""
        import time
        odd = [{}, {"q": 2}, {"q": 1, "l": {"titles": [], "genres": [], "three_am": []}}, {"l": "x"}, {"s": [], "l": {"songs": "x", "three_am": [3, None]}},
               {"l": {"genres": [{"name": "a", "share": 1e30}, {"name": "b", "share": -5}]}},
               {"s": {"year": 2026}, "l": {"roast": "A" * 100000, "titles": ["漢" * 5000] * 4}}]
        for p in odd:
            with tempfile.TemporaryDirectory() as d:
                t = time.time()
                files, boxes, _ = run(p, out=d, fonts=self.fonts, display=False)
                self.assertGreaterEqual(len(files), 2, p)
                self.assertLess(time.time() - t, 20, "too slow")
                if boxes:
                    self.check(files, boxes)


_CWD = []


def setUpModule():
    """The link code writes my-agents-wrapped.json to the working folder: keep it out of the repo."""
    _CWD.append((os.getcwd(), tempfile.TemporaryDirectory()))
    os.chdir(_CWD[0][1].name)


def tearDownModule():
    os.chdir(_CWD[0][0])
    _CWD[0][1].cleanup()


if __name__ == "__main__":
    unittest.main()
