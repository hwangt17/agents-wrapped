"""Chat edition: a ChatGPT or Claude.ai export -> stats.json, and stats + llm -> one link.

Bundled into chat/wrapped_chat.py by scripts/make_chat_script.py. Usage (from that file):

  python3 wrapped_chat.py export.zip --stats-out stats.json --digest-out digest.json [--tz Europe/Paris]
  python3 wrapped_chat.py --stats stats.json --llm llm.json --pack my-agents-wrapped.json --cards

--cards also draws the cards as PNG images to show in the chat (chat_cards.py, needs Pillow).
The link is https://agents-wrapped.vercel.app/#v1.<data>, where <data> is the compact JSON
{"v":1,"s":stats,"l":llm}, deflate-raw compressed and base64url encoded without padding.
"""

import argparse
import base64
import datetime
import json
import os
import re
import sys
import time
import zlib

# templates/cards.css styles; the page reads ?look= (web/app.js keeps the same list)
LOOKS = ["glow", "recap", "poster", "term", "edit", "b-claude", "b-chatgpt", "b-codex", "b-gemini", "b-grok"]
BASE = "https://agents-wrapped.vercel.app/"

# What chat data can't tell: Claude Code features, the agent army, the rig.
CHAT_NULL = ("level", "army", "rig", "skills", "mcp", "limits", "receipt", "wasted", "trust",
             "patience", "esc", "rage", "voice", "accounts", "context", "projects")

# The stats that may go into a link: key -> the sub-keys allowed (None = the whole value). Only counts,
# dates, times and fixed labels (tool names, model families, catchphrase labels, language codes) are on it.
# Anything that can carry the person's own words is not: words, project/skill/MCP names, prompt snippets.
# The cards that need text get it from llm.json, which the agent wrote and vetted.
PUBLIC = {
    "year": None, "range": None, "tools": None, "clock": None, "paste": None, "counters": None,
    "lazy": None, "phrases": None, "type": None, "place": None,
    "first": ("time", "date", "tool"),
    "totals": ("hours", "prompts", "sessions", "hours_by_month"),
    "heat": ("days", "streak", "streak_end", "longest_break", "longest_session"),
    "night": ("count", "by_hour"),
    "models": ("top", "switches", "switches_after_midnight", "after_midnight_to"),
    "ghost": ("count", "longest_wait_days"),
    "hits": ("longest_words",),
    "lang": ("primary", "secondary", "works", "breaks", "by_state"),
    "caught": ("count",),
}

# Kept for the tests: text fields that must never be in a link.
RAW_TEXT = (("first", "text"), ("first", "project"), ("night", "items"), ("ghost", "top"),
            ("esc", "after"), ("hits", "top"), ("hits", "shortest"), ("caught", "top"),
            ("voice", "sample"), ("lang", "sample_secondary"))


# Common abbreviations people type for their zone. Most aren't valid zone names, and an unknown name
# silently becomes UTC, so they are mapped to the zone they usually mean.
TZ_ABBR = {
    "KST": "Asia/Seoul", "JST": "Asia/Tokyo", "HKT": "Asia/Hong_Kong", "SGT": "Asia/Singapore",
    "IST": "Asia/Kolkata", "CST": "America/Chicago", "CDT": "America/Chicago", "EST": "America/New_York",
    "EDT": "America/New_York", "MST": "America/Denver", "MDT": "America/Denver",
    "PST": "America/Los_Angeles", "PDT": "America/Los_Angeles", "AKST": "America/Anchorage",
    "HST": "Pacific/Honolulu", "BST": "Europe/London", "CET": "Europe/Paris", "CEST": "Europe/Paris",
    "EET": "Europe/Athens", "EEST": "Europe/Athens", "WET": "Europe/Lisbon", "MSK": "Europe/Moscow",
    "AEST": "Australia/Sydney", "AEDT": "Australia/Sydney", "AWST": "Australia/Perth",
    "NZST": "Pacific/Auckland", "NZDT": "Pacific/Auckland", "BRT": "America/Sao_Paulo",
}


def _zone_ok(name):
    try:
        import zoneinfo
    except ImportError:          # Python < 3.9: trust the name
        return True
    try:
        zoneinfo.ZoneInfo(name)
        return True
    except Exception:
        return False


