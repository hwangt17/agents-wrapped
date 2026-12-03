"""Turn reader output into stats.json and digest.json.

Every key is computed from the readers' data or set to None. A key that
fails to compute is set to None and the error goes into sources.notes, so
one odd file never stops the run.
"""

import datetime
import re
import statistics
import time
from collections import Counter, defaultdict

from . import redact

SCHEMA = 1
HUMAN_CAP = 600      # seconds a prompt can add to active time
SPLIT_GAP = 1800     # a longer quiet gap ends a session for "longest session"
RAGE_MIN = 10        # "please" prompts each 5-minute bin needs for the rage curve
DOW = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
FEATURES = ["Plan mode", "Subagents", "Hooks", "MCP", "Worktrees", "Parallel runs",
            "Custom skills", "Runs while you sleep"]
LEVEL_TITLES = ["Tourist", "Tourist", "Prompter", "Tinkerer", "Builder", "Operator",
                "Conductor", "Orchestrator", "Overlord"]
DIGEST_NOTE = ("stats.json holds counts and short redacted snippets only; digest.json "
               "(separate, never rendered or linked) holds the redacted samples the agent reads to write llm.json")

STOPWORDS = frozenset("""
a about above after again against all am an and any are aren't as at be because been before
being below between both but by can can't cannot could couldn't did didn't do does doesn't doing
don't down during each few for from further had hadn't has hasn't have haven't having he he'd
he'll he's her here here's hers herself him himself his how how's i i'd i'll i'm i've if in into
is isn't it it's its itself let's me more most mustn't my myself nor of off on once only or other
ought our ours ourselves out over own same shan't she she'd she'll she's should shouldn't so some
such than that that's the their theirs them themselves then there there's these they they'd
they'll they're they've this those through to too under until up very was wasn't we we'd we'll
we're we've were weren't what what's when when's where where's which while who who's whom why's
with won't would wouldn't you you'd you'll you're you've your yours yourself yourselves
also will im ive dont cant thats its it's u ur get got one like into use using used make
s t d ll re ve m o y let need want see now new file files not
""".split())

BUG_RX = re.compile(r"\b(?:error|errors|bug|bugs|broken|break(?:s|ing)?|fail(?:s|ed|ing|ure)?|"
                    r"crash(?:es|ed|ing)?|not working|doesn'?t work|isn'?t working|wrong|issue)\b|"
                    r"에러|오류|버그|안\s?돼|안\s?되|실패|깨[지졌]", re.I)
# everyday words that ride along in bug reports but never name a bug
BUG_PLAIN = frozenset("""
check sure please thanks thank okay fine good great work works working worked help still again same just
really think know look looks looking make sure maybe also every always never something anything thing things
should could would doesn't isn't wasn't won't can't didn't happen happens happened right wrong correct actually
now here there what why how when where which fix fixed fixing try tried trying
""".split())
STUCK_RX = re.compile(r"\b(?:still|again|same (?:issue|error|problem)|keeps?)\b|여전히|또\s|아직", re.I)
PLEASE_RX = re.compile(r"\b(?:please|pls|plz)\b|제발|부탁", re.I)
WTF_RX = re.compile(r"\bwtf\b|what the f|\bffs\b", re.I)
NO_RX = re.compile(r"^\s*(?:no+|nope|nah)\b|^\s*아니", re.I)
PERFECT_RX = re.compile(r"\bperfect\b|완벽", re.I)
WRONG_RX = re.compile(r"\bthat'?s (?:wrong|not right|incorrect)|\bthat is (?:wrong|not right)|"
                      r"\byou(?:'re| are) wrong|틀렸", re.I)
CAUGHT = [
    (re.compile(r"(?:does ?n[o']?t|did ?n[o']?t|does not) exist", re.I), "doesn't exist"),
    (re.compile(r"made (?:that|it|this|those|these) up|making (?:that|it|things) up", re.I), "you made that up"),
    (re.compile(r"\bnot a real\b|\bisn'?t (?:a )?real\b", re.I), "that's not real"),
    (re.compile(r"hallucinat", re.I), "hallucinating"),
    (re.compile(r"\bno such (?:file|command|flag|option|function|method)", re.I), "no such thing"),
    (re.compile(r"\byou invented\b|\bthere is no such\b", re.I), "you invented that"),
    (re.compile(r"없는 (?:파일|함수|명령|옵션)|지어(?:냈|내)", re.I), "that doesn't exist"),
]
# Prompts that tell the agent not to make things up are instructions, not catches.
CAUGHT_INSTRUCTION = re.compile(r"\bmake sure\b|\bdon'?t\b|\bdo not\b|\bavoid\b|"
                                r"\b(?:not|no|stop|never) hallucinat|double[- ]?check|\bverify\b|\bensure\b|"
                                r"\b(?:check|audit|review|qa|scan|look) (?:for|to see|if|whether|and|your|the|all|it)\b|"
                                r"하지 ?마|하지 ?말", re.I)
# Clock bucket of the busiest hours -> the place card's kind. templates/cards.js PLACES and the
# media/manifest.json photos ("place-<kind>") use the same names.
PLACE_KINDS = {"0-6": "kitchen-night", "6-12": "office-morning", "12-18": "desk-day", "18-24": "couch-evening"}
CODE_LINE = re.compile(r"[{};=<>|]|^\s{2,}\S|^\s*(?:at |File \"|Traceback|\$ |>>> |#include|def |"
                       r"function |import |from |const |let |var |class |return )|"
                       r"\d{2}:\d{2}:\d{2}|Error|Exception|^\s*[-+] ")
PASTE_TAG = re.compile(r"\[(?:Pasted text|Image|Pasted image)[^\]]*\]", re.I)
WORD_RX = re.compile(r"[a-z][a-z']+|[가-힣]{2,}|[぀-ヿ一-鿿]{2,}")
URLISH = re.compile(r"https?://\S+|[~./\\][\w./\\-]+|\S+\.\w{1,5}\b|`[^`]*`")


def _lt(ts):
    return time.localtime(ts)


def _date(ts):
    return time.strftime("%Y-%m-%d", _lt(ts))


def _hm(ts):
    return time.strftime("%H:%M", _lt(ts))


def _pct(part, whole):
    return int(round(100.0 * part / whole)) if whole else 0


