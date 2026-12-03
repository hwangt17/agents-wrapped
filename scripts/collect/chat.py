"""Chat edition: a ChatGPT or Claude.ai export -> stats.json, and stats + llm -> one link.

Bundled into chat/wrapped_chat.py by scripts/make_chat_script.py. Usage (from that file):

  python3 wrapped_chat.py export.zip --stats-out stats.json --digest-out digest.json [--tz Europe/Paris]
  python3 wrapped_chat.py --stats stats.json --llm llm.json --pack my-agents-wrapped.json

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


def public_stats(stats):
    """The whitelist that goes into the link (PUBLIC): no free text, nulls dropped, heat as one array."""
    s = {}
    for k, subs in PUBLIC.items():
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


def pack(stats, llm, public=True):
    """{"v":1,"s":..,"l":..} -> base64url(deflate-raw(compact JSON)), no padding."""
    payload = {"v": 1, "s": public_stats(stats) if public else stats, "l": _strip_nulls(llm or {})}
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    data = c.compress(raw) + c.flush()
    return payload, base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


# Quick edition (no export yet): the llm fields that need no stats. No numbers anywhere.
QUICK_LLM = ("handle", "genres", "genre_surprise", "three_am", "type_name", "type_code", "diary", "eras", "titles", "book",
             "roast", "toast")


def quick_llm(llm):
    """Only the quick fields; drop shares, times, counts and any text with a digit in it."""
    def nod(v):
        if isinstance(v, str):
            return None if re.search(r"\d", v) else v
        if isinstance(v, list):
            return [x for x in (nod(x) for x in v) if x not in (None, {}, [])]
        if isinstance(v, dict):
            o = {k: nod(x) for k, x in v.items() if k not in ("share", "time", "n")}
            return {k: x for k, x in o.items() if x not in (None, {}, [])}
        return None
    out = {k: nod(llm[k]) for k in QUICK_LLM if k in (llm or {})}
    return {k: v for k, v in out.items() if v not in (None, {}, [])}


def quick_link(llm, year, base=BASE, look=None):
    payload = {"v": 1, "q": 1, "s": {"year": int(year)}, "l": quick_llm(llm)}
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
    if a.quick:
        payload, url = quick_link(_load(a.llm) if a.llm else {}, a.year, a.base, a.look)
        if a.pack:
            _write(a.pack, payload, indent=None)
        print("QUICK LINK (%d characters):" % len(url))
        print(url)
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
    elif not a.export:
        ap.print_help()
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
