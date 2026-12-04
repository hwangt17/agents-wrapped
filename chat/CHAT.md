# Agents Wrapped in a chat app (ChatGPT, Claude.ai, Grok…)

For the chat model. The person asked for their Agents Wrapped, often with their ChatGPT or Claude.ai export zip
attached. You give back **one link** that opens their story cards. There is no video in the chat edition.

**No zip attached?** Don't just ask for it. After step 0, go by what you can actually see, not by the app's name:

- **A dated list of their recent chats** (Claude.ai's `recent_chats` tool, ChatGPT's recent chat history): offer the
  chat-list edition (section L, real chat counts, no export).
- **Only memory or summaries about them** (saved memories, a condensed summary of past conversation, as in Grok Bot):
  the quick edition (section Q). Keyword search over past chats is not a list, and neither are the timestamped
  messages of one ongoing conversation: never count with them.
- **Nothing about them at all**: the interview edition (section I).

A **Grok export** (`prod-grok-backend.json`) isn't read in the chat edition yet: say so, then go on as if no zip.

Everything you write for the cards follows **What may be shown** (section P).

Follow these steps in order. Keep your messages to the person short.

## 0. Check you can run code

You need code execution (a Python sandbox) to read the zip.
If you can't run code, stop and tell the person how to turn it on, then to send the prompt again:

- **ChatGPT:** code runs by default on most plans. If it's off, start a new chat with a model that can analyze files.
- **Claude.ai:** Settings → Capabilities (or Features) → turn on **Code execution and file creation**.
- **Grok, Grok Bot and other apps:** if you can run Python, go on.

If no zip is attached, go by the list at the top: section L, Q or I. The export links, for when they want the full version: ChatGPT: https://chatgpt.com/settings/data-controls → Export data (ChatGPT emails the zip; it can take a few days). Claude.ai: https://claude.ai/new#settings/data-privacy-controls → Export data (Claude emails it, usually within a few hours, up to 12). The zip arrives by email.

## 1. Ask one question (two parts)

Once code runs and the zip is there, ask once, as a short numbered list:

**Which style?**

1. **Glow** (default): dark, with soft colour glows
2. **Recap**: a year-end video recap: red and pastel, big condensed caps, oval titles
3. **Poster**: big bold type, flat colours
4. **Terminal**: amber on black, like a shell window
5. **Editorial**: magazine look, cream paper and red
6. **Claude**, **ChatGPT**, **Codex**, **Gemini** or **Grok**: a nod to that app's colours (no logos)

**And which city's time are you on?** (so the 3am cards are really 3am)

