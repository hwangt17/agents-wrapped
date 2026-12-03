"""Shared helpers: time parsing, session activity, JSON streaming, names."""

import calendar
import codecs
import io
import json
import os
import re
import zipfile
from collections import Counter

# A gap between two events counts toward active time up to this many seconds.
GAP_CAP = 300

# Assistant catchphrases counted in assistant text. Pattern -> display text.
PHRASES = [
    (r"you(?:'|’)re absolutely right", "You're absolutely right"),
    (r"you(?:'|’)re right", "You're right"),
    (r"great question", "Great question"),
    (r"good catch", "Good catch"),
    (r"i apologi[sz]e for the confusion", "I apologize for the confusion"),
    (r"let me check", "Let me check"),
    (r"let me (?:take a )?look", "Let me look"),
    (r"i see the (?:issue|problem)", "I see the issue"),
    (r"now i understand", "Now I understand"),
    (r"perfect!", "Perfect!"),
    (r"excellent!", "Excellent!"),
    (r"you(?:'|’)re correct", "You're correct"),
    (r"i(?:'|’)ll help you", "I'll help you"),
    (r"should (?:now )?work", "should work now"),
]
PHRASE_RX = [(re.compile(p, re.I), label) for p, label in PHRASES]

LIMIT_RX = re.compile(
    r"usage limit reached|hit your (?:\w+ )?limit|limit reached\s*[∙·•|]|"
    r"rate limit(?:ed)? .*resets|out of (?:extra )?usage", re.I)

BARE_COMMAND_RX = re.compile(r"^\s*[/!][\w:.\-]+\s*$")


def parse_ts(value):
    """Parse an ISO-8601 string, epoch seconds or epoch ms into epoch seconds.

    Python 3.9's fromisoformat rejects the "Z" suffix, so this is manual.
    Returns None when the value can't be read.
    """
    if value is None:
        return None
    if isinstance(value, (int, float)):
        v = float(value)
        if v > 1e12:  # milliseconds
            v /= 1000.0
        return v if v > 0 else None
    if not isinstance(value, str) or len(value) < 19:
        return None
    s = value.strip()
    try:
        year, mon, day = int(s[0:4]), int(s[5:7]), int(s[8:10])
        hh, mm, ss = int(s[11:13]), int(s[14:16]), int(s[17:19])
    except ValueError:
        return None
    rest = s[19:]
    frac = 0.0
    if rest.startswith("."):
        i = 1
        while i < len(rest) and rest[i].isdigit():
            i += 1
        digits = rest[1:i]
        if digits:
            frac = int(digits) / (10 ** len(digits))
        rest = rest[i:]
    offset = 0
    if rest and rest[0] in "+-" and len(rest) >= 3:
        try:
            sign = 1 if rest[0] == "+" else -1
            body = rest[1:].replace(":", "")
            offset = sign * (int(body[0:2]) * 3600 + int(body[2:4] or 0) * 60)
        except ValueError:
            offset = 0
    try:
        base = calendar.timegm((year, mon, day, hh, mm, ss, 0, 0, 0))
    except (ValueError, OverflowError):
        return None
    return base + frac - offset


class Activity(object):
    """Active time of one session from its event timestamps.

    Each gap between consecutive events counts, capped at GAP_CAP seconds.
    Stretches with no gap longer than GAP_CAP become spans, used to find
    sessions that ran at the same time.
    """

    __slots__ = ("first", "last", "active", "spans", "_start")

    def __init__(self):
        self.first = None
        self.last = None
        self.active = 0.0
        self.spans = []
        self._start = None

    def add(self, ts):
        if ts is None:
            return
        if self.first is None:
            self.first = self.last = self._start = ts
            return
        gap = ts - self.last
        if gap < 0:
            if ts < self.first:
                self.first = ts
            return
        if gap > GAP_CAP:
            self.spans.append((self._start, self.last))
            self._start = ts
        self.active += min(gap, GAP_CAP)
        self.last = ts

    def finish(self):
        if self._start is not None:
            self.spans.append((self._start, self.last))
            self._start = None
        return self


def new_source(key, tool):
    """Empty container every reader fills in. metrics.py reads these keys."""
    return {
        "key": key,
        "tool": tool,
        # typed prompts: {ts, text, session, project, pasted, images, cmd}
        "prompts": [],
        # session key -> {first, last, active, spans, prompts, title, project}
        "sessions": {},
        # transcript turns: {ts, session, mode, interrupted, last, cost, wait, text}
        "turns": [],
        # interrupts: {ts, secs, next}
        "interrupts": [],
        "replies": Counter(),        # model id -> assistant replies
        "switches": [],              # (timestamp, new model) of user-visible model switches
        "tokens": {},                # model id -> token counters
        "skills": Counter(),         # skill name -> tool calls seen
        "skill_first": {},           # skill name -> earliest ts
        "mcp": Counter(),            # server -> calls
        "subagents": Counter(),      # agent type -> spawned count
        "limits": [],                # timestamps of usage-limit messages
        "phrases": Counter(),        # catchphrase -> count
        "titles": [],                # (ts, title)
        "features": {},              # feature name -> earliest ts
        "prs": {},                   # project -> set of PR ids
        "voice": [],                 # (ts, text) dictations
        "agent_words": 0,            # words in assistant replies
        "compactions": [],           # timestamps of context compactions
        "coverage": {},              # reader-specific notes for `sources`
        "rig": {},                   # installed bits
        "counters": {},              # lifetime counters from config files
    }