def _shares(counts):
    """Integer percentages that sum to 100 (largest remainder)."""
    total = float(sum(counts))
    if not total:
        return [0 for _ in counts]
    raw = [100.0 * c / total for c in counts]
    out = [int(r) for r in raw]
    rest = 100 - sum(out)
    order = sorted(range(len(raw)), key=lambda i: raw[i] - out[i], reverse=True)
    for i in order[:rest]:
        out[i] += 1
    return out


def norm(text):
    s = re.sub(r"\s+", " ", (text or "").strip().lower())
    return s.strip(" .!?,;:~")


def words_of(text):
    return len(re.findall(r"\S+", PASTE_TAG.sub(" ", text or "")))


def lang_of(text):
    hangul = kana = cjk = cyr = latin = 0
    for ch in text or "":
        o = ord(ch)
        if 0xAC00 <= o <= 0xD7A3 or 0x1100 <= o <= 0x11FF or 0x3130 <= o <= 0x318F:
            hangul += 1
        elif 0x3040 <= o <= 0x30FF:
            kana += 1
        elif 0x4E00 <= o <= 0x9FFF:
            cjk += 1
        elif 0x0400 <= o <= 0x04FF:
            cyr += 1
        elif ("a" <= ch <= "z") or ("A" <= ch <= "Z") or 0xC0 <= o <= 0x24F:
            latin += 1
    # Any real amount of a non-Latin script marks the prompt: code words
    # and file names are Latin even in a Korean or Japanese prompt.
    if hangul >= 2 and hangul * 4 >= latin * 0.6:
        return "KO"
    if kana >= 2:
        return "JA"
    if cjk >= 2 and cjk * 3 >= latin * 0.6:
        return "ZH"
    if cyr >= 3 and cyr >= latin:
        return "RU"
    if latin >= 2:
        return "EN"
    return None


def paste_kind(p):
    text = p.get("text") or ""
    typed = PASTE_TAG.sub(" ", text)
    has_paste = bool(p.get("pasted") or p.get("images")) or typed != text
    if has_paste:
        return "paste_words" if len(re.findall(r"\w+", typed)) >= 3 else "paste_only"
    lines = [l for l in text.splitlines() if l.strip()]
    if len(lines) >= 4:
        codeish = sum(1 for l in lines if CODE_LINE.search(l))
        if codeish >= max(3, 0.5 * len(lines)):
            prose = [l for l in lines if not CODE_LINE.search(l) and len(l.split()) >= 3]
            return "paste_words" if prose else "paste_only"
    return "words_only"


def family(model):
    m = (model or "").lower()
    for key, name in (("opus", "Opus"), ("sonnet", "Sonnet"), ("haiku", "Haiku"),
                      ("fable", "Fable"), ("mythos", "Mythos"), ("gemini", "Gemini"), ("grok", "Grok")):
        if key in m:
            return name
    if re.match(r"^(?:gpt|o\d|codex|chatgpt|text-davinci)", m):
        return "GPT"
    if m.startswith("claude"):
        return "Claude"
    return "others"


def agent_label(t):
    t = (t or "").lower()
    if "explore" in t or "search" in t or "scout" in t:
        return "Explorers"
    if "review" in t or "qa" in t or "audit" in t or "check" in t:
        return "Reviewers"
    if "plan" in t or "architect" in t:
        return "Planners"
    if "workflow" in t:
        return "Workflow crew"
    if "fetch" in t or "web" in t or "research" in t:
        return "Researchers"
    if "fork" in t:
        return "Forks"
    if "guide" in t or "doc" in t:
        return "Librarians"
    if "general" in t or t in ("", "unknown", "claude", "default") or "worker" in t or "build" in t:
        return "Builders"
    return "Specialists"


def mcp_label(name):
    n = re.sub(r"^claude_ai_", "", name)
    n = re.sub(r"^plugin_[^_]+_", "", n)
    return (n or name).replace("_", " ")


def merge_spans(spans):
    """Merge overlapping (start, end) spans; returns them sorted, without overlaps."""
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1]:
            if b > out[-1][1]:
                out[-1][1] = b
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def split_by_month(a, b):
    """(month index, seconds) parts of the span a..b, cut at local month starts."""
    out = []
    while a < b:
        t = _lt(a)
        y, m = (t.tm_year + 1, 1) if t.tm_mon == 12 else (t.tm_year, t.tm_mon + 1)
        nxt = time.mktime((y, m, 1, 0, 0, 0, 0, 0, -1))
        cut = min(b, nxt) if nxt > a else b
        out.append((t.tm_mon - 1, cut - a))
        a = cut
    return out