Map the style to its name: Glow `glow`, Recap `recap`, Poster `poster`, Terminal `term`, Editorial `edit`, Claude `b-claude`,
ChatGPT `b-chatgpt`, Codex `b-codex`, Gemini `b-gemini`, Grok `b-grok`. Answers in their own words ("dark", "like a
magazine"): pick the closest. No answer or "you pick": `glow`.
Turn the city into an IANA time zone (`America/New_York`, `Europe/Paris`, `Asia/Tokyo`); no answer: leave it out, and the
cards show times in UTC and say "(UTC)" instead of "local time".
The year is the current year (last year until 15 January) unless they ask for another.

## 2. Compute the stats

**ChatGPT: go straight to path B** (its sandbox has no internet). **Claude.ai and others: try path A**; if the
download fails or times out, use path B.

**Path A, the script.** Run:

```
curl -sLO https://raw.githubusercontent.com/hwangt17/agents-wrapped/main/chat/wrapped_chat.py
python3 wrapped_chat.py export.zip --tz America/New_York --stats-out stats.json --digest-out digest.json
```

Use the real zip path, and pass `--tz` with the time zone from step 1 (leave `--tz` out if they didn't say; an unknown name prints a WARNING and falls back to UTC, so fix the name and run it again). It prints the export type and the counts. Read `digest.json` (redacted samples)
for step 3. Never show stats.json or digest.json to the person.

**Path B, no internet.** Run this block exactly. Change only the first line.
It fills the same counted cards as the script. Two things it leaves out, on purpose: model switches (exports don't
record them) and your words cloud, which comes from `llm.words` in step 3. The cards that need text (first prompt,
3am questions, greatest hits and others) come from your llm fields in step 3, which you write from the conversations
yourself. It loads `conversations.json` in one go; that's fine for exports up to a few hundred MB.

```python
ZIP, YEAR, TZ = "export.zip", None, ""  # <- the attached zip, the year (None: this year), the IANA time zone ("" if unknown)
# Agents Wrapped chat fallback (same definitions as docs/STATS.md). Do not edit below this line.
import base64, datetime, json, os, re, time, zipfile, zlib
from collections import Counter, defaultdict
YEAR = YEAR or (lambda d: d.year - (d.month == 1 and d.day <= 15))(datetime.date.today()); TZ = (TZ or "").strip()
try:
    import zoneinfo; TZ and TZ.upper() not in ("UTC", "GMT") and zoneinfo.ZoneInfo(TZ)
except ImportError: pass
except Exception: print("*** WARNING: unknown time zone %r. Using UTC; the cards will say (UTC). Use an IANA name like Europe/Paris. ***" % TZ); TZ = ""
os.environ["TZ"] = TZ or "UTC"; time.tzset(); lt = time.localtime; D = lambda o: o if isinstance(o, dict) else {}
def ts_of(v):
    if isinstance(v, (int, float)): return v / 1000.0 if v > 1e12 else float(v)
    try: return datetime.datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp()
    except ValueError: return None
def shares(c):
    t = float(sum(c)); raw = [100.0 * x / t if t else 0 for x in c]; out = [int(r) for r in raw]
    for i in sorted(range(len(c)), key=lambda i: raw[i] - out[i], reverse=True)[:(100 - sum(out)) if t else 0]: out[i] += 1
    return out
PASTE = re.compile(r"\[(?:Pasted text|Image|Pasted image)[^\]]*\]", re.I)
CODE = re.compile(r"[{};=<>|]|^\s{2,}\S|^\s*(?:at |File \"|Traceback|\$ |>>> |#include|def |function |import |from |const |let |var |class |return )|\d{2}:\d{2}:\d{2}|Error|Exception|^\s*[-+] ")
def paste_kind(text, att):
    typed = PASTE.sub(" ", text)
    if att or typed != text: return "paste_words" if len(re.findall(r"\w+", typed)) >= 3 else "paste_only"
    lines = [l for l in text.splitlines() if l.strip()]
    if len(lines) >= 4 and sum(1 for l in lines if CODE.search(l)) >= max(3, 0.5 * len(lines)):
        return "paste_words" if [l for l in lines if not CODE.search(l) and len(l.split()) >= 3] else "paste_only"
    return "words_only"
PHR = [(r"you(?:'|’)re absolutely right", "You're absolutely right"), (r"you(?:'|’)re right", "You're right"), (r"great question", "Great question"),
       (r"good catch", "Good catch"), (r"i apologi[sz]e for the confusion", "I apologize for the confusion"), (r"let me check", "Let me check"),
       (r"let me (?:take a )?look", "Let me look"), (r"i see the (?:issue|problem)", "I see the issue"), (r"now i understand", "Now I understand"),
       (r"perfect!", "Perfect!"), (r"excellent!", "Excellent!"), (r"you(?:'|’)re correct", "You're correct"), (r"i(?:'|’)ll help you", "I'll help you"), (r"should (?:now )?work", "should work now")]
CAUGHT = [r"(?:does ?n[o']?t|did ?n[o']?t|does not) exist", r"made (?:that|it|this|those|these) up|making (?:that|it|things) up", r"\bnot a real\b|\bisn'?t (?:a )?real\b", r"hallucinat",
          r"\bno such (?:file|command|flag|option|function|method)", r"\byou invented\b|\bthere is no such\b", r"없는 (?:파일|함수|명령|옵션)|지어(?:냈|내)"]
NOT_CAUGHT = (r"\bmake sure\b|\bdon'?t\b|\bdo not\b|\bavoid\b|\b(?:not|no|stop|never) hallucinat|double[- ]?check|\bverify\b|\bensure\b|"
              r"\b(?:check|audit|review|qa|scan|look) (?:for|to see|if|whether|and|your|the|all|it)\b|하지 ?마|하지 ?말")
z = zipfile.ZipFile(ZIP); convs = json.load(z.open(next(n for n in z.namelist() if n.endswith("conversations.json"))))
start, end = time.mktime((YEAR, 1, 1, 0, 0, 0, 0, 0, -1)), time.mktime((YEAR + 1, 1, 1, 0, 0, 0, 0, 0, -1))
now = min(time.time(), end - 1); P, sess, replies, phrases, tool = [], {}, Counter(), Counter(), None
for i, c in enumerate(convs if isinstance(convs, list) else []):
    c, items = D(c), []
    if isinstance(c.get("mapping"), dict):
        tool = "ChatGPT"
        for node in c["mapping"].values():
            m = D(D(node).get("message"))
            if not m or D(m.get("metadata")).get("is_visually_hidden_from_conversation"): continue
            ct = D(m.get("content")); parts = ct.get("parts") if isinstance(ct.get("parts"), list) else None
            if parts is None: texts, att = ([ct["text"]] if isinstance(ct.get("text"), str) else []), 0
            else:
                texts = [p if isinstance(p, str) else p["text"] for p in parts if isinstance(p, str) or (isinstance(p, dict) and isinstance(p.get("text"), str))]
                att = sum(1 for p in parts if isinstance(p, dict) and not isinstance(p.get("text"), str))
            items.append((ts_of(m.get("create_time")) or ts_of(c.get("create_time")), D(m.get("author")).get("role"), "\n".join(t for t in texts if t).strip(), att,
                          ct.get("content_type") in (None, "text", "multimodal_text"), D(m.get("metadata")).get("model_slug")))
    elif isinstance(c.get("chat_messages"), list):
        tool = "Claude.ai"
        for m in c["chat_messages"]:
            m = D(m); text = m.get("text").strip() if isinstance(m.get("text"), str) else ""
            if not text and isinstance(m.get("content"), list): text = "\n".join(x["text"] for x in m["content"] if isinstance(x, dict) and x.get("type") == "text" and isinstance(x.get("text"), str)).strip()
            items.append((ts_of(m.get("created_at")) or ts_of(c.get("created_at")), {"human": "user", "assistant": "assistant"}.get(m.get("sender")), text,
                          len(m.get("attachments") or []) + len(m.get("files") or []), True, None))
    items = sorted((x for x in items if x[0] and start <= x[0] < end), key=lambda x: x[0])
    ps = [x[0] for x in items if x[1] == "user" and x[4] and (x[2] or x[3])]
    for x in items:
        if x[1] == "user" and x[4] and (x[2] or x[3]): P.append({"ts": x[0], "s": i, "text": x[2], "att": x[3], "first": x[0] == ps[0]})
        elif x[1] == "assistant" and x[2]:
            if tool == "ChatGPT": replies[x[5] or "chatgpt"] += 1
            low = x[2][:20000].lower()
            for rx, label in PHR: phrases[label] += len(re.findall(rx, low))
    if ps: sess[i] = {"first": items[0][0], "last_reply": max([x[0] for x in items if x[1] == "assistant" and x[0] >= ps[-1]] or [None], key=lambda v: v or 0)}
P.sort(key=lambda p: p["ts"]); S = {"year": YEAR, "tools": [tool] if tool else []}; words = lambda t: len(re.findall(r"\S+", PASTE.sub(" ", t)))
if P:
    f = datetime.date.fromtimestamp(min([v["first"] for v in sess.values()] + [P[0]["ts"]])); e = min(datetime.date.fromtimestamp(now), datetime.date(YEAR, 12, 31))
    S["range"] = {"from": f.isoformat(), "to": e.isoformat(), "days": (e - f).days + 1}
    if not TZ: S["range"]["tz"] = "UTC"  # the cards say (UTC) instead of local time
    T = [p for p in P if p["text"]]
    if T: S["first"] = {"time": time.strftime("%H:%M", lt(T[0]["ts"])), "date": time.strftime("%Y-%m-%d", lt(T[0]["ts"])), "tool": tool}
    by = defaultdict(list); [by[p["s"]].append(p) for p in P]; total, month, longest, iv = 0.0, [0.0] * 12, None, []
    for sid, ps in by.items():
        seg, s0 = 0.0, ps[0]["ts"]
        for k, p in enumerate(ps):
            gap = ps[k + 1]["ts"] - p["ts"] if k + 1 < len(ps) else None; lr = sess[sid]["last_reply"]
            cr = min(max(0.0, gap), 600) if gap is not None else (min(max(0.0, lr - p["ts"]), 600) if lr else 0.0)
            if cr > 0: iv.append((p["ts"], min(p["ts"] + cr, end)))
            seg += cr
            if gap is None or gap > 1800:
                if longest is None or seg > longest[0]: longest = (seg, s0)
                seg = 0.0; s0 = ps[k + 1]["ts"] if gap is not None else s0
    cur = None  # chats open side by side count once: merge the stretches, then split them at month starts
    for a, b in sorted(iv) + [(float("inf"), 0.0)]:
        if cur and a <= cur[1]: cur[1] = max(cur[1], b); continue
        while cur and cur[0] < cur[1]:
            t = lt(cur[0]); nxt = time.mktime((t.tm_year + (t.tm_mon == 12), t.tm_mon % 12 + 1, 1, 0, 0, 0, 0, 0, -1))
            cut = min(cur[1], nxt) if nxt > cur[0] else cur[1]; total += cut - cur[0]; month[t.tm_mon - 1] += cut - cur[0]; cur[0] = cut
        cur = [a, b]
    S["totals"] = {"hours": int(round(total / 3600)), "prompts": len(P), "sessions": len(sess), "hours_by_month": [int(round(x / 3600)) for x in month]}
    hourly = [0] * 24; cell = Counter()
    for p in P: t = lt(p["ts"]); hourly[t.tm_hour] += 1; cell[(t.tm_wday, t.tm_hour)] += 1
    sh = shares([sum(hourly[6:12]), sum(hourly[12:18]), sum(hourly[18:24]), sum(hourly[0:6])]); (dw, hr), _ = cell.most_common(1)[0]
    S["clock"] = {"buckets": dict(zip(["6-12", "12-18", "18-24", "0-6"], sh)), "hourly": hourly, "peak": {"dow": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"][dw], "hour": hr}}
    days = Counter(time.strftime("%Y-%m-%d", lt(p["ts"])) for p in P); ds = sorted(datetime.date.fromisoformat(d) for d in days); best = run = 1; bend = ds[0]; brk = 0
    for a, b in zip(ds, ds[1:]):
        run = run + 1 if (b - a).days == 1 else 1; brk = brk if (b - a).days == 1 else max(brk, (b - a).days - 1)
        if run > best: best, bend = run, b
    S["heat"] = {"days": dict(sorted(days.items())), "streak": best, "streak_end": bend.isoformat(), "longest_break": brk,
                 "longest_session": {"minutes": int(round(longest[0] / 60)), "date": time.strftime("%Y-%m-%d", lt(longest[1]))} if longest else None}
    nb = [0, 0, 0, 0]
    for p in P:
        if 1 <= lt(p["ts"]).tm_hour <= 4: nb[lt(p["ts"]).tm_hour - 1] += 1
    S["night"] = {"count": sum(nb), "by_hour": nb}
    fam = Counter()
    for m, n in replies.items():
        ml = m.lower(); fam[next((v for k, v in (("opus", "Opus"), ("sonnet", "Sonnet"), ("haiku", "Haiku"), ("fable", "Fable"), ("mythos", "Mythos"), ("gemini", "Gemini")) if k in ml),
                                 "GPT" if re.match(r"^(?:gpt|o\d|codex|chatgpt|text-davinci)", ml) else "Claude" if ml.startswith("claude") else "others")] += n
    if fam:
        top = [(k, v) for k, v in fam.most_common() if k != "others"][:3]; rest = sum(v for k, v in fam.items() if k not in dict(top)); rows = top + ([("others", rest)] if rest else [])
        S["models"] = {"top": [{"name": k, "share": s} for (k, _), s in zip(rows, shares([v for _, v in rows])) if s > 0], "switches": 0, "switches_after_midnight": 0}
    one = [ps[0]["ts"] for ps in by.values() if len(ps) == 1]
    S["ghost"] = {"count": len(one), "longest_wait_days": int((now - min(one)) // 86400) if one else None}
    pk = Counter(paste_kind(p["text"], p["att"]) for p in P); S["paste"] = dict(zip(["paste_only", "paste_words", "words_only"], shares([pk["paste_only"], pk["paste_words"], pk["words_only"]])))
    rx = {"please": r"\b(?:please|pls|plz)\b|제발|부탁", "wtf": r"\bwtf\b|what the f|\bffs\b", "no": r"^\s*(?:no+|nope|nah)\b|^\s*아니", "perfect": r"\bperfect\b|완벽",
          "thats_wrong": r"\bthat'?s (?:wrong|not right|incorrect)|\bthat is (?:wrong|not right)|\byou(?:'re| are) wrong|틀렸"}
    S["counters"] = {k: sum(1 for p in T if re.search(r, p["text"], re.I)) for k, r in rx.items()}
    wb = [[0, 0] for _ in range(12)]; pm = [0] * 12
    for p in T:
        mo = lt(p["ts"]).tm_mon - 1; pm[mo] += 1
        if paste_kind(p["text"], p["att"]) == "words_only": wb[mo][0] += words(p["text"]); wb[mo][1] += 1
    S["lazy"] = {"words_by_month": [int(round(a / float(n))) if n else None for a, n in wb], "prompts_by_month": pm}
    S["hits"] = {"longest_words": max(words(p["text"]) for p in T)} if T else None
    S["phrases"] = [{"text": k, "n": v} for k, v in phrases.most_common(6) if v] or None
    S["caught"] = {"count": sum(1 for p in T if words(p["text"]) <= 60 and not p["first"] and not re.search(NOT_CAUGHT, p["text"], re.I) and any(re.search(r, p["text"], re.I) for r in CAUGHT))}
    S["place"] = {"kind": {"0-6": "kitchen-night", "6-12": "office-morning", "12-18": "desk-day", "18-24": "couch-evening"}[max(["6-12", "12-18", "18-24", "0-6"], key=lambda k: S["clock"]["buckets"][k])]}
KEEP = {"year": None, "range": None, "tools": None, "clock": None, "paste": None, "counters": None, "lazy": None, "phrases": None, "place": None, "first": ("time", "date", "tool"),
        "totals": None, "heat": None, "night": ("count", "by_hour"), "models": None, "ghost": ("count", "longest_wait_days"), "hits": ("longest_words",), "caught": ("count",)}
def wrapped_link(stats, llm, look="glow"):
    s = {k: (v if KEEP[k] is None else {f: v[f] for f in KEEP[k] if f in v}) for k, v in json.loads(json.dumps(stats)).items() if k in KEEP and v is not None}; h = s.get("heat")
    if h and h.get("days"):
        d0 = datetime.date.fromisoformat(min(h["days"])); d1 = datetime.date.fromisoformat(max(h["days"]))
        h["d"] = [d0.isoformat(), [h["days"].get((d0 + datetime.timedelta(i)).isoformat(), 0) for i in range((d1 - d0).days + 1)]]; del h["days"]
    strip = lambda o: {k: strip(v) for k, v in o.items() if v is not None} if isinstance(o, dict) else [strip(v) for v in o] if isinstance(o, list) else o
    payload = {"v": 1, "s": strip(s), "l": strip(llm)}
    out = "/mnt/data/my-agents-wrapped.json" if os.path.isdir("/mnt/data") else "my-agents-wrapped.json"
    with open(out, "w") as fh: json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))
    c = zlib.compressobj(9, zlib.DEFLATED, -15); raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
    q = "?look=" + look if look in ("poster", "term", "edit", "b-claude", "b-chatgpt", "b-codex", "b-gemini", "b-grok", "recap") else ""
    return "https://agents-wrapped.vercel.app/" + q + "#v1." + base64.urlsafe_b64encode(c.compress(raw) + c.flush()).decode().rstrip("=")
print(tool, YEAR, "prompts:", len(P), "conversations:", len(sess), "time zone:", time.strftime("%z"))
```

## 3. Write the llm fields

Read the person's conversations (`digest.json` in path A; in path B, read `conversations.json` from the zip yourself)
and write a Python dict `llm`. The full rules are in SKILL.md step 3 ("Write the funny parts"), with a complete example
in examples/sample-llm.json. If you can open them, follow them:

- https://raw.githubusercontent.com/hwangt17/agents-wrapped/main/SKILL.md
- https://raw.githubusercontent.com/hwangt17/agents-wrapped/main/examples/sample-llm.json

If you can't, this is enough. Every field is optional: leave out what you can't fill well, and that card is skipped or
uses a plain line. Unknown keys are ignored.

```
llm = {
  "handle": "sam",                                 # the name signed on every card (instead of @you): their own first name or handle, if you know it; leave out if not
  "titles": ["Fix flaky login", "Rent prices", "Birthday toast", "Why is my code slow"],  # 4-8 conversation titles, word for word unless private (section P); leave out if they're all "New chat"
  "first": {"text": "fix the build pls"},          # the year's first prompt, at most 8 words, paraphrased if it's private
  "three_am": [{"time": "02:14", "text": "Why is prod down"}],  # up to 4 prompts sent 01:00-04:59, their real local time, short
  "hits_shortest": "y",                            # the shortest prompt (one or two words are fine as they are)
  "hits": [{"text": "continue", "n": 41}],          # prompts they typed again and again, with real counts (only if n >= 2)
  "words": [{"w": "actually", "n": 212}, {"w": "quick", "n": 98}],  # 6-12 habit words they use a lot, real counts; never a name, company, place or sensitive word
  "genres": [{"name": "Debugging", "share": 31}, {"name": "Writing", "share": 24}],  # 3-5 kinds of task, shares add up to about 100
  "genre_surprise": "Renaming things",             # a funny niche genre
  "type_name": "The Night Owl",                    # a 2-3 word title for them
  "diary": ["Day 3. They said please. I think we'll be friends.", "..."],  # 3 short entries from the AI's side; dates day first (29 Jan)
  "eras": [{"months": "Jan–Mar", "name": "The Setup Era"}, {"months": "Apr–Jun", "name": "..."}],  # 3-6 eras
  "book": {"title": "Forty Ways to Say “Fix It”", "blurb": "A novel in 412 prompts."},
  "place_why": "Because you prompt after midnight a lot.",
  "roast": "Two or three short sentences, teasing but kind, built on real numbers.",
  "toast": "One warm sentence.",
}
```

Chat edition notes:

- Skip the coding-only fields: `skill_card`, `groundhog`, `esc_after`, `priciest`, `voice_sample`, `projects`.
- Use the real numbers from the stats you computed; never invent a count.
- `words`: count them yourself in their prompts. Only everyday habit words ("actually", "quick", "again", "why"),
  never a name, a company or anything private under section P. The link carries no words of its own.
- Every text is short, and paraphrased when it's private.
- **What may be shown** (section P) decides every text: private details never appear, not even paraphrased or as a
  joke. Leave a field out rather than risk it.

## 4. Make the link

Path A: save `llm` as `llm.json`, then run

```
python3 wrapped_chat.py --stats stats.json --llm llm.json --look <style> --pack my-agents-wrapped.json
```

(`<style>` is the name from step 1, such as `term`; leave `--look` out for Glow.)

Path B: run `print(wrapped_link(S, llm, "<style>"))` with the style name from step 1. If your sandbox forgot `S`
since step 2, run the step 2 block again first (it also writes `my-agents-wrapped.json`).

Copy the link **exactly as the code printed it**, in one piece. Never type it, shorten it or rebuild it yourself.

## 5. Reply

Reply with a short message:

1. The link, as one clickable link: `[Open your Agents Wrapped](<the link>)`.
2. One line: "Your stats live only in this link. There's no server, so nothing was sent to us."
3. One line: they can save each card as an image and share it, and switch styles on the page if they change their mind.

Don't paste stats, tables or the digest into the chat. Don't offer `my-agents-wrapped.json` by default: the link is
the whole result. Only if they say the link didn't open, offer that file (path B wrote it to `/mnt/data/` when that
folder exists) as a download and say they can drop it on https://agents-wrapped.vercel.app.

## P. What may be shown (every edition)

This rule covers every text that reaches a card: titles, prompt snippets, phrases, session names, anything you
write from summaries or conversations. It is the same rule for the Claude Code and Codex skill (SKILL.md). It does not
touch computed stats: hours, counts and the receipt stay as they are.

**Fine word for word:**
- general places: cities, countries, "the gym";
- tool, skill, app, plugin, MCP server and model names: "legalize-kr", "Figma plugin", "/swap skill", "Opus";
- money in general: "budget spreadsheet", "saving for a trip".

**Private: reword it to a generic version, or leave it out:**
- people's names (the person's own `handle` is the one exception);
- companies, clients and employers (and, in Claude Code and Codex, project names: they get aliases);
- exact addresses;
- exact money amounts: "$16,326", "₩3.4M";
- health, legal and relationship details;
- dating, children and their names, and confidential business (plans, deals, funding or job applications);
- account IDs, emails, keys and URLs with IDs.