def set_tz(tz):
    """Use the person's time zone: an IANA name (Europe/Paris), a common abbreviation (KST) or an
    offset (+09:00, -5). Returns the label for cards that show times: None when the time zone is the
    person's own, "UTC" when none was given or the name was not recognised (with a warning)."""
    name = (tz or "").strip()
    label = None
    m = re.match(r"^(?:UTC|GMT)?\s*([+-])(\d{1,2})(?::?(\d{2}))?$", name, re.I)
    if not name:
        os.environ["TZ"] = "UTC"
        label = "UTC"
    elif m:
        # POSIX TZ strings count the other way: UTC+9 is "XXX-9".
        sign = "-" if m.group(1) == "+" else "+"
        os.environ["TZ"] = "AW%s%s:%s" % (sign, m.group(2), m.group(3) or "00")
    elif name.upper() in ("UTC", "GMT", "Z"):
        os.environ["TZ"] = "UTC"
    else:
        zone = TZ_ABBR.get(name.upper(), name)
        if _zone_ok(zone):
            os.environ["TZ"] = zone
        else:
            sys.stderr.write("\n*** WARNING: unknown time zone %r. Using UTC: the clock, 3am and first-prompt "
                             "cards will say (UTC). Pass an IANA name like Europe/Paris or an offset like "
                             "+09:00. ***\n\n" % name)
            os.environ["TZ"] = "UTC"
            label = "UTC"
    if hasattr(time, "tzset"):
        time.tzset()
    return label


def default_year(today=None):
    """This year, or last year in the first half of January (when this year has barely started)."""
    d = today or datetime.date.today()
    return d.year - 1 if (d.month == 1 and d.day <= 15) else d.year


def detect(path, common):
    """'chatgpt', 'claude' or None, from the first conversation in conversations.json."""
    fh, close = common.open_export(path)
    if fh is None:
        return None
    try:
        for conv in common.iter_json_array(fh):
            if isinstance(conv, dict):
                if "mapping" in conv:
                    return "chatgpt"
                if "chat_messages" in conv:
                    return "claude"
            return None
    finally:
        close()
    return None


def collect_export(path, year, tz=None):
    """Read one export. Returns (stats, digest, kind)."""
    from . import chatgpt_export, claude_export, common, metrics
    tz_label = set_tz(tz)
    kind = detect(path, common)
    if kind is None:
        raise SystemExit("No conversations.json from ChatGPT or Claude.ai found in %s" % path)
    start = time.mktime((year, 1, 1, 0, 0, 0, 0, 0, -1))
    end = time.mktime((year + 1, 1, 1, 0, 0, 0, 0, 0, -1))
    now = min(time.time(), end - 1)
    reader = chatgpt_export if kind == "chatgpt" else claude_export
    src = reader.collect(path, start, end, "/nonexistent-home")
    stats, digest = metrics.build([src] if src else [], year, start, end, now, None, [])
    for k in CHAT_NULL:
        if k in stats:
            stats[k] = None
    if tz_label and isinstance(stats.get("range"), dict):
        stats["range"]["tz"] = tz_label   # the cards say "(UTC)" instead of "local time"
    if stats.get("sources") is not None:
        stats["sources"]["notes"] = ["chat edition: %s export, time zone %s" % (kind, time.strftime("%z"))]
    return stats, digest, kind


def _strip_nulls(o):
    if isinstance(o, dict):
        return {k: _strip_nulls(v) for k, v in o.items() if v is not None}
    if isinstance(o, list):
        return [_strip_nulls(v) for v in o]
    return o


