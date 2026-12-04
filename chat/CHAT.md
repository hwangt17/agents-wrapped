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
The cards you show in the chat have one look of their own (dark, lime and violet); the style is for the page the link
opens. Turn the city into an IANA time zone (`America/New_York`, `Europe/Paris`, `Asia/Tokyo`); no answer: leave it out, and the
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
  "type_code": "WNTB",                             # for the in-chat agent type card: 4 letters and one short line per letter, as in section Q
  "type_why": ["Three chats open at once.", "Most prompts after 6pm.", "You rarely ask for sources.", "Short asks."],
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

## 4. Make the link and the cards

Path A: save `llm` as `llm.json`, then run

```
python3 wrapped_chat.py --stats stats.json --llm llm.json --look <style> --pack my-agents-wrapped.json --cards
```

(`<style>` is the name from step 1, such as `term`; leave `--look` out for Glow.) `--cards` also draws the card
images (section C) and prints where it saved them.

Path B: run `link = wrapped_link(S, llm, "<style>"); print(link)` with the style name from step 1. If your sandbox
forgot `S` since step 2, run the step 2 block again first (it also writes `my-agents-wrapped.json`). Then draw the
cards: run the section C block once, then `cards(link)`.

Copy the link **exactly as the code printed it**, in one piece. Never type it, shorten it or rebuild it yourself.

## 5. Reply: the cards in the chat, then the link

The cards are the result, shown right in this chat. Reply with a short message, in this order:

1. **The cards, as images in the chat.** First the contact sheet `00-all-cards.png` (every card at a glance), then
   each card (`01-cover.png`, `02-…`), so they can long-press or save each one and post it. Actually show or attach
   the images; never just mention their paths:
   - **ChatGPT:** `cards()` shows every image in the code output. Also put the contact sheet in your reply, and each
     card as an image or a download (`sandbox:/mnt/data/agents-wrapped/01-cover.png`).
   - **Claude.ai:** the files are in `/mnt/user-data/outputs/agents-wrapped/`. Share (present) them as files so each
     shows as an image in the chat, the contact sheet first.
   - **Grok, Grok Bot and others:** show them the way your app shows files made in code: an image in the output, or
     attached files.
2. The zip `agents-wrapped-cards.zip` as a download: every card in one file.
3. **One line** for the video: "Want the video, music and 10 looks? [Open your Agents Wrapped](<the link>)".
4. The privacy line: "Your stats live only in these images and this link. There's no server, so nothing was sent to us."

If your app can't show images, give the zip and the link line instead (and the privacy line). If `cards()` said
Pillow is missing or stopped with an error, there are no images, so give the link on its own line as
`[Open your Agents Wrapped](<the link>)` and say it opens their cards, the video and the looks; in the privacy line,
leave out "these images and".

Don't paste stats, tables or the digest into the chat. Don't offer `my-agents-wrapped.json` by default. Only if they
say the link didn't open, offer that file (path B wrote it to `/mnt/data/` when that folder exists) as a download and
say they can drop it on https://agents-wrapped.vercel.app.

## C. Cards in the chat (every edition)