Private details never appear, not even paraphrased or as a joke. "Lunch with Jennifer at Acme" becomes "Lunch plans";
"Fix the Figma plugin" stays as it is.

## Q. Quick edition (no export yet)

When there's no zip, offer this in one short message:

> Your export takes a few hours (Claude.ai) to a few days (ChatGPT). Want a quick Wrapped now from what I already
> know about you, with the full stats once the export arrives?

If they say yes, ask the style question from step 1 (no time zone needed), unless their answer already named a style.
In an app whose export the chat edition can't read (Grok, Grok Bot), leave the export part out of the offer and the
reply: the full version needs a ChatGPT or Claude.ai export.

Then write `llm` from **only** what you already have: your memory or saved facts about them, and, in Claude.ai, past-chat
search if it's on. Don't ask them questions to fill it in, and don't invent: fewer items is fine, and a field you
can't fill from what you know stays out. Only these fields:

```
llm = {
  "roast": "Two or three short sentences, teasing but kind.",
  "toast": "One warm sentence.",
  "type_name": "The Night Owl",           # a 2-3 word title
  "type_code": "SNCE",                    # 4 letters: S solo (one chat at a time) or W swarm (many at once), D day or N night,
                                          # C checks every answer or T trusts it, E long essay prompts or B brief ones
  "type_why": ["You finish one thing first.", "Your best ideas show up after dark.", "You ask for sources.", "Your prompts read like briefs."],
                                          # one short line per letter, in order, from what you know; "" for a letter you can't back up
  "eras": [{"months": "Jan–Mar", "name": "The Setup Era"}, {"name": "..."}],  # 2-6 eras; "months" only if you know roughly when
  "diary": ["They asked me to rename everything. Again.", "..."],  # 4 short entries from the AI's side
  "book": {"title": "Forty Ways to Say Fix It", "blurb": "A novel in too many prompts."},
  "titles": ["Fix the flaky login", "Rent prices", "Birthday toast", "Why is my code slow"],  # 4-8 typical chat titles
  "genres": [{"name": "Flaky test hunts"}, {"name": "Toast writing"}, {"name": "Trip planning"}],  # 3-5 specific kinds of task, no percentages
  "genre_surprise": "Renaming things",
  "three_am": ["Can cats eat grapes", "Is it too late to learn piano"],  # the 3am vibe: 2-4 short questions, no times
  "x_posts": ["Benchmarks are vibes", "Agents that book flights"],  # optional, opt-in: see "X posts" below
}
```