def public_stats(stats, whitelist=None):
    """The whitelist that goes into the link (PUBLIC, or LIST_PUBLIC for the chat-list edition): no free text,
    nulls dropped, heat as one array."""
    s = {}
    for k, subs in (whitelist or PUBLIC).items():
        v = stats.get(k)
        if v is None:
            continue
        if subs is not None:
            if not isinstance(v, dict):
                continue
            v = {f: v[f] for f in subs if v.get(f) is not None}
        s[k] = json.loads(json.dumps(v))
    h = s.get("heat")
    if isinstance(h, dict) and isinstance(h.get("days"), dict):
        days = sorted(d for d in h["days"] if re.match(r"^\d{4}-\d{2}-\d{2}$", d))
        if days:
            d0 = datetime.date(*map(int, days[0].split("-")))
            d1 = datetime.date(*map(int, days[-1].split("-")))
            n = [h["days"].get((d0 + datetime.timedelta(i)).isoformat(), 0) or 0 for i in range((d1 - d0).days + 1)]
            h["d"] = [days[0], n]
        h.pop("days", None)
    return _strip_nulls(s)


def expand_heat(s):
    """Inverse of the heat compaction (the web page does the same in JS)."""
    h = s.get("heat")
    if isinstance(h, dict) and isinstance(h.get("d"), list) and len(h["d"]) == 2:
        d0 = datetime.date(*map(int, h["d"][0].split("-")))
        h["days"] = {(d0 + datetime.timedelta(i)).isoformat(): v for i, v in enumerate(h["d"][1]) if v}
        del h["d"]
    return s


# llm.songs: the soundtrack the agent picked for the page (it looks each one up on iTunes and falls back to its fixed
# songs). Up to 4 entries {"part", "title", "artist"}, one per part of the story; title and artist 1-60 characters
# after trimming; a bad or repeated entry is dropped. The same rule in every edition (song titles may hold digits).
SONG_PARTS = ("open", "stack", "habits", "end")


def songs(v):
    out = {}
    for x in v if isinstance(v, list) else []:
        if not isinstance(x, dict) or x.get("part") not in SONG_PARTS:
            continue
        t, a = [x.get(k).strip() if isinstance(x.get(k), str) else "" for k in ("title", "artist")]
        if 0 < len(t) <= 60 and 0 < len(a) <= 60:
            out.setdefault(x["part"], {"part": x["part"], "title": t, "artist": a})
    return list(out.values())


def _with_songs(l, llm):
    """l without songs, plus the valid songs from llm (none: no key)."""
    l = {k: v for k, v in l.items() if k != "songs"}
    sg = songs((llm or {}).get("songs"))
    if sg:
        l["songs"] = sg
    return l


def pack(stats, llm, public=True):
    """{"v":1,"s":..,"l":..} -> base64url(deflate-raw(compact JSON)), no padding."""
    payload = {"v": 1, "s": public_stats(stats) if public else stats, "l": _with_songs(_strip_nulls(llm or {}), llm)}
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    data = c.compress(raw) + c.flush()
    return payload, base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


# Quick edition (no export yet): the llm fields that need no stats. No numbers anywhere.
QUICK_LLM = ("handle", "genres", "genre_surprise", "three_am", "type_name", "type_code", "type_why", "diary", "eras", "titles", "book",
             "roast", "toast", "via", "app", "x_posts", "songs")  # via "answers": the interview edition (CHAT.md section I);
# app "grok": made in Grok or Grok Bot, whose export the chat edition can't read (no "attach your export" lines)


def _nod(v):
    """The quick edition's text rule: no numbers. Drops shares, times, counts and any text with a digit in it."""
    if isinstance(v, str):
        return None if re.search(r"\d", v) else v
    if isinstance(v, list):
        return [x for x in (_nod(x) for x in v) if x not in (None, {}, [])]
    if isinstance(v, dict):
        o = {k: _nod(x) for k, x in v.items() if k not in ("share", "time", "n")}
        return {k: x for k, x in o.items() if x not in (None, {}, [])}
    return None


def _why(v):
    """type_why: one short line per letter of type_code, in order. A line with a digit becomes "" so the rest keep
    their letter; nothing at all when every line is empty."""
    out = [x.strip() if isinstance(x, str) and not re.search(r"\d", x) else "" for x in (v if isinstance(v, list) else [])[:4]]
    return out if any(out) else None


def quick_llm(llm):
    """Only the quick fields; drop shares, times, counts and any text with a digit in it (songs: their own rule)."""
    out = {k: _why(llm[k]) if k == "type_why" else _nod(llm[k]) for k in QUICK_LLM if k in (llm or {})}
    return _with_songs({k: v for k, v in out.items() if v not in (None, {}, [], "")}, llm)