def mark_feature(src, name, ts):
    if ts is None:
        return
    cur = src["features"].get(name)
    if cur is None or ts < cur:
        src["features"][name] = ts


def count_phrases(src, text):
    """Count catchphrases and words in one piece of assistant text."""
    if not text:
        return 0
    words = len(text.split())
    src["agent_words"] = src.get("agent_words", 0) + words
    low = text.lower() if len(text) < 20000 else text[:20000].lower()
    for rx, label in PHRASE_RX:
        n = len(rx.findall(low))
        if n:
            src["phrases"][label] += n
    return words


def iter_jsonl(path):
    """Yield parsed objects from a JSON-lines file, skipping bad lines."""
    try:
        fh = open(path, "r", encoding="utf-8", errors="replace")
    except OSError:
        return
    with fh:
        for line in fh:
            if not line or line == "\n":
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if isinstance(obj, dict):
                yield obj


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def iter_json_array(fh, chunk_size=1 << 20):
    """Stream the items of a top-level JSON array from a text file handle.

    Keeps only one item (plus a read buffer) in memory, so a large export
    doesn't have to be loaded whole.
    """
    dec = json.JSONDecoder()
    buf = ""
    pos = 0
    started = False
    eof = False

    def fill():
        nonlocal buf, pos, eof
        data = fh.read(chunk_size)
        if not data:
            eof = True
            return False
        buf = buf[pos:] + data
        pos = 0
        return True

    while True:
        # skip whitespace and separators
        while True:
            while pos < len(buf) and buf[pos] in " \t\r\n,﻿":
                pos += 1
            if pos < len(buf) or eof:
                break
            if not fill():
                break
        if pos >= len(buf):
            return
        ch = buf[pos]
        if not started:
            if ch != "[":
                # Not an array: try a single object holding a list.
                rest = buf[pos:] + fh.read()
                try:
                    obj = json.loads(rest)
                except ValueError:
                    # JSON lines: one item per line
                    for line in rest.splitlines():
                        try:
                            item = json.loads(line)
                        except ValueError:
                            continue
                        yield item
                    return
                if isinstance(obj, dict):
                    for k in ("conversations", "items", "data"):
                        if isinstance(obj.get(k), list):
                            for item in obj[k]:
                                yield item
                            return
                return
            started = True
            pos += 1
            continue
        if ch == "]":
            return
        while True:
            try:
                item, end = dec.raw_decode(buf, pos)
                pos = end
                yield item
                break
            except ValueError:
                if eof:
                    return
                if not fill():
                    return


def open_export(path, filename="conversations.json"):
    """Return a text handle to ``filename`` inside a zip, a folder or a file.

    Returns (handle, closer) or (None, None). The caller must call closer().
    """
    if not path:
        return None, None
    path = os.path.expanduser(path)
    try:
        if os.path.isdir(path):
            best = None
            for root, _dirs, files in os.walk(path):
                if filename in files:
                    cand = os.path.join(root, filename)
                    if best is None or len(cand) < len(best):
                        best = cand
            if not best:
                return None, None
            fh = open(best, "r", encoding="utf-8", errors="replace")
            return fh, fh.close
        if zipfile.is_zipfile(path):
            zf = zipfile.ZipFile(path)
            names = [n for n in zf.namelist()
                     if n.rsplit("/", 1)[-1] == filename]
            if not names:
                zf.close()
                return None, None
            names.sort(key=len)
            raw = zf.open(names[0])
            fh = io.TextIOWrapper(raw, encoding="utf-8", errors="replace")

            def closer():
                try:
                    fh.close()
                finally:
                    zf.close()
            return fh, closer
        if os.path.isfile(path):
            fh = codecs.open(path, "r", encoding="utf-8", errors="replace")
            return fh, fh.close
    except (OSError, zipfile.BadZipFile):
        return None, None
    return None, None


_TMP_PREFIXES = ("/tmp/", "/private/tmp/", "/var/folders/", "/private/var/folders/")
_WORKTREE_RX = re.compile(r"[/\\](?:\.claude[/\\]worktrees|\.worktrees|worktrees)[/\\][^/\\]+.*$")


def project_name(path, home):
    """Short, privacy-safe project name from a working directory."""
    if not path or not isinstance(path, str):
        return None
    p = path.rstrip("/\\")
    if not p:
        return None
    if home and os.path.normpath(p) == os.path.normpath(home):
        return "~"
    if re.match(r"^(?:/Users|/home|[A-Za-z]:[/\\]+Users)[/\\]+[^/\\]+$", p):
        return "~"
    low = p.lower()
    for pre in _TMP_PREFIXES:
        if low.startswith(pre) or low + "/" == pre:
            return "tmp"
    if low.startswith("/tmp") or "/scratchpad" in low:
        return "tmp"
    p = _WORKTREE_RX.sub("", p)
    base = re.split(r"[/\\]", p)[-1] or "~"
    user = os.path.basename(os.path.normpath(home)) if home else None
    if user and base == user:
        return "~"
    return base


def is_bare_command(text):
    return bool(BARE_COMMAND_RX.match(text or ""))