Rules for the quick edition:

- **No numbers anywhere:** no hours, counts, money, percentages, times or dates. Any text with a digit in it is dropped.
- The same tone as step 3, and section P (What may be shown).
- Genres are specific and characterful ("Menu translation", "Race pacing math"), never generic buckets like
  "Research", "Language" or "Writing".
- If you know too little about them, say so in one line and suggest waiting for the export instead, or, where no
  export is read (Grok, Grok Bot), offer the interview edition (section I).
- In Claude.ai without the `recent_chats` tool, add one line: "On a paid plan, turn on Settings → Your Claude → Search
  and reference chats and start a new chat, and I can count your real chats (section L)."
- In ChatGPT when you can't see a list of their recent chats (or it has fewer than 10), add one line: "With Settings →
  Personalization → Memory → Reference chat history on, I can count your recent chats in a new chat."
- **X posts (opt-in):** only if you can look up their **public** X posts (Grok Bot can), ask once: "Want a card about
  what you posted on X about AI this year?" If yes, `x_posts`: 2–3 short themes, in your own words. Never quote a
  post, never use likes, section P applies.

Make the link in the same code cell as `llm` (define `llm` first; `<style>` is the name from step 1, `glow` for Glow;
the year is this year, or last year until 15 January):

```python
import base64, json, re, zlib
def quick_link(llm, year=None, look="glow"):
    import datetime; d = datetime.date.today(); year = year or d.year - (d.month == 1 and d.day <= 15)
    keep = ("genres", "genre_surprise", "three_am", "type_name", "type_code", "type_why", "diary", "eras", "titles", "book", "roast", "toast", "via", "x_posts")
    def nod(v):
        if isinstance(v, str): return None if re.search(r"\d", v) else v
        if isinstance(v, list): return [x for x in (nod(x) for x in v) if x not in (None, {}, [])]
        if isinstance(v, dict): return {k: y for k, y in ((k, nod(x)) for k, x in v.items() if k not in ("share", "time", "n")) if y not in (None, {}, [])}
        return None
    why = lambda v: (lambda o: o if any(o) else None)([x.strip() if isinstance(x, str) and not re.search(r"\d", x) else "" for x in (v if isinstance(v, list) else [])[:4]])
    l = {k: why(llm[k]) if k == "type_why" else nod(llm[k]) for k in keep if k in llm}; l = {k: v for k, v in l.items() if v not in (None, {}, [])}
    raw = json.dumps({"v": 1, "q": 1, "s": {"year": year}, "l": l}, ensure_ascii=False, separators=(",", ":")).encode()
    c = zlib.compressobj(9, zlib.DEFLATED, -15); q = "?look=" + look if look != "glow" else ""
    return "https://agents-wrapped.vercel.app/" + q + "#v1." + base64.urlsafe_b64encode(c.compress(raw) + c.flush()).decode().rstrip("=")
print(quick_link(llm, None, "<style>"))
```

