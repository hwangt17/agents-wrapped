# Agents Wrapped in a chat app (ChatGPT, Claude.ai, Grok…)

For the chat model. The person asked for their Agents Wrapped, often with their ChatGPT or Claude.ai export zip
attached. You show their story cards as images **right in the chat**, so they can save each one and post it, then
give one link for the video, the music and the other looks.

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

## 1. Ask one question

Once code runs and the zip is there, ask once: **Which city's time are you on?** (so the 3am cards are really 3am).
Don't ask about styles: the cards in the chat have their own look, and the page the link opens has a style switch.

Turn the city into an IANA time zone (`America/New_York`, `Europe/Paris`, `Asia/Tokyo`); no answer: leave it out, and the
cards show times in UTC and say "(UTC)" instead of "local time".
The year is the current year (last year until 15 January) unless they ask for another.

## 2. Count, then show a first look

**ChatGPT: go straight to path B** (its sandbox has no internet). **Claude.ai and others: try path A**; if the
download fails or times out, use path B.

**Path A, the script.** Run:

```
curl -fsSLO https://raw.githubusercontent.com/hwangt17/agents-wrapped/main/chat/wrapped_chat.py
python3 wrapped_chat.py export.zip --tz America/New_York --stats-out stats.json --digest-out digest.json --hero
```

