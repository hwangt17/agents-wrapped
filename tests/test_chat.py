"""Tests for the chat edition: scripts/collect/chat.py, the generated chat/wrapped_chat.py and
the fallback block in chat/CHAT.md.

Run: python3 -m unittest discover -s tests
"""

import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from collect import chat  # noqa: E402

BUNDLE = os.path.join(ROOT, "chat", "wrapped_chat.py")
CHAT_MD = os.path.join(ROOT, "chat", "CHAT.md")
TEXTS = ["please fix the login page", "wtf is this error", "no that's wrong", "perfect thanks",
         "how do I center a div?", "why is the build slow", "write a haiku about rain", "pls help"]
MODELS = ["gpt-4o", "o3", "gpt-5", "gpt-4o"]


def fake_conversations(kind):
    """30 conversations across 2026, some at night, some with one message, three model families."""
    base = datetime.datetime(2026, 2, 3, 9, 15, tzinfo=datetime.timezone.utc).timestamp()
    out = []
    for i in range(30):
        t = base + i * 86400 * 7 + (i * 5 % 24) * 3600 + i * 60
        n = 1 + (i % 4)
        msgs = []
        for j in range(n):
            u = t + j * 240
            msgs.append(("user", u, TEXTS[(i + j) % len(TEXTS)], None))
            msgs.append(("assistant", u + 30, "Great question. Here is the fix.", MODELS[(i + j) % len(MODELS)]))
        if kind == "chatgpt":
            mapping = {}
            for k, (role, ts, text, model) in enumerate(msgs):
                mapping["n%d" % k] = {"message": {"author": {"role": role}, "create_time": ts,
                                                  "content": {"content_type": "text", "parts": [text]},
                                                  "metadata": {"model_slug": model} if model else {}}}
            out.append({"id": "c%d" % i, "title": "Chat %d" % i, "create_time": t, "mapping": mapping})
        else:
            iso = lambda ts: datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000000Z")
            out.append({"uuid": "u%d" % i, "name": "Chat %d" % i, "created_at": iso(t),
                        "chat_messages": [{"sender": "human" if r == "user" else "assistant", "text": x,
                                           "created_at": iso(ts)} for r, ts, x, _ in msgs]})
    return out


def make_zip(d, kind):
    p = os.path.join(d, kind + ".zip")
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("conversations.json", json.dumps(fake_conversations(kind)))
    return p


def read_json(*p):
    with open(os.path.join(*p), encoding="utf-8") as fh:
        return json.load(fh)


def run_bundle(args, cwd):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-I", BUNDLE] + args, cwd=cwd, env=env, capture_output=True, text=True, timeout=120)
    if r.returncode:
        raise AssertionError(r.stderr)
    return r.stdout


def md_block(start):
    """The one python block in CHAT.md that starts with this text."""
    with open(CHAT_MD, encoding="utf-8") as fh:
        md = fh.read()
    blocks = [b for b in re.findall(r"```python\n(.*?)```", md, re.S) if b.startswith(start)]
    assert len(blocks) == 1, "CHAT.md should have exactly one block starting with " + start
    return blocks[0]


def fallback_block():
    return md_block("ZIP, YEAR, TZ")


def kit():
    """Blocks C1 and C2 together: the same code as scripts/collect/chat_cards.py (test_cards checks that)."""
    return md_block("# Agents Wrapped in-chat cards, block C1") + md_block("# Block C2")


def kit_ns():
    ns = {}
    exec(kit(), ns)  # noqa: S102 - our own docs
    return ns


NODE = shutil.which("node")
try:
    import PIL  # noqa: F401
    HAS_PIL = True
except ImportError:
    HAS_PIL = False
CARDS_JS = os.path.join(ROOT, "templates", "cards.js")