def quick_link(llm, year, base=BASE, look=None):
    payload = {"v": 1, "q": 1, "s": {"year": int(year)}, "l": quick_llm(llm)}
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    data = base64.urlsafe_b64encode(c.compress(raw) + c.flush()).decode("ascii").rstrip("=")
    q = "?look=" + look if look and look != "glow" and look in LOOKS else ""
    return payload, base + q + "#v1." + data


# Chat-list edition (no export; chat/CHAT.md section L). Claude.ai: the agent pages through recent_chats and
# records, per chat, [uuid, updated_at, title, genre tag]; every count is by LAST-ACTIVE time (updated_at), as the
# chat list has no created time. ChatGPT: the agent copies the recent chats its own context shows (about 40) as
# ["", compact local time like 20261204T11:23 or 20261120T13, title, genre tag]; no ids, not sorted, may repeat.
# Link: {"v":1,"q":2,"src":"claude"|"chatgpt","s":list stats,"l":list llm}; no src means claude (older links).
# The stats that may go into a q:2 link: counts, dates and fixed labels only, never a title.
LIST_PUBLIC = {
    "year": None,
    "range": ("from", "to", "days", "tz", "since"),   # since: set when the call budget ran out (partial coverage)
    "totals": ("chats", "chats_by_month"),
    "clock": ("buckets", "hourly", "peak"),
    "heat": ("days", "streak", "streak_end", "longest_break"),   # streak is a lower bound, the break an upper bound
    "night": ("count", "by_hour"),
    "place": ("kind",),
}
# The llm fields of a q:2 link. Text keeps the quick edition's rule (any text with a digit is dropped); the only
# numbers are the counted ones: genres[].share (0-100) and three_am[].time (HH:MM, the real last-active time).
LIST_LLM = ("handle", "genres", "genre_surprise", "three_am", "type_name", "type_code", "type_why", "diary", "eras", "titles", "book",
            "roast", "toast", "place_why", "songs")
LIST_FOOTNOTE = "From your Claude.ai chat list (chats in Projects not included)"
LIST_SRC = ("claude", "chatgpt")   # where the chat list came from; the first is the default
LIST_FOOTNOTES = {"claude": LIST_FOOTNOTE, "chatgpt": "From your recent ChatGPT history (the last chats ChatGPT shows)"}
_HHMM = re.compile(r"^(?:[01]?\d|2[0-3]):[0-5]\d$")
_DOW = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def list_llm(llm):
    """The q:2 llm allowlist: the quick rule for every text, plus genre shares and real 3am times."""
    llm = llm or {}
    out = {k: _why(llm[k]) if k == "type_why" else _nod(llm[k]) for k in LIST_LLM if k in llm and k not in ("genres", "three_am")}
    g = []
    for x in llm.get("genres") or []:
        if isinstance(x, dict) and isinstance(x.get("name"), str) and x["name"].strip() and not re.search(r"\d", x["name"]):
            y = {"name": x["name"]}
            if _num(x.get("share")) and 0 <= x["share"] <= 100:
                y["share"] = x["share"]
            g.append(y)
    t = []
    for x in llm.get("three_am") or []:
        x = {"text": x} if isinstance(x, str) else x
        if isinstance(x, dict) and isinstance(x.get("text"), str) and x["text"].strip() and not re.search(r"\d", x["text"]):
            y = {"text": x["text"]}
            if isinstance(x.get("time"), str) and _HHMM.match(x["time"]):
                y["time"] = x["time"]
            t.append(y)
    out["genres"], out["three_am"] = g, t
    return _with_songs({k: v for k, v in out.items() if v not in (None, {}, [], "")}, llm)


# ChatGPT's compact local times: 20261204T11:23, 20261204T1123 or 20261120T13 (hour only). No zone: already local.
_COMPACT = re.compile(r"^(\d{4})-?(\d{2})-?(\d{2})[T ](\d{1,2})(?::?(\d{2}))?(?::?(\d{2}))?$")