Use the real zip path, and pass `--tz` with the time zone from step 1 (leave `--tz` out if they didn't say; an unknown name prints a WARNING and falls back to UTC, so fix the name and run it again). It prints the export type and the counts, and `--hero` draws the first look (below). Read `digest.json` (redacted samples)
for step 3. Never show stats.json or digest.json to the person.

**Path B, no internet.** Run block B1 exactly. Change only the first line.
It fills the same counted cards as the script. Two things it leaves out, on purpose: model switches (exports don't
record them) and your words cloud, which comes from `llm.words` in step 3. The cards that need text (first prompt,
3am questions, greatest hits and others) come from your llm fields in step 3, which you write from the conversations
yourself. It loads `conversations.json` in one go; that's fine for exports up to a few hundred MB.
Then run block C1 (section C) and `hero(S)`.

```python
ZIP, YEAR, TZ = "export.zip", None, ""  # <- the attached zip, the year (None: this year), the IANA time zone ("" if unknown)
# Agents Wrapped chat fallback, block B1: the counts (same definitions as docs/STATS.md). Do not edit below this line.
import datetime, json, os, re, time, zipfile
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
PHR = [(r"you(?:'|’)re absolutely right", "You're absolutely right"), (r"you(?:'|’)re right", "You're right"), (r"great question", "Great question"),
       (r"good catch", "Good catch"), (r"i apologi[sz]e for the confusion", "I apologize for the confusion"), (r"let me check", "Let me check"),
       (r"let me (?:take a )?look", "Let me look"), (r"i see the (?:issue|problem)", "I see the issue"), (r"now i understand", "Now I understand"),
       (r"perfect!", "Perfect!"), (r"excellent!", "Excellent!"), (r"you(?:'|’)re correct", "You're correct"), (r"i(?:'|’)ll help you", "I'll help you"), (r"should (?:now )?work", "should work now")]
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
P.sort(key=lambda p: p["ts"]); S = {"year": YEAR, "tools": [tool] if tool else []}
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
print(tool, YEAR, "prompts:", len(P), "conversations:", len(sess), "time zone:", time.strftime("%z"))
```

**The first look.** As soon as the counts exist, show the summary card that `hero` drew (`00-first-look.png`, printed
after `SHOW:`) with one short, truthful line, for example "Here's a first look. Writing your roast now…". In ChatGPT
`hero(S)` already shows it in the code output, so just write the line; in Claude.ai, present the file. Don't wait for an
answer: go on to step 3. (If it printed that Pillow is missing, or that there are no counts, skip the first look.)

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
  "type_code": "WNTB",                             # for the in-chat agent type card: 4 letters and one short line per letter, as in section Q
  "type_why": ["Three chats open at once.", "Most prompts after 6pm.", "You rarely ask for sources.", "Short asks."],
  "diary": ["Day 3. They said please. I think we'll be friends.", "..."],  # 3 short entries from the AI's side; dates day first (29 Jan)
  "eras": [{"months": "Jan–Mar", "name": "The Setup Era"}, {"months": "Apr–Jun", "name": "..."}],  # 3-6 eras
  "book": {"title": "Forty Ways to Say “Fix It”", "blurb": "A novel in 412 prompts."},
  "place_why": "Because you prompt after midnight a lot.",
  "roast": "Two or three short sentences, teasing but kind, built on real numbers.",
  "toast": "One warm sentence.",
  "songs": [{"part": "open", "title": "Mr. Blue Sky", "artist": "Electric Light Orchestra"}, {"part": "end", "title": "Don't Stop Me Now", "artist": "Queen"}],  # see Songs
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
- **Songs** (every edition): `songs` is their soundtrack on the page, up to 4 `{"part", "title", "artist"}`, one per
  part of the story: `open` (the start), `stack` (their tools and habits of work), `habits` (their quirks) and `end`
  (the roast and the goodbye). Pick real, widely known songs whose official title and artist you are sure of, chosen to
  fit this person (their mood, their habits, the roast). Title and artist at most 60 characters each. Nothing explicit
  or offensive. The page looks each one up and plays a preview, or its own song when it can't find one. Not sure of a
  song? Leave that part out.

## 4. Draw the cards, then make the link

Path A: save `llm` as `llm.json`, then run

```
python3 wrapped_chat.py --stats stats.json --llm llm.json --pack my-agents-wrapped.json --cards
```

It prints the link, then `--cards` draws the cards (section C) and prints `SHOW:` and `ZIP:`.

Path B: run block C2 (section C), then `files = cards({"s": S, "l": llm})`: the cards appear. Then run block B2 exactly,
and `link = wrapped_link(S, llm); print(link)`. (If your sandbox forgot `S`, run B1 again first.)

```python
# Agents Wrapped chat fallback, block B2: the page's extra counts and the link. Run it after B1, C1 and C2, as it is.
PASTE = re.compile(r"\[(?:Pasted text|Image|Pasted image)[^\]]*\]", re.I)
CODE = re.compile(r"[{};=<>|]|^\s{2,}\S|^\s*(?:at |File \"|Traceback|\$ |>>> |#include|def |function |import |from |const |let |var |class |return )|\d{2}:\d{2}:\d{2}|Error|Exception|^\s*[-+] ")
def paste_kind(text, att):
    typed = PASTE.sub(" ", text)
    if att or typed != text: return "paste_words" if len(re.findall(r"\w+", typed)) >= 3 else "paste_only"
    lines = [l for l in text.splitlines() if l.strip()]
    if len(lines) >= 4 and sum(1 for l in lines if CODE.search(l)) >= max(3, 0.5 * len(lines)):
        return "paste_words" if [l for l in lines if not CODE.search(l) and len(l.split()) >= 3] else "paste_only"
    return "words_only"
CAUGHT = [r"(?:does ?n[o']?t|did ?n[o']?t|does not) exist", r"made (?:that|it|this|those|these) up|making (?:that|it|things) up", r"\bnot a real\b|\bisn'?t (?:a )?real\b", r"hallucinat",
          r"\bno such (?:file|command|flag|option|function|method)", r"\byou invented\b|\bthere is no such\b", r"없는 (?:파일|함수|명령|옵션)|지어(?:냈|내)"]
NOT_CAUGHT = (r"\bmake sure\b|\bdon'?t\b|\bdo not\b|\bavoid\b|\b(?:not|no|stop|never) hallucinat|double[- ]?check|\bverify\b|\bensure\b|"
              r"\b(?:check|audit|review|qa|scan|look) (?:for|to see|if|whether|and|your|the|all|it)\b|하지 ?마|하지 ?말")
words = lambda t: len(re.findall(r"\S+", PASTE.sub(" ", t)))
if P:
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
def wrapped_link(S, llm):  # the link, once blocks C1 and C2 have run
    s = {k: (v if KEEP[k] is None else {f: v[f] for f in KEEP[k] if f in v}) for k, v in json.loads(json.dumps(S)).items() if k in KEEP and v is not None}; h = s.get("heat")
    if h and h.get("days"):
        d0, d1 = (datetime.date.fromisoformat(f(h["days"])) for f in (min, max)); h["d"] = [str(d0), [h["days"].get(str(d0 + datetime.timedelta(i)), 0) for i in range((d1 - d0).days + 1)]]; del h["days"]
    return aw_pack(0, s, llm)
```

Copy the link **exactly as the code printed it**, in one piece. Never type it, shorten it or rebuild it yourself.

## 5. Reply: the cards in the chat, then the link

The cards are the result, shown right in this chat. Reply with a short message, in this order:

1. **The cards, as images in the chat, each one once:** the files `cards()` printed after `SHOW:`, in that order (it
   leaves out the summary when the first look already showed it). The contact sheet `00-all-cards.png` and the
   1200×630 summary `summary-1200x630.png` (for X and link previews) go only in the zip. Actually show or attach the
   images; never just mention their paths:
   - **ChatGPT:** `cards()` already showed them in the code output. Don't add them to your reply again.
   - **Claude.ai:** the files are in `/mnt/user-data/outputs/agents-wrapped/`. Share (present) the `SHOW:` files so each
     shows as an image in the chat.
   - **Grok, Grok Bot and others:** show them the way your app shows files made in code: an image in the output, or
     attached files.
2. The zip `agents-wrapped-cards.zip` as a download: every card, the wide summary and the contact sheet.
3. **One line** for the video: "Want the video, music and 10 looks? [Open your Agents Wrapped](<the link>)".
4. The privacy line: "Your stats live only in these images and this link. There's no server, so nothing was sent to us."

If your app can't show images, give the zip and the link line instead (and the privacy line). If `cards()` said
Pillow is missing or stopped with an error, there are no images, so give the link on its own line as
`[Open your Agents Wrapped](<the link>)` and say it opens their cards, the video and the looks; in the privacy line,
leave out "these images and".

Don't paste stats, tables or the digest into the chat. Don't offer `my-agents-wrapped.json` by default. Only if they
say the link didn't open, offer that file (the link code wrote it to `/mnt/user-data/outputs/` or `/mnt/data/` when that
folder exists) as a download and say they can drop it on https://agents-wrapped.vercel.app.