def node_cards(payload, quick=False):
    """Card keys and plain text that templates/cards.js makes from a link payload."""
    js = ("const A=require(process.argv[1]);const p=JSON.parse(process.argv[2]);const s=p.s;"
          "if(s.heat&&s.heat.d){const d0=new Date(s.heat.d[0]+'T00:00:00Z'),o={};s.heat.d[1].forEach((v,i)=>{if(v)o[new Date(d0.getTime()+i*864e5).toISOString().slice(0,10)]=v});s.heat.days=o;delete s.heat.d}"
          "const c=A.build(s,p.l||{},{quick:p.q===1,list:p.q===2,src:p.src});console.log(JSON.stringify(c.map(x=>[x.k,x.html.replace(/<[^>]+>/g,' ')])));")
    r = subprocess.run([NODE, "-e", js, CARDS_JS, json.dumps(payload)], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def node_html(payload):
    """Card key -> raw card HTML from templates/cards.js (for the markup the plain-text helper strips)."""
    js = ("const A=require(process.argv[1]);const p=JSON.parse(process.argv[2]);const s=p.s;"
          "if(s.heat&&s.heat.d){const d0=new Date(s.heat.d[0]+'T00:00:00Z'),o={};s.heat.d[1].forEach((v,i)=>{if(v)o[new Date(d0.getTime()+i*864e5).toISOString().slice(0,10)]=v});s.heat.days=o;delete s.heat.d}"
          "const c=A.build(s,p.l||{},{quick:p.q===1,list:p.q===2,src:p.src});console.log(JSON.stringify(c.map(x=>[x.k,x.html])));")
    r = subprocess.run([NODE, "-e", js, CARDS_JS, json.dumps(payload)], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise AssertionError(r.stderr)
    return dict(json.loads(r.stdout))


def list_block():
    """L4 (counts), the kit and L6 (the link), as the model runs them in one sandbox."""
    return md_block("ROWS, YEAR, TZ, END, SRC") + kit() + md_block("def list_link(S, llm, src=SRC):")


def chat_md_section(letter):
    with open(CHAT_MD, encoding="utf-8") as fh:
        md = fh.read()
    m = re.search(r"^## %s\. .*?(?=^## |\Z)" % letter, md, re.S | re.M)
    assert m, "CHAT.md has no section " + letter
    return m.group(0)


def run_fallback(zip_path, tz, cwd):
    code = fallback_block().split("\n", 1)
    assert code[0].startswith('ZIP, YEAR, TZ = "export.zip"'), code[0]
    src = 'ZIP, YEAR, TZ = %r, 2026, %r\n' % (zip_path, tz) + code[1] + kit() + md_block("# Agents Wrapped chat fallback, block B2")
    src += "\nimport json as _j\nprint('STATS=' + _j.dumps(S))\nprint('LINK=' + wrapped_link(S, {'roast': 'x'}))\n"
    r = subprocess.run([sys.executable, "-I", "-c", src], cwd=cwd, capture_output=True, text=True, timeout=120)
    if r.returncode:
        raise AssertionError(r.stderr)
    stats = json.loads(re.search(r"^STATS=(.*)$", r.stdout, re.M).group(1))
    url = re.search(r"^LINK=(.*)$", r.stdout, re.M).group(1)
    return stats, url


class ChatTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = cls.tmp.name
        cls.zips = {k: make_zip(cls.d, k) for k in ("chatgpt", "claude")}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def bundle_stats(self, kind, tz):
        out = os.path.join(self.d, "%s-%s.json" % (kind, tz.replace("/", "_")))
        log = run_bundle([self.zips[kind], "--year", "2026", "--tz=" + tz, "--stats-out", out], self.d)
        with open(out, encoding="utf-8") as fh:
            return json.load(fh), log

    def test_generated_bundle_is_current(self):
        r = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "scripts", "make_chat_script.py"), "--check"],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, "chat/wrapped_chat.py is stale: run scripts/make_chat_script.py\n" + r.stdout + r.stderr)

    def test_both_formats(self):
        for kind, label in (("chatgpt", "ChatGPT"), ("claude", "Claude.ai")):
            s, log = self.bundle_stats(kind, "UTC")
            self.assertIn(label + " export", log)
            self.assertEqual(s["totals"]["prompts"], sum(1 + i % 4 for i in range(30)))
            self.assertEqual(s["totals"]["sessions"], 30)
            self.assertEqual(s["tools"], [label])
            for k in chat.CHAT_NULL:
                self.assertIsNone(s.get(k), k)
        self.assertEqual(self.bundle_stats("chatgpt", "UTC")[0]["models"]["top"][0]["name"], "GPT")

    def test_time_zone_shifts_the_clock(self):
        utc = self.bundle_stats("chatgpt", "UTC")[0]["clock"]["hourly"]
        fixed = self.bundle_stats("chatgpt", "-05:00")[0]["clock"]["hourly"]
        self.assertEqual(fixed, utc[5:] + utc[:5])
        try:
            from zoneinfo import ZoneInfo
        except ImportError:
            return
        want = [0] * 24
        for c in fake_conversations("chatgpt"):
            for node in c["mapping"].values():
                m = node["message"]
                if m["author"]["role"] == "user":
                    want[datetime.datetime.fromtimestamp(m["create_time"], ZoneInfo("America/New_York")).hour] += 1
        self.assertEqual(self.bundle_stats("chatgpt", "America/New_York")[0]["clock"]["hourly"], want)

    def test_time_zone_label(self):
        """No --tz, or a name that isn't a zone: UTC, said on the cards. Common abbreviations work."""
        out = os.path.join(self.d, "tz-none.json")
        run_bundle([self.zips["chatgpt"], "--year", "2026", "--stats-out", out], self.d)
        s = read_json(out)
        self.assertEqual(s["range"]["tz"], "UTC")
        self.assertEqual(chat.unpack(chat.link(s, {})[1])["s"]["range"]["tz"], "UTC")   # it reaches the link
        r = subprocess.run([sys.executable, "-I", BUNDLE, self.zips["chatgpt"], "--year", "2026", "--tz", "Mars/Olympus",
                            "--stats-out", out], cwd=self.d, capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("WARNING", r.stderr)
        self.assertEqual(read_json(out)["range"]["tz"], "UTC")
        kst, _ = self.bundle_stats("chatgpt", "KST")
        self.assertNotIn("tz", kst["range"])
        try:
            from zoneinfo import ZoneInfo  # noqa: F401
        except ImportError:
            return
        self.assertEqual(kst["clock"]["hourly"], self.bundle_stats("chatgpt", "Asia/Seoul")[0]["clock"]["hourly"])
        if NODE:
            text = " ".join(t for k, t in node_cards(chat.unpack(chat.link(s, {})[1])) if k == "clock")
            self.assertIn("(UTC)", text)
            self.assertNotIn("local time", text)

    def test_roundtrip_and_whitelist(self):
        S = read_json(ROOT, "examples", "sample-stats.json")
        L = read_json(ROOT, "examples", "sample-llm.json")
        payload, url = chat.link(S, L)
        self.assertLess(len(url), 8000)
        self.assertIn("/?look=term#v1.", chat.link(S, L, look="term")[1])
        self.assertNotIn("look=", chat.link(S, L, look="glow")[1])
        back = chat.unpack(url)
        self.assertEqual(back, json.loads(json.dumps(payload, ensure_ascii=False)))
        self.assertEqual(chat.expand_heat(back["s"])["heat"]["days"], {k: v for k, v in S["heat"]["days"].items() if v})
        self.assertFalse(set(back["s"]) - set(chat.PUBLIC))
        for k, f in chat.RAW_TEXT:
            self.assertNotIn(f, back["s"].get(k) or {}, k + "." + f)

    def test_fallback_matches_bundle(self):
        """The CHAT.md block (no internet path) gives the same numbers as the bundle."""
        keys = ["range", "first.time", "first.date", "first.tool", "totals.hours", "totals.prompts", "totals.sessions",
                "totals.hours_by_month", "clock", "heat.days", "heat.streak", "heat.streak_end", "heat.longest_break",
                "heat.longest_session", "night.count", "night.by_hour", "ghost.count", "ghost.longest_wait_days",
                "counters.please", "counters.wtf", "counters.no", "counters.perfect", "counters.thats_wrong",
                "lazy", "place", "tools", "year", "paste", "phrases", "caught.count", "hits.longest_words"]
        get = lambda s, k: (lambda a: a)(s.get(k.split(".")[0]) if "." not in k else (s.get(k.split(".")[0]) or {}).get(k.split(".")[1]))
        for kind in ("chatgpt", "claude"):
            for tz in ("UTC", "America/New_York"):
                b, _ = self.bundle_stats(kind, tz)
                f, url = run_fallback(self.zips[kind], tz, self.d)
                for k in keys:
                    self.assertEqual(get(f, k), get(b, k), "%s %s %s" % (kind, tz, k))
                if kind == "chatgpt":
                    self.assertEqual(f["models"]["top"], b["models"]["top"])
                p = chat.unpack(url)
                self.assertEqual(p["v"], 1)
                if NODE:  # the same cards from both paths
                    bp = chat.unpack(chat.link(b, {"roast": "x"})[1])
                    self.assertEqual([k for k, _ in node_cards(p)], [k for k, _ in node_cards(bp)], "%s %s" % (kind, tz))
                self.assertEqual(chat.expand_heat(p["s"])["heat"]["days"], b["heat"]["days"])
                self.assertTrue(os.path.exists(os.path.join(self.d, "my-agents-wrapped.json")))


    def test_no_names_in_link(self):
        """An export full of names, companies and places: none of them reach the link."""
        secret = ["Jennifer Okafor", "Brightwater Capital", "Montevideo", "Kowalczyk", "742 Evergreen Terrace", "Zylophant"]
        convs = []
        for i in range(12):
            t = datetime.datetime(2026, 3, 1 + i, 2, 30, tzinfo=datetime.timezone.utc).timestamp()
            txt = "please email %s at %s about %s, %s, %s and %s again" % tuple(secret) if i % 2 else secret[i % 6]
            convs.append({"id": "n%d" % i, "title": secret[i % 6] + " plan", "create_time": t, "mapping": {
                "a": {"message": {"author": {"role": "user"}, "create_time": t, "content": {"content_type": "text", "parts": [txt]}, "metadata": {}}},
                "b": {"message": {"author": {"role": "assistant"}, "create_time": t + 20, "content": {"content_type": "text", "parts": ["Great question, " + secret[0]]}, "metadata": {"model_slug": "gpt-4o"}}}}})
        z = os.path.join(self.d, "names.zip")
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("conversations.json", json.dumps(convs))
        out = os.path.join(self.d, "names-stats.json")
        run_bundle([z, "--year", "2026", "--tz", "UTC", "--stats-out", out], self.d)
        stats = read_json(out)
        self.assertTrue(stats.get("words"), "the fixture should have words in stats.json")
        blob = json.dumps(chat.unpack(chat.link(stats, {})[1]), ensure_ascii=False).lower()
        for name in secret:
            for part in name.lower().split():
                if len(part) >= 4 and not part.isdigit():
                    self.assertNotIn(part, blob, name)
        f, url = run_fallback(z, "UTC", self.d)
        blob = json.dumps(chat.unpack(url), ensure_ascii=False).lower()
        for name in secret:
            for part in name.lower().split():
                if len(part) >= 4 and not part.isdigit() and part != "roast":
                    self.assertNotIn(part, blob, "path B: " + name)

    def test_quick_edition(self):
        L = read_json(ROOT, "examples", "sample-llm.json")
        L.update({"type_code": "WNTB", "diary": ["They renamed everything. Again.", "Day 3 was rough."],
                  "roast": "You ask for quick fixes that are never quick.", "toast": "You keep going."})
        payload, url = chat.quick_link(L, 2026, look="poster")
        self.assertLess(len(url), 4000)
        self.assertIn("/?look=poster#v1.", url)
        back = chat.unpack(url)
        self.assertEqual(back["q"], 1)
        self.assertEqual(back["s"], {"year": 2026})
        self.assertFalse(re.search(r"\d", json.dumps(back["l"], ensure_ascii=False)), "no digits in quick llm text")
        # the CHAT.md kit (blocks C1 and C2) makes the same payload
        self.assertEqual(chat.unpack(kit_ns()["quick_link"](L, 2026)), back)
        if not NODE:
            return
        # stats sneaked into a quick payload are ignored, and no card shows a number from stats
        back["s"].update({"totals": {"hours": 4321, "prompts": 98765}, "night": {"count": 777}})
        cards = node_cards(back)
        keys = [k for k, _ in cards]
        quick = json.loads(subprocess.run([NODE, "-e", "console.log(JSON.stringify(require(process.argv[1]).QUICK))", CARDS_JS],
                                          capture_output=True, text=True).stdout)
        self.assertTrue(set(keys) <= set(quick), keys)
        self.assertEqual(keys[0], "cover")
        self.assertEqual(keys[-1], "more")
        for k, text in cards:
            for n in ("4321", "4,321", "98765", "98,765", "777"):
                self.assertNotIn(n, text, k)
            self.assertFalse(re.search(r"\d+\s*%", text), k)

    def test_interview_and_x_posts(self):
        """The interview edition says "from your answers"; x_posts is quick-only, digit-free, escaped and capped."""
        llm = {"via": "answers", "genres": [{"name": "Recipe rescues"}, {"name": "Gym math"}], "roast": "You ask AI to pick lunch.",
               "x_posts": ["Benchmarks are vibes", "<b>Agents</b> that book flights", "Top 5 prompts", "Open models", "One more"],
               "diary": ["He asked for lunch ideas.", "He ignored them."], "type_code": "SDTB", "type_why": ["", "", "", "Short asks."]}
        back = chat.unpack(chat.quick_link(llm, 2026)[1])
        self.assertEqual(back["l"]["via"], "answers")
        self.assertEqual(back["l"]["x_posts"], ["Benchmarks are vibes", "<b>Agents</b> that book flights", "Open models", "One more"])
        self.assertEqual(chat.unpack(kit_ns()["quick_link"](llm, 2026)), back)
        I = chat_md_section("I")
        for must in ("one** message", '"via": "answers"', "Turn on memory", "No numbers"):
            self.assertIn(must, I, must)
        if not NODE:
            return
        html = node_html(back)
        self.assertIn("from your answers", html["cover"])
        self.assertIn("(from your answers)", html["genres"])
        self.assertIn("(from your answers)", html["type"])

        self.assertNotIn("our guess", " ".join(html.values()))
        x = html["xposts"]
        self.assertIn("&lt;b&gt;Agents&lt;/b&gt;", x)                         # escaped
        self.assertNotIn("<b>Agents", x)
        self.assertNotIn("One more", x)                                    # three themes at most
        plain = dict(node_cards(chat.unpack(chat.quick_link(dict(llm, via="memory", x_posts=["Only one"]), 2026)[1])))
        self.assertNotIn("xposts", plain)                                  # one theme: no card
        self.assertNotIn("from your answers", plain["cover"])
        self.assertIn("our guess", plain["genres"])
        full = dict(node_cards({"v": 1, "s": {"year": 2026, "totals": {"hours": 5}}, "l": {"x_posts": ["a b", "c d"], "via": "answers"}}))
        self.assertNotIn("xposts", full)                                   # quick edition only
        self.assertNotIn("from your answers", " ".join(full.values()))

    def test_grok_quick_link_never_asks_for_its_export(self):
        """app "grok" (Grok, Grok Bot): the link keeps it, and the last card points at a ChatGPT or Claude.ai export."""
        llm = {"app": "grok", "roast": "You ask AI to pick lunch.", "genres": [{"name": "Recipe rescues"}], "book": {"title": "Lunch"}}
        back = chat.unpack(chat.quick_link(llm, 2026)[1])
        self.assertEqual(back["l"]["app"], "grok")
        self.assertEqual(chat.unpack(kit_ns()["quick_link"](llm, 2026)), back)
        self.assertIn('"app": "grok"', chat_md_section("Q"))
        if not NODE:
            return
        more = node_html(back)["more"]
        self.assertIn("ChatGPT or Claude.ai export", more)
        self.assertNotIn("Attach your export", more)
        self.assertIn("Attach your export", node_html(chat.unpack(chat.quick_link(dict(llm, app=None), 2026)[1]))["more"])

    def test_names_regex_is_linear(self):
        if not NODE:
            return
        js = ("const A=require(process.argv[1]);const S={year:2026,projects:[]};"
              "for(let i=0;i<300;i++)S.projects.push({name:'a a a a a a'.slice(0,11)+' '+'b'.repeat(i%50+3),sessions:1});"
              "S.projects.push({name:'x'.repeat(5000)});const L={roast:('a '.repeat(5000))+'!',lines:{hours:'a-'.repeat(3000)}};"
              "const t=Date.now();A.build(S,L,{});console.log(Date.now()-t);")
        r = subprocess.run([NODE, "-e", js, CARDS_JS], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertLess(int(r.stdout.strip()), 2000)




# ---------- chat-list edition (Claude.ai, no export; link q:2) ----------

def iso(y, mo, d, h, mi, tz="UTC"):
    from zoneinfo import ZoneInfo
    return datetime.datetime(y, mo, d, h, mi, 7, 123456, tzinfo=ZoneInfo(tz)).astimezone(datetime.timezone.utc).isoformat()


def list_rows():
    """Rows as the agent records them, newest first: New York chats around both DST changes, late nights, a duplicate
    at a page edge, an empty title, and one chat last active on New Year's Eve 2025 (so the list is complete)."""
    ny = "America/New_York"
    rows = [
        ["u-dec", iso(2026, 12, 2, 2, 40, ny), "Why does my sourdough collapse", "Cooking"],
        ["u-nov2", iso(2026, 11, 1, 1, 30, ny), "Fix the Figma plugin", "Coding"],         # after DST ends (EST)
        ["u-nov1", iso(2026, 11, 1, 0, 50, ny), "Trip ideas for Lisbon", "Trip planning"],  # before it ends (EDT)
        ["u-oct", iso(2026, 10, 31, 23, 10, ny), "", ""],                                    # empty title and summary
        ["u-oct", iso(2026, 10, 31, 23, 10, ny), "", ""],                                    # the same chat again
        ["u-mar2", iso(2026, 3, 8, 3, 15, ny), "Budget spreadsheet formulas", "Spreadsheets"],  # after DST starts
        ["u-mar1", iso(2026, 3, 7, 22, 0, ny), "Refactor the login test", "Coding"],
        ["u-mar0", iso(2026, 3, 6, 9, 5, ny), "Rename the /swap skill", "Coding"],
        ["u-jan", iso(2026, 1, 1, 0, 30, ny), "New year goals", "Planning"],
        ["u-old", iso(2025, 12, 31, 23, 30, ny), "Toast for the party", "Writing"],
    ]
    return rows


def app_valid_js():
    """web/app.js's link check (and the src allowlist it reads), runnable on its own in node."""
    with open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8") as fh:
        src = fh.read()
    return re.search(r"^var SRC = .*;$", src, re.M).group(0) + "\n" + re.search(r"^function valid\(p\) \{.*\}$", src, re.M).group(0)


def gpt_rows():
    """Rows as ChatGPT shows them (made-up titles): compact local times, some hour only, mostly newest first but not
    sorted, one exact duplicate, Korean and English titles, no ids. The current chat is already left out."""
    return [
        ["", "20261203T22:05", "주말 등산 코스 추천", "Travel"],
        ["", "20261201T09:40", "Fix the flaky login test", "Coding"],
        ["", "20261120T13", "Sourdough starter help", "Cooking"],        # listed before 22 Nov (not sorted)
        ["", "20261122T02:15", "왜 잠이 안 올까", "Life"],
        ["", "20261122T02:15", "왜 잠이 안 올까", "Life"],               # the same title and time twice
        ["", "20261118T02", "Late-night bug hunt", "Coding"],              # hour only, at night
        ["", "20261031T23:50", "Halloween costume ideas", "Fun"],
        ["", "20260923T08:00", "Rename the /swap skill", "Coding"],
        ["", "20261120T13", "New chat", ""],                              # same time as another chat, other title: kept
        ["", "not a time", "Broken row", "Coding"],                        # an unreadable time is skipped
    ]


@unittest.skipIf(sys.version_info < (3, 9), "zoneinfo needed")
class ChatListTest(unittest.TestCase):
    def test_counts_by_last_activity(self):
        from zoneinfo import ZoneInfo
        rows = list_rows()
        s = chat.list_stats(rows, 2026, "America/New_York", today=datetime.date(2026, 12, 4))
        uniq = {r[0]: r for r in rows if r[1].startswith("2026") or "2026-01-01" in r[1]}
        local = [datetime.datetime.fromisoformat(r[1]).astimezone(ZoneInfo("America/New_York")) for r in uniq.values()]
        local = [d for d in local if d.year == 2026]
        self.assertEqual(s["totals"]["chats"], 8)
        self.assertEqual(s["totals"]["chats"], len(local))
        months = [0] * 12
        hours = [0] * 24
        for d in local:
            months[d.month - 1] += 1
            hours[d.hour] += 1
        self.assertEqual(s["totals"]["chats_by_month"], months)
        self.assertEqual(s["clock"]["hourly"], hours)
        self.assertEqual(s["night"]["count"], sum(1 for d in local if 1 <= d.hour <= 4))
        self.assertEqual(s["night"]["count"], 3)
        self.assertEqual(s["heat"]["streak"], 3)                 # 6, 7, 8 Mar
        self.assertEqual(s["heat"]["streak_end"], "2026-03-08")
        self.assertEqual(s["range"]["from"], "2026-01-01")
        self.assertNotIn("since", s["range"])                     # a chat older than 1 Jan: complete
        self.assertNotIn("tz", s["range"])
        self.assertIsNone(chat.coverage_label(s))
        self.assertEqual(sum(s["clock"]["buckets"].values()), 100)
        g = chat.list_genres(rows, 2026)
        self.assertEqual(g[0], {"name": "Coding", "share": 43})   # 3 of the 7 tagged chats this year
        self.assertEqual(sum(x["share"] for x in chat.list_genres(rows, 2026, top=99)), 100)

    def test_coverage_label(self):
        rows = [r for r in list_rows() if r[0] not in ("u-old", "u-jan")]
        s = chat.list_stats(rows, 2026, "America/New_York", today=datetime.date(2026, 12, 4))
        self.assertEqual(s["range"]["since"], "2026-03-06")
        self.assertEqual(chat.coverage_label(s), "Your last 7 chats, since 6 Mar")
        s = chat.list_stats(rows, 2026, "America/New_York", end=True, today=datetime.date(2026, 12, 4))
        self.assertNotIn("since", s["range"])                     # the tool said there are no more
        self.assertIsNone(chat.coverage_label(s))
        self.assertEqual(chat.coverage_label({"range": {"since": "2026-06-03"}, "totals": {"chats": 1}}), "Your last 1 chat, since 3 Jun")
        s = chat.list_stats(rows, 2026, "", today=datetime.date(2026, 12, 4))
        self.assertEqual(s["range"]["tz"], "UTC")

    def payload(self, partial=False, **extra):
        rows = [r for r in list_rows() if not (partial and r[0] in ("u-old", "u-jan"))]
        s = chat.list_stats(rows, 2026, "America/New_York", today=datetime.date(2026, 12, 4))
        s.update({"totals": dict(s["totals"], hours=4321, prompts=98765), "models": {"top": [{"name": "Opus", "share": 90}]},
                  "esc": {"count": 777}, "session_titles": ["Lunch with Jennifer"], "first": {"time": "00:30", "text": "secret"}})
        llm = {"titles": ["Fix the Figma plugin", "Rent was $2,400", "Rename the /swap skill", "Trip ideas for Lisbon"],
               "three_am": [{"time": "02:40", "text": "Why does my sourdough collapse"}, {"time": "3am", "text": "x"}, {"time": "01:30", "text": "Call at 9"}],
               "genres": chat.list_genres(rows, 2026), "roast": "Forty chats, zero naps.", "toast": "You kept at it 24/7.",
               "type_name": "The Night Baker", "type_code": "SNCB", "eras": [{"months": "Jan–Mar", "name": "The Setup Era"}, {"name": "The Bread Era"}],
               "diary": ["They asked about bread again.", "Day 3 was rough."], "book": {"title": "Forty Ways to Proof", "blurb": "A novel."},
               "groundhog": {"bug": "login", "times": 9}, "phrases": [{"text": "x", "n": 3}], "hits": [{"text": "continue", "n": 41}],
               "words": [{"w": "actually", "n": 9}], "lines": {"hours": "sneaky"}}
        llm.update(extra)
        return chat.list_link(s, llm, look="term")

    def test_link_roundtrip_and_allowlist(self):
        payload, url = self.payload()
        self.assertIn("/?look=term#v1.", url)
        back = chat.unpack(url)
        self.assertEqual(back, json.loads(json.dumps(payload, ensure_ascii=False)))
        self.assertEqual(back["q"], 2)
        self.assertEqual(back["src"], "claude")
        S = back["s"]
        self.assertFalse(set(S) - set(chat.LIST_PUBLIC))
        for k, subs in chat.LIST_PUBLIC.items():
            if subs and k in S:
                self.assertFalse(set(S[k]) - set(subs) - {"d"}, k)
        self.assertNotIn("hours", S["totals"])
        self.assertNotIn("prompts", S["totals"])
        # the counted fields keep their numbers (no digit stripping there)
        self.assertEqual(S["totals"]["chats"], 8)
        self.assertEqual(sum(S["totals"]["chats_by_month"]), 8)
        self.assertEqual(S["heat"]["streak"], 3)
        self.assertEqual(chat.expand_heat(json.loads(json.dumps(S)))["heat"]["days"]["2026-03-08"], 1)
        blob = json.dumps(S, ensure_ascii=False)
        for title in ("Figma", "Lisbon", "sourdough", "Jennifer", "secret"):
            self.assertNotIn(title, blob)
        L = back["l"]
        self.assertFalse(set(L) - set(chat.LIST_LLM))
        self.assertEqual(L["titles"], ["Fix the Figma plugin", "Rename the /swap skill", "Trip ideas for Lisbon"])  # digit rule
        self.assertEqual(L["three_am"], [{"text": "Why does my sourdough collapse", "time": "02:40"}, {"text": "x"}])
        self.assertEqual(L["genres"][0], {"name": "Coding", "share": 43})
        self.assertEqual(L["roast"], "Forty chats, zero naps.")
        for k in ("toast", "groundhog", "phrases", "hits", "words", "lines"):
            self.assertNotIn(k, L, k)
        self.assertEqual(L["diary"], ["They asked about bread again."])
        self.assertFalse(re.search(r"\d", json.dumps({k: v for k, v in L.items() if k not in ("genres", "three_am")}, ensure_ascii=False)))

    def test_old_links_still_decode(self):
        S = read_json(ROOT, "examples", "sample-stats.json")
        L = read_json(ROOT, "examples", "sample-llm.json")
        full = chat.unpack(chat.link(S, L)[1])
        quick = chat.unpack(chat.quick_link(L, 2026)[1])
        self.assertNotIn("q", full)
        self.assertEqual(quick["q"], 1)
        valid = app_valid_js()
        if not NODE:
            return
        js = valid + ";const t=JSON.parse(process.argv[1]);console.log(JSON.stringify(t.map(p=>!!valid(p))));"
        tests = [full, quick, chat.unpack(self.payload()[1]), dict(quick, q=3), dict(quick, q="2"), dict(full, v=2)]
        r = subprocess.run([NODE, "-e", js, json.dumps(tests)], capture_output=True, text=True, timeout=60)
        self.assertEqual(json.loads(r.stdout), [True, True, True, False, False, False], r.stderr)
        fk = [k for k, _ in node_cards(full)]
        qk = [k for k, _ in node_cards(quick)]
        self.assertIn("hours", fk)
        self.assertIn("models", fk)
        self.assertEqual(qk[0], "cover")
        self.assertNotIn("hours", qk)

    @unittest.skipUnless(NODE, "node needed")
    def test_list_cards(self):
        LIST = json.loads(subprocess.run([NODE, "-e", "console.log(JSON.stringify(require(process.argv[1]).LIST))", CARDS_JS],
                                         capture_output=True, text=True).stdout)
        foot = chat.LIST_FOOTNOTE
        counted = ("hours", "clock", "heat", "3am", "genres", "place", "summary")
        cards = node_cards(chat.unpack(self.payload()[1]))
        keys = [k for k, _ in cards]
        self.assertTrue(set(keys) <= set(LIST), keys)
        for k in counted:
            self.assertIn(k, keys)
        self.assertNotIn("models", keys)
        self.assertNotIn("esc", keys)
        for k, text in cards:
            for n in ("4321", "4,321", "98765", "98,765", "777", "Jennifer", "secret"):
                self.assertNotIn(n, text, k)
            if k != "more":
                self.assertNotRegex(text, re.compile(r"prompt", re.I), k)
            self.assertNotIn("Your last", text, k)                        # complete list: no coverage label
            self.assertEqual(foot in text, k in counted, k)
        text = dict(cards)
        self.assertIn(" 8 ", text["hours"])
        self.assertIn("chats", text["hours"])
        self.assertIn("At least 3 days in a row", text["heat"])
        self.assertIn("Fix the Figma plugin", text["titles"])             # real titles, as written
        self.assertNotIn("our guess", text["titles"])
        self.assertIn("02:40", text["3am"].replace("2:40", "02:40"))
        self.assertIn("43%", text["genres"])
        # partial: every counted card says what it covers, and nothing claims the year
        cards = node_cards(chat.unpack(self.payload(partial=True)[1]))
        for k, text in cards:
            if k != "cover":   # the cover keeps "Your 2026, wrapped." under its coverage label
                self.assertNotRegex(text, re.compile(r"this year|your year|your 2026", re.I), k)
            if k in counted:
                self.assertIn("Your last 7 chats, since 6 Mar", text, k)
        self.assertIn("Since 6 Mar you were in", dict(cards)["hours"])

    def test_compact_timestamps(self):
        from zoneinfo import ZoneInfo
        chat.set_tz("Asia/Seoul")
        seoul = ZoneInfo("Asia/Seoul")
        for v, want in (("20261204T11:23", (2026, 12, 4, 11, 23)), ("20261204T1123", (2026, 12, 4, 11, 23)),
                        ("20261120T13", (2026, 11, 20, 13, 0)), ("20261120T3", (2026, 11, 20, 3, 0)),
                        ("2026-12-04T11:23", (2026, 12, 4, 11, 23))):
            self.assertEqual(chat._ts(v), datetime.datetime(*want, tzinfo=seoul).timestamp(), v)
        for v in ("20261340T11", "20261204T25", "20261204", "yesterday", ""):
            self.assertIsNone(chat._ts(v), v)
        # ISO with an offset is still converted, as for Claude.ai rows
        self.assertEqual(chat._ts("2026-11-28T14:11:11.904752+00:00"), 1795875071.904752)
        # no zone: the wall clock stays as written in any time zone (never converted)
        chat.set_tz("America/New_York")
        t = chat._ts("20261120T13")
        self.assertEqual(datetime.datetime.fromtimestamp(t, ZoneInfo("America/New_York")).hour, 13)

    def test_chatgpt_dedupe_sort_and_coverage(self):
        rows = gpt_rows()
        s = chat.list_stats(rows, 2026, "Asia/Seoul", today=datetime.date(2026, 12, 4), src="chatgpt")
        self.assertEqual(s["totals"]["chats"], 8)                      # 10 rows - 1 duplicate - 1 unreadable
        self.assertEqual(s["totals"]["chats_by_month"], [0] * 8 + [1, 1, 4, 2])
        self.assertEqual(s["clock"]["hourly"][13], 2)                  # hour-only rows count for their hour
        self.assertEqual(s["clock"]["hourly"][2], 2)
        self.assertEqual(s["night"]["count"], 2)
        self.assertEqual(s["range"]["from"], "2026-09-23")
        self.assertEqual(s["range"]["since"], "2026-09-23")           # ChatGPT: always the recent window
        self.assertEqual(chat.coverage_label(s), "Your last 8 chats, since 23 Sep")
        self.assertEqual(s["heat"]["days"]["2026-11-22"], 1)
        self.assertEqual(s["heat"]["days"]["2026-11-20"], 2)
        # the order the rows came in doesn't matter
        self.assertEqual(chat.list_stats(rows[::-1], 2026, "Asia/Seoul", today=datetime.date(2026, 12, 4), src="chatgpt"), s)
        # still a window even when a chat is older than 1 January
        old = rows + [["", "20251230T10:00", "Year-end plans", "Planning"]]
        s2 = chat.list_stats(old, 2026, "Asia/Seoul", today=datetime.date(2026, 12, 4), src="chatgpt")
        self.assertEqual(s2["range"]["since"], "2026-09-23")
        self.assertNotIn("since", chat.list_stats(old, 2026, "Asia/Seoul", today=datetime.date(2026, 12, 4))["range"])
        # no city: the times are already local, so no "(UTC)" label; Claude.ai rows still get it
        s3 = chat.list_stats(rows, 2026, "", today=datetime.date(2026, 12, 4), src="chatgpt")
        self.assertNotIn("tz", s3["range"])
        self.assertEqual(s3["clock"]["hourly"], s["clock"]["hourly"])
        self.assertEqual(chat.list_stats(list_rows(), 2026, "", today=datetime.date(2026, 12, 4))["range"]["tz"], "UTC")
        g = chat.list_genres(rows, 2026)
        self.assertEqual(g[0], {"name": "Coding", "share": 43})       # 3 of the 7 tagged chats

    def test_src_allowlist_and_default(self):
        rows = gpt_rows()
        s = chat.list_stats(rows, 2026, "Asia/Seoul", today=datetime.date(2026, 12, 4), src="chatgpt")
        llm = {"titles": ["주말 등산 코스 추천", "Fix the flaky login test", "Sourdough starter help", "Halloween costume ideas"], "roast": "Forty chats, one mountain.",
               "three_am": [{"time": "02:15", "text": "왜 잠이 안 올까"}, {"text": "Late-night bug hunt"}], "genres": chat.list_genres(rows, 2026)}
        self.assertEqual(chat.list_link(s, llm, src="chatgpt")[0]["src"], "chatgpt")
        self.assertEqual(chat.list_link(s, llm)[0]["src"], "claude")
        self.assertEqual(chat.list_link(s, llm, src="gemini")[0]["src"], "claude")
        self.assertEqual(chat.list_stats(rows, 2026, "Asia/Seoul", src="bogus"), chat.list_stats(rows, 2026, "Asia/Seoul"))
        gpt = chat.unpack(chat.list_link(s, llm, src="chatgpt")[1])
        self.assertEqual(gpt["l"]["titles"], llm["titles"])               # Korean titles survive the link
        if not NODE:
            return
        old = dict(gpt)
        del old["src"]                                                    # a q:2 link made before src existed
        js = app_valid_js() + ";const t=JSON.parse(process.argv[1]);console.log(JSON.stringify(t.map(p=>!!valid(p))));"
        tests = [gpt, old, dict(gpt, src="claude"), dict(gpt, src="gemini"), dict(gpt, src=["chatgpt"]), dict(gpt, src="toString")]
        r = subprocess.run([NODE, "-e", js, json.dumps(tests)], capture_output=True, text=True, timeout=60)
        self.assertEqual(json.loads(r.stdout), [True, True, True, False, False, False], r.stderr)
        g = chat.LIST_FOOTNOTES["chatgpt"]
        self.assertEqual(g, "From your recent ChatGPT history (the last chats ChatGPT shows)")
        cards = dict(node_cards(gpt))
        self.assertNotIn("3am", cards)                                    # two late-night chats: no card
        for k in ("hours", "clock", "heat", "genres", "place", "summary"):
            self.assertIn(g, cards[k], k)
            self.assertIn("Your last 8 chats, since 23 Sep", cards[k], k)
            self.assertNotIn("Claude", cards[k], k)
            self.assertNotIn("last active", cards[k], k)
        self.assertIn("recent ChatGPT history", cards["cover"])
        self.assertIn("주말 등산 코스 추천", cards["titles"])
        self.assertIn("ChatGPT shows only your most recent chats", cards["more"])
        for p in (old, dict(gpt, src="gemini"), dict(gpt, src={"x": 1})):   # no src (or a bad one reaching build): Claude.ai text
            c = dict(node_cards(p))
            self.assertIn(chat.LIST_FOOTNOTE, c["hours"])
            self.assertIn("Claude.ai chat list", c["cover"])
        # a short window charts weeks (73 days here), ending on the last day; a long one keeps months
        self.assertIn("Chats per week", cards["hours"])
        self.assertNotIn("last activity", cards["hours"])
        self.assertIn("Since 23 Sep you were in", cards["hours"])
        two = chat.list_stats([r for r in rows if r[1] >= "20261120"], 2026, "Asia/Seoul", today=datetime.date(2026, 12, 4), src="chatgpt")
        self.assertIn("Chats per day", dict(node_cards(chat.unpack(chat.list_link(two, llm, src="chatgpt")[1])))["hours"])
        claude_partial = dict(node_cards(chat.unpack(self.payload(partial=True)[1])))["hours"]
        self.assertIn("Chats per month (by last activity)", claude_partial)      # 6 Mar to 4 Dec: months

    def test_chatgpt_block_matches_module(self):
        """The CHAT.md block with SRC = "chatgpt" gives the module's stats and link, and prints hour-only night times as hours."""
        rows = gpt_rows()
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "aw-chatlist.jsonl")
            with open(p, "w", encoding="utf-8") as fh:
                for r in rows:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            llm = {"titles": ["주말 등산 코스 추천", "Late-night bug hunt"], "three_am": [{"text": "Late-night bug hunt"}], "roast": "ok"}
            src = ("llm = %r\nROWS, YEAR, TZ, END, SRC = %r, 2026, 'Asia/Seoul', False, 'chatgpt'\n" % (llm, p)) + list_block().split("\n", 1)[1]
            src += "\nimport json as _j\nprint('STATS=' + _j.dumps(S))\n"
            r = subprocess.run([sys.executable, "-I", "-c", src], cwd=d, capture_output=True, text=True, timeout=120, env=dict(os.environ, HOME=d))
            self.assertEqual(r.returncode, 0, r.stderr)
            b = json.loads(re.search(r"^STATS=(.*)$", r.stdout, re.M).group(1))
            m = chat.list_stats(rows, 2026, "Asia/Seoul", src="chatgpt")
            self.assertEqual(b, m)
            self.assertIn("covers: Your last 8 chats, since 23 Sep", r.stdout)
            self.assertIn("exact duplicates removed: 1", r.stdout)
            self.assertIn("1 rows with an unreadable time were skipped", r.stdout)
            self.assertIn("out of order: 0", r.stdout)
            self.assertRegex(r.stdout, r"\n\s+02 \(hour only: leave time out\) Late-night bug hunt")
            self.assertRegex(r.stdout, r"\n\s+02:15 왜 잠이 안 올까")
            url = re.search(r"^(https://agents-wrapped\.vercel\.app/#v1\.\S+)$", r.stdout, re.M).group(1)
            want = dict(llm, genres=chat.list_genres(rows, 2026))
            self.assertEqual(chat.unpack(url), json.loads(json.dumps(chat.list_link(m, want, src="chatgpt")[0], ensure_ascii=False)))
            # the bundle's --src gives the same link
            out = run_bundle(["--list", p, "--year", "2026", "--tz", "Asia/Seoul", "--src", "chatgpt"], d)
            back = chat.unpack(re.search(r"^https://\S+$", out, re.M).group(0))
            self.assertEqual(back["src"], "chatgpt")
            self.assertEqual(back["s"], chat.list_link(m, {})[0]["s"])

    @unittest.skipUnless(NODE, "node needed")
    def test_short_window_cards(self):
        """A short chat list draws only its window: week rows for the heat grid, no month outside it, no late-night card
        for two chats, and era counts only for months inside the window."""
        rows = gpt_rows()   # 23 Sep to 4 Dec: 1 chat in Sep, 1 in Oct, 4 in Nov, 2 in Dec; two between 1 and 5am
        s = chat.list_stats(rows, 2026, "Asia/Seoul", today=datetime.date(2026, 12, 4), src="chatgpt")
        eras = [{"months": "Jan–Mar", "name": "The Old Era"}, {"months": "Late Sep", "name": "The Start Era"}, {"months": "Oct", "name": "The Oct Era"},
                {"months": "Nov", "name": "The Nov Era"}, {"months": "Dec so far", "name": "The Now Era"}, {"name": "The Undated Era"}]
        llm = {"titles": ["a", "b", "c"], "eras": eras, "diary": ["One.", "Two.", "Three."]}
        html = node_html(chat.unpack(chat.list_link(s, llm, src="chatgpt")[1]))
        heat = html["heat"]
        self.assertIn('class="heat wk"', heat)
        self.assertEqual(re.findall(r"<u>([A-Z][a-z]{2})</u>", heat), ["Sep", "Oct", "Nov", "Dec"])
        self.assertEqual(len(re.findall(r"<u>[^<]*</u>", heat)), 1 + 11)    # header + 11 whole weeks (Mon 21 Sep to Sun 6 Dec)
        self.assertEqual(heat.count('<i class="o">'), 2 + 2)                # 21-22 Sep and 5-6 Dec are outside the window
        months = set(re.findall(r"January|February|March|April|May|June|July|August|September|October|November|December", re.sub(r"<[^>]+>", " ", heat)))
        self.assertLessEqual(months, {"September", "October", "November", "December"})
        self.assertNotIn("3am", html)
        e = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html["eras"]))
        for name, n in (("The Start Era", "1 chat"), ("The Oct Era", "1 chat"), ("The Nov Era", "4 chats"), ("The Now Era", "2 chats")):
            self.assertIn(name + " " + n, e)
        self.assertEqual(len(re.findall(r"\d+ chats?", e)), 4)             # Jan–Mar (outside) and the undated era: no count
        self.assertEqual(html["eras"].count('<div class="o">'), 2)          # their tiles get the bigger name instead
        self.assertIn('class="diary s"', html["diary"])                     # three entries: a page sized to them
        late_oct = dict(llm, eras=[{"months": "Late Oct", "name": "A"}, {"months": "Sep so far", "name": "B"}])
        self.assertNotRegex(node_html(chat.unpack(chat.list_link(s, late_oct, src="chatgpt")[1]))["eras"], r"\d+</span> chat")
        # a long window keeps month rows, cropped to the months it covers; the full year keeps all twelve
        part = node_html(chat.unpack(self.payload(partial=True)[1]))["heat"]    # 6 Mar to 4 Dec
        self.assertNotIn("heat wk", part)
        self.assertEqual(len(re.findall(r"<u>", part)), 10)
        self.assertEqual(len(re.findall(r"<u>", node_html(chat.unpack(self.payload()[1]))["heat"])), 12)

    @unittest.skipUnless(NODE, "node needed")
    def test_heat_headline(self):
        """'Then <month> happened' only when the streak ran to a month's end and that month is in the range."""
        def head(end, to, list_=True):
            s = {"year": 2026, "range": {"from": "2026-01-01", "to": to}, "totals": {"chats": 9},
                 "heat": {"d": [end, [1]], "streak": 4, "streak_end": end}}
            h = node_html({"v": 1, "q": 2 if list_ else 0, "s": s, "l": {}})["heat"]
            return re.search(r'<p class="h s">(.*?)</p>', h).group(1)
        self.assertEqual(head("2026-10-26", "2026-12-04"), "At least 4 days in a row, up to 26 Oct.")
        self.assertEqual(head("2026-07-31", "2026-12-04"), "At least 4 days in a row. Then August happened.")
        self.assertEqual(head("2026-12-04", "2026-12-04"), "At least 4 days in a row.")
        self.assertEqual(head("2026-10-26", "2026-12-04", False), "4-day streak.")
        self.assertEqual(head("2026-07-31", "2026-12-04", False), "4-day streak. Then August happened.")

    def test_type_why_and_filled_cards(self):
        """type_why keeps one line per letter (a line with a digit becomes ""), and the type, eras and book cards fill up."""
        why = ["One tab at a time.", "Up at 3am again.", "", "Short asks."]
        self.assertEqual(chat.list_llm({"type_why": why})["type_why"], ["One tab at a time.", "", "", "Short asks."])
        self.assertEqual(chat.quick_llm({"type_why": why})["type_why"], ["One tab at a time.", "", "", "Short asks."])
        self.assertNotIn("type_why", chat.list_llm({"type_why": ["9 to 5", ""]}))
        if not NODE:
            return
        llm = {"type_code": "SNCB", "type_why": why, "type_name": "The Night Baker",
               "eras": [{"months": "Jan–Mar", "name": "The Setup Era"}, {"months": "Mar", "name": "The Bread Era"},
                        {"months": "Nov - Dec", "name": "The Late Era"}, {"months": "Spring", "name": "The Vague Era"}],
               "book": {"title": "Forty Ways to Proof", "blurb": "A novel."}}
        cards = dict(node_cards(chat.unpack(self.payload(**llm)[1])))
        t = cards["type"]
        for w in ("Solo", "one chat at a time", "One tab at a time.", "Night", "Checks", "Brief", "Short asks."):
            self.assertIn(w, t)
        self.assertNotIn("Up at 3am", t)
        self.assertIn("% of your chats were between", t)              # D/N from the counted clock
        self.assertRegex(t, r"S\s+solo\s+N\s+night\s+C\s+checks\s+B\s+brief")   # tile words follow the letters
        p = chat.unpack(self.payload(**llm)[1])
        b = p["s"]["clock"]["buckets"]
        night = b.get("18-24", 0) + b.get("0-6", 0) >= 50
        flip = dict(p, l=dict(p["l"], type_code="SDCB" if night else "SNCB"))
        self.assertNotIn("% of your chats were", dict(node_cards(flip))["type"])   # a guess the clock contradicts gets no clock line
        e = cards["eras"]
        e = re.sub(r"\s+", " ", e)
        self.assertIn("The Setup Era 4 chats", e)                     # Jan–Mar: 1 Jan + 3 in March
        self.assertIn("The Bread Era 3 chats", e)                     # Mar
        self.assertIn("The Late Era 3 chats", e)                      # Nov - Dec: 2 + 1
        self.assertEqual(e.count("chats"), 3)                         # "Spring" gets no count
        self.assertIn("A novel", cards["book"])
        self.assertIn("by you &amp; your agent".replace("&amp;", "&"), cards["book"].replace("&amp;", "&"))
        q = dict(node_cards(chat.unpack(chat.quick_link(llm, 2026)[1])))
        self.assertIn("One tab at a time.", q["type"])
        self.assertNotIn("% of your", q["type"])                       # no clock in the quick edition
        self.assertNotIn("chats", q["eras"])                           # no counts in the quick edition

    def test_bundle_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "rows.jsonl")
            with open(p, "w", encoding="utf-8") as fh:
                for r in list_rows():
                    fh.write(json.dumps(r) + "\n")
            out = run_bundle(["--list", p, "--year", "2026", "--tz", "America/New_York", "--look", "poster"], d)
            self.assertIn("8 chats by last activity", out)
            url = re.search(r"^https://\S+$", out, re.M).group(0)
            back = chat.unpack(url)
            self.assertEqual(back["q"], 2)
            self.assertEqual(back["l"]["genres"][0]["name"], "Coding")

    def test_chat_md_block_matches_module(self):
        """The CHAT.md section L block gives the same stats and the same link as scripts/collect/chat.py."""
        for partial, end in ((False, False), (True, False), (True, True)):
            rows = [r for r in list_rows() if not (partial and r[0] in ("u-old", "u-jan"))]
            with tempfile.TemporaryDirectory() as d:
                p = os.path.join(d, "aw-chatlist.jsonl")
                with open(p, "w", encoding="utf-8") as fh:
                    for r in rows:
                        fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                code = list_block().split("\n", 1)
                self.assertTrue(code[0].startswith('ROWS, YEAR, TZ, END, SRC = "~/aw-chatlist.jsonl"'), code[0])
                llm = {"handle": "sam", "titles": ["Fix the Figma plugin", "Rent was $2,400"], "roast": "ok", "toast": "24/7",
                       "three_am": [{"time": "02:40", "text": "Bread"}, "Tides", {"time": "9am", "text": "x"}, {"text": "Call at 9"}],
                       "eras": [{"months": "Jan–Mar", "name": "The Setup Era"}, {"name": "Q3 Era"}], "diary": ["Day 3.", "Bread again."],
                       "book": {"title": "Forty Ways", "blurb": "A novel in 412 chats."}, "type_name": "The Night Baker", "type_code": "SNCB",
                       "genre_surprise": "Bread science", "place_why": "Because of 2am.", "lines": {"hours": "x"}, "words": [{"w": "hi", "n": 3}],
                       "type_why": ["One tab at a time.", "", "Checks twice, 2x.", "Short asks."]}
                src = ("llm = %r\nROWS, YEAR, TZ, END, SRC = %r, 2026, 'America/New_York', %r, 'claude'\n" % (llm, p, end)) + code[1]
                src += "\nimport json as _j\nprint('STATS=' + _j.dumps(S))\n"
                r = subprocess.run([sys.executable, "-I", "-c", src], cwd=d, capture_output=True, text=True, timeout=120,
                                   env=dict(os.environ, HOME=d))
                self.assertEqual(r.returncode, 0, r.stderr)
                b = json.loads(re.search(r"^STATS=(.*)$", r.stdout, re.M).group(1))
                m = chat.list_stats(rows, 2026, "America/New_York", end=end)
                self.assertEqual(b, m, (partial, end))
                self.assertIn("covers: " + (chat.coverage_label(m) or "the whole year"), r.stdout)
                self.assertIn("unique: %d out of order: 0" % len({x[0] for x in rows}), r.stdout)
                url = re.search(r"^(https://agents-wrapped\.vercel\.app/#v1\.\S+)$", r.stdout, re.M).group(1)
                want = dict(llm, genres=chat.list_genres(rows, 2026))
                self.assertEqual(chat.unpack(url), json.loads(json.dumps(chat.list_link(m, want)[0], ensure_ascii=False)))
                self.assertTrue(os.path.exists(os.path.join(d, "my-agents-wrapped.json")))

    def test_section_l_rules(self):
        """Section L carries the probe's paging rules, the budget, the privacy rule and the footnote wording."""
        L = chat_md_section("L")
        for must in ("recent_chats(n=20)", "before=", "10 calls", "No recent conversations found.", "Skip this chat",
                     "last-active", "word for word", "section P", "Never quote a summary", "Content:",
                     "Search and reference chats", "chats in Projects not",
                     # ChatGPT: the visible recent-chats list, copied exactly, never filled in
                     "ChatGPT: your recent chats", "fewer than 10", 'SRC = "chatgpt"', "Never guess, invent", "personal_context.search",
                     "already local", "exact duplicates", "hour only", "recent ChatGPT history", "Reference chat history"):
            self.assertIn(must, L, must)
        P = chat_md_section("P")
        for must in ("cities", "MCP server", "people's names", "companies, clients and employers", "exact addresses",
                     "exact money amounts", "health, legal and relationship", "account IDs, emails, keys"):
            self.assertIn(must, P, must)
        with open(os.path.join(ROOT, "SKILL.md"), encoding="utf-8") as fh:
            self.assertIn("What may be shown", fh.read())


