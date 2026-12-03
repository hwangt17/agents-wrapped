"""Codex reader.

Sources (under the home folder):
- ``.codex/sessions/YYYY/MM/DD/rollout-*.jsonl`` and ``.codex/archived_sessions``:
  ``session_meta`` (who started it), ``turn_context`` (model, approval
  policy), ``event_msg`` (items, token counts, aborts).
- ``.codex/history.jsonl``: typed prompts; used only for sessions whose
  rollout file is gone, so nothing is counted twice.
- ``.codex/session_index.jsonl``: thread names.
- ``.codex/dictation-history`` / ``transcription-history.jsonl``: voice input.
- ``.codex/config.toml``, ``.codex/skills``: the rig.

Only interactive sessions count as the user's prompts. ``codex exec`` runs
and subagent threads are counted separately in ``sources``.
"""

import glob
import os
import re

from . import common
from .common import mark_feature, parse_ts

SOURCE_KEY = "codex"
TOOL = "Codex"

_AUTO = frozenset(("never",))
_ASK = frozenset(("on-request", "untrusted", "on-failure"))
_MACHINE_OPENERS = ("<", "# AGENTS.md", "# Context from my IDE", "<!--")
# The VS Code extension wraps the typed prompt in IDE context; the person's words follow this line.
_IDE_REQUEST = re.compile(r"^#+\s*My request for Codex:?\s*$", re.M)


def user_text(txt):
    """The person's own words in a user message, or None for machine text (AGENTS.md, IDE context
    with no request, injected tags)."""
    if not isinstance(txt, str):
        return None
    txt = txt.strip()
    if txt.startswith("# Context from my IDE"):
        m = _IDE_REQUEST.search(txt)
        txt = txt[m.end():].strip() if m else ""
    if not txt or txt.startswith(_MACHINE_OPENERS):
        return None
    return txt


def _approval_class(policy, collab):
    if collab == "plan":
        return "plan"
    if policy in _AUTO:
        return "auto"
    if policy in _ASK:
        return "ask"
    return None


def _item_text(item):
    out = []
    content = item.get("content")
    if isinstance(content, list):
        for c in content:
            if isinstance(c, dict) and isinstance(c.get("text"), str):
                out.append(c["text"])
    elif isinstance(content, str):
        out.append(content)
    if not out and isinstance(item.get("text"), str):
        out.append(item["text"])
    return "\n".join(out).strip()


def _year_maybe(path, year):
    """False only for files that can't hold an event of the year: a rollout's folder date is the day it
    started, so a session started in an earlier year may run into this one, never the other way."""
    m = re.search(r"[/\\](\d{4})[/\\]\d{2}[/\\]\d{2}[/\\]", path) or \
        re.search(r"rollout-(\d{4})-", os.path.basename(path))
    return not m or int(m.group(1)) <= year