## C. Cards in the chat (every edition)

Two blocks, each run once per sandbox, exactly as they are: **C1** (fonts, drawing and `hero(S)`, the first look) and
**C2** (the story cards, `cards(...)`, and the link code). Path A doesn't need them: `--hero` and `--cards` run the
same code. They need Pillow, which chat sandboxes usually have, and no internet.

**Fetch, don't type.** With internet (Claude.ai, Grok), don't type C1 and C2: run
`curl -fsSLO https://raw.githubusercontent.com/hwangt17/agents-wrapped/main/scripts/collect/chat_cards.py`, then
`from chat_cards import *` in the Python that runs the next step: the same code as C1 and C2 together. Fetch only that
address. If the download or the import fails, type C1 and C2 below instead. ChatGPT can't download, so type them there. Where Python doesn't keep its variables between runs (Claude.ai), save any block you typed
to a file the first time and `exec(open(<file>).read())` it later, rather than typing it again.

`hero(S)` draws the summary card from the counts alone. `cards(link)` draws the summary and up to four story cards
(1080×1920 PNG), the same summary at 1200×630, a contact sheet and a zip, from the link's own data (or from
`{"s": S, "l": llm}` in path B), so the cards follow the same rules as the page (section P, and no digits in the quick
and chat-list editions' text). Both save to `/mnt/user-data/outputs/agents-wrapped/`, `/mnt/data/agents-wrapped/` or
`./agents-wrapped/`, whichever comes first, show the images in a notebook (ChatGPT), and print `SHOW:` (the images for
the chat, in order) and `ZIP:`. A line in a script no font here can draw (Korean with no Korean font, emoji) is left out
rather than drawn as boxes. Call `cards(link)` with the link held in a variable: never type the link into the call.

```python
# Agents Wrapped in-chat cards, block C1 of chat/CHAT.md: fonts, drawing, hero(S). Needs Pillow.
import base64, datetime, json, os, re, zipfile, zlib
try: from PIL import Image, ImageDraw, ImageFont
except ImportError: Image = None
INK, WHITE, LIME, VIO, PINK, ORANGE, SKY = (16, 14, 26), (250, 249, 255), (233, 255, 107), (109, 91, 255), (255, 92, 170), (255, 136, 56), (120, 220, 255)
NAMES = {"bold": ["LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf"], "cjk": ["NotoSansCJK-Bold.ttc", "NotoSansKR-Bold.ttf", "NanumGothicBold.ttf", "AppleSDGothicNeo.ttc", "Arial Unicode.ttf"]}
MON = "January February March April May June July August September October November December".split()
FONTS, BOXES, _F, CUR = {}, [], {}, ["", 40]
def find_fonts():
    seen = {}
    try: import matplotlib; m = [os.path.dirname(matplotlib.__file__) + "/mpl-data/fonts/ttf"]
    except Exception: m = []
    for d in ["/usr/share/fonts", "/usr/local/share/fonts", "/System/Library/Fonts", "/Library/Fonts"] + m:
        for r, _, fs in os.walk(d): seen = dict({f: os.path.join(r, f) for f in fs}, **seen)
    return {k: next((seen[n] for n in v if n in seen), None) for k, v in NAMES.items()}
def font(p, z):
    if (p, z) not in _F:
        try: _F[p, z] = ImageFont.truetype(p, z) if p else ImageFont.load_default(z)
        except TypeError: _F[p, z] = ImageFont.load_default()
    return _F[p, z]
def covers(p, t):  # a missing glyph draws the same box as U+FFFF
    ink = lambda c: (lambda im: (ImageDraw.Draw(im).text((8, 8), c, font=font(p, 40), fill=255), im.tobytes())[1])(Image.new("L", (96, 72)))
    return all(_F[p, c] if (p, c) in _F else _F.setdefault((p, c), ink(c) != ink("\uffff")) for c in set(t) - {" "})
def pick(t):  # (text, font), or (None, None) when no font here draws it: the line is left out
    t = re.sub(r"\s+", " ", re.sub("[\U0001F000-\U0001FFFF\u2600-\u27bf\ufe0f\u200d]", "", str(t)[:600])).strip(); o = re.search("[^\x00-\u052f\u2010-\u2027\u2192]", t)
    p = FONTS.get("cjk") if o else FONTS.get("bold") or FONTS.get("cjk")
    return (t, p) if t and (covers(p, t) if o and p else p or not re.search("[^\x00-\xff]", t)) else (None, None)
def wrap(t, f, w):
    out, cur = [], ""
    for k in re.findall(r"\S+\s*", t):
        if f.getlength((cur + k).rstrip()) > w:
            out += [cur.rstrip()] * bool(cur.strip()); cur = ""
            while len(k) > 1 and f.getlength(k.rstrip()) > w and len(out) < 40:
                i = max(1, int(len(k) * w / f.getlength(k)))
                while i > 1 and f.getlength(k[:i]) > w: i -= 1
                out.append(k[:i]); k = k[i:]
        cur += k
    return out + [cur.rstrip()] * bool(cur.strip())
def fit(d, t, box, col, big, al="l", lh=1.1, low=0):  # biggest size that fits (x, y, w, h), else cut; draws if d; low: at the bottom
    t, p = pick(t) if t else (None, None); x, y, w, h = box; z = max(big, CUR[1])
    if not t or h < CUR[1]: return 0, 0
    while 1:
        n = max(1, int((h - z) // int(z * lh)) + 1); f = font(p, z); u = t[:int(4 * w * (n + 1) / z)]; ls = wrap(u, f, w)
        if len(ls) <= n and z <= h and max([f.getlength(x) for x in t.split() if len(x) < 15] + [0]) <= w or z <= CUR[1]: break
        z = max(CUR[1], int(z * 0.92))
    if len(ls) > n or u != t:
        ls = ls[:n]
        while ls[-1] and f.getlength(ls[-1] + "\u2026") > w: ls[-1] = ls[-1][:-1]
        ls[-1] = ls[-1].rstrip(" ,.;:") + "\u2026"
    st = int(z * lh); u = st * (len(ls) - 1) + z; y += (h - u) * low
    for i, s in enumerate(ls if d else []):
        a = (x, x + w, x + w / 2)["lrm".index(al)], y + i * st
        d.text(a, s, font=f, fill=col, anchor=al + "a"); BOXES.append((CUR[0], s, d.textbbox(a, s, font=f, anchor=al + "a"), z))
    return u, z
def on(bg): return WHITE if bg in (INK, VIO) else INK
def num(v): return isinstance(v, (int, float)) and not isinstance(v, bool)
def fmt(n): return "{:,}".format(int(round(n)))
def bars(d, box, v, col, hi):
    x, y, w, h = box; m = max(v) or 1; b = (w + 6) / len(v)
    for i, n in enumerate(v): d.rectangle([x + i * b, y + h - max(6, h * n / m), x + i * b + b - 6, y + h], fill=hi if n == m else col)
def facts(S, L, q, src=None):
    g = lambda o, *k: o if not k else g(o.get(k[0]), *k[1:]) if isinstance(o, dict) else None
    ok = lambda v: pick(v)[0] if isinstance(v, str) and v.strip() and not (q and re.search(r"\d", v)) else None
    tot = g(S, "totals") or {}; big, mon = tot.get("chats" if q == 2 else "hours"), tot.get("chats_by_month" if q == 2 else "hours_by_month")
    v12 = lambda v, n: v if isinstance(v, list) and len(v) == n and all(map(num, v)) and max(v) > 0 else None
    n3, st, dw, si, tz = g(S, "night", "count"), g(S, "heat", "streak"), g(S, "clock", "peak", "dow"), g(S, "range", "since"), g(S, "range", "tz")
    gs, tn = [x for x in (ok(g(x, "name")) for x in L.get("genres") or []) if x][:3], ok(L.get("type_name"))
    c = str(g(S, "type", "code") or L.get("type_code") or "").upper(); c = c if re.match(r"^[WS][ND][TC][BE]$", c) else ""; ty = tn and tn + " \u00b7 " * bool(c) + c or c and "Type " + c
    if q == 1: t = [("Your type", ty), ("Top genres", " \u00b7 ".join(gs)), ("Your eras", ", ".join(x for x in (ok(g(x, "name")) for x in L.get("eras") or []) if x)), ("Your book", ok(g(L, "book", "title")))]
    else: t = [("Chats" if q == 2 else "Hours together", num(big) and big > 0 and fmt(big)), ("Streak", q == 0 and num(st) and st > 1 and "%d days" % st),
               ("1-5am", num(n3) and n3 > 0 and fmt(n3) + (" chats" if q == 2 else " prompts")), ("Busiest month", v12(mon, 12) and MON[mon.index(max(mon))]),
               ("Busiest day", dw in [x + "day" for x in "Mon Tues Wednes Thurs Fri Satur Sun".split()] and dw), ("Top genre", gs and gs[0]), ("Your type", ty)]
    note = "Quick edition, " + ("from your answers" if L.get("via") == "answers" else "our guess from what your AI knows") if q == 1 else " \u00b7 ".join(x for x in S.get("tools") or [] if ok(x))
    if q == 2: note = ("Your last %s chats, since %d %s. " % (fmt(big), int(si[8:10]), MON[int(si[5:7]) - 1][:3]) if num(big) and re.match(r"\d{4}-\d\d-\d\d", str(si)) else "") + ("From your recent ChatGPT history (the last chats ChatGPT shows)" if src == "chatgpt" else "From your Claude.ai chat list, by last activity (chats in Projects not included)")
    return {"year": S.get("year") or "", "tiles": [x for x in t if x[1] and (x[0] != "Top genre" or sum(1 for y in t if y[1]) < 7)] if q == 1 or num(big) and big > 0 else [], "note": note, "mon": v12(mon, 12), "hr": v12(g(S, "clock", "hourly"), 24),
            "code": c, "n3": n3, "tz": "(%s)" % tz if isinstance(tz, str) and re.match(r"^[A-Za-z0-9+:\-]{1,9}$", tz) else "(local time)"}
def bento(F, path, wide, handle=""):
    W, H, M, s = (1200, 630, 44, 0.55) if wide else (1080, 1920, 72, 1); t, i, G, P = F["tiles"], 0, int(28 * s), int(34 * s)
    CUR[:] = [path, int(40 * s)]; im = Image.new("RGB", (W, H), INK); d = ImageDraw.Draw(im)
    a = (M, M, 380, 270, 150, 330, 380, 100) if wide else (M, M, W - 2 * M, 250, 250, 330, 396, 130)
    fit(d, "My %s" % F["year"], a[:4], WHITE, a[4], lh=0.95); fit(d, ("@" + handle + "  \u00b7  ") * bool(handle) + "AGENTS WRAPPED", (M, a[5], a[2], 44 * s), LIME, int(44 * s))
    fit(d, F["note"], (M, a[6], a[2], a[7]), (190, 186, 210), int(40 * s))
    if F["hr"]: bars(d, (M, 510, 380, 76) if wide else (M, H - M - 120, W - 2 * M, 120), F["hr"], (56, 52, 76), LIME)
    A = H - M - 550 - 130 * bool(F["hr"]); n = len(t) // 2 + 1
    rows, x0, w0, y = ([(240, 2), (146, 2), (146, 2)], 460, W - 504, M) if wide else ([(A * (0.36 if n > 1 else 1), 1)] + [(A * 0.64 / max(1, n - 1), 2)] * (n - 1), M, W - 2 * M, 550)
    for rh, k in rows:
        x, k = x0, min(k, len(t) - i)
        for _ in range(k):
            (lab, v), bg, w, sp = t[i], [LIME, PINK, VIO, ORANGE, SKY, WHITE, PINK][i], (w0 - G * (k - 1)) / k, i == 0 and F["mon"]
            d.rounded_rectangle([x, y, x + w, y + rh - G], int(36 * s), fill=bg); fit(d, lab.upper(), (x + P, y + P, w - 2 * P, 44 * s), on(bg), int(40 * s))
            fit(d, v, (x + P, y + P + 76 * s, w - 2 * P, rh - G - 2 * P - 76 * s - 100 * s * bool(sp)), on(bg), int((240 if i == 0 else 130) * s), lh=1.0, low=1)
            if sp: bars(d, (x + P, y + rh - G - P - 76 * s, w - 2 * P, 76 * s), F["mon"], tuple((a + b) // 2 for a, b in zip(on(bg), bg)), on(bg))
            x += w + G; i += 1
        y += rh
    im.save(path); return path
def out_dir(out=None):
    out = out or next((d for d in ("/mnt/user-data/outputs", "/mnt/data") if os.path.isdir(d)), ".") + "/agents-wrapped"
    os.makedirs(out, exist_ok=True); return out
def show(fs):
    try:
        if get_ipython():  # noqa: F821 - a notebook (ChatGPT): the images appear in the output
            from IPython.display import Image as I, display
            for f in fs: display(I(filename=f))
    except Exception: pass
def hero(S, src=None, out=None, fonts=None, display=True):
    if Image is None: return print("Pillow is missing: no first look.")
    FONTS.clear(); FONTS.update(find_fonts() if fonts is None else fonts); BOXES[:] = []; F = facts(S, {}, 2 if "chats" in (S.get("totals") or {}) else 0, src)
    if not F["tiles"]: return print("No counts: no first look.")
    f = bento(F, out_dir(out) + "/00-first-look.png", 0)
    if display: show([f])
    print("SHOW:", f); return f
```

```python
# Block C2 of chat/CHAT.md: the story cards and the link. Run C1 first.
LETTER = dict(zip("SWDNCTEB", "Solo|One chat at a time,Swarm|Many chats at once,Day|Daylight hours,Night|After dark,Checks|Checks every answer,Trusts|Takes the answer and goes,Essay|Long messages,Brief|Short messages".split(",")))
def story(path, pal, label, deco, items, note, foot, big, alt):
    bg, fg, ac = pal; CUR[:] = [path, 40]; im = Image.new("RGB", (1080, 1920), bg); d = ImageDraw.Draw(im); M, W = 84, 912
    fit(d, label, (M, M, W, 110), fg, 50); y = M + 150 + fit(d, deco, (M - 8, M + 150, W, 360), ac, 400, lh=0.92)[0]
    nh = fit(None, note, (M, 0, W, 200), fg, 44)[0]; h = 1700 - nh - y; n = len(items); sh = (h - 40 * n) / n
    z = min(fit(None, t, (0, 0, W, sh - 58 * bool(k)), fg, big)[1] for k, t in items); hs = [fit(None, t, (0, 0, W, sh - 58 * bool(k)), fg, z)[0] + 58 * bool(k) for k, t in items]
    sp = min(110, (h - sum(hs)) / max(1, n - 1)); y += 40 + (h - sum(hs) - sp * (n - 1)) / 2
    for i, (k, t) in enumerate(items):
        a = "lr"[alt and i % 2]; fit(d, k, (M, y, W, 50), ac, 44, a); fit(d, t, (M, y + 58 * bool(k), W, hs[i] - 58 * bool(k)), ac if a == "r" else fg, z, a); y += hs[i] + sp
    fit(d, note, (M, 1752 - nh, W, nh), fg, 44); fit(d, foot[0], (M, 1792, 520, 44), ac, 40); fit(d, "@" + foot[1], (620, 1792, 376, 44), fg, 40, "r")
    im.save(path); return path
def cards(link, out=None, fonts=None, display=True):
    if Image is None: return print("Pillow is missing: no cards. Give the link instead.") or []
    p = link if isinstance(link, dict) else link.strip().split("#v1.", 1)[-1]
    p = p if isinstance(p, dict) else json.loads(zlib.decompress(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)), -15))
    S, L, q = p.get("s"), p.get("l"), p.get("q") or 0
    S, L = S if isinstance(S, dict) else {}, L if isinstance(L, dict) else {}
    FONTS.clear(); FONTS.update(find_fonts() if fonts is None else fonts); BOXES[:] = []
    ok = lambda v: pick(v)[0] if isinstance(v, str) and v.strip() and not (q and re.search(r"\d", v)) else None
    ls = lambda k, f=ok: [x for x in map(f, L.get(k) if isinstance(L.get(k), list) else []) if x]
    tx = lambda x: ok(x if isinstance(x, str) else x.get("text") if isinstance(x, dict) else None)
    F, C, cov = facts(S, L, q, p.get("src")), {}, q == 2 and (S.get("range") or {}).get("since")
    gu = " (from your answers)" if L.get("via") == "answers" and q == 1 else " (our guess)"
    am = ls("three_am", lambda x: tx(x) and (q != 1 and isinstance(x, dict) and re.match(r"^\d{1,2}:\d\d$", str(x.get("time"))) and re.sub("^0(\\d)", r"\1", x["time"]) or None, tx(x)))[:4]
    if len(am) > 1 and (q == 1 or num(F["n3"]) and F["n3"] >= 3):
        C["3am"] = ("Your 3am energy" if q == 1 else "Between 1 and 5am " + F["tz"], "3AM", am, "Nobody makes good decisions at 3am." + ("" if q == 1 else " You were in %s chats that late." % fmt(F["n3"]) if q == 2 else " You made %s." % fmt(F["n3"])), 120)
    gs = ls("genres", lambda x: isinstance(x, dict) and ok(x.get("name")) and (q != 1 and num(x.get("share")) and 0 <= x["share"] <= 100 and "%d%%" % x["share"] or None, ok(x["name"])))[:5]
    sur = ok(L.get("genre_surprise"))
    if len(gs) > 1: C["genres"] = ("Your top genres" + gu * (q == 1), None, gs, sur and "The genre you didn't know you had: %s." % sur, 130)
    why = ls("type_why", lambda x: [ok(x)]) + [[None]] * 4
    if F["code"]: C["type"] = ("Your agent type" + gu * (not (S.get("type") or {}).get("code")), ok(L.get("type_name")) or "Type " + F["code"],
                               [(c + " \u00b7 " + LETTER[c].split("|")[0].upper(), LETTER[c].split("|")[1] + ". " + (why[i][0] or "")) for i, c in enumerate(F["code"])], None, 80)
    sg = ls("songs", lambda x: isinstance(x, dict) and ok(x.get("title")) and ok(x.get("artist")) and "%s by %s" % (x["title"], x["artist"]))[:2]
    if ok(L.get("roast")): C["roast"] = ("We asked your agent to be honest", "ROAST", [(None, ok(L["roast"]))] + [("TOAST", ok(L.get("toast")))] * bool(ok(L.get("toast"))), sg and "Your soundtrack: " + ", ".join(sg), 120)
    if len(ls("titles")) > 2: C["titles"] = ("Your recent chat titles" if cov else "Your year, in chat titles", None, [(None, x) for x in ls("titles")[:6]], None, 120)
    if ls("diary"): C["diary"] = ("From your agent's diary", "\u201c", [(None, x) for x in ls("diary")[:3]], None, 90)
    k = [k for k in {1: "3am diary type titles genres", 2: "titles 3am type genres diary"}.get(q, "3am genres type titles diary").split() if k in C][:4 - ("roast" in C)] + ["roast"] * ("roast" in C)
    out, h = out_dir(out), re.sub(r"[^\w.\-]+", "", str(L.get("handle") or ""))[:16] or "you"; h = h if pick("@" + h)[0] == "@" + h else "you"
    pal = [(LIME, INK, VIO), (VIO, WHITE, LIME), (PINK, INK, WHITE), (ORANGE, INK, INK)]
    fs = [bento(F, out + "/01-summary.png", 0, h)] if F["tiles"] else []
    fs += [story("%s/%02d-%s.png" % (out, i + len(fs) + 1, x), pal[i], *C[x][:4], ("AGENTS WRAPPED '%s" % str(F["year"])[-2:], h), C[x][4], x == "titles") for i, x in enumerate(k)]
    rest = ([bento(F, out + "/summary-1200x630.png", 1, h)] if F["tiles"] else []) + [out + "/00-all-cards.png", out + "/agents-wrapped-cards.zip"]
    sheet = Image.new("RGB", (len(fs) * 294 + 24, 528), INK)
    for i, f in enumerate(fs): sheet.paste(Image.open(f).resize((270, 480)), (24 + i * 294, 24))
    sheet.save(rest[-2])
    with zipfile.ZipFile(rest[-1], "w") as z:
        for f in fs + rest[:-1]: z.write(f, os.path.basename(f))
    sh = fs[bool(F["tiles"] and q != 1 and os.path.exists(out + "/00-first-look.png")):]
    if display: show(sh)
    print("\n".join(["SHOW:"] + sh + ["ZIP: " + rest[-1]])); return fs + rest
def aw_nod(v):
    if isinstance(v, str): return None if re.search(r"\d", v) else v
    if isinstance(v, list): return [x for x in map(aw_nod, v) if x not in (None, {}, [])]
    if isinstance(v, dict): return {k: y for k, y in ((k, aw_nod(x)) for k, x in v.items() if k not in ("share", "time", "n")) if y not in (None, {}, [])}
def aw_pack(q, s, llm, keys=(), more=None, src=None):
    strip = lambda o: {k: strip(v) for k, v in o.items() if v is not None} if isinstance(o, dict) else [strip(v) for v in o] if isinstance(o, list) else o
    so, w, g = {}, llm.get("type_why"), llm.get("songs")
    for x in g if isinstance(g, list) else []:
        t = [x.get(k).strip() if isinstance(x, dict) and isinstance(x.get(k), str) else "" for k in ("title", "artist")]
        if all(0 < len(y) <= 60 for y in t) and x.get("part") in ("open", "stack", "habits", "end"): so.setdefault(x["part"], dict(part=x["part"], title=t[0], artist=t[1]))
    w = [x.strip() if isinstance(x, str) and not re.search(r"\d", x) else "" for x in (w if isinstance(w, list) else [])[:4]]
    l = dict({k: aw_nod(llm.get(k)) for k in keys}, type_why=w if any(w) else None, **(more or {})) if q else strip(llm)
    l = {k: v for k, v in dict(l, songs=list(so.values())).items() if not q and k != "songs" or v not in (None, {}, [], "")}
    p = dict({k: v for k, v in (("v", 1), ("q", q), ("src", src)) if v}, s=strip(s), l=l)
    with open(next((d for d in ("/mnt/user-data/outputs", "/mnt/data") if os.path.isdir(d)), ".") + "/my-agents-wrapped.json", "w") as fh: json.dump(p, fh, ensure_ascii=False, separators=(",", ":"))
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    return "https://agents-wrapped.vercel.app/#v1." + base64.urlsafe_b64encode(c.compress(json.dumps(p, ensure_ascii=False, separators=(",", ":")).encode()) + c.flush()).decode().rstrip("=")
def quick_link(llm, year=None):
    d = datetime.date.today(); k = "handle genres genre_surprise three_am type_name type_code diary eras titles book roast toast via app x_posts".split()
    return aw_pack(1, {"year": year or d.year - (d.month == 1 and d.day <= 15)}, llm, k)
```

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

If they say yes, go straight on: no questions (no time zone needed, and no style: the page has a style switch).
In an app whose export the chat edition can't read (Grok, Grok Bot), leave the export part out of the offer and the
reply: the full version needs a ChatGPT or Claude.ai export. Also add `"app": "grok"` to `llm` there, so the cards don't ask for an
export either.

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
  "app": "grok",                          # only in Grok or Grok Bot (their export isn't read); leave it out elsewhere
  "songs": [{"part": "open", "title": "Mr. Blue Sky", "artist": "Electric Light Orchestra"}],  # their soundtrack: see Songs in step 3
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

Then run blocks C1 and C2 (section C; fetch them where you can), and in one cell define `llm` and run
`link = quick_link(llm); print(link)` (the year is this year, or last year until 15 January), then `files = cards(link)`.
Reply as in step 5, with two changes: the privacy line becomes "Your Wrapped lives only in these images and this link.
There's no server, so nothing was sent to us.", and say it's the quick edition, and that they can send the same prompt
with their export zip later for the full stats (ChatGPT: https://chatgpt.com/settings/data-controls → Export data;
Claude.ai: https://claude.ai/new#settings/data-privacy-controls → Export data).

## I. Interview edition (nothing about them, no zip)

When you have no memory, no past chats and no zip (Grok, for example), ask in **one** message, and only once (no
style question, no follow-ups: a question they skip just stays out of the cards):

> I don't know anything about you yet, so five quick questions (a line each is plenty):
> 1. What do you mostly ask AI for?
> 2. Your weirdest late-night question?
> 3. Which AI do you use most?
> 4. A phrase you type to AI all the time?
> 5. One thing AI got hilariously wrong?

Then write `llm` as in section Q from their answers **only** (riff on them, don't invent facts), with
`"via": "answers"` so the cards say "from your answers" (and `"app": "grok"` in Grok or Grok Bot, as in Q). No numbers; section P applies. Make the link with
`quick_link` as in Q, draw the cards (section C) and reply as in Q, adding one line: "Turn on memory, or attach a ChatGPT or Claude.ai export, and the next one is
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

If yes, ask the one question from step 1: the city or time zone (the hour and 3am cards need it).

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
ROWS, YEAR, TZ, END, SRC = "~/aw-chatlist.jsonl", None, "", False, "claude"  # <- rows file, year (None: this year), IANA time zone ("" if unknown), True if recent_chats said "No recent conversations found.", "claude" or "chatgpt"
# Agents Wrapped chat-list edition (same as scripts/collect/chat.py list_stats). Do not edit below this line.
import datetime, json, os, re, time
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
```

**The first look.** Then run block C1 (section C) and `hero(S, SRC)`, and show the summary card as in step 2 ("Here's a
first look. Writing the rest now…"). Where Python forgets its variables between runs (Claude.ai), save the L4 block as
`aw_l4.py` once, fetch `chat_cards.py` (section C), and run them together each time:
`exec(open("aw_l4.py").read()); from chat_cards import *; hero(S, SRC)`.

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
- `songs`: as in step 3 (Songs).
- No fields for tokens, Esc, models, hours or prompts: the chat list doesn't have them.

**L6. Make the link and the cards:** run block C2 (section C), then define `llm = {...}` and run this block as it is
(it uses `S`, `GENRES` and `SRC` from L4: in the same sandbox, don't run L4 again; in Claude.ai, run
`exec(open("aw_l4.py").read()); from chat_cards import *` first in the same run, with `llm` and this block). It prints
the link, writes `my-agents-wrapped.json` and keeps the link in `link`. Then `files = cards(link)`. If you type the link into your reply, copy it exactly as
printed.

```python
def list_link(S, llm, src=SRC):  # Agents Wrapped chat-list link (block L6). Run it after L4, C1 and C2, as it is.
    s = json.loads(json.dumps(S)); h = s.get("heat"); ok = lambda x, k: isinstance(x, dict) and isinstance(x.get(k), str) and x[k].strip() and not re.search(r"\d", x[k])
    if h and h.get("days"):
        d0, d1 = (datetime.date.fromisoformat(f(h["days"])) for f in (min, max)); h["d"] = [str(d0), [h["days"].get(str(d0 + datetime.timedelta(i)), 0) for i in range((d1 - d0).days + 1)]]; del h["days"]
    g = [dict(name=x["name"], **({"share": x["share"]} if num(x.get("share")) and 0 <= x["share"] <= 100 else {})) for x in llm.get("genres", GENRES) if ok(x, "name")]
    t = [dict(text=x["text"], **({"time": x["time"]} if re.match(r"^(?:[01]?\d|2[0-3]):[0-5]\d$", str(x.get("time"))) else {})) for x in ({"text": x} if isinstance(x, str) else x for x in llm.get("three_am") or []) if ok(x, "text")]
    return aw_pack(2, s, llm, "handle genre_surprise type_name type_code diary eras titles book roast toast place_why".split(), {"genres": g, "three_am": t}, src)
link = list_link(S, llm); print(link)
```

**L7. Reply** as in step 5 (the cards in the chat, then the link line), with these changes:

- The privacy line: "Your Wrapped lives only in these images and this link. There's no server, so nothing was sent to us."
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

   If yes, ask for or confirm the city once ("<their city> time, right?" if you already know it). The times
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
5. **First look, link and reply** as in L4 to L7, but the counted line is: "Counted from your recent ChatGPT history (the last
   chats ChatGPT shows me). Your export has the whole year: hours, prompts and more." Then say what the cards cover
   ("your last 39 chats, since 23 Sep"), the titles line and the rows file line.
