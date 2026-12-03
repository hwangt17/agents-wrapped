"""Gemini app (gemini.google.com) export reader: Google Takeout → My Activity → Gemini Apps.

Input: the Takeout zip, its unzipped folder, or the activity file itself. Google's help page
(support.google.com/gemini/answer/16920332) gives the steps but not the format; what's below is
from exports people have posted:

- ``Takeout/My Activity/Gemini Apps/MyActivity.json`` (folder and file names follow the account
  language, so the file is found by its content): one flat JSON array, one entry per turn.
- Each entry: ``header`` ("Gemini Apps"), ``title`` ("Prompted <the prompt>"), ``time`` (ISO
  8601), ``products`` (["Gemini Apps"]), ``safeHtmlItem`` [{``html``: the reply}], and sometimes
  ``attachedFiles``, ``imageFile``, ``titleUrl``. Older exports carry the prompt in ``details``
  ({name: Request, value}) or ``userInteractions``.
- There is no chat id and no model name. Turns are grouped into chats by ``titleUrl`` when it has
  one, otherwise by time: a gap over 30 minutes starts a new chat. Those time-grouped chats are
  flagged ``clustered``, and the one-message-chat card (ghost) leaves them out.
- My Activity's default format is HTML (MyActivity.html). It isn't parsed: the reader stops with a
  message to export again as JSON.
"""

import io
import json
import os
import re
import zipfile
from collections import Counter

from . import common
from .common import parse_ts

SOURCE_KEY = "gemini_export"
TOOL = "Gemini"
GAP = 1800

_SNIFF = re.compile(r'"(?:header|products)"\s*:\s*\[?\s*"[^"]*(?:Gemini|Bard)')
_HTML_SNIFF = re.compile(r"outer-cell|mdl-grid", re.I)
_TAG = re.compile(r"<[^>]+>")
_CHAT = re.compile(r"gemini\.google\.com/app/(?:c/)?([0-9a-zA-Z_-]{8,})")


class HtmlExport(Exception):
    """The activity file is HTML; ask for a JSON export."""


def _candidates(path):
    """(name, opener) for every .json/.html file in a zip, a folder or the file itself."""
    path = os.path.expanduser(path)
    if os.path.isdir(path):
        out = []
        for root, _d, files in os.walk(path):
            for f in files:
                if f.lower().endswith((".json", ".html")):
                    full = os.path.join(root, f)
                    out.append((full, (lambda p=full: open(p, "rb"))))
        return out, None
    if zipfile.is_zipfile(path):
        zf = zipfile.ZipFile(path)
        return [(n, (lambda n=n: zf.open(n))) for n in zf.namelist()
                if n.lower().endswith((".json", ".html"))], zf
    if os.path.isfile(path):
        return [(path, (lambda: open(path, "rb")))], None
    return [], None


def find_activity(path):
    """The opener of the Gemini Apps activity JSON, or None. Raises HtmlExport if only an HTML
    activity file is there."""
    cands, zf = _candidates(path)
    found, html = [], False
    for name, opener in cands:
        try:
            with opener() as fh:
                head = fh.read(65536).decode("utf-8", "replace")
        except (OSError, zipfile.BadZipFile, RuntimeError):
            continue
        if not re.search(r"Gemini|Bard", head):
            continue
        if name.lower().endswith(".json") and _SNIFF.search(head):
            found.append(name)
        elif name.lower().endswith(".html") and _HTML_SNIFF.search(head):
            html = True
    if not found:
        if zf is not None:
            zf.close()
        if html:
            raise HtmlExport("This Gemini export is HTML. Export it again as JSON: in Takeout, under My Activity, "
                             "select Multiple formats and set Activity records to JSON.")
        return None
    found.sort(key=lambda n: (0 if "gemini" in n.lower() else 1, len(n)))
    best = dict(cands)[found[0]]

    def open_text():
        return io.TextIOWrapper(best(), encoding="utf-8", errors="replace")

    def close():
        if zf is not None:
            zf.close()
    return open_text, close


def _is_gemini(e):
    prods = e.get("products") if isinstance(e.get("products"), list) else []
    return any(isinstance(x, str) and re.search(r"Gemini|Bard", x) for x in prods + [e.get("header") or ""])


def _strings(o, out):
    if isinstance(o, str):
        out.append(o)
    elif isinstance(o, list):
        for x in o:
            _strings(x, out)
    elif isinstance(o, dict):
        for x in o.values():
            _strings(x, out)