class _Reader(object):
    def __init__(self, home, start, end, year):
        self.home = home
        self.cdir = os.path.join(home, ".codex")
        self.start = start
        self.end = end
        self.year = year
        self.src = common.new_source(SOURCE_KEY, TOOL)
        self.kinds = {"interactive": 0, "exec": 0, "subagent": 0}
        self.known_sessions = set()
        self.unpriced_models = set()
        self.oldest = None

    def in_year(self, ts):
        return ts is not None and self.start <= ts < self.end

    def read_sessions(self):
        files = glob.glob(os.path.join(self.cdir, "sessions", "**", "*.jsonl"), recursive=True)
        files += glob.glob(os.path.join(self.cdir, "archived_sessions", "**", "*.jsonl"),
                           recursive=True)
        for f in sorted(set(files)):
            if _year_maybe(f, self.year):
                self.read_file(f)

    def read_file(self, path):
        src = self.src
        kind = None
        sid = None
        cwd = None
        role = None
        model = None
        approval = None
        collab = None
        act = common.Activity()
        turns = []
        cur = None
        last_end = None
        pending = None
        prev_total = None
        seen_year = False   # any event inside the year (a file started last year may have none)
        user_items = 0
        fallback = []   # (ts, text) from response_item user messages
        legacy_replies = common.Counter()
        item_replies = 0
        for o in common.iter_jsonl(path):
            t = o.get("type")
            p = o.get("payload")
            if not isinstance(p, dict):
                p = {}
            ts = parse_ts(o.get("timestamp"))
            if t == "session_meta":
                if kind is None:
                    sid = p.get("id") or p.get("session_id")
                    cwd = p.get("cwd")
                    source = p.get("source")
                    orig = p.get("originator") or ""
                    if isinstance(source, dict) and "subagent" in source:
                        kind = "subagent"
                        role = p.get("agent_role")
                        if not role:
                            spawn = (source.get("subagent") or {})
                            if isinstance(spawn, dict):
                                ts_ = spawn.get("thread_spawn") or {}
                                role = ts_.get("agent_role") if isinstance(ts_, dict) else None
                    elif source == "exec" or orig == "codex_exec":
                        kind = "exec"
                    else:
                        kind = "interactive"
                continue
            if t == "turn_context":
                model = p.get("model") or model
                approval = p.get("approval_policy") or approval
                cm = p.get("collaboration_mode")
                if isinstance(cm, dict):
                    collab = cm.get("mode") or collab
                if collab == "plan" and self.in_year(ts):
                    mark_feature(src, "Plan mode", ts)
                continue
            if not self.in_year(ts):
                # keep the running token total, so the year's first count adds only its own part
                if t == "event_msg" and p.get("type") == "token_count":
                    info = p.get("info")
                    if isinstance(info, dict) and isinstance(info.get("total_token_usage"), dict):
                        prev_total = info["total_token_usage"]
                continue
            seen_year = True
            if self.oldest is None or ts < self.oldest:
                self.oldest = ts
            interactive = kind in (None, "interactive")
            if interactive:
                act.add(ts)
            if t == "response_item":
                pt = p.get("type")
                if pt == "message" and p.get("role") == "user" and interactive:
                    txt = user_text(_item_text(p))
                    if txt:
                        fallback.append((ts, txt))
                continue
            if t != "event_msg":
                continue
            et = p.get("type")
            if et == "item_completed":
                item = p.get("item")
                if not isinstance(item, dict):
                    continue
                it = item.get("type")
                if it == "UserMessage":
                    user_items += 1
                    if not interactive:
                        continue
                    txt = user_text(_item_text(item))
                    if not txt:
                        continue
                    wait = None
                    if cur is not None and last_end is not None and last_end >= cur["ts"]:
                        wait = ts - last_end
                    cur = {"ts": ts, "session": "codex:%s" % sid, "mode": _approval_class(approval, collab),
                           "interrupted": False, "last": False, "cost": None,
                           "wait": wait, "text": txt, "words": 0,
                           "prev_words": cur["words"] if (cur is not None and wait is not None) else None}
                    turns.append(cur)
                    if pending is not None:
                        pending["next"] = txt
                        pending = None
                elif it == "AgentMessage":
                    item_replies += 1
                    src["replies"][model or "unknown"] += 1
                    last_end = ts
                    if interactive:
                        w = common.count_phrases(src, _item_text(item))
                        if cur is not None:
                            cur["words"] = cur.get("words", 0) + w
                elif it == "McpToolCall":
                    server = item.get("server")
                    if isinstance(server, str) and server:
                        src["mcp"][server] += 1
                        mark_feature(src, "MCP", ts)
                elif it == "CollabAgentToolCall" or it == "SubAgentActivity":
                    mark_feature(src, "Subagents", ts)
                elif it == "ContextCompaction":
                    if interactive:
                        src["compactions"].append(ts)
                elif it == "WebSearch":
                    tok = self._tok(model)
                    tok["web_searches"] += 1
            elif et == "user_message" and interactive:
                # older rollout format
                txt = user_text(p.get("message"))
                if txt:
                    user_items += 1
                    cur = {"ts": ts, "session": "codex:%s" % sid, "mode": _approval_class(approval, collab),
                           "interrupted": False, "last": False, "cost": None,
                           "wait": (ts - last_end) if (cur and last_end and last_end >= cur["ts"]) else None,
                           "text": txt.strip()}
                    turns.append(cur)
                    if pending is not None:
                        pending["next"] = cur["text"]
                        pending = None
            elif et == "agent_message":
                # older rollouts; counted only if the file has no AgentMessage items
                legacy_replies[model or "unknown"] += 1
                last_end = ts
            elif et == "token_count":
                info = p.get("info")
                if isinstance(info, dict) and isinstance(info.get("total_token_usage"), dict):
                    total = info["total_token_usage"]
                    if prev_total is None:
                        delta = total
                    else:
                        delta = {k: (total.get(k) or 0) - (prev_total.get(k) or 0) for k in total}
                    if all((v or 0) >= 0 for v in delta.values() if isinstance(v, (int, float))):
                        self._add_tokens(model, delta)
                    prev_total = total
                rl = p.get("rate_limits")
                if isinstance(rl, dict):
                    hit = bool(rl.get("rate_limit_reached_type"))
                    for k in ("primary", "secondary"):
                        w = rl.get(k)
                        if isinstance(w, dict) and (w.get("used_percent") or 0) >= 100:
                            hit = True
                    if hit:
                        src["limits"].append(ts)
            elif et == "turn_aborted":
                if p.get("reason") == "interrupted" and interactive:
                    secs = None
                    if isinstance(p.get("duration_ms"), (int, float)):
                        secs = p["duration_ms"] / 1000.0
                    elif cur is not None:
                        secs = ts - cur["ts"]
                    rec = {"ts": ts, "secs": secs, "next": None}
                    src["interrupts"].append(rec)
                    if cur is not None:
                        cur["interrupted"] = True
                    pending = rec
            elif et == "task_complete":
                last_end = ts
        if kind is None:
            kind = "interactive"
        if not item_replies:
            src["replies"].update(legacy_replies)
        if not seen_year:
            return
        self.kinds[kind] = self.kinds.get(kind, 0) + 1
        if sid:
            self.known_sessions.add(sid)
        if kind == "subagent":
            src["subagents"][role or "codex-subagent"] += 1
            return
        if kind != "interactive":
            return
        if not turns and fallback:
            for ts, txt in fallback:
                turns.append({"ts": ts, "session": "codex:%s" % sid, "mode": _approval_class(approval, collab),
                              "interrupted": False, "last": False, "cost": None,
                              "wait": None, "text": txt})
        act.finish()
        if act.first is None:
            return
        proj = common.project_name(cwd, self.home)
        key = "codex:%s" % (sid or os.path.basename(path))
        for tr in turns:
            tr["session"] = key
            src["prompts"].append({"ts": tr["ts"], "text": tr["text"], "session": key,
                                   "project": proj, "pasted": 0, "images": 0,
                                   "cmd": common.is_bare_command(tr["text"])})
        if turns:
            turns[-1]["last"] = True
            src["turns"].extend(turns)
        src["sessions"][key] = {"first": act.first, "last": act.last, "active": act.active,
                                "spans": act.spans, "prompts": len(turns), "title": None,
                                "project": proj, "transcript": True,
                                "last_turn": ((turns[-1]["ts"], last_end if (last_end and last_end >= turns[-1]["ts"]) else None)
                                              if turns else None)}

    def _tok(self, model):
        m = model or "unknown"
        return self.src["tokens"].setdefault(m, {
            "input": 0, "output": 0, "cache_read": 0, "cache_write": 0,
            "web_searches": 0, "cost_input": 0.0, "cost_output": 0.0, "cost_cache": 0.0,
            "cost_web": 0.0, "priced": False})

    def _add_tokens(self, model, d):
        tok = self._tok(model)
        inp = d.get("input_tokens") or 0
        cached = d.get("cached_input_tokens") or 0
        tok["input"] += max(0, inp - cached)
        tok["cache_read"] += cached
        tok["cache_write"] += d.get("cache_write_input_tokens") or 0
        tok["output"] += d.get("output_tokens") or 0
        # No list price is kept for Codex models; their tokens stay unpriced.
        self.unpriced_models.add(model or "unknown")

    def read_history(self):
        """Prompts from history.jsonl for sessions with no rollout file left."""
        path = os.path.join(self.cdir, "history.jsonl")
        if not os.path.isfile(path):
            return 0
        n = 0
        groups = {}
        for o in common.iter_jsonl(path):
            sid = o.get("session_id")
            ts = parse_ts(o.get("ts"))
            txt = o.get("text")
            if not self.in_year(ts) or not isinstance(txt, str) or not txt.strip():
                continue
            if sid and sid in self.known_sessions:
                continue
            key = "codex:%s" % (sid or "h%d" % int(ts // 1800))
            groups.setdefault(key, []).append((ts, txt.strip()))
        for key, items in groups.items():
            items.sort()
            act = common.Activity()
            for ts, txt in items:
                act.add(ts)
                self.src["prompts"].append({"ts": ts, "text": txt, "session": key, "project": None,
                                            "pasted": 0, "images": 0,
                                            "cmd": common.is_bare_command(txt)})
                n += 1
            act.finish()
            self.src["sessions"][key] = {"first": act.first, "last": act.last, "active": act.active,
                                         "spans": act.spans, "prompts": len(items), "title": None,
                                         "project": None, "transcript": False}
        return n

    def read_titles(self):
        path = os.path.join(self.cdir, "session_index.jsonl")
        for o in common.iter_jsonl(path):
            name = o.get("thread_name")
            key = "codex:%s" % o.get("id")
            s = self.src["sessions"].get(key)
            if not isinstance(name, str) or not name.strip() or s is None:
                continue
            s["title"] = name.strip()
            self.src["titles"].append((s["first"], name.strip()))

    def read_voice(self):
        paths = glob.glob(os.path.join(self.cdir, "dictation-history", "**", "*"), recursive=True)
        paths.append(os.path.join(self.cdir, "transcription-history.jsonl"))
        for p in paths:
            if not os.path.isfile(p):
                continue
            objs = []
            if p.endswith(".jsonl"):
                objs = list(common.iter_jsonl(p))
            elif p.endswith(".json"):
                d = common.read_json(p, None)
                objs = d if isinstance(d, list) else ([d] if isinstance(d, dict) else [])
            for o in objs:
                if not isinstance(o, dict):
                    continue
                txt = o.get("text") or o.get("transcript") or o.get("transcription")
                ts = parse_ts(o.get("ts") or o.get("timestamp") or o.get("created_at"))
                if isinstance(txt, str) and txt.strip() and (ts is None or self.in_year(ts)):
                    self.src["voice"].append((ts, txt.strip()))

    def read_rig(self):
        mcp = set()
        hooks = 0
        cfg = os.path.join(self.cdir, "config.toml")
        try:
            with open(cfg, "r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    m = re.match(r'^\s*\[mcp_servers\.("?)([^\]".]+)\1\]\s*$', line)
                    if m:
                        mcp.add(m.group(2))
                    if re.match(r"^\s*\[\[hooks\.", line):
                        hooks += 1
        except OSError:
            pass
        skills = set(os.path.basename(os.path.dirname(p))
                     for p in glob.glob(os.path.join(self.cdir, "skills", "*", "SKILL.md")))
        self.src["rig"] = {"mcp_servers": sorted(mcp), "skills": sorted("codex:" + s for s in skills),
                           "hooks": hooks}

    def finish(self):
        cov = self.src["coverage"]
        cov["sessions_interactive"] = self.kinds.get("interactive", 0)
        cov["exec_runs"] = self.kinds.get("exec", 0)
        cov["subagent_threads"] = self.kinds.get("subagent", 0)
        cov["unpriced_models"] = sorted(self.unpriced_models)
        if self.oldest is not None:
            cov["oldest_session_ts"] = self.oldest
        return self.src


def collect(home, start, end, year):
    cdir = os.path.join(home, ".codex")
    if not os.path.isdir(cdir):
        return None
    r = _Reader(home, start, end, year)
    r.read_rig()
    r.read_sessions()
    r.read_history()
    r.read_titles()
    r.read_voice()
    return r.finish()
