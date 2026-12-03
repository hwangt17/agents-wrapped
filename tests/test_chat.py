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


def fallback_block():
    with open(CHAT_MD, encoding="utf-8") as fh:
        md = fh.read()
    blocks = [b for b in re.findall(r"```python\n(.*?)```", md, re.S) if b.startswith("ZIP, YEAR, TZ")]
    assert len(blocks) == 1, "CHAT.md should have exactly one path B block"
    return blocks[0]


def quick_block():
    with open(CHAT_MD, encoding="utf-8") as fh:
        md = fh.read()
    blocks = [b for b in re.findall(r"```python\n(.*?)```", md, re.S) if "def quick_link" in b]
    assert len(blocks) == 1, "CHAT.md should have exactly one quick block"
    return blocks[0]


NODE = shutil.which("node")
CARDS_JS = os.path.join(ROOT, "templates", "cards.js")


def node_cards(payload, quick=False):
    """Card keys and plain text that templates/cards.js makes from a link payload."""
    js = ("const A=require(process.argv[1]);const p=JSON.parse(process.argv[2]);const s=p.s;"
          "if(s.heat&&s.heat.d){const d0=new Date(s.heat.d[0]+'T00:00:00Z'),o={};s.heat.d[1].forEach((v,i)=>{if(v)o[new Date(d0.getTime()+i*864e5).toISOString().slice(0,10)]=v});s.heat.days=o;delete s.heat.d}"
          "const c=A.build(s,p.l||{},{quick:!!p.q});console.log(JSON.stringify(c.map(x=>[x.k,x.html.replace(/<[^>]+>/g,' ')])));")
    r = subprocess.run([NODE, "-e", js, CARDS_JS, json.dumps(payload)], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def run_fallback(zip_path, tz, cwd):
    code = fallback_block().split("\n", 1)
    assert code[0].startswith('ZIP, YEAR, TZ = "export.zip"'), code[0]
    src = 'ZIP, YEAR, TZ = %r, 2026, %r\n' % (zip_path, tz) + code[1]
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
        # the CHAT.md quick block makes the same payload
        src = quick_block().replace('print(quick_link(llm, None, "<style>"))', "")
        ns = {}
        exec(src, ns)  # noqa: S102 - our own docs
        self.assertEqual(chat.unpack(ns["quick_link"](L, 2026, "poster")), back)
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


if __name__ == "__main__":
    unittest.main()