Reply as in step 5, with two changes: line 2 becomes "Your Wrapped lives only in this link. There's no server, so nothing was sent to us.",
and say it's the quick edition, and that they can send the same prompt with their export
zip later for the full stats (ChatGPT: https://chatgpt.com/settings/data-controls → Export data; Claude.ai:
https://claude.ai/new#settings/data-privacy-controls → Export data). There is no `my-agents-wrapped.json` to offer.

## I. Interview edition (nothing about them, no zip)

When you have no memory, no past chats and no zip (Grok, for example), ask in **one** message, together with the
style question from step 1, and only once (no follow-ups: a question they skip just stays out of the cards):

> I don't know anything about you yet, so five quick questions (a line each is plenty):
> 1. What do you mostly ask AI for?
> 2. Your weirdest late-night question?
> 3. Which AI do you use most?
> 4. A phrase you type to AI all the time?
> 5. One thing AI got hilariously wrong?

Then write `llm` as in section Q from their answers **only** (riff on them, don't invent facts), with
`"via": "answers"` so the cards say "from your answers". No numbers; section P applies. Make the link with the Q code
and reply as in Q, adding one line: "Turn on memory, or attach a ChatGPT or Claude.ai export, and the next one is
about what you really asked." Leave out Q's line about sending their export when it's an app whose export isn't read.

## L. Chat-list edition (Claude.ai or ChatGPT, no export)

Real chat counts without an export, from the person's own chat list. **In ChatGPT, follow "ChatGPT: your recent
chats" at the end of this section**; it reuses L3 to L7. In Claude.ai, use it when **all** of these hold:
you're in Claude.ai, no zip is attached, code runs (step 0), and you have the past-chats tool `recent_chats` (it can
show as `mcp__claude_ai__recent_chats`). Otherwise do the quick edition (section Q), adding one line: "On a paid plan,
turn on Settings → Your Claude → **Search and reference chats** and start a new chat, and I can count your real chats."

**L1. Offer it** in one short message:

> I can make your Wrapped now from your Claude.ai chat list. I read your chat titles, when each chat was last active
> and Claude's own summaries of them, never quote the summaries, and the numbers are real. Or wait for the export for
> the full stats. Go?

If yes, ask the two questions from step 1: the style, and the city or time zone (the hour and 3am cards need it).

**L2. Page through the list.**

- First call: `recent_chats(n=20)`. If the Wrapped year is last year, add `before="<this year>-01-01T00:00:00Z"`.
- Every next call: `recent_chats(n=20, before="<the oldest updated_at you have so far>")`, copied exactly. It leaves that
  chat out, and times go to microseconds, so pages neither overlap nor skip. Don't subtract a second.
- Stop when a chat is older than 1 January of the year, when the tool says "No recent conversations found.", or after
  **10 calls** (about 200 chats, about 90k tokens), whichever comes first. Never more than 10.
- Skip this chat: if the newest entry is the conversation you're in now (updated moments ago), leave that one entry
  out. If it isn't on the list, skip nothing.
- Each entry is `<chat url='https://claude.ai/chat/<uuid>' updated_at='…'>Title: …` plus `Summary: …` (written by
  Claude) or, for older chats, `Content: …` (the person's raw turns). Some have an empty title and summary. There is no
  created time and no project field, and chats inside Projects aren't on the list.

**L3. Record as you go**, after each page or every two, with this cell. Write **every** entry of the page (except this chat), newest
first, including empty titles and any chat older than 1 January (that's how the code knows the list is complete). Per
entry: the uuid from the url, `updated_at` exactly as given, the title as given (`""` if empty), and a genre tag: one
or two words you pick from the title and summary (Coding, Writing, Research, Trip planning…), the same tags each time,
`""` if you can't tell. The tags are shown on the genres card, so keep them generic and within section P (no client,
person or health tag). Never put a summary, or anything copied from one, in the file.

```python
import json, os
rows = [  # this page, newest first: [uuid, updated_at, title, genre tag]
    ["5f0c2d1e-…", "2026-11-28T14:11:11.904752+00:00", "Fix the flaky login test", "Coding"],
]
with open(os.path.expanduser("~/aw-chatlist.jsonl"), "a", encoding="utf-8") as fh:
    for r in rows: fh.write(json.dumps(r, ensure_ascii=False) + "\n")
print(len(rows), "rows added")
```

**L4. Count in code.** Run this block exactly; change only the first line. Never count in your head. Every number is
by **last-active time** (the list has no start times). It prints the counts, what they cover, the late-night chats
with their real times and the genre shares from your tags. If `unique` is less than `rows` or `out of order` isn't 0,
a page went in twice or out of order: fix the file, never guess. That check is for Claude.ai only: with
`SRC = "chatgpt"` the block removes exact duplicates and sorts by time itself, so skip it. Fewer than 5 chats: use
section Q instead.

```python
ROWS, YEAR, TZ, END, LOOK, SRC = "~/aw-chatlist.jsonl", None, "", False, "glow", "claude"  # <- rows file, year (None: this year), IANA time zone ("" if unknown), True if recent_chats said "No recent conversations found.", style, "claude" or "chatgpt"
# Agents Wrapped chat-list edition (same as scripts/collect/chat.py list_stats). Do not edit below this line.
import base64, datetime, json, os, re, time, zlib
YEAR = YEAR or (lambda d: d.year - (d.month == 1 and d.day <= 15))(datetime.date.today()); TZ = (TZ or "").strip()
try:
    import zoneinfo; TZ and TZ.upper() not in ("UTC", "GMT") and zoneinfo.ZoneInfo(TZ)
except ImportError: pass
except Exception: print("*** WARNING: unknown time zone %r. Using UTC; the cards will say (UTC). Use an IANA name like Europe/Paris. ***" % TZ); TZ = ""
os.environ["TZ"] = TZ or "UTC"; time.tzset(); lt = time.localtime; SRC = SRC if SRC in ("claude", "chatgpt") else "claude"; GPT = SRC == "chatgpt"
CMP = re.compile(r"^(\d{4})-?(\d{2})-?(\d{2})[T ](\d{1,2})(?::?(\d{2}))?(?::?(\d{2}))?$")  # ChatGPT: 20261204T11:23 or 20261120T13, already local
def ts_of(v):
    v = str(v).strip(); m = CMP.match(v)
    try: return time.mktime(datetime.datetime(*[int(x or 0) for x in m.groups()]).timetuple()) if m else datetime.datetime.fromisoformat(v.replace("Z", "+00:00")).timestamp()
    except ValueError: return None
def shares(c):
    t = float(sum(c)); raw = [100.0 * x / t if t else 0 for x in c]; out = [int(r) for r in raw]
    for i in sorted(range(len(c)), key=lambda i: raw[i] - out[i], reverse=True)[:(100 - sum(out)) if t else 0]: out[i] += 1
    return out
n_rows, seen, U, order, bad = 0, set(), [], 0, 0
for ln in open(os.path.expanduser(ROWS), encoding="utf-8"):
    if not ln.strip(): continue
    r = json.loads(ln); n_rows += 1
    r = [str(r.get("uuid") or r.get("url") or "").rsplit("/", 1)[-1], r.get("updated_at"), r.get("title") or "", r.get("genre") or ""] if isinstance(r, dict) else (list(r) + ["", "", "", ""])[:4]
    t = ts_of(r[1]); key = str(r[0] or "") or (str(r[1]).strip(), str(r[2] or ""))  # no id (ChatGPT): same time and title = a duplicate
    bad += t is None
    if t is None or key in seen: continue
    order += bool(not GPT and U and t > U[-1][1]); seen.add(key); U.append((str(r[0] or ""), t, str(r[2] or ""), str(r[3] or "").strip(), str(r[1]).strip()))
start, stop = time.mktime((YEAR, 1, 1, 0, 0, 0, 0, 0, -1)), time.mktime((YEAR + 1, 1, 1, 0, 0, 0, 0, 0, -1))
complete = not GPT and (bool(END) or any(x[1] < start for x in U)); IN = sorted((x for x in U if start <= x[1] < stop), key=lambda x: x[1]); T = [x[1] for x in IN]; S = {"year": YEAR}
if T:
    f = datetime.date.fromtimestamp(T[0]); e = max(min(datetime.date.today(), datetime.date(YEAR, 12, 31)), datetime.date.fromtimestamp(T[-1]))
    S["range"] = {"from": f.isoformat(), "to": e.isoformat(), "days": (e - f).days + 1}
    if not TZ and not GPT: S["range"]["tz"] = "UTC"  # the cards say (UTC) instead of local time (ChatGPT's times are already local)
    if not complete: S["range"]["since"] = f.isoformat()  # the call budget ran out, or ChatGPT's recent window: the cards say what they cover
    month, hourly, dow, days, nb = [0] * 12, [0] * 24, [0] * 7, {}, [0] * 4
    for t in T:
        x = lt(t); month[x.tm_mon - 1] += 1; hourly[x.tm_hour] += 1; dow[x.tm_wday] += 1; d = time.strftime("%Y-%m-%d", x); days[d] = days.get(d, 0) + 1
        if 1 <= x.tm_hour <= 4: nb[x.tm_hour - 1] += 1
    S["totals"] = {"chats": len(T), "chats_by_month": month}; b = dict(zip(["6-12", "12-18", "18-24", "0-6"], shares([sum(hourly[6:12]), sum(hourly[12:18]), sum(hourly[18:24]), sum(hourly[0:6])])))
    S["clock"] = {"buckets": b, "hourly": hourly, "peak": {"dow": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"][dow.index(max(dow))], "hour": hourly.index(max(hourly))}}
    ds = sorted(datetime.date.fromisoformat(d) for d in days); best = run = 1; bend = ds[0]; brk = 0
    for a, c in zip(ds, ds[1:]):
        run = run + 1 if (c - a).days == 1 else 1; brk = brk if (c - a).days == 1 else max(brk, (c - a).days - 1)
        if run > best: best, bend = run, c
    S["heat"] = {"days": dict(sorted(days.items())), "streak": best, "streak_end": bend.isoformat(), "longest_break": brk}
    S["night"] = {"count": sum(nb), "by_hour": nb}
    S["place"] = {"kind": {"0-6": "kitchen-night", "6-12": "office-morning", "12-18": "desk-day", "18-24": "couch-evening"}[max(["6-12", "12-18", "18-24", "0-6"], key=lambda k: b[k])]}
tags = [x[3] for x in IN if x[3] and not re.search(r"\d", x[3])]; cnt = {}
for g in tags: cnt[g] = cnt.get(g, 0) + 1
names = sorted(cnt, key=lambda k: (-cnt[k], tags.index(k))); GENRES = [{"name": k, "share": v} for k, v in zip(names, shares([cnt[k] for k in names]))][:5]
since = S.get("range", {}).get("since"); COVER = "Your last %d chat%s, since %d %s" % (len(T), "" if len(T) == 1 else "s", int(since[8:]), "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[int(since[5:7]) - 1]) if since else None
print("rows:", n_rows, "unique:", len(U), "out of order:", order, "| %d: %d chats by %s, time zone %s" % (YEAR, len(T), "time" if GPT else "last activity", time.strftime("%z")) +
      (" | exact duplicates removed: %d" % (n_rows - bad - len(U)) if GPT else "") + (" | *** %d rows with an unreadable time were skipped: fix them ***" % bad if bad else ""))
print("covers:", COVER or "the whole year (complete)")
if T:
    print("per month:", S["totals"]["chats_by_month"], "| busiest:", S["clock"]["peak"], "| days:", len(days), "| streak at least", best, "| longest break up to", brk, "days")
    print("late-night chats (01:00-04:59), latest 8, for three_am:")
    for x in [x for x in IN if 1 <= lt(x[1]).tm_hour <= 4][-8:]:
        m = CMP.match(x[4]); ho = bool(m and m.group(5) is None); print("  ", time.strftime("%H" if ho else "%H:%M", lt(x[1])) + (" (hour only: leave time out)" if ho else ""), x[2] or "(no title)")
print("genres from your tags (shares of %d tagged chats):" % len(tags), GENRES)
if len(T) < 5: print("*** Fewer than 5 chats this year: use the quick edition (section Q) instead. ***")
def list_link(S, llm, look="glow"):
    nod = lambda v: (None if re.search(r"\d", v) else v) if isinstance(v, str) else [y for y in (nod(x) for x in v) if y not in (None, {}, [])] if isinstance(v, list) else {k: y for k, y in ((k, nod(x)) for k, x in v.items() if k not in ("share", "time", "n")) if y not in (None, {}, [])} if isinstance(v, dict) else None
    l = {k: nod(llm[k]) for k in ("handle", "genre_surprise", "type_name", "type_code", "diary", "eras", "titles", "book", "roast", "toast", "place_why") if k in llm}
    why = [x.strip() if isinstance(x, str) and not re.search(r"\d", x) else "" for x in (llm.get("type_why") if isinstance(llm.get("type_why"), list) else [])[:4]]; l["type_why"] = why if any(why) else None
    l["genres"] = [dict({"name": g["name"]}, **({"share": g["share"]} if isinstance(g.get("share"), (int, float)) and not isinstance(g.get("share"), bool) and 0 <= g["share"] <= 100 else {}))
                   for g in llm.get("genres") or [] if isinstance(g, dict) and isinstance(g.get("name"), str) and g["name"].strip() and not re.search(r"\d", g["name"])]
    l["three_am"] = [dict({"text": i["text"]}, **({"time": i["time"]} if isinstance(i.get("time"), str) and re.match(r"^(?:[01]?\d|2[0-3]):[0-5]\d$", i["time"]) else {}))
                     for i in ({"text": i} if isinstance(i, str) else i for i in llm.get("three_am") or []) if isinstance(i, dict) and isinstance(i.get("text"), str) and i["text"].strip() and not re.search(r"\d", i["text"])]
    s = json.loads(json.dumps(S)); h = s.get("heat")
    if h and h.get("days"):
        d0 = datetime.date.fromisoformat(min(h["days"])); d1 = datetime.date.fromisoformat(max(h["days"]))
        h["d"] = [d0.isoformat(), [h["days"].get((d0 + datetime.timedelta(i)).isoformat(), 0) for i in range((d1 - d0).days + 1)]]; del h["days"]
    payload = {"v": 1, "q": 2, "src": SRC, "s": s, "l": {k: v for k, v in l.items() if v not in (None, {}, [], "")}}
    out = next((d for d in ("/mnt/user-data/outputs", "/mnt/data") if os.path.isdir(d)), ".") + "/my-agents-wrapped.json"
    with open(out, "w") as fh: json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))
    c = zlib.compressobj(9, zlib.DEFLATED, -15); raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
    q = "?look=" + look if look in ("poster", "term", "edit", "b-claude", "b-chatgpt", "b-codex", "b-gemini", "b-grok", "recap") else ""
    return "https://agents-wrapped.vercel.app/" + q + "#v1." + base64.urlsafe_b64encode(c.compress(raw) + c.flush()).decode().rstrip("=")
if isinstance(globals().get("llm"), dict):
    llm.setdefault("genres", GENRES); print("LINK:", list_link(S, llm, LOOK))
```

**L5. Write `llm`** from the list and the summaries. Only these fields; anything else is ignored:

- `titles`: 4–8 real chat titles from the list, **word for word** when they pass section P (What may be shown). A title
  with a private detail gets a light, generic rewording ("Lunch with Jennifer" → "Lunch plans") or stays out. Tool,
  app and model names and general places are fine as they are.
- `three_am`: up to 4 `{"time": "02:14", "text": "<title>"}` from the late-night list the block printed: the time as
  printed, the title under the same rule.
- `genres`: leave it out; the block fills it from your tags (shares of the chats seen this year).
- `type_why`: four short lines, one per letter of `type_code`, in order (as in Q); `""` for a letter you can't back
  up. The D/N line is filled from the clock on the card, so write `""` there.
- `genre_surprise`, `type_name`, `type_code` (as in Q: a guess), `eras` (months by last activity), `diary`, `book`,
  `roast`, `toast`, `place_why`: written from the titles and summaries, same tone as step 3 and the same rule
  (section P). Never quote a summary or a `Content:` excerpt, and never carry over its details: no names, exact
  amounts, health, legal or relationship details, no employer or client.
- **No digits in any text:** the link drops any text with a digit in it (a title too; reword it without the number or
  pick another). Write numbers in words if you need one ("forty chats"); the real counts are on the counted cards.
- No fields for tokens, Esc, models, hours or prompts: the chat list doesn't have them.

**L6. Make the link:** put `llm = {...}` at the top of the L4 block, in the same cell, and run it again. It prints
`LINK: …` and writes `my-agents-wrapped.json`. Copy the link exactly as printed.

**L7. Reply** as in step 5, with these changes:

- Line 2: "Your Wrapped lives only in this link. There's no server, so nothing was sent to us."
- One line: "Counted from your Claude.ai chat list, by when each chat was last active (chats in Projects not
  included). Your export adds hours, prompts and more." If the block printed a partial `covers:`, say what the cards
  cover ("your last 200 chats, since 3 Jun"); the cards say it too.
- One line: "Some cards show your real chat titles, so look before you share."
- They can delete `aw-chatlist.jsonl`; it holds only titles, times and your genre tags.

### ChatGPT: your recent chats

ChatGPT's chat history shows you, in your own context, the person's last chats (about 40): a title and a compact
local time each, like `20261204T11:23` or `20261120T13`. No tool call is needed. Use this when **all** of these hold:
you're in ChatGPT, no zip is attached, code runs (step 0), and you can **see** such a list with times. If you can't,
or it has fewer than 10 chats, do the quick edition (section Q) with its ChatGPT line (Reference chat history is
probably off).

1. **Offer it** in one short message:

   > I can see your most recent ChatGPT chats (titles and times). I can count those for real numbers now, or you can
   > wait for the export for the whole year. Go?

   If yes, ask the style question from step 1, and ask for or confirm the city once ("<their city> time, right?" if you already know it). The times
   you see are already local: never convert them. The city only makes the card label right.
2. **Copy the rows exactly as you see them**, all in one L3 cell (same file, same format), with `""` for the uuid:
   `["", "20261204T11:23", "<title as shown>", "<genre tag>"]`.
   - The time exactly as shown, with or without minutes: an hour-only time counts for its hour, day and month.
     Titles as shown, in any language.
   - Leave out this chat (the entry for the conversation you're in now, usually the newest, timestamped moments ago).
     If it isn't on the list, leave nothing out.
   - Copy every other entry, repeats and out-of-order ones too: the block removes exact duplicates (same time and
     title) and sorts by time.
   - **Never guess, invent or "fill in" a chat**, a time or a title. Never add rows or counts from
     `personal_context.search`, memory or the excerpts of their messages: only the list itself counts. There are no
     conversation ids; don't make any up.
   - Genre tags from the title (and what the excerpts make obvious), under section P, but **specific and
     characterful**, not L3's generic ones: "Menu translation", "Hairstyle prompts", "Race pacing math", never
     "Research", "Language", "Writing" or "Coding". Reuse one tag for chats that share it, so the top five cover
     much of the list: the shares are counted over the listed chats.
3. **Count in code:** the L4 block with `SRC = "chatgpt"`, `END = False` and `TZ` from the city. It always sets the
   coverage label ("Your last 39 chats, since 23 Sep"), because ChatGPT only ever shows the most recent window.
   A late-night time without minutes prints as hour only: leave `time` out of that `three_am` item.
4. **Write `llm`** as in L5. You see only titles, memory and excerpts of their own past messages, so work harder:
   - `titles`: 8 titles picked from the whole list for variety and humour, not just the newest. Word for word in their
     original language (Korean is fine) when they pass section P.
   - `three_am`: every chat the block printed between 1 and 5am, up to 4.
   - **Required:** `type_code` and `type_why`, at least 4 `diary` entries, and a `roast` that names 2–3 concrete things
     from the titles.
   - `eras`: inside the window the cards cover, e.g. "Late Sep", "Oct", "Nov", "Dec so far". Memory from before the
     window can feed the jokes, not the eras.
   - The roast, toast, eras, diary, book and genre surprise may also draw on memory and the excerpts of their own
     messages for flavour (their phrasing, habits, running jokes), under section P. Never quote anything private.
     Never use anything about relationships or dating, health, children or their names, or confidential business
     (plans, deals, clients, funding or job applications), even when memory has it, not even as a joke.
5. **Link and reply** as in L6 and L7, but the counted line is: "Counted from your recent ChatGPT history (the last
   chats ChatGPT shows me). Your export has the whole year: hours, prompts and more." Then say what the cards cover
   ("your last 39 chats, since 23 Sep"), the titles line and the rows file line.