Run this block exactly, once per sandbox (path A doesn't need it: `--cards` runs the same code). It needs Pillow,
which chat sandboxes usually have, and no internet. (With internet, as in Claude.ai or Grok, you may instead run
`curl -sLO https://raw.githubusercontent.com/hwangt17/agents-wrapped/main/scripts/collect/chat_cards.py` and
`from chat_cards import cards`: the same code.) Then call `cards(link)` with the link your code just made, held in a
variable: never type the link into the call yourself. It draws 6–9 cards (1080×1920 PNG), a contact sheet and a zip,
from the link's own data, so the cards follow the same rules as the page (section P, and no digits in the quick
edition's text). It saves them to `/mnt/user-data/outputs/agents-wrapped/`, `/mnt/data/agents-wrapped/` or
`./agents-wrapped/`, whichever comes first, and prints the paths. It uses the fonts it finds; a line in a script no
font can draw (Korean with no Korean font, emoji) is left out rather than drawn as boxes.

```python
# Agents Wrapped in-chat cards (chat/CHAT.md section C). Needs Pillow. Run this cell as is, then: files = cards(link)
import base64, json, os, re, zipfile, zlib
try: from PIL import Image, ImageDraw, ImageFont
except ImportError: Image = None
W, H, M = 1080, 1920, 96
BG, FG, DIM, LIME, VIO = (12, 11, 20), (246, 245, 250), (150, 147, 170), (233, 255, 107), (109, 91, 255)
NAMES = {"bold": ["LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf", "NotoSans-Bold.ttf", "Arial Bold.ttf", "Arial Unicode.ttf"],
         "reg": ["LiberationSans-Regular.ttf", "DejaVuSans.ttf", "NotoSans-Regular.ttf", "Arial.ttf", "Arial Unicode.ttf"],
         "cjk": ["NotoSansCJK-Bold.ttc", "NotoSansCJKkr-Bold.otf", "NotoSansKR-Bold.ttf", "NanumGothicBold.ttf", "NotoSansCJK-Regular.ttc",
                 "NotoSansKR-Regular.ttf", "NanumGothic.ttf", "AppleSDGothicNeo.ttc", "Arial Unicode.ttf", "DroidSansFallbackFull.ttf", "wqy-zenhei.ttc"]}
DIRS = ["/usr/share/fonts", "/usr/local/share/fonts", "~/.fonts", "~/.local/share/fonts", "/System/Library/Fonts", "/Library/Fonts"]
MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
MONTHS = "January February March April May June July August September October November December".split()
LETTER = {"S": ("Solo", "one chat at a time"), "W": ("Swarm", "many chats at once"), "D": ("Day", "you chat in daylight"), "N": ("Night", "you chat after dark"),
          "C": ("Checks", "you check every answer"), "T": ("Trusts", "you take the answer and go"), "E": ("Essay", "long, detailed messages"), "B": ("Brief", "short, quick messages")}
SHIFT = {"6-12": "Morning Builder.", "12-18": "Day Shift.", "18-24": "Night Shift.", "0-6": "Vampire Hours."}
FOOT = {"claude": "From your Claude.ai chat list (chats in Projects not included)", "chatgpt": "From your recent ChatGPT history (the last chats ChatGPT shows)"}
EMOJI = re.compile("[\U0001F000-\U0001FFFF\u2600-\u27bf\ufe0e\ufe0f\u200d]")
FOLD = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-", "\u2026": "...", "\u00b7": "-"})
FLEX, FONTS, BOXES, _F, _G, CUR = "flex", {}, [], {}, {}, [""]
def find_fonts():  # file name -> path, from the usual font folders (and matplotlib's own DejaVu)
    seen, dirs = {}, [os.path.expanduser(d) for d in DIRS]
    try:
        import matplotlib; dirs.append(os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf"))
    except Exception: pass
    for d in dirs:
        for root, _, files in os.walk(d):
            for f in files: seen.setdefault(f, os.path.join(root, f))
    return {k: next((seen[n] for n in v if n in seen), None) for k, v in NAMES.items()}
def font(path, size):
    if (path, size) not in _F:
        try: _F[path, size] = ImageFont.truetype(path, size) if path else ImageFont.load_default(size=size)
        except TypeError: _F[path, size] = ImageFont.load_default()
    return _F[path, size]
def covers(path, text):  # a missing glyph draws the same box as U+FFFF
    ink = lambda ch: (lambda im: (ImageDraw.Draw(im).text((8, 8), ch, font=font(path, 40), fill=255), im.tobytes())[1])(Image.new("L", (96, 72)))
    for ch in set(text) - set(" "):
        if (path, ch) not in _G: _G[path, ch] = ink(ch) != ink("\uffff")
        if not _G[path, ch]: return False
    return True
def pick(text, weight="bold"):  # (text, font) that draws every glyph; (None, None) drops the line rather than draw boxes
    text = re.sub(r"\s+", " ", EMOJI.sub("", str(text)[:1000])).strip()  # no card shows more than this
    paths = [p for p in dict.fromkeys([FONTS.get(weight), FONTS.get("bold"), FONTS.get("cjk")]) if p] or [None]
    for t in (text, text.translate(FOLD)):
        for p in paths:
            if t and covers(p, t): return t, p
    return None, None
def wrap(t, f, width, most=99):  # stops after most + 1 lines: enough to know the text gets cut
    lines, cur = [], ""
    for tok in re.findall(r"\S+\s*", t):
        if len(lines) > most: break
        if f.getlength((cur + tok[:400]).rstrip()) <= width and len(tok) <= 400: cur += tok; continue
        if cur.strip(): lines.append(cur.rstrip())
        while len(lines) <= most and f.getlength(tok[:400].rstrip()) > width:  # too wide alone (CJK, a long word): break it by character
            i, hi = 1, min(len(tok), 400)  # the longest start that fits (at least one character), by halving
            while i < hi: mid = (i + hi + 1) // 2; i, hi = (mid, hi) if f.getlength(tok[:mid]) <= width else (i, mid - 1)
            lines.append(tok[:i]); tok = tok[i:]
        cur = tok
    return lines + ([cur.rstrip()] if cur.strip() else [])
def put(d, xy, t, f, fill, anchor="la"):
    d.text(xy, t, font=f, fill=fill, anchor=anchor); BOXES.append((CUR[0], t, d.textbbox(xy, t, font=f, anchor=anchor)))
def Txt(text, size, color=FG, weight="bold", gap=0, lines=3, lh=1.14, right=None, bar=None):
    # text that wraps, shrinks to fit, then ends in an ellipsis; right: a value at the right edge; bar: a violet bar under it (0-1)
    def item(d, s, y):
        t, p = pick(text, weight) if text else (None, None)
        if not t: return 0
        z, g, rf = max(14, int(size * s)), int(gap * s), font(FONTS.get("bold"), max(14, int(size * s)))
        wd = W - 2 * M - (int(rf.getlength(right)) + 40 if right else 0)
        while z > 24 and max(font(p, z).getlength(w) if len(w) <= 14 else 0 for w in t.split()) > wd: z = int(z * 0.92)
        while z > max(24, size * s * 0.6) and len(wrap(t, font(p, z), wd, lines)) > lines: z = int(z * 0.92)  # too many lines: smaller first, then cut
        f = font(p, z); ls = wrap(t, f, wd, lines); step = int(z * lh); e = "\u2026" if covers(p, "\u2026") else "..."
        if len(ls) > lines:
            ls = ls[:lines]
            while ls[-1] and f.getlength(ls[-1] + e) > wd: ls[-1] = ls[-1][:-1]
            ls[-1] = ls[-1].rstrip(" ,.;:") + e
        if d:
            for i, ln in enumerate(ls): put(d, (M, y + g + i * step), ln, f, color)
            if right: put(d, (W - M, y + g), right, rf, LIME, "ra")
            if bar is not None: d.rectangle([M, y + g + step * len(ls) + int(10 * s), M + max(12, (W - 2 * M) * bar), y + g + step * len(ls) + int(24 * s)], fill=VIO)
        return g + step * len(ls) + (int(36 * s) if bar is not None else 0)
    return item
def Bars(vals, labels, hi, h=300):
    def item(d, s, y):
        hh, n, mx = int(h * s), len(vals), max(vals) or 1
        if d:
            gap = 12 if n <= 12 else 6; bw = (W - 2 * M - gap * (n - 1)) / n; f = font(FONTS.get("reg"), max(14, int(26 * s)))
            for i, v in enumerate(vals):
                x = M + i * (bw + gap)
                d.rectangle([x, min(y + 24 + (hh - 70) * (1 - v / mx), y + hh - 50), x + bw, y + hh - 46], fill=LIME if i == hi else VIO)
                if labels[i]: put(d, (x + bw / 2, y + hh - 34), labels[i], f, DIM, "ma")
        return hh
    return item
def Grid(tiles, cols=2, hi=0, vs=72, rh=190):  # (label, value) tiles under a violet rule; a value shrinks to fit (or is cut)
    def item(d, s, y):
        cw = (W - 2 * M - 48 * (cols - 1)) // cols
        for i, (k, v) in enumerate(tiles):
            x, yy, (t, p), z = M + (i % cols) * (cw + 48), y + (i // cols) * int(rh * s), pick(v), int(vs * s)
            if d and t:
                d.line([x, yy, x + cw, yy], fill=VIO, width=4)
                put(d, (x, yy + int(24 * s)), k.upper(), font(FONTS.get("bold"), max(14, int(24 * s))), DIM)
                while z > 20 and font(p, z).getlength(t) > cw: z -= 4
                put(d, (x, yy + int(68 * s)), t if font(p, z).getlength(t) <= cw else wrap(t, font(p, z), cw)[0], font(p, z), LIME if i == hi or hi < 0 else FG)
        return int(rh * s) * ((len(tiles) + cols - 1) // cols)
    return item
def draw(name, items, foot, out):
    CUR[0] = name; avail = H - 2 * M - 134
    for s in [1 - 0.05 * i for i in range(11)]:  # shrink the whole card until it fits
        hs = [0 if it == FLEX else it(None, s, 0) for it in items]
        if sum(hs) <= avail: break
    im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
    d.rectangle([M, M, M + 120, M + 12], fill=VIO)
    if name.endswith("cover"): d.ellipse([W - 470, 1060, W + 70, 1600], fill=VIO)
    flex = max(0, avail - sum(hs)) / max(1, items.count(FLEX)); y = M + 44
    for it, h in zip(items, hs):
        if it == FLEX: y += flex
        elif y + h <= H - M - 90: it(d, s, int(y)); y += h  # a block that would reach the footer is left out
    (t, p), (u, pu) = pick(foot[0]), pick("@" + foot[1])
    put(d, (M, H - M), t, font(p, 30), LIME, "ls"); put(d, (W - M, H - M), u, font(pu, 30), DIM, "rs")
    path = os.path.join(out, name + ".png"); im.save(path, optimize=True); return path
def cards(link, out=None, fonts=None, show=True):
    # link: the Agents Wrapped link (or its payload). Writes 1080x1920 PNG cards, a contact sheet and a zip; returns their paths.
    if Image is None: print("Pillow is missing: no cards. Give the link instead."); return []
    p = link if isinstance(link, dict) else link.strip().split("#v1.", 1)[-1]
    p = p if isinstance(p, dict) else json.loads(zlib.decompress(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)), -15))
    S, L, q = p.get("s") or {}, p.get("l") or {}, p.get("q") or 0  # q: 0 full, 1 quick (and interview), 2 chat list
    FONTS.clear(); FONTS.update(fonts if fonts is not None else find_fonts()); BOXES[:] = []; _F.clear(); _G.clear()
    ok = lambda v: pick(v)[0] if isinstance(v, str) and v.strip() and not (q and re.search(r"\d", v)) else None  # drawable, and no digits in q 1 and 2
    g = lambda o, *k: o if not k else g(o.get(k[0]), *k[1:]) if isinstance(o, dict) else None
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    fmt = lambda n: "{:,}".format(int(round(n)))
    day = lambda s: "%d %s" % (int(s[8:10]), MON[int(s[5:7]) - 1]) if isinstance(s, str) and re.match(r"\d{4}-\d\d-\d\d", s) else ""
    year, r, tot, clk, C = S.get("year") or "", S.get("range") or {}, S.get("totals") or {}, S.get("clock") or {}, {}
    since, src = r.get("since") if q == 2 else None, FOOT.get(p.get("src"), FOOT["claude"])
    cov = "Your last %s chat%s, since %s" % (fmt(tot["chats"]), "" if tot["chats"] == 1 else "s", day(since)) if since and num(tot.get("chats")) else None
    note = [Txt((cov + ". " if cov else "") + src, 26, DIM, "reg", 30, 3)] if q == 2 else []  # the chat list's counted cards say what they count
    guess = " (from your answers)" if q == 1 and L.get("via") == "answers" else " (our guess)" if q else ""
    tz = "(%s)" % r["tz"] if isinstance(r.get("tz"), str) and re.match(r"^[A-Za-z0-9+:\-]{1,9}$", r["tz"]) else "(local time)"
    handle = re.sub(r"[^\w.\-]+", "", str(L.get("handle") or "").lstrip("@"))[:16] or "you"
    handle = handle if pick("@" + handle)[0] == "@" + handle else "you"
    K = lambda t: Txt(t, 44, DIM, "bold", 0, 2)
    big, mon = (tot.get("chats"), tot.get("chats_by_month")) if q == 2 else (tot.get("hours"), tot.get("hours_by_month"))
    mon = mon if isinstance(mon, list) and len(mon) == 12 and all(num(x) for x in mon) and max(mon) > 0 else None
    hr = clk.get("hourly") if isinstance(clk.get("hourly"), list) and len(clk["hourly"]) == 24 and max(clk["hourly"]) > 0 else None
    hd = g(S, "heat", "d"); hd = hd[1] if isinstance(hd, list) and len(hd) == 2 and isinstance(hd[1], list) else []
    kick = "Quick edition" if q == 1 else cov or "Chat-list edition" if q == 2 else "%s \u2013 %s" % (day(r.get("from")), day(r.get("to"))) if r.get("from") else str(year)
    sub = "Quick edition \u00b7 " + ("from your answers" if guess == " (from your answers)" else "from what your AI already knows about you") if q == 1 else \
        "Chat-list edition \u00b7 from " + src[5:].split(" (")[0] if q == 2 else " \u00b7 ".join(x for x in S.get("tools") or [] if ok(x))
    C["cover"] = [K(kick), FLEX, Txt("Your", 190), Txt("%s," % year, 190, LIME), Txt("wrapped.", 190), FLEX, Txt(sub, 36, DIM, "reg", 0, 3)]
    if q != 1 and num(big):
        bars = []
        if mon:
            m0 = next(i for i, v in enumerate(mon) if v); m1 = int(r["to"][5:7]) if re.match(r"\d{4}-\d\d", str(r.get("to"))) else 12
            v = mon[m0:max(m1, m0 + 1)]; hi = v.index(max(v))
            bars = [FLEX, Bars(v, [MON[m0 + i][:1 if len(v) > 6 else 3] for i in range(len(v))], hi),
                    Txt("Peak: %s%s in %s" % (fmt(v[hi]), "" if q == 2 else "h", MONTHS[m0 + hi]), 32, DIM, "reg", 12, 1)]
            if len(v) < 4 and hd and max(hd) > 0:  # a short window: chats per week (or per day)
                per = 7 if len(hd) > 21 else 1; wk = [sum(hd[i:i + per]) for i in range(0, len(hd), per)]
                bars = [FLEX, Bars(wk, [""] * len(wk), wk.index(max(wk))), Txt("Busiest %s: %s" % ("week" if per == 7 else "day", fmt(max(wk))), 32, DIM, "reg", 12, 1)]
        meta = ("Counted from the times ChatGPT shows for your recent chats." if p.get("src") == "chatgpt" else "Counted by when each chat was last active.") if q == 2 else " \u00b7 ".join("%s %s" % (fmt(tot[k]), k) for k in ("prompts", "sessions") if num(tot.get(k)))
        C["hours"] = [K("Since %s you were in" % day(since) if since else "This year you were in" if q == 2 else "This year you and your agents spent"), FLEX,
                      Txt(fmt(big), 330, LIME, lh=1.12), Txt(("chat" if big == 1 else "chats") if q == 2 else "hours together", 80), Txt(meta, 34, DIM, "reg", 20, 2)] + bars + note
    b = clk.get("buckets") or {}
    if q != 1 and all(num(b.get(k)) for k in SHIFT):
        top, pk = max(SHIFT, key=lambda k: b[k]), g(clk, "peak", "dow"); hi = hr.index(max(hr)) if hr else g(clk, "peak", "hour")
        C["clock"] = [K("Your %s clock %s" % ("chat" if q == 2 else "prompt", tz)), FLEX, Txt(SHIFT[top], 120, lh=1.05), FLEX,
                      Grid([(k.replace("-", "\u2013"), "%d%%" % b[k]) for k in SHIFT], 2, list(SHIFT).index(top), 110, 220)] + \
            ([FLEX, Bars(hr, [str(i) if i % 6 == 0 else "" for i in range(24)], hi, 260)] if hr else []) + \
            [Txt(" ".join(x for x in ["Busiest day: %s." % pk if isinstance(pk, str) else "", "Busiest hour: %02d:00." % hi if num(hi) else ""] if x), 34, DIM, "reg", 16, 2), FLEX] + note
    am = [(ok(x if isinstance(x, str) else g(x, "text")), g(x, "time") if q != 1 and re.match(r"^\d{1,2}:\d\d$", str(g(x, "time"))) else "") for x in L.get("three_am") or []]
    am, n3 = [x for x in am if x[0]][:4], g(S, "night", "count")
    if am and (len(am) >= 2 if q == 1 else num(n3) and n3 >= 3):
        tail = "" if q == 1 else " You were in %s chats that late." % fmt(n3) if q == 2 else " You made %s." % fmt(n3)
        C["3am"] = [K("Your 3am energy" if q == 1 else "Your chats between 1 and 5am" + (" (UTC)" if tz == "(UTC)" else "") if q == 2 else "Between 1 and 5am %s you asked about" % tz), FLEX] + \
            [Txt(t, 72, FG, "bold", 44, 3, right=re.sub(r"^0(\d:)", r"\1", tm) or None) for t, tm in am] + [FLEX, Txt("Nobody makes good decisions at 3am." + tail, 36, DIM, "reg", 0, 3)] + note
    gs = [(ok(g(x, "name")), g(x, "share") if q != 1 and num(g(x, "share")) and 0 <= g(x, "share") <= 100 else None) for x in L.get("genres") or []]
    gs = [x for x in gs if x[0]][:5]; gmax = max([x[1] or 0 for x in gs] + [1])
    if gs:
        C["genres"] = [K("Your top %s genres%s" % ("chat" if q == 2 else "task", guess if q == 1 else "")), FLEX] + \
            [Txt(t, (88 if i == 0 else 66) + (16 if v is None else 0), LIME if i == 0 else FG, "bold", 44, 2, right=v is not None and "%d%%" % v or None, bar=v is not None and v / gmax or None) for i, (t, v) in enumerate(gs)] + \
            [FLEX, Txt("The genre you didn't know you had: %s." % ok(L.get("genre_surprise")) if ok(L.get("genre_surprise")) else "", 38, FG, "reg", 0, 3),
             Txt("" if all(v is None for _, v in gs) else "Shares of the chats seen, sorted by your agent." if q == 2 else "Shares are your agent's rough guess.", 26, DIM, "reg", 24, 2)] + note
    code, why = str(g(S, "type", "code") or L.get("type_code") or "").upper(), L.get("type_why") if isinstance(L.get("type_why"), list) else []
    why = [ok(why[i]) if i < len(why) else None for i in range(4)]
    if re.match(r"^[WS][ND][TC][BE]$", code):
        C["type"] = [K("Your agent type" + (guess or ("" if g(S, "type", "code") else " (our guess)"))), FLEX, Txt(ok(L.get("type_name")) or "Type " + code, 130, lines=2, lh=1.05), FLEX,
                     Grid([(LETTER[c][0], c) for c in code], 4, -1, 170, 260)] + [FLEX] + \
            [Txt("%s \u00b7 %s.%s" % (LETTER[c][0], LETTER[c][1], " " + why[i] if why[i] else ""), 34, FG if why[i] else DIM, "reg", 22, 3) for i, c in enumerate(code)] + [FLEX]
    if ok(L.get("roast")):
        C["roast"] = [K("We asked your agent to be honest"), FLEX, Txt("ROAST", 34, LIME), Txt(ok(L["roast"]), 76, FG, "bold", 16, 9, 1.16)] + \
            ([Txt("TOAST", 34, VIO, "bold", 70), Txt(ok(L["toast"]), 56, FG, "reg", 16, 4)] if ok(L.get("toast")) else []) + [FLEX]
    eras = [(ok(g(x, "months")) or "", ok(g(x, "name"))) for x in L.get("eras") or []]; eras = [x for x in eras if x[1]][:6]
    if len(eras) >= 2: C["eras"] = [K("Your %s, in eras" % ("chats" if cov else year)), FLEX] + sum([[Txt(m.upper(), 30, LIME, "bold", 48, 1), Txt(e, 76, FG, "bold", 8 if m else 48, 2)] for m, e in eras], []) + [FLEX]
    di = [ok(x) for x in L.get("diary") or [] if ok(x)][:3]
    if di: C["diary"] = [K("From your agent's diary"), FLEX] + [Txt("\u201c%s\u201d" % x, 62, FG, "reg", 64, 5, 1.2) for x in di] + [FLEX]
    ti = [ok(x) for x in L.get("titles") or [] if ok(x)][:8]
    if len(ti) >= 3: C["titles"] = [K("Your recent chat titles" if cov else "Your year, in chat titles" if q == 2 else "Your year, in session titles" + guess), FLEX] + [Txt(x, 72, LIME if i % 2 else FG, "bold", 34, 2) for i, x in enumerate(ti)] + [FLEX]
    bk = ok(g(L, "book", "title"))
    if bk: C["book"] = [K("If your %s a book" % ("chats were" if cov else "year were")), FLEX, Txt("A NOVEL", 30, LIME), Txt(bk, 140, FG, "bold", 24, 4, 1.05), Txt(ok(g(L, "book", "blurb")), 40, DIM, "reg", 40, 4), Txt("by you & your agent", 32, VIO, "bold", 40), FLEX]
    tm = [x for x in g(S, "models", "top") or [] if isinstance(x, dict) and ok(x.get("name")) and x["name"] != "others"][:1]
    if q == 2: tl = [("Chats", fmt(big) if num(big) else None), ("Days in a chat", fmt(sum(1 for x in hd if x)) if hd else None), ("Busiest month", MONTHS[mon.index(max(mon))] if mon else None), ("Busiest hour", "%02d:00" % hr.index(max(hr)) if hr else None)]
    else: tl = [(k.title(), fmt(tot[k]) if num(tot.get(k)) and tot[k] else None) for k in ("hours", "prompts")] + [("Top model", tm and tm[0]["name"] + (" \u00b7 %d%%" % tm[0]["share"] if num(tm[0].get("share")) else ""))]
    tl += [("Top genre", gs and gs[0][0]), ("Late-night " + ("chats" if q == 2 else "prompts"), fmt(n3) if num(n3) else None)] + \
        [("Longest streak", "%d days" % S["heat"]["streak"] if q == 0 and num(g(S, "heat", "streak")) and S["heat"]["streak"] > 1 else None)]
    tl = [x for x in tl if x[1]]; tl = tl[:len(tl) - len(tl) % 2]
    if q != 1 and num(big) and len(tl) >= 4:
        C["summary"] = [K("Your chats, wrapped" if cov else "Your %s, wrapped" % year), FLEX, Txt(ok(L.get("type_name")), 96, FG, "bold", 0, 2, 1.05), FLEX, Grid(tl)] + \
            ([Txt("Your %s as a book" % ("chats" if cov else "year"), 26, DIM, "bold", 30), Txt(bk, 48, FG, "bold", 8, 2)] if bk else []) + [FLEX] + note
    keys = [k for k in (["cover", "genres", "3am", "type", "diary", "eras", "titles", "book", "roast"] if q == 1 else ["cover", "hours", "clock", "3am", "genres", "type", "roast"]) if k in C]
    keys += [k for k in (["titles", "book", "eras", "diary"] if q == 2 else ["book", "eras", "diary", "titles"]) if k in C and k not in keys][:max(0, 8 - len(keys))]
    keys = keys[:9 - ("summary" in C)] + ["summary"] * ("summary" in C)
    out = out or os.path.join(next((d for d in ("/mnt/user-data/outputs", "/mnt/data") if os.path.isdir(d)), "."), "agents-wrapped")
    os.makedirs(out, exist_ok=True)
    files = [draw("%02d-%s" % (i + 1, k), C[k], ("AGENTS WRAPPED \u2019%s" % str(year)[-2:], handle), out) for i, k in enumerate(keys)]
    cols = 4 if len(files) in (4, 7, 8) else 3; rows = (len(files) + cols - 1) // cols  # the contact sheet: every card at a glance
    sheet = Image.new("RGB", (cols * 270 + (cols + 1) * 24, rows * 480 + (rows + 1) * 24), BG)
    for i, f in enumerate(files): sheet.paste(Image.open(f).resize((270, 480), Image.LANCZOS), (24 + (i % cols) * 294, 24 + (i // cols) * 504))
    files.insert(0, os.path.join(out, "00-all-cards.png")); sheet.save(files[0], optimize=True)
    with zipfile.ZipFile(os.path.join(out, "agents-wrapped-cards.zip"), "w") as z:
        for f in files: z.write(f, os.path.basename(f))
    files.append(os.path.join(out, "agents-wrapped-cards.zip"))
    try:
        if show and get_ipython():  # noqa: F821 - a notebook sandbox (ChatGPT): show every image in the output
            from IPython.display import Image as IImage, display
            for f in files[:-1]: display(IImage(filename=f))
    except Exception: pass
    print("\n".join(files)); return files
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
link = quick_link(llm, None, "<style>"); print(link)
```

Then draw the cards: run the section C block once, then `cards(link)`. Reply as in step 5, with two changes: the
privacy line becomes "Your Wrapped lives only in these images and this link. There's no server, so nothing was sent to us.",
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
`"via": "answers"` so the cards say "from your answers". No numbers; section P applies. Make the link with the Q code,
draw the cards (section C) and reply as in Q, adding one line: "Turn on memory, or attach a ChatGPT or Claude.ai export, and the next one is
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
    llm.setdefault("genres", GENRES); link = list_link(S, llm, LOOK); print("LINK:", link)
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
`LINK: …` and writes `my-agents-wrapped.json`, and keeps the link in `link`. Then draw the cards: run the section C
block once, then `cards(link)`. If you type the link into your reply, copy it exactly as printed.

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