class ShownRuleTest(unittest.TestCase):
    """The shared "What may be shown" rule in the redaction code and the cards' snippet filter."""

    def test_redact_money(self):
        from collect import redact
        self.assertEqual(redact.clean("Paid $16,326 for rent"), "Paid [amount] for rent")
        self.assertEqual(redact.clean("the ₩3.4M quote"), "the [amount] quote")
        self.assertEqual(redact.clean("월세 50만원 냈어"), "월세 [amount] 냈어")
        self.assertEqual(redact.clean("a 1,200 USD invoice"), "a [amount] invoice")
        self.assertEqual(redact.clean("rent is $2,400 and $3.50 tips"), "rent is [amount] and [amount] tips")
        self.assertEqual(redact.clean("a 2.5 million dollars deal"), "a [amount] deal")
        self.assertEqual(redact.clean("커피 5천원"), "커피 [amount]")
        # kept on purpose: shell/regex positionals ("$1", so a lone "$5" stays too) and the word "won"
        for keep in ("budget spreadsheet", "fix the Figma plugin", "use the /swap skill", "legalize-kr search",
                     "echo $HOME", "v1.2 release", "3 apples", "these 2 won't work", "player 1 won", "echo $1 and $2"):
            self.assertEqual(redact.clean(keep), keep)

    @unittest.skipUnless(NODE, "node needed")
    def test_card_filter(self):
        js = ("const A=require(process.argv[1]);const S=JSON.parse(process.argv[2]);const out={};"
              "for(const t of JSON.parse(process.argv[3])){S.hits={top:[{text:t,n:5}]};const c=A.build(S,{},{}).filter(x=>x.k==='hits')[0];out[t]=!!c&&c.html.indexOf(A.esc(t))>-1}"
              "console.log(JSON.stringify(out));")
        S = {"year": 2026, "totals": {"prompts": 10}, "skills": {"top": [{"name": "swap", "calls": 4}, {"name": "acme-site", "calls": 2}]},
             "projects": [{"name": "acme-site", "prompts": 3}], "mcp": [{"name": "legalize-kr", "calls": 3}]}
        texts = ["fix the Figma plugin", "run the /swap skill again", "ask legalize-kr", "now try Opus", "ask Jennifer about it",
                 "rent is $2,400", "a 2.5 million dollars deal", "5천원", "send it to /Users/x/notes", "email bob@example.com", "these 2 won't work", "fix the $1 arg"]
        r = subprocess.run([NODE, "-e", js, CARDS_JS, json.dumps(S), json.dumps(texts)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(r.stdout)
        self.assertEqual(got, {"fix the Figma plugin": True, "run the /swap skill again": True, "ask legalize-kr": True, "now try Opus": True,
                               "ask Jennifer about it": False, "rent is $2,400": False, "a 2.5 million dollars deal": False, "5천원": False, "send it to /Users/x/notes": False,
                               "email bob@example.com": False, "these 2 won't work": True, "fix the $1 arg": True})
        # skill and MCP names are shown as they are, even one that shares a project's name
        js2 = ("const A=require(process.argv[1]);const c=A.build(JSON.parse(process.argv[2]),{},{});"
               "console.log(JSON.stringify(c.filter(x=>x.k==='skills'||x.k==='mcp').map(x=>x.html)))")
        r = subprocess.run([NODE, "-e", js2, CARDS_JS, json.dumps(dict(S, skills={"top": [{"name": "acme-site", "calls": 4}]}))],
                           capture_output=True, text=True, timeout=60)
        html = " ".join(json.loads(r.stdout))
        self.assertIn("/acme-site", html)
        self.assertIn("legalize-kr", html)


class SongsTest(unittest.TestCase):
    """llm.songs: the soundtrack the agent picks for the page (looked up on iTunes there, the fixed songs as fallback)."""
    SONGS = [{"part": "open", "title": "  Mr. Blue Sky ", "artist": "Electric Light Orchestra"},
             {"part": "open", "title": "Again", "artist": "Twice"},                       # a second "open": dropped
             {"part": "stack", "title": "7 Rings", "artist": "Ariana Grande"},            # digits are fine in a song
             {"part": "habits", "title": "T" * 61, "artist": "Too long"},                # over 60 characters: dropped
             {"part": "outro", "title": "Hey Jude", "artist": "The Beatles"},            # not a part: dropped
             {"part": "end", "title": "Don't Stop Me Now", "artist": "Queen", "extra": 1},
             {"part": "habits", "title": "", "artist": "Nobody"}, "Hey Ya", None]
    WANT = [{"part": "open", "title": "Mr. Blue Sky", "artist": "Electric Light Orchestra"}, {"part": "stack", "title": "7 Rings", "artist": "Ariana Grande"},
            {"part": "end", "title": "Don't Stop Me Now", "artist": "Queen"}]

    def test_validation_in_every_edition(self):
        self.assertEqual(chat.songs(self.SONGS), self.WANT)
        self.assertEqual(chat.songs("x"), [])
        S = read_json(ROOT, "examples", "sample-stats.json")
        rows = [["u%d" % i, "2026-03-%02dT10:00:00+00:00" % (1 + i), "Chat", "Coding"] for i in range(9)]
        LS = chat.list_stats(rows, 2026, "UTC", end=True, today=datetime.date(2026, 12, 4))
        ns = kit_ns()
        for name, mod, k in (("full", chat.link(S, {"roast": "x", "songs": self.SONGS})[1], ns["aw_pack"](0, chat.public_stats(S), {"roast": "x", "songs": self.SONGS})),
                             ("quick", chat.quick_link({"roast": "x", "songs": self.SONGS}, 2026)[1], ns["quick_link"]({"roast": "x", "songs": self.SONGS}, 2026))):
            with self.subTest(name):
                self.assertEqual(chat.unpack(mod)["l"]["songs"], self.WANT)
                self.assertEqual(chat.unpack(k), chat.unpack(mod))               # the CHAT.md code: the same payload
        self.assertEqual(chat.unpack(chat.list_link(LS, {"songs": self.SONGS})[1])["l"]["songs"], self.WANT)
        for bad in ([], "x", [{"part": "open"}], None):
            self.assertNotIn("songs", chat.unpack(chat.link(S, {"roast": "x", "songs": bad})[1])["l"])
            self.assertNotIn("songs", chat.unpack(chat.quick_link({"roast": "x", "songs": bad}, 2026)[1])["l"])
            self.assertNotIn("songs", chat.unpack(ns["quick_link"]({"roast": "x", "songs": bad}, 2026))["l"])
        self.assertEqual(len(chat.songs([{"part": p, "title": "a", "artist": "b"} for p in ("open", "stack", "habits", "end")] * 3)), 4)

    @unittest.skipUnless(NODE, "node needed")
    def test_site_accepts_songs(self):
        """Today's site accepts a link with l.songs (it ignores the field until the web side reads it)."""
        p = chat.unpack(chat.quick_link({"roast": "x", "songs": self.SONGS}, 2026)[1])
        r = subprocess.run([NODE, "-e", app_valid_js() + "\nconsole.log(valid(JSON.parse(process.argv[1])))", json.dumps(p)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stdout.strip(), "true", r.stderr)


@unittest.skipUnless(HAS_PIL, "Pillow needed")
class BlockOrderTest(unittest.TestCase):
    """The blocks in the order the model runs them: the first look from B1 + C1 alone (before C2 exists), the cards from
    B1's own S before B2, the first look in the chat list from L4 + C1, and the bundle's --hero."""

    def run_py(self, src, cwd):
        r = subprocess.run([sys.executable, "-c", src], cwd=cwd, capture_output=True, text=True, timeout=180, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_path_b_order(self):
        c1, c2 = md_block("# Agents Wrapped in-chat cards, block C1"), md_block("# Block C2")
        with tempfile.TemporaryDirectory() as d:
            z = make_zip(d, "chatgpt")
            b1 = 'ZIP, YEAR, TZ = %r, 2026, "UTC"\n' % z + fallback_block().split("\n", 1)[1]
            out = self.run_py(b1 + c1 + "\nassert 'cards' not in globals()\nhero(S, display=False)\n" + c2 +
                              "\nfiles = cards({'s': S, 'l': {'roast': 'You typed please a lot.', 'type_code': 'SNCB'}}, display=False)\n"
                              "assert 'paste' not in S and 'wrapped_link' not in globals()\n" + md_block("# Agents Wrapped chat fallback, block B2") +
                              "\nprint('LINK=' + wrapped_link(S, {'roast': 'x'}))\n", d)
            self.assertIn("00-first-look.png", out)
            shown = out.split("SHOW:\n")[1].split("ZIP:")[0].split()
            self.assertTrue(shown and not [f for f in shown if "summary" in f], shown)   # the first look stood in for the summary
            self.assertTrue(re.search(r"^LINK=https://agents-wrapped\.vercel\.app/#v1\.", out, re.M))

    @unittest.skipIf(sys.version_info < (3, 9), "zoneinfo needed")
    def test_chat_list_order(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "rows.jsonl")
            with open(p, "w", encoding="utf-8") as fh:
                for r in list_rows():
                    fh.write(json.dumps(r) + "\n")
            l4 = "ROWS, YEAR, TZ, END, SRC = %r, 2026, 'America/New_York', False, 'claude'\n" % p + md_block("ROWS, YEAR, TZ, END, SRC").split("\n", 1)[1]
            out = self.run_py(l4 + md_block("# Agents Wrapped in-chat cards, block C1") + "\nhero(S, SRC, display=False)\n", d)
            self.assertIn("00-first-look.png", out)

    def test_bundle_hero(self):
        with tempfile.TemporaryDirectory() as d:
            z = make_zip(d, "claude")
            r = subprocess.run([sys.executable, BUNDLE, z, "--year", "2026", "--tz", "UTC", "--stats-out", "s.json", "--hero", os.path.join(d, "fl")],
                               cwd=d, capture_output=True, text=True, timeout=180, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
            self.assertEqual(r.returncode, 0, r.stderr)
            out = r.stdout
            self.assertIn("FIRST LOOK:", out)
            self.assertTrue(os.path.exists(os.path.join(d, "fl", "00-first-look.png")))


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