def _ts(v):
    """A timestamp -> epoch seconds. ISO with an offset is converted; times with no zone are local (set_tz)."""
    v = str(v).strip()
    m = _COMPACT.match(v)
    try:
        if m:
            return time.mktime(datetime.datetime(*[int(x or 0) for x in m.groups()]).timetuple())
        return datetime.datetime.fromisoformat(v.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _shares(c):
    """Whole-number shares that add up to 100 (largest remainders), as in CHAT.md path B."""
    t = float(sum(c))
    raw = [100.0 * x / t if t else 0 for x in c]
    out = [int(r) for r in raw]
    for i in sorted(range(len(c)), key=lambda i: raw[i] - out[i], reverse=True)[:(100 - sum(out)) if t else 0]:
        out[i] += 1
    return out


def read_chatlist(path):
    """The rows the agent recorded: one JSON array [uuid, updated_at, title, genre] (or an object) per line."""
    rows = []
    with open(path, encoding="utf-8") as fh:
        for ln in fh:
            ln = ln.strip()
            if not ln:
                continue
            r = json.loads(ln)
            if isinstance(r, dict):
                r = [str(r.get("uuid") or r.get("url") or "").rsplit("/", 1)[-1], r.get("updated_at"), r.get("title") or "", r.get("genre") or ""]
            rows.append((list(r) + ["", "", "", ""])[:4])
    return rows


def _list_rows(rows):
    """Unique rows: the first copy of each uuid wins (page edges never overlap, but a re-read page could). Rows with
    no uuid (ChatGPT) are duplicates when the time and the title are exactly the same."""
    seen, out = set(), []
    for r in rows:
        uid, t, title = str(r[0] or ""), _ts(r[1]), str(r[2] or "")
        key = uid or (str(r[1]).strip(), title)
        if t is None or key in seen:
            continue
        seen.add(key)
        out.append((uid, t, title, str(r[3] or "").strip()))
    return out


def _src(src):
    return src if src in LIST_SRC else LIST_SRC[0]


def list_stats(rows, year, tz=None, end=False, today=None, src="claude"):
    """Chat-list rows -> the q:2 stats. end=True when recent_chats said "No recent conversations found."; the list is
    also complete when a recorded chat is older than 1 January. Otherwise range.since marks how far back it reaches.
    src="chatgpt": the list is always the most recent window (range.since always set), and its times are already
    local, so no city means no "(UTC)" label either."""
    chatgpt = _src(src) == "chatgpt"
    label = set_tz(tz)
    if chatgpt and label == "UTC" and not (tz or "").strip():
        label = None
    lt = time.localtime
    start = time.mktime((year, 1, 1, 0, 0, 0, 0, 0, -1))
    stop = time.mktime((year + 1, 1, 1, 0, 0, 0, 0, 0, -1))
    U = _list_rows(rows)
    complete = not chatgpt and (bool(end) or any(t < start for _, t, _, _ in U))
    T = sorted(t for _, t, _, _ in U if start <= t < stop)
    S = {"year": year}
    if not T:
        return S
    f = datetime.date.fromtimestamp(T[0])
    e = max(min(today or datetime.date.today(), datetime.date(year, 12, 31)), datetime.date.fromtimestamp(T[-1]))
    S["range"] = {"from": f.isoformat(), "to": e.isoformat(), "days": (e - f).days + 1}
    if label:
        S["range"]["tz"] = label
    if not complete:
        S["range"]["since"] = f.isoformat()
    month, hourly, dow, days, nb = [0] * 12, [0] * 24, [0] * 7, {}, [0] * 4
    for t in T:
        x = lt(t)
        month[x.tm_mon - 1] += 1
        hourly[x.tm_hour] += 1
        dow[x.tm_wday] += 1
        d = time.strftime("%Y-%m-%d", x)
        days[d] = days.get(d, 0) + 1
        if 1 <= x.tm_hour <= 4:
            nb[x.tm_hour - 1] += 1
    S["totals"] = {"chats": len(T), "chats_by_month": month}
    sh = _shares([sum(hourly[6:12]), sum(hourly[12:18]), sum(hourly[18:24]), sum(hourly[0:6])])
    buckets = dict(zip(["6-12", "12-18", "18-24", "0-6"], sh))
    S["clock"] = {"buckets": buckets, "hourly": hourly, "peak": {"dow": _DOW[dow.index(max(dow))], "hour": hourly.index(max(hourly))}}
    ds = sorted(datetime.date.fromisoformat(d) for d in days)
    best = run = 1
    bend, brk = ds[0], 0
    for a, b in zip(ds, ds[1:]):
        gap = (b - a).days
        run = run + 1 if gap == 1 else 1
        brk = brk if gap == 1 else max(brk, gap - 1)
        if run > best:
            best, bend = run, b
    S["heat"] = {"days": dict(sorted(days.items())), "streak": best, "streak_end": bend.isoformat(), "longest_break": brk}
    S["night"] = {"count": sum(nb), "by_hour": nb}
    kinds = {"0-6": "kitchen-night", "6-12": "office-morning", "12-18": "desk-day", "18-24": "couch-evening"}
    S["place"] = {"kind": kinds[max(["6-12", "12-18", "18-24", "0-6"], key=lambda k: buckets[k])]}
    return S


def list_genres(rows, year, top=5):
    """Genre shares counted over the chats seen this year that the agent tagged (set_tz must already be set)."""
    start = time.mktime((year, 1, 1, 0, 0, 0, 0, 0, -1))
    stop = time.mktime((year + 1, 1, 1, 0, 0, 0, 0, 0, -1))
    tags = [g for _, t, _, g in sorted(_list_rows(rows), key=lambda x: x[1]) if start <= t < stop and g and not re.search(r"\d", g)]
    if not tags:
        return []
    count = {}
    for g in tags:
        count[g] = count.get(g, 0) + 1
    names = sorted(count, key=lambda k: (-count[k], tags.index(k)))
    sh = _shares([count[k] for k in names])
    return [{"name": k, "share": s} for k, s in zip(names, sh)][:top]


def coverage_label(stats):
    """What the counted cards cover when the call budget ran out ("Your last 200 chats, since 3 Jun"), else None."""
    r, n = stats.get("range") or {}, (stats.get("totals") or {}).get("chats")
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", str(r.get("since") or ""))
    if not m or not _num(n) or n <= 0:
        return None
    mon = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[int(m.group(2)) - 1]
    return "Your last %d chat%s, since %d %s" % (n, "" if n == 1 else "s", int(m.group(3)), mon)


def list_link(stats, llm, base=BASE, look=None, src="claude"):
    payload = {"v": 1, "q": 2, "src": _src(src), "s": public_stats(stats, LIST_PUBLIC), "l": list_llm(llm)}
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    data = base64.urlsafe_b64encode(c.compress(raw) + c.flush()).decode("ascii").rstrip("=")
    q = "?look=" + look if look and look != "glow" and look in LOOKS else ""
    return payload, base + q + "#v1." + data


def unpack(data):
    data = data.split("#v1.", 1)[-1]
    raw = zlib.decompress(base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)), -15)
    return json.loads(raw.decode("utf-8"))