def _interaction(e, which):
    out = []
    for ui in e.get("userInteractions") or []:
        v = ((ui or {}).get("userInteraction") or {}).get(which) if isinstance(ui, dict) else None
        if isinstance(v, str):
            try:
                v = json.loads(v)
            except ValueError:
                pass
        _strings(v, out)
    return "\n".join(s for s in out if s.strip()).strip()


def _detail(e, name):
    for d in e.get("details") or []:
        if isinstance(d, dict) and d.get("name") == name and isinstance(d.get("value"), str):
            return d["value"].strip()
    return ""


def reply_text(e):
    html = " ".join(x.get("html") for x in e.get("safeHtmlItem") or []
                    if isinstance(x, dict) and isinstance(x.get("html"), str))
    if html:
        return re.sub(r"\s+", " ", _TAG.sub(" ", html)).replace("&nbsp;", " ").replace("&#39;", "'").replace("&quot;", '"').replace("&amp;", "&").strip()
    return _detail(e, "Response") or _interaction(e, "response")


def prefix_of(entries):
    """The leading word(s) Google puts before the prompt ("Prompted "), learned from the entries
    that have a reply, so other account languages work too. None if no prefix is common enough."""
    c = Counter()
    n = 0
    for t in entries:
        m = re.match(r"^(\S+\s)", t)
        n += 1
        if m:
            c[m.group(1)] += 1
    if not c:
        return None
    word, k = c.most_common(1)[0]
    return word if k >= max(2, 0.6 * n) or word == "Prompted " else None


def collect(path, start, end, home):
    found = find_activity(path)
    if not found:
        return None
    open_text, close = found
    src = common.new_source(SOURCE_KEY, TOOL)
    # pass 1: the title prefix (only titles of entries with a reply)
    titles = []
    try:
        fh = open_text()
        for e in common.iter_json_array(fh):
            if isinstance(e, dict) and _is_gemini(e) and isinstance(e.get("title"), str) and reply_text(e):
                titles.append(e["title"][:40])
        fh.close()
        pre = "Prompted " if any(t.startswith("Prompted ") for t in titles) else prefix_of(titles)
        del titles
        # pass 2: the turns
        turns = []
        entries = 0
        fh = open_text()
        for e in common.iter_json_array(fh):
            if not isinstance(e, dict) or not _is_gemini(e):
                continue
            entries += 1
            ts = parse_ts(e.get("time"))
            if ts is None or not (start <= ts < end):
                continue
            title = e.get("title") if isinstance(e.get("title"), str) else ""
            reply = reply_text(e)
            text = _detail(e, "Request") or _interaction(e, "request")
            if not text:
                if pre and title.startswith(pre):
                    text = title[len(pre):].strip()
                elif reply and title:
                    text = title.strip()
                else:
                    continue       # "Used Gemini Apps", feedback, Gems: not a prompt
            files = len(e.get("attachedFiles") or []) + (1 if e.get("imageFile") else 0)
            m = _CHAT.search(e.get("titleUrl") or "")
            turns.append((ts, text, files, reply, m.group(1) if m else None))
        fh.close()
    finally:
        close()
    turns.sort(key=lambda x: x[0])
    groups = {}
    n_clusters, last_ts, cur = 0, None, None
    for ts, text, files, reply, chat in turns:
        if chat:
            key = "geminiapp:c:%s" % chat
        else:
            if last_ts is None or ts - last_ts > GAP:
                n_clusters += 1
                cur = "geminiapp:t:%d" % n_clusters
            last_ts = ts
            key = cur
        groups.setdefault(key, []).append((ts, text, files, reply))
    for key, items in groups.items():
        act = common.Activity()
        for ts, text, files, reply in items:
            act.add(ts)
            src["prompts"].append({"ts": ts, "text": text, "session": key, "project": None,
                                   "pasted": 1 if files else 0, "images": files, "cmd": False})
            if reply:
                common.count_phrases(src, reply)
        act.finish()
        src["sessions"][key] = {"first": act.first, "last": act.last, "active": act.active,
                                "spans": act.spans, "prompts": len(items), "title": None,
                                "project": None, "transcript": True,
                                "last_turn": (items[-1][0], None), "clustered": key.startswith("geminiapp:t:")}
    src["coverage"]["conversations"] = len(groups)
    src["coverage"]["entries"] = entries
    return src