class Builder(object):
    def __init__(self, sources, year, start, end, now, home_user, harnesses):
        self.sources = [s for s in sources if s]
        self.year = year
        self.start = start
        self.end = end
        self.now = now
        self.home_user = home_user
        self.harnesses = harnesses
        self.notes = []
        self.nulls = []
        allp = []
        for s in self.sources:
            for p in s["prompts"]:
                q = dict(p)
                q["tool"] = s["tool"]
                allp.append(q)
        allp.sort(key=lambda p: p["ts"])
        self.all_prompts = allp
        self.prompts = [p for p in allp if not p.get("cmd")]
        self.text_prompts = [p for p in self.prompts if (p.get("text") or "").strip()]
        self.sessions = []
        for s in self.sources:
            for k, v in s["sessions"].items():
                if v.get("headless") or v.get("first") is None:
                    continue
                self.sessions.append((s["key"], k, v))
        self.turns = [t for s in self.sources for t in s["turns"]]
        self.turns.sort(key=lambda t: t["ts"])
        self._human = None
        self.by_session = defaultdict(list)
        for p in self.prompts:
            self.by_session[p["session"]].append(p)

    def snip(self, text, limit=redact.MAX_SNIPPET):
        return redact.snippet(text, self.home_user, limit)

    def src(self, key):
        for s in self.sources:
            if s["key"] == key:
                return s
        return None

    # ----------------------------------------------------------- keys
    def k_range(self):
        firsts = [v["first"] for _, _, v in self.sessions] + [p["ts"] for p in self.all_prompts[:1]]
        if not firsts:
            return None
        f = min(firsts)
        end_day = min(datetime.date.fromtimestamp(self.now), datetime.date(self.year, 12, 31))
        fd = datetime.date.fromtimestamp(f)
        return {"from": fd.isoformat(), "to": end_day.isoformat(), "days": (end_day - fd).days + 1}

    def k_first(self):
        if not self.text_prompts:
            return None
        p = self.text_prompts[0]
        return {"time": _hm(p["ts"]), "date": _date(p["ts"]), "text": self.snip(p["text"]),
                "tool": p["tool"], "project": p.get("project")}

    def k_totals(self):
        if not self.prompts and not self.sessions:
            return None
        ht = self.human_time()
        active = ht["total"]
        by_month = ht["by_month"]
        projects = set(p["project"] for p in self.prompts if p.get("project"))
        sessions = sum(1 for _, _, v in self.sessions if v.get("prompts"))
        return {"hours": int(round(active / 3600.0)), "prompts": len(self.prompts),
                "sessions": sessions, "projects": len(projects) if projects else None,
                "hours_by_month": [int(round(x / 3600.0)) for x in by_month]}

    def human_time(self):
        """Time a person was there, from human-started prompts only.

        Each prompt covers the time until the next prompt in the same session,
        capped at HUMAN_CAP; the last prompt covers the agent's reply time,
        capped the same way. Agent, scheduled and notification turns, Codex
        exec runs and subagents never appear in the prompt lists, so they add
        nothing. Sessions that ran side by side (in any tool) are counted once:
        the covered stretches are merged before they are added up, and split at
        month starts for the monthly chart. For the longest session, a session
        is split wherever two prompts are more than SPLIT_GAP apart.
        """
        if self._human is not None:
            return self._human
        meta = {}
        for s in self.sources:
            meta.update(s["sessions"])
        groups = defaultdict(list)
        for p in self.all_prompts:          # bare commands count as presence
            groups[p["session"]].append(p)
        spans = []
        longest = None
        for sid, ps in groups.items():
            seg = 0.0
            seg_start = ps[0]["ts"]
            for i, p in enumerate(ps):
                if i + 1 < len(ps):
                    gap = max(0.0, ps[i + 1]["ts"] - p["ts"])
                    credit = min(gap, HUMAN_CAP)
                else:
                    gap = None
                    credit = 0.0
                    lt = (meta.get(sid) or {}).get("last_turn")
                    if lt and lt[1] is not None and abs(lt[0] - p["ts"]) <= 10:
                        credit = min(max(0.0, lt[1] - p["ts"]), HUMAN_CAP)
                if credit > 0:
                    # inside the year only: a prompt at 23:58 on 31 Dec adds nothing to next January
                    spans.append((p["ts"], min(p["ts"] + credit, self.end) if self.end else p["ts"] + credit))
                seg += credit
                if gap is None or gap > SPLIT_GAP:
                    if longest is None or seg > longest[0]:
                        longest = (seg, seg_start)
                    seg = 0.0
                    if gap is not None:
                        seg_start = ps[i + 1]["ts"]
        total = 0.0
        by_month = [0.0] * 12
        for a, b in merge_spans(spans):
            total += b - a
            for m, part in split_by_month(a, b):
                by_month[m] += part
        self._human = {"total": total, "by_month": by_month, "longest": longest}
        return self._human

    def k_accounts(self):
        cc = self.src("claude_code")
        if not cc:
            return None
        seq = sorted((v["first"], v["owner"]) for v in cc["sessions"].values()
                     if v.get("owner") is not None and v.get("first") is not None)
        if not seq:
            return None
        return {"count": len(set(o for _, o in seq)),
                "swaps": sum(1 for a, b in zip(seq, seq[1:]) if a[1] != b[1])}

    def k_context(self):
        ts = sorted(t for s in self.sources for t in s.get("compactions", []) if t)
        if not ts:
            return None
        starts = []
        for s in self.sources:
            if s.get("compactions"):
                cov = s["coverage"]
                starts.append(cov.get("oldest_transcript_ts") or cov.get("oldest_session_ts") or ts[0])
        weeks = max(1.0, (self.now - min(starts + [ts[0]])) / (7 * 86400.0))
        return {"count": len(ts), "per_week": round(len(ts) / weeks, 1)}

    def k_clock(self):
        if not self.prompts:
            return None
        hourly = [0] * 24
        cell = Counter()
        for p in self.prompts:
            t = _lt(p["ts"])
            hourly[t.tm_hour] += 1
            cell[(t.tm_wday, t.tm_hour)] += 1
        b = [sum(hourly[6:12]), sum(hourly[12:18]), sum(hourly[18:24]), sum(hourly[0:6])]
        sh = _shares(b)
        (dow, hour), _n = cell.most_common(1)[0]
        return {"buckets": {"6-12": sh[0], "12-18": sh[1], "18-24": sh[2], "0-6": sh[3]},
                "hourly": hourly, "peak": {"dow": DOW[dow], "hour": hour}}

    def k_heat(self):
        if not self.prompts:
            return None
        days = Counter(_date(p["ts"]) for p in self.prompts)
        ds = sorted(datetime.date.fromisoformat(d) for d in days)
        best = run = 1
        best_end = ds[0]
        brk = 0
        for a, b in zip(ds, ds[1:]):
            gap = (b - a).days
            if gap == 1:
                run += 1
            else:
                run = 1
                brk = max(brk, gap - 1)
            if run > best:
                best, best_end = run, b
        longest = self.human_time()["longest"]
        ls = {"minutes": int(round(longest[0] / 60.0)), "date": _date(longest[1])} if longest else None
        return {"days": dict(sorted(days.items())), "streak": best,
                "streak_end": best_end.isoformat(), "longest_break": brk, "longest_session": ls}

    def night_prompts(self):
        return [p for p in self.text_prompts if 1 <= _lt(p["ts"]).tm_hour <= 4]

    def k_night(self):
        if not self.prompts:
            return None
        night = [p for p in self.prompts if 1 <= _lt(p["ts"]).tm_hour <= 4]
        by_hour = [0, 0, 0, 0]
        for p in night:
            by_hour[_lt(p["ts"]).tm_hour - 1] += 1
        items = []
        for h in (1, 2, 3, 4):
            cands = [p for p in self.night_prompts() if _lt(p["ts"]).tm_hour == h
                     and 3 <= words_of(p["text"]) <= 12 and paste_kind(p) == "words_only"]
            if not cands:
                continue
            q = [p for p in cands if p["text"].strip().endswith("?")] or cands
            q.sort(key=lambda p: (len(p["text"]), p["ts"]))
            pick = q[len(q) // 2]
            items.append({"time": _hm(pick["ts"]), "text": self.snip(pick["text"])})
        return {"count": len(night), "items": items, "by_hour": by_hour}

    def k_projects(self):
        c = Counter(p["project"] for p in self.prompts if p.get("project"))
        if not c:
            return None
        cc = self.src("claude_code")
        prs = cc["prs"] if cc else {}
        with_transcripts = set(v.get("project") for k, _, v in self.sessions if v.get("transcript"))
        out = []
        for name, n in c.most_common(8):
            if name in prs:
                pr = len(prs[name])
            elif prs and name in with_transcripts:
                pr = 0
            else:
                pr = None
            out.append({"name": name, "prompts": n, "prs": pr})
        return out

    def skill_calls(self):
        cc = self.src("claude_code")
        calls = Counter()
        lifetime = (cc or {}).get("counters", {}).get("skill_usage") if cc else None
        if lifetime:
            calls.update({k: v for k, v in lifetime.items() if v})
        for s in self.sources:
            for k, v in s["skills"].items():
                if k not in calls or calls[k] < v:
                    calls[k] = v
        return calls, bool(lifetime)

    def installed_skills(self):
        names = set()
        found = False
        for s in self.sources:
            if "skills" in s["rig"]:
                found = True
                names.update(s["rig"]["skills"])
        return (names if found else None)

    def k_skills(self):
        inst = self.installed_skills()
        calls, lifetime = self.skill_calls()
        if inst is None and not calls:
            return None
        total = sum(calls.values())
        top = []
        first = {}
        for s in self.sources:
            for k, v in s["skill_first"].items():
                if k not in first or v < first[k]:
                    first[k] = v
        for name, n in calls.most_common(5):
            f = first.get(name) or first.get(name.lower())
            top.append({"name": name, "calls": n, "share": _pct(n, total),
                        "first": _date(f) if f else None})
        if lifetime:
            self.notes.append("skills.total_calls and calls are all-time: Claude Code's lifetime skillUsage "
                              "counter (or the transcript count where that is higher)")
        return {"installed": len(inst) if inst is not None else None,
                "used": sum(1 for v in calls.values() if v > 0), "total_calls": total, "top": top,
                "all_time": lifetime}

    def k_mcp(self):
        c = Counter()
        for s in self.sources:
            for k, v in s["mcp"].items():
                c[mcp_label(k)] += v
        if not c:
            return None
        return [{"name": k, "calls": v} for k, v in c.most_common(8)]

    def k_models(self):
        fam = Counter()
        for s in self.sources:
            for m, n in s["replies"].items():
                if m and m != "<synthetic>":
                    fam[family(m)] += n
        if not fam:
            return None
        named = [(k, v) for k, v in fam.most_common() if k != "others"]
        top = named[:3]
        other = sum(v for k, v in fam.items() if k not in dict(top))
        rows = top + ([("others", other)] if other else [])
        sh = _shares([v for _, v in rows])
        sw = sorted(x if isinstance(x, tuple) else (x, None) for s in self.sources for x in s["switches"])
        night = [m for t, m in sw if 0 <= _lt(t).tm_hour < 6]
        # The model family most switched TO after midnight, so the card can name who you cheated with.
        to = Counter(family(m) for m in night if m and m != "<synthetic>").most_common(1)
        return {"top": [{"name": k, "share": p} for (k, _), p in zip(rows, sh) if p > 0],
                "switches": len(sw),
                "switches_after_midnight": len(night),
                "after_midnight_to": to[0][0] if to and to[0][0] != "others" else None}

    def parallel(self):
        evs = []
        for _, _, v in self.sessions:
            for a, b in v.get("spans") or []:
                evs.append((a, 1))
                evs.append((b + 1, -1))
        if not evs:
            return None, None
        evs.sort()
        cur = best = 0
        first2 = None
        for t, d in evs:
            cur += d
            if cur > best:
                best = cur
            if cur >= 2 and first2 is None:
                first2 = t
        return best, first2

    def k_army(self):
        c = Counter()
        for s in self.sources:
            c.update(s["subagents"])
        best, _ = self.parallel()
        if not c and not best:
            return None
        labels = Counter()
        for k, v in c.items():
            labels[agent_label(k)] += v
        return {"subagents": sum(c.values()), "max_parallel_sessions": best,
                "by_type": [{"name": k, "count": v} for k, v in labels.most_common(4)]}

    def k_rig(self):
        if not self.sources:
            return None
        hooks = 0
        mcp = set()
        md = None
        any_rig = False
        for s in self.sources:
            r = s["rig"]
            if not r:
                continue
            any_rig = True
            hooks += r.get("hooks") or 0
            mcp.update(r.get("mcp_servers") or [])
            if r.get("claude_md_lines") is not None:
                md = (md or 0) + r["claude_md_lines"]
        if not any_rig:
            return None
        inst = self.installed_skills()
        calls, _ = self.skill_calls()
        return {"harnesses": len(self.harnesses), "hooks": hooks, "mcp_servers": len(mcp),
                "skills_installed": len(inst) if inst is not None else None,
                "skills_used": sum(1 for v in calls.values() if v > 0),
                "claude_md_lines": md}

    def k_level(self):
        feats = {}
        for s in self.sources:
            for k, v in s["features"].items():
                if k not in feats or v < feats[k]:
                    feats[k] = v
        _, first2 = self.parallel()
        if first2:
            feats["Parallel runs"] = first2
        if not self.sources:
            return None
        out = {}
        for f in FEATURES:
            out[f] = time.strftime("%Y-%m", _lt(feats[f])) if f in feats else None
        lv = sum(1 for v in out.values() if v)
        return {"lv": lv, "title": LEVEL_TITLES[min(lv, len(LEVEL_TITLES) - 1)], "features": out}

    def k_limits(self):
        ts = sorted(t for s in self.sources for t in s["limits"] if t)
        if not ts:
            return None
        events = []
        for t in ts:
            if not events or t - events[-1] > 900:
                events.append(t)
        by = [0] * 7
        for t in events:
            by[_lt(t).tm_wday] += 1
        top = max(range(7), key=lambda i: by[i])
        return {"count": len(events), "by_dow": by, "top_dow": DOW[top], "top_dow_count": by[top]}

    def k_receipt(self):
        inp = out = cread = web = 0
        cin = cout = ccache = cweb = 0.0
        unpriced = 0
        any_tok = False
        for s in self.sources:
            for m, t in s["tokens"].items():
                any_tok = True
                if not t.get("priced"):
                    unpriced += t["input"] + t["output"] + t["cache_read"] + t["cache_write"]
                    continue
                inp += t["input"] + t["cache_write"]
                out += t["output"]
                cread += t["cache_read"]
                web += t["web_searches"]
                cin += t["cost_input"]
                cout += t["cost_output"]
                ccache += t["cost_cache"]
                cweb += t["cost_web"]
        if not any_tok or not (inp or out or cread):
            return None
        priciest = None
        best = None
        for t in self.turns:
            if t.get("cost") and (best is None or t["cost"] > best["cost"]):
                best = t
        if best:
            priciest = {"text": self.snip(best["text"]), "cost": round(best["cost"], 2)}
        if unpriced:
            self.notes.append("receipt leaves out %d tokens from models with no list price" % unpriced)
        return {"input_tokens": inp, "output_tokens": out, "cache_read_tokens": cread,
                "web_searches": web,
                "cost": {"input": round(cin, 2), "output": round(cout, 2), "cache": round(ccache, 2),
                         "web": round(cweb, 2), "total": round(cin + cout + ccache + cweb, 2)},
                "priciest": priciest}

    def k_wasted(self):
        if len(self.turns) < 10:
            return None
        # Interrupted: the person cut the reply off. Ghosted: the only reply of a session with one
        # human turn, never answered. The last reply of a longer session is just where work ended.
        per = Counter(t.get("session") for t in self.turns)
        inter = [t for t in self.turns if t["interrupted"]]
        ghost = [t for t in self.turns if not t["interrupted"]
                 and (t["solo"] if "solo" in t else per[t.get("session")] == 1)]
        kept = len(self.turns) - len(inter) - len(ghost)
        sh = _shares([kept, len(inter), len(ghost)])
        cost = sum((t.get("cost") or 0) for t in inter)
        return {"kept": sh[0], "interrupted": sh[1], "ghosted": sh[2], "cost": int(round(cost))}

    def k_trust(self):
        c = Counter(t["mode"] for t in self.turns if t.get("mode"))
        if sum(c.values()) < 5:
            return None
        sh = _shares([c["auto"], c["ask"], c["plan"]])
        return {"auto": sh[0], "ask": sh[1], "plan": sh[2]}

    def k_patience(self):
        waits = [t["wait"] for t in self.turns if t.get("wait") is not None and 0 <= t["wait"] <= 3600]
        if len(waits) < 5:
            return None
        b = [0] * 5
        for w in waits:
            if w < 5:
                b[0] += 1
            elif w < 10:
                b[1] += 1
            elif w < 30:
                b[2] += 1
            elif w < 60:
                b[3] += 1
            else:
                b[4] += 1
        sh = _shares(b)
        # Words in the agent's reply just before each measured wait (median).
        aw = [t["prev_words"] for t in self.turns if t.get("wait") is not None
              and 0 <= t["wait"] <= 3600 and t.get("prev_words")]
        agent_words = int(round(statistics.median(aw))) if aw else None
        return {"median_seconds": int(round(statistics.median(waits))),
                "buckets": {"<5s": sh[0], "<10s": sh[1], "<30s": sh[2], "<1m": sh[3], ">1m": sh[4]},
                "agent_words": agent_words}

    def k_esc(self):
        ints = [i for s in self.sources for i in s["interrupts"]]
        if not ints:
            return None
        nxt = Counter()
        sample = {}
        for i in ints:
            if i.get("next"):
                n = norm(i["next"])
                if n and words_of(n) <= 12:
                    nxt[n] += 1
                    sample.setdefault(n, i["next"])
        after = None
        if nxt:
            top = max(nxt.items(), key=lambda kv: (kv[1], -len(kv[0])))
            after = self.snip(sample[top[0]])
        secs = [i["secs"] for i in ints if i.get("secs") is not None and i["secs"] > 0]
        return {"count": len(ints), "after": after,
                "fastest_seconds": round(min(secs), 1) if secs else None}

    def k_ghost(self):
        if not self.by_session:
            return None
        openers = Counter()
        sample = {}
        n = 0
        oldest = None
        # Gemini app chats are rebuilt from time gaps, so a "one-message chat" there means nothing.
        clustered = set(k for _, k, v in self.sessions if v.get("clustered"))
        if self.by_session and all(sid in clustered for sid in self.by_session):
            return None
        for sid, ps in self.by_session.items():
            if len(ps) == 1 and sid not in clustered:
                n += 1
                if oldest is None or ps[0]["ts"] < oldest:
                    oldest = ps[0]["ts"]
                t = ps[0].get("text") or ""
                k = norm(t)
                if k and len(k) <= 80:
                    openers[k] += 1
                    sample.setdefault(k, t)
        # The oldest one-message session: how long that agent has been waiting.
        wait = int((self.now - oldest) // 86400) if oldest is not None else None
        return {"count": n, "top": [{"text": self.snip(sample[k]), "n": v}
                                    for k, v in openers.most_common(3) if v >= 2],
                "longest_wait_days": wait}

    def k_paste(self):
        if not self.prompts:
            return None
        c = Counter(paste_kind(p) for p in self.prompts)
        sh = _shares([c["paste_only"], c["paste_words"], c["words_only"]])
        return {"paste_only": sh[0], "paste_words": sh[1], "words_only": sh[2]}

    def k_rage(self):
        bins = [[0, 0] for _ in range(8)]
        for sid, ps in self.by_session.items():
            t0 = ps[0]["ts"]
            for p in ps:
                b = int((p["ts"] - t0) // 300)
                if 0 <= b < 8:
                    bins[b][0] += 1
                    if PLEASE_RX.search(p.get("text") or ""):
                        bins[b][1] += 1
        total_please = sum(b[1] for b in bins)
        # every bin is compared with the first, so each needs RAGE_MIN "please" prompts to mean anything
        if total_please < 20 or any(b[0] < 20 or b[1] < RAGE_MIN for b in bins):
            return None
        rates = [b[1] / float(b[0]) for b in bins]
        curve = [int(round(100 * r / rates[0])) for r in rates]
        low = min(curve[1:])
        drop_after = None
        for i, v in enumerate(curve):
            if v < 50:
                drop_after = i * 5
                break
        if drop_after is None:
            drop_after = curve.index(low) * 5
        return {"session_minutes": 40, "please_drop": max(0, 100 - low),
                "drop_after_minute": drop_after, "curve": curve}

    def k_voice(self):
        v = [x for s in self.sources for x in s["voice"]]
        if not v:
            return None
        short = sorted((t for _, t in v if 2 <= words_of(t) <= 10), key=len)
        return {"count": len(v), "sample": self.snip(short[len(short) // 2]) if short else None}

    def k_words(self):
        c = Counter()
        for p in self.text_prompts:
            t = p["text"]
            if words_of(t) > 200:
                continue
            t = URLISH.sub(" ", PASTE_TAG.sub(" ", t)).lower()
            for w in WORD_RX.findall(t):
                w = w.strip("'")
                if len(w) < 2 or w in STOPWORDS or (self.home_user and w == self.home_user.lower()):
                    continue
                c[w] += 1
        if not c:
            return None
        return [{"w": w, "n": n} for w, n in c.most_common(12)]

    def k_hits(self):
        if not self.text_prompts:
            return None
        c = Counter()
        sample = {}
        for p in self.text_prompts:
            k = norm(p["text"])
            if k and len(k) <= 120:
                c[k] += 1
                sample.setdefault(k, p["text"])
        top = [{"text": self.snip(sample[k]), "n": v} for k, v in c.most_common(5) if v >= 2]
        shortest = min((p["text"].strip() for p in self.text_prompts if p["text"].strip()), key=len)
        longest = max(words_of(p["text"]) for p in self.text_prompts)
        return {"top": top, "shortest": self.snip(shortest), "longest_words": longest}

    def k_counters(self):
        if not self.text_prompts:
            return None
        c = Counter()
        early = [0, 0]
        late = [0, 0]
        wtf = [0, 0]                      # wtf before 23:00 (from 6am), wtf from 23:00 to 6am
        for p in self.text_prompts:
            t = p["text"]
            pl = bool(PLEASE_RX.search(t))
            if pl:
                c["please"] += 1
            h = _lt(p["ts"]).tm_hour
            if WTF_RX.search(t):
                c["wtf"] += 1
                wtf[0 if 6 <= h < 23 else 1] += 1
            if NO_RX.search(t):
                c["no"] += 1
            if PERFECT_RX.search(t):
                c["perfect"] += 1
            if WRONG_RX.search(t):
                c["thats_wrong"] += 1
            letters = re.findall(r"[A-Za-z]", PASTE_TAG.sub("", t))
            if len(letters) >= 8 and paste_kind(p) == "words_only":
                up = sum(1 for ch in letters if ch.isupper())
                if up >= 0.7 * len(letters):
                    c["all_caps"] += 1
            bucket = early if 6 <= h < 23 else late
            bucket[0] += 1
            bucket[1] += 1 if pl else 0
        pb = None
        if early[0] >= 20 and late[0] >= 20:
            pb = (early[1] / float(early[0])) > (late[1] / float(late[0]))
        # "mostly after 11pm" needs a real majority of real wtfs, not the please split
        wa = (wtf[1] > wtf[0]) if sum(wtf) >= 5 else None
        return {"please": c["please"], "wtf": c["wtf"], "no": c["no"], "perfect": c["perfect"],
                "thats_wrong": c["thats_wrong"], "all_caps": c["all_caps"], "please_before_23": pb,
                "wtf_after_23": wa}

    def k_lazy(self):
        if not self.text_prompts:
            return None
        sums = [[0, 0] for _ in range(12)]
        for p in self.text_prompts:
            if paste_kind(p) != "words_only":
                continue
            m = _lt(p["ts"]).tm_mon - 1
            sums[m][0] += words_of(p["text"])
            sums[m][1] += 1
        per = [0] * 12
        for p in self.text_prompts:
            per[_lt(p["ts"]).tm_mon - 1] += 1
        return {"words_by_month": [int(round(a / float(n))) if n else None for a, n in sums],
                "prompts_by_month": per}

    def states(self):
        """Prompt -> state: Working, Stuck, Broken (+ After 1am, any state)."""
        out = []
        for sid, ps in self.by_session.items():
            ps = [p for p in ps if (p.get("text") or "").strip()]
            for i, p in enumerate(ps):
                t = p["text"]
                if BUG_RX.search(t):
                    st = "Broken"
                elif STUCK_RX.search(t):
                    st = "Stuck"
                elif i + 1 < len(ps) and BUG_RX.search(ps[i + 1]["text"]):
                    st = None
                else:
                    st = "Working"
                out.append((p, st))
        return out

    def k_lang(self):
        if not self.text_prompts:
            return None
        langs = Counter()
        for p in self.text_prompts:
            p["_lang"] = lang_of(p["text"])
            if p["_lang"]:
                langs[p["_lang"]] += 1
        if not langs:
            return None
        total = sum(langs.values())
        ranked = langs.most_common()
        primary = ranked[0][0]
        secondary = ranked[1][0] if len(ranked) > 1 and ranked[1][1] >= 0.03 * total else None
        st = self.states()
        per = defaultdict(Counter)
        for p, s in st:
            if s and p.get("_lang"):
                per[s][p["_lang"]] += 1
        for p in self.text_prompts:
            if 1 <= _lt(p["ts"]).tm_hour <= 4 and p.get("_lang"):
                per["After 1am"][p["_lang"]] += 1

        def top_share(c):
            if not c:
                return None
            k, v = c.most_common(1)[0]
            return {"lang": k, "share": _pct(v, sum(c.values()))}

        by_state = []
        for name in ("Working", "Stuck", "Broken", "After 1am"):
            c = per.get(name)
            if c and sum(c.values()) >= 5:
                # "en" holds the primary language's share (the sample's key name).
                by_state.append({"state": name, "en": _pct(c[primary], sum(c.values()))})
        sample = None
        if secondary:
            cands = [p for p, s in st if p.get("_lang") == secondary and s == "Broken"
                     and words_of(p["text"]) <= 10]
            if not cands:
                cands = [p for p in self.text_prompts if p.get("_lang") == secondary
                         and 2 <= words_of(p["text"]) <= 10]
            if cands:
                cands.sort(key=lambda p: (len(p["text"]), p["ts"]))
                sample = self.snip(cands[len(cands) // 2]["text"])
        self.notes.append("lang: script-based; any Latin-script prompt counts as EN")
        return {"primary": primary, "secondary": secondary, "works": top_share(per.get("Working")),
                "breaks": top_share(per.get("Broken")), "by_state": by_state,
                "sample_secondary": sample}

    def k_phrases(self):
        c = Counter()
        for s in self.sources:
            c.update(s["phrases"])
        c = Counter({k: v for k, v in c.items() if v})
        if not c:
            return None
        return [{"text": k, "n": v} for k, v in c.most_common(6)]

    def caught_prompts(self):
        """Complaints that the agent made something up, made right after it said something.

        Instructions ("make sure you don't hallucinate") don't count. Where the transcript is there,
        the agent must have replied before the prompt; where only the prompt history is, the prompt
        must not open its session."""
        turn_at = defaultdict(list)
        for t in self.turns:
            turn_at[t.get("session")].append(t)
        opened = {}
        for p in self.all_prompts:
            opened.setdefault(p.get("session"), p["ts"])
        out = []
        for p in self.text_prompts:
            if words_of(p["text"]) > 60 or CAUGHT_INSTRUCTION.search(p["text"]):
                continue
            near = [t for t in turn_at.get(p.get("session"), ()) if abs(t["ts"] - p["ts"]) <= 5]
            if near:
                if near[0].get("wait") is None:
                    continue
            elif opened.get(p.get("session")) == p["ts"]:
                continue
            for rx, label in CAUGHT:
                if rx.search(p["text"]):
                    out.append((p, label))
                    break
        return out

    def k_caught(self):
        if not self.text_prompts:
            return None
        hits = self.caught_prompts()
        if not hits:
            return {"count": 0, "top": []}
        by = defaultdict(list)
        for p, label in hits:
            by[label].append(p)
        top = []
        for label, ps in sorted(by.items(), key=lambda kv: -len(kv[1]))[:3]:
            short = sorted((p for p in ps if len(p["text"].strip()) <= 60),
                           key=lambda p: len(p["text"]))
            text = self.snip(short[0]["text"]) if short else label
            top.append({"text": text, "n": len(ps)})
        return {"count": len(hits), "top": top}

    def all_titles(self):
        seen = set()
        out = []
        for s in self.sources:
            for ts, t in s["titles"]:
                k = norm(t)
                if not k or k in seen:
                    continue
                seen.add(k)
                out.append((ts, t))
        out.sort()
        return out

    def k_session_titles(self):
        titles = self.all_titles()
        if not titles:
            return None
        n = min(12, len(titles))
        step = len(titles) / float(n)
        return [self.snip(titles[int(i * step)][1]) for i in range(n)]

    def k_type(self, stats):
        army = stats.get("army") or {}
        totals = stats.get("totals") or {}
        if not self.prompts:
            return None
        sessions = max(1, totals.get("sessions") or 1)
        per = (army.get("subagents") or 0) / float(sessions)
        par = army.get("max_parallel_sessions") or 1
        swarm = int(round(50 * min(1.0, per / 2.0) + 50 * min(1.0, (par - 1) / 4.0)))
        night = _pct(sum(1 for p in self.prompts
                         if _lt(p["ts"]).tm_hour >= 21 or _lt(p["ts"]).tm_hour < 5), len(self.prompts))
        trust = stats.get("trust")
        trusts = trust["auto"] if trust else None
        short = [p for p in self.text_prompts]
        brief = _pct(sum(1 for p in short if words_of(p["text"]) <= 10), len(short)) if short else None
        axes = {"swarm": swarm, "night": night, "trusts": trusts, "brief": brief}
        if any(v is None for v in axes.values()):
            code = None
        else:
            code = (("W" if swarm >= 50 else "S") + ("N" if night >= 50 else "D")
                    + ("T" if trusts >= 50 else "C") + ("B" if brief >= 50 else "E"))
        return {"code": code, "axes": axes}

    def k_place(self, stats):
        clock = stats.get("clock")
        if not clock:
            return None
        b = clock["buckets"]
        top = max(("6-12", "12-18", "18-24", "0-6"), key=lambda k: b[k])
        return {"kind": PLACE_KINDS[top]}

    def k_sources(self):
        out = {"claude_code": None, "codex": None, "chatgpt_export": None, "claude_export": None,
               "gemini_cli": None, "cursor": None, "gemini_export": None, "grok_export": None}
        for s in self.sources:
            cov = s["coverage"]
            d = {"prompts": sum(1 for p in s["prompts"] if not p.get("cmd")),
                 "sessions": sum(1 for v in s["sessions"].values() if not v.get("headless") and v.get("prompts"))}
            if s["key"] == "claude_code":
                old = cov.get("oldest_transcript_ts")
                if old:
                    d["oldest_transcript"] = _date(old)
                    d["transcript_days"] = (datetime.date.fromtimestamp(self.now)
                                            - datetime.date.fromtimestamp(old)).days + 1
                else:
                    d["oldest_transcript"] = None
                    d["transcript_days"] = 0
                for k in ("commands", "transcript_files", "transcript_turns", "agent_tool_calls",
                          "compactions", "accounts_seen", "unreadable_files"):
                    if k in cov:
                        d[k] = cov[k]
            elif s["key"] in ("codex", "gemini_cli", "cursor"):
                for k in ("sessions_interactive", "exec_runs", "subagent_threads", "unpriced_models",
                          "session_files", "sessions_main", "subagent_sessions", "databases",
                          "composers", "ai_lines"):
                    if k in cov:
                        d[k] = cov[k]
                if cov.get("oldest_session_ts"):
                    d["oldest_session"] = _date(cov["oldest_session_ts"])
            else:
                d["conversations"] = cov.get("conversations")
            out[s["key"]] = d
        out["prices_date"] = None
        out["transcript_only_keys"] = ["models", "army", "mcp", "limits", "receipt", "wasted",
                                       "trust", "patience", "esc", "phrases", "session_titles"]
        return out

    def coverage(self, stats):
        """What each number is based on, for cards that should say so."""
        cc = (stats.get("sources") or {}).get("claude_code") or {}
        old = cc.get("oldest_transcript")
        out = {
            "hours": ("human-started prompts only: each adds the time to the next prompt in its "
                      "session, capped at 10 min; the last adds the agent's reply time, capped at "
                      "10 min (0 where no transcript is left)"),
            "hours_by_month": "same rule as hours, by the month of each prompt; sums to hours",
            "longest_session": "same rule, with a session split at any gap over 30 min",
            "context": "compactions per week since the oldest transcript",
            "accounts": "distinct Claude Code session owners in transcripts; swaps between consecutive sessions",
            "transcript_since": old,
            "receipt_rates": ("list prices as of the table date; cache writes at 1.25x (5 min) and "
                              "2x (1 h) input; cache reads at 0.1x input where the list gives none"),
        }
        if old:
            first_month = old[:7]
            lv = (stats.get("level") or {}).get("features") or {}
            out["level_earliest_seen"] = sorted(k for k, v in lv.items() if v == first_month)
            sk = (stats.get("skills") or {}).get("top") or []
            out["skills_first_earliest_seen"] = sorted(
                x["name"] for x in sk if x.get("first") and x["first"][:7] == first_month)
        return out

    # ---------------------------------------------------------- build
    def build(self):
        stats = {"schema": SCHEMA, "year": self.year}

        def safe(key, fn, *a):
            try:
                v = fn(*a)
            except Exception as e:  # one bad key must not stop the run
                self.notes.append("%s failed: %s" % (key, type(e).__name__))
                v = None
            stats[key] = v
            return v

        safe("range", self.k_range)
        stats["tools"] = [s["tool"] for s in self.sources
                          if any(not p.get("cmd") for p in s["prompts"])]
        safe("sources", self.k_sources)
        safe("first", self.k_first)
        safe("totals", self.k_totals)
        safe("clock", self.k_clock)
        safe("heat", self.k_heat)
        safe("night", self.k_night)
        safe("projects", self.k_projects)
        safe("skills", self.k_skills)
        safe("mcp", self.k_mcp)
        safe("models", self.k_models)
        safe("army", self.k_army)
        safe("rig", self.k_rig)
        safe("level", self.k_level)
        safe("accounts", self.k_accounts)
        safe("limits", self.k_limits)
        safe("receipt", self.k_receipt)
        safe("wasted", self.k_wasted)
        safe("trust", self.k_trust)
        safe("patience", self.k_patience)
        safe("esc", self.k_esc)
        safe("ghost", self.k_ghost)
        safe("paste", self.k_paste)
        safe("context", self.k_context)
        safe("rage", self.k_rage)
        safe("voice", self.k_voice)
        safe("words", self.k_words)
        safe("hits", self.k_hits)
        safe("counters", self.k_counters)
        safe("lazy", self.k_lazy)
        safe("lang", self.k_lang)
        safe("phrases", self.k_phrases)
        safe("caught", self.k_caught)
        safe("session_titles", self.k_session_titles)
        safe("type", self.k_type, stats)
        safe("place", self.k_place, stats)
        stats["digest_note"] = DIGEST_NOTE
        if stats.get("sources") is not None:
            stats["sources"]["coverage"] = self.coverage(stats)
            stats["sources"]["notes"] = sorted(set(self.notes))
        return stats

    # --------------------------------------------------------- digest
    def digest(self, stats):
        S = self.snip

        def item(p):
            return {"date": _date(p["ts"]), "time": _hm(p["ts"]), "tool": p["tool"],
                    "project": p.get("project"), "text": S(p["text"])}

        tp = [p for p in self.text_prompts if paste_kind(p) == "words_only"]
        night = [item(p) for p in self.night_prompts()][-120:]
        c = Counter()
        sample = {}
        for p in self.text_prompts:
            k = norm(p["text"])
            if k and len(k) <= 120:
                c[k] += 1
                sample.setdefault(k, p["text"])
        repeated = [{"text": S(sample[k]), "n": v} for k, v in c.most_common(40) if v >= 2]

        # Repeated-bug candidates: terms that keep showing up in bug-flavoured
        # prompts on different days, and mostly in those (so "check" or "sure",
        # which are everywhere, never qualify). Single words need 5+ letters.
        days_by_term = defaultdict(set)
        all_days = defaultdict(set)
        samples_by_term = defaultdict(list)
        for p in tp:
            words = [w.strip("'") for w in WORD_RX.findall(URLISH.sub(" ", p["text"]).lower())]
            words = [w for w in words if len(w) >= 3 and w not in STOPWORDS and w not in BUG_PLAIN
                     and not BUG_RX.search(w)]
            terms = set(w for w in words if len(w) >= 5 or not w.isascii()) | set(a + " " + b for a, b in zip(words, words[1:]))
            d = _date(p["ts"])
            bug = bool(BUG_RX.search(p["text"]))
            for t in terms:
                all_days[t].add(d)
                if bug:
                    days_by_term[t].add(d)
                    if len(samples_by_term[t]) < 3:
                        samples_by_term[t].append(S(p["text"]))
        bugs = []
        for t, ds in sorted(days_by_term.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            if len(ds) < 3:
                break
            if len(ds) < 0.5 * len(all_days[t]):
                continue
            ds = sorted(ds)
            bugs.append({"term": S(t, 40), "days": len(ds),
                         "months": [MONTHS[int(d[5:7]) - 1] for d in ds],
                         "samples": samples_by_term[t]})
            if len(bugs) >= 20:
                break

        complaints = [{"date": _date(p["ts"]), "label": label, "text": S(p["text"])}
                      for p, label in self.caught_prompts()][:60]
        proj = defaultdict(lambda: {"prompts": 0, "first": None, "last": None})
        for p in self.prompts:
            if not p.get("project"):
                continue
            r = proj[p["project"]]
            r["prompts"] += 1
            r["first"] = r["first"] or _date(p["ts"])
            r["last"] = _date(p["ts"])
        sess_by_proj = Counter(v.get("project") for _, _, v in self.sessions if v.get("project"))
        projects = [{"name": k, "prompts": v["prompts"], "sessions": sess_by_proj.get(k, 0),
                     "first": v["first"], "last": v["last"]}
                    for k, v in sorted(proj.items(), key=lambda kv: -kv[1]["prompts"])]
        by_month = defaultdict(list)
        for p in tp:
            by_month[time.strftime("%Y-%m", _lt(p["ts"]))].append(p)
        month_samples = {}
        for m, ps in sorted(by_month.items()):
            step = max(1, len(ps) // 20)
            month_samples[m] = [S(p["text"]) for p in ps[::step][:20]]
        return {
            "schema": SCHEMA,
            "note": "Redacted samples for the agent writing llm.json. Never rendered, never put in a link.",
            "year": self.year,
            "counts": {"prompts": len(self.prompts), "sessions": (stats.get("totals") or {}).get("sessions")},
            "night_prompts": night,
            "repeated_prompts": repeated,
            "session_titles": [{"date": _date(ts), "text": S(t)} for ts, t in self.all_titles()][-300:],
            "repeated_bug_candidates": bugs,
            "earliest_prompts": [item(p) for p in self.text_prompts[:15]],
            "latest_prompts": [item(p) for p in self.text_prompts[-15:]],
            "complaints": complaints,
            "projects": projects,
            "monthly_samples": month_samples,
        }


def build(sources, year, start, end, now, home_user, harnesses):
    b = Builder(sources, year, start, end, now, home_user, harnesses)
    stats = b.build()
    digest = b.digest(stats)
    return stats, digest