def link(stats, llm, base=BASE, look=None):
    payload, data = pack(stats, llm)
    q = "?look=" + look if look and look != "glow" and look in LOOKS else ""
    return payload, base + q + "#v1." + data


def _load(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def _write(p, obj, indent=1):
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=indent, separators=None if indent else (",", ":"))
        fh.write("\n")


def _hero(a, stats, src=None):
    """--hero: the first look, the summary card from the counted stats, before the llm fields exist."""
    if a.hero is not None:
        from . import chat_cards
        print("FIRST LOOK:")
        chat_cards.hero(stats, src, out=a.hero or None, display=False)


def _cards(a, payload):
    """--cards: the in-chat card images, drawn from the same payload as the link."""
    if a.cards is not None:
        from . import chat_cards
        print("CARDS:")
        chat_cards.cards(json.loads(json.dumps(payload)), out=a.cards or None, display=False)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Agents Wrapped, chat edition: export -> stats; stats + llm -> link.")
    ap.add_argument("export", nargs="?", help="ChatGPT or Claude.ai export zip (or its folder, or conversations.json)")
    ap.add_argument("--stats-out", help="write stats.json here")
    ap.add_argument("--digest-out", help="write digest.json (redacted samples, for you to read) here")
    ap.add_argument("--year", type=int, default=default_year(),
                    help="default: this year (last year until 15 January)")
    ap.add_argument("--tz", help="the person's time zone, e.g. America/New_York, KST or -05:00 "
                                 "(default: UTC, and the cards say so)")
    ap.add_argument("--stats", help="stats.json to pack")
    ap.add_argument("--llm", help="llm.json to pack")
    ap.add_argument("--pack", help="also write the payload here (my-agents-wrapped.json)")
    ap.add_argument("--look", choices=LOOKS, help="the style they picked (glow is the default)")
    ap.add_argument("--quick", action="store_true", help="quick edition: a link from --llm alone, no export")
    ap.add_argument("--list", help="chat-list edition: the chat list rows the agent recorded (JSON lines)")
    ap.add_argument("--end", action="store_true", help="with --list: recent_chats said there are no older chats")
    ap.add_argument("--src", choices=LIST_SRC, default=LIST_SRC[0],
                    help="with --list: where the list came from (claude: recent_chats; chatgpt: the recent chats ChatGPT shows)")
    ap.add_argument("--cards", nargs="?", const="", metavar="DIR",
                    help="also draw the cards as PNG images, a contact sheet and a zip (needs Pillow; default folder: /mnt/user-data/outputs/agents-wrapped, /mnt/data/agents-wrapped or ./agents-wrapped)")
    ap.add_argument("--hero", nargs="?", const="", metavar="DIR",
                    help="with an export or --list: also draw the first look (the summary card from the counts; needs Pillow)")
    ap.add_argument("--base", default=BASE)
    a = ap.parse_args(argv)
    stats = None
    if a.export:
        stats, digest, kind = collect_export(a.export, a.year, a.tz)
        if a.stats_out:
            _write(a.stats_out, stats)
        if a.digest_out:
            _write(a.digest_out, digest)
        t = stats.get("totals") or {}
        nulls = [k for k in PUBLIC if stats.get(k) is None]
        print("%s export, %d: %s prompts in %s conversations, time zone %s" % (
            "ChatGPT" if kind == "chatgpt" else "Claude.ai", a.year, t.get("prompts", 0), t.get("sessions", 0), time.strftime("%z")))
        print("no data for: " + ", ".join(nulls))
        if a.stats_out:
            print("wrote " + a.stats_out + (" and " + a.digest_out if a.digest_out else ""))
        _hero(a, stats)
    if a.list:
        rows = read_chatlist(a.list)
        stats = list_stats(rows, a.year, a.tz, a.end, src=a.src)
        llm = _load(a.llm) if a.llm else {}
        if "genres" not in llm:
            llm["genres"] = list_genres(rows, a.year)
        if a.stats_out:
            _write(a.stats_out, stats)
        t = stats.get("totals") or {}
        print("chat list, %d: %d chats by last activity, time zone %s%s" % (
            a.year, t.get("chats", 0), time.strftime("%z"), "; " + coverage_label(stats) if coverage_label(stats) else ""))
        _hero(a, stats, a.src)
        payload, url = list_link(stats, llm, a.base, a.look, a.src)
        if a.pack:
            _write(a.pack, payload, indent=None)
        print("LIST LINK (%d characters):" % len(url))
        print(url)
        _cards(a, payload)
        return 0
    if a.quick:
        payload, url = quick_link(_load(a.llm) if a.llm else {}, a.year, a.base, a.look)
        if a.pack:
            _write(a.pack, payload, indent=None)
        print("QUICK LINK (%d characters):" % len(url))
        print(url)
        _cards(a, payload)
        return 0
    if a.stats or (stats is not None and a.llm):
        stats = _load(a.stats) if a.stats else stats
        llm = _load(a.llm) if a.llm else {}
        payload, url = link(stats, llm, a.base, a.look)
        if a.pack:
            _write(a.pack, payload, indent=None)
        print("LINK (%d characters):" % len(url))
        print(url)
        if a.pack:
            print("payload file: " + a.pack)
        _cards(a, payload)
    elif not a.export:
        ap.print_help()
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
