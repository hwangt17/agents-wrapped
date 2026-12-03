"""Claude Code reader.

Sources (all under the home folder):
- ``.claude/history.jsonl``: every typed prompt, all year. The only source
  for prompt text metrics, so prompts are never counted twice.
- ``.claude/projects/*/*.jsonl``: transcripts, kept for ``cleanupPeriodDays``.
  Used for tokens, models, tools, turns, interrupts, titles and limits.
  Subagent transcripts live in ``<session>/subagents/**.jsonl``.
- ``.claude.json``: lifetime counters (skillUsage, promptQueueUseCount).
- ``.claude/settings*.json``, ``.claude/skills``, plugins, MCP config and
  ``CLAUDE.md`` files: the rig.
"""

import bisect
import glob
import os
import re
import time

from . import common
from .common import mark_feature, parse_ts

SOURCE_KEY = "claude_code"
TOOL = "Claude Code"

# Line types that never matter here. They are skipped before any other work.
_SKIP_TYPES = frozenset((
    "api-request", "api-request-blob", "api-request-shape", "data-flow-records",
    "file-history-snapshot", "file-history-delta", "atis-latch", "mode",
    "frame-link", "artifact-comment-monitor", "artifact-autoreact-ledger",
    "last-prompt", "tools-used", "derived-from", "agent-name",
))

_HUMAN_SOURCES = frozenset(("typed", "queued", "suggestion_accepted"))
_INTERRUPT = "[Request interrupted by user"
_CONTINUED = "This session is being continued from a previous conversation"
_AUTO_MODES = frozenset(("auto", "bypassPermissions", "acceptEdits", "dontAsk"))
# "/name args": a slash command at the start (not a path like /Users/x/shot.png)
_SLASH = re.compile(r"^\s*/([\w:.\-]+)(?:\s|$)")

# ---------------------------------------------------------------------------
# List prices in USD per million tokens, from Anthropic's public price list
# as cached on 2026-11-03. Keys are matched as prefixes of the model id,
# longest first. ``cache_read`` values marked "derived" are 0.1x input, the
# standard cache-read multiplier, because the list gives no separate figure.
# Cache writes are priced at 1.25x input (5-minute) and 2x input (1-hour),
# the standard multipliers. Web search is $10 per 1,000 searches.
# ---------------------------------------------------------------------------
PRICES_DATE = "2026-11-03"
PRICES = {
    "claude-fable-5-2": (8.00, 40.00, 0.20),
    "claude-mythos-5-2": (8.00, 40.00, 0.20),
    "claude-fable-5-1": (10.00, 50.00, 1.00),    # cache read derived
    "claude-mythos-5-1": (10.00, 50.00, 1.00),   # cache read derived
    "claude-fable-5": (10.00, 50.00, 1.00),      # cache read derived
    "claude-mythos-5": (10.00, 50.00, 1.00),     # cache read derived
    "claude-opus-5-5": (4.00, 20.00, 0.20),
    "claude-opus-5": (5.00, 25.00, 0.50),        # cache read derived
    "claude-opus-4-8": (5.00, 25.00, 0.50),      # cache read derived
    "claude-opus-4-7": (5.00, 25.00, 0.50),      # cache read derived
    "claude-opus-4-6": (5.00, 25.00, 0.50),      # cache read derived
    "claude-opus-4-5": (5.00, 25.00, 0.50),      # cache read derived
    "claude-opus-4": (15.00, 75.00, 1.50),       # opus 4 / 4.1, cache read derived
    "claude-sonnet-5-5": (2.00, 10.00, 0.10),
    "claude-sonnet-5": (2.00, 10.00, 0.20),      # cache read derived
    "claude-sonnet-4": (3.00, 15.00, 0.30),      # sonnet 4 / 4.5 / 4.6, cache read derived
    "claude-haiku-5-5": (0.10, 0.50, 0.01),      # cache read derived
    "claude-haiku-4-5": (1.00, 5.00, 0.10),      # cache read derived
}
_PRICE_KEYS = sorted(PRICES, key=len, reverse=True)
CACHE_WRITE_5M = 1.25
CACHE_WRITE_1H = 2.0
WEB_SEARCH_PER_CALL = 10.0 / 1000.0


def price_for(model):
    if not model:
        return None
    m = model.lower()
    for k in _PRICE_KEYS:
        if m.startswith(k):
            return PRICES[k]
    return None


def usage_cost(model, u):
    """(input, output, cache_read, web) cost in USD of one usage dict.

    Cache writes are billed with input. Returns None when the model has no
    list price.
    """
    p = price_for(model)
    if p is None:
        return None
    pin, pout, pread = p
    cw = u.get("cache_creation") or {}
    w1h = cw.get("ephemeral_1h_input_tokens") or 0
    w5m = cw.get("ephemeral_5m_input_tokens")
    total_w = u.get("cache_creation_input_tokens") or 0
    if w5m is None:
        w5m = max(0, total_w - w1h)
    web = ((u.get("server_tool_use") or {}).get("web_search_requests") or 0)
    cin = ((u.get("input_tokens") or 0) * pin
           + w5m * pin * CACHE_WRITE_5M + w1h * pin * CACHE_WRITE_1H) / 1e6
    cout = (u.get("output_tokens") or 0) * pout / 1e6
    cread = (u.get("cache_read_input_tokens") or 0) * pread / 1e6
    return cin, cout, cread, web * WEB_SEARCH_PER_CALL


def mode_class(mode):
    if not mode:
        return None
    if mode in _AUTO_MODES:
        return "auto"
    if mode == "plan":
        return "plan"
    if mode == "default":
        return "ask"
    return None


def _text_of(content):
    if isinstance(content, str):
        return content
    out = []
    if isinstance(content, list):
        for b in content:
            if isinstance(b, dict) and b.get("type") == "text":
                out.append(b.get("text") or "")
    return "\n".join(out)


def _local_hour(ts):
    return time.localtime(ts).tm_hour


class _Reader(object):
    def __init__(self, home, start, end, notes):
        self.home = home
        self.start = start
        self.end = end
        self.notes = notes
        self.src = common.new_source(SOURCE_KEY, TOOL)
        self.seen_ids = set()       # hashes of assistant message ids, all files
        self.accounts = set()
        self.compactions = 0
        self.oldest = None
        self.newest = None
        self.files = 0
        self.bad_files = 0
        self.task_calls = 0
        self.task_types = {}
        self.user_skills = set()
        self.prompt_skills = set()  # lower-case names whose "/name ..." is a prompt (skills, custom commands)
        self.seen_users = {}        # uuids of user lines already read (resumed sessions copy them) -> its turn
        self.history_sessions = set()
        self.last_words = 0

    def in_year(self, ts):
        return ts is not None and self.start <= ts < self.end

    # ----------------------------------------------------------- history
    def read_history(self):
        path = os.path.join(self.home, ".claude", "history.jsonl")
        if not os.path.isfile(path):
            return 0
        src = self.src
        n = 0
        cmds = 0
        pseudo = {}
        mine = []           # this file's prompts: commands are told apart once project commands are known
        proj_paths = set()
        for o in common.iter_jsonl(path):
            ts = parse_ts(o.get("timestamp"))
            if not self.in_year(ts):
                continue
            text = o.get("display")
            if not isinstance(text, str):
                continue
            proj_path = o.get("project")
            proj = common.project_name(proj_path, self.home)
            sid = o.get("sessionId")
            if not sid:
                # Old entries have no session id: group a project's prompts
                # that are at most 30 minutes apart.
                prev = pseudo.get(proj)
                if prev and ts - prev[1] <= 1800:
                    sid = prev[0]
                else:
                    sid = "p%s:%d" % (proj, int(ts))
                pseudo[proj] = (sid, ts)
            pasted = o.get("pastedContents") or {}
            n_paste = 0
            n_img = 0
            if isinstance(pasted, dict):
                for v in pasted.values():
                    if isinstance(v, dict) and v.get("type") == "image":
                        n_img += 1
                    else:
                        n_paste += 1
            n_img += len(re.findall(r"\[Image #\d+\]", text))
            if isinstance(proj_path, str) and proj_path:
                proj_paths.add(proj_path)
            rec = {"ts": ts, "text": text, "session": sid, "project": proj,
                   "pasted": n_paste, "images": n_img, "cmd": False}
            src["prompts"].append(rec)
            mine.append(rec)
            self.history_sessions.add(sid)
            n += 1
            low = text.strip().lower()
            if low.startswith("/"):
                name = low[1:].split()[0] if len(low) > 1 else ""
                if name == "plan":
                    mark_feature(src, "Plan mode", ts)
                elif name == "hooks":
                    mark_feature(src, "Hooks", ts)
                elif name == "mcp":
                    mark_feature(src, "MCP", ts)
                elif name in ("agents", "workflow", "workflows"):
                    mark_feature(src, "Subagents", ts)
                if name and name in self.user_skills:
                    mark_feature(src, "Custom skills", ts)
                    first = src["skill_first"].get(name)
                    if first is None or ts < first:
                        src["skill_first"][name] = ts
            if proj_path and re.search(r"[/\\](?:\.claude[/\\])?worktrees[/\\]", proj_path):
                mark_feature(src, "Worktrees", ts)
        # a project's own commands and skills ("/deploy staging") are prompts too
        for pp in proj_paths:
            pdir = os.path.join(pp, ".claude")
            if not os.path.isdir(pdir):
                continue
            for f in glob.glob(os.path.join(pdir, "commands", "**", "*.md"), recursive=True):
                self.prompt_skills.add(os.path.splitext(os.path.basename(f))[0].lower())
            for f in glob.glob(os.path.join(pdir, "skills", "*", "SKILL.md")):
                self.prompt_skills.add(os.path.basename(os.path.dirname(f)).lower())
        for rec in mine:
            rec["cmd"] = bool(common.is_bare_command(rec["text"]) or self.is_command_line(rec["text"]))
            if rec["cmd"]:
                cmds += 1
        src["coverage"]["history_prompts"] = n
        src["coverage"]["commands"] = cmds
        return n

    def is_command_line(self, text):
        """A shell line typed in bash mode ("!git status") or a built-in slash command with
        arguments ("/model opus"). Skills and custom commands ("/review the diff") stay prompts."""
        t = text.lstrip()
        if t.startswith("!"):
            return True
        m = _SLASH.match(t)
        if not m:
            return False
        name = m.group(1).lower()
        short = name.split(":")[-1]
        return name not in self.prompt_skills and short not in self.prompt_skills

    # ------------------------------------------------------- transcripts
    def read_transcripts(self):
        root = os.path.join(self.home, ".claude", "projects")
        if not os.path.isdir(root):
            return
        try:
            proj_dirs = sorted(os.listdir(root))
        except OSError:
            return
        for d in proj_dirs:
            pdir = os.path.join(root, d)
            if not os.path.isdir(pdir):
                continue
            try:
                entries = os.listdir(pdir)
            except OSError:
                continue
            mains = {}
            subdirs = set()
            for e in entries:
                full = os.path.join(pdir, e)
                if e.endswith(".jsonl") and os.path.isfile(full):
                    mains[e[:-6]] = full
                elif os.path.isdir(full):
                    subdirs.add(e)
            for sid in sorted(set(mains) | subdirs):
                turns = None
                if sid in mains:
                    turns = self.read_main(mains[sid], sid)
                if sid in subdirs:
                    subs = glob.glob(os.path.join(pdir, sid, "**", "*.jsonl"),
                                     recursive=True)
                    for f in sorted(subs):
                        self.read_sub(f, sid, turns)

    def _cover(self, ts):
        if self.oldest is None or ts < self.oldest:
            self.oldest = ts
        if self.newest is None or ts > self.newest:
            self.newest = ts

    def _usage(self, model, u, ts):
        tok = self.src["tokens"].setdefault(model, {
            "input": 0, "output": 0, "cache_read": 0, "cache_write": 0,
            "web_searches": 0, "cost_input": 0.0, "cost_output": 0.0, "cost_cache": 0.0,
            "cost_web": 0.0, "priced": price_for(model) is not None})
        tok["input"] += u.get("input_tokens") or 0
        tok["output"] += u.get("output_tokens") or 0
        tok["cache_read"] += u.get("cache_read_input_tokens") or 0
        tok["cache_write"] += u.get("cache_creation_input_tokens") or 0
        tok["web_searches"] += ((u.get("server_tool_use") or {}).get("web_search_requests") or 0)
        c = usage_cost(model, u)
        if c is None:
            return 0.0
        tok["cost_input"] += c[0]
        tok["cost_output"] += c[1]
        tok["cost_cache"] += c[2]
        tok["cost_web"] += c[3]
        return sum(c)

    def _tool(self, name, inp, ts, main):
        src = self.src
        if not isinstance(name, str):
            return
        if not isinstance(inp, dict):
            inp = {}
        if name == "Skill":
            skill = inp.get("skill") or inp.get("name") or inp.get("command")
            if isinstance(skill, str) and skill:
                skill = skill.lstrip("/")
                src["skills"][skill] += 1
                first = src["skill_first"].get(skill)
                if first is None or ts < first:
                    src["skill_first"][skill] = ts
                if skill in self.user_skills:
                    mark_feature(src, "Custom skills", ts)
        elif name in ("Task", "Agent"):
            self.task_calls += 1
            t = inp.get("subagent_type") or "general-purpose"
            if isinstance(t, str):
                self.task_types[t] = self.task_types.get(t, 0) + 1
            mark_feature(src, "Subagents", ts)
        elif name == "Workflow":
            mark_feature(src, "Subagents", ts)
        elif name.startswith("mcp__"):
            parts = name.split("__")
            if len(parts) >= 3 and parts[1]:
                src["mcp"][parts[1]] += 1
                mark_feature(src, "MCP", ts)
        elif name == "EnterWorktree":
            mark_feature(src, "Worktrees", ts)
        elif name in ("ExitPlanMode", "EnterPlanMode"):
            mark_feature(src, "Plan mode", ts)

    def _assistant(self, o, ts, main, file_ids, state):
        """Handle one assistant line. Returns the cost of a new message."""
        src = self.src
        m = o.get("message")
        if not isinstance(m, dict):
            return 0.0
        model = m.get("model") or ""
        content = m.get("content")
        if model == "<synthetic>" or o.get("isApiErrorMessage"):
            if o.get("error") == "rate_limit" or common.LIMIT_RX.search(_text_of(content)[:400]):
                src["limits"].append(ts)
            return 0.0
        mid = m.get("id") or o.get("requestId") or o.get("uuid")
        h = hash(mid) if mid else None
        if h is not None and h in self.seen_ids:
            return 0.0  # copied from another file (resumed session)
        cost = 0.0
        if h is None or h not in file_ids:
            if h is not None:
                file_ids.add(h)
            src["replies"][model] += 1
            u = m.get("usage")
            if isinstance(u, dict):
                cost = self._usage(model, u, ts)
            if main and state is not None:
                prev = state.get("model")
                if prev and model and prev != model:
                    src["switches"].append((ts, model))
                if model:
                    state["model"] = model
        if isinstance(content, list):
            for b in content:
                if not isinstance(b, dict):
                    continue
                bt = b.get("type")
                if bt == "tool_use":
                    self._tool(b.get("name"), b.get("input"), ts, main)
                elif bt == "text" and main:
                    self.last_words += common.count_phrases(src, b.get("text"))
        elif isinstance(content, str) and main:
            self.last_words += common.count_phrases(src, content)
        return cost

    def read_main(self, path, sid):
        """Read one main-session transcript. Returns its turns for subagents."""
        src = self.src
        self.files += 1
        act = common.Activity()
        file_ids = set()
        state = {"model": None}
        mode = None
        turns = []
        cur = None
        last_asst = None
        last_human = None
        pending = None
        title = custom = summary = None
        cwd = None
        prs = set()
        good = 0
        owner = None
        cur_open = False
        n_human = 0             # human turns in this file, copied ones included
        try:
            fh = open(path, "r", encoding="utf-8", errors="replace")
        except OSError:
            self.bad_files += 1
            return turns
        with fh:
            for line in fh:
                try:
                    o = common.json.loads(line)
                except ValueError:
                    continue
                if not isinstance(o, dict):
                    continue
                good += 1
                t = o.get("type")
                if t in _SKIP_TYPES:
                    continue
                if t == "permission-mode":
                    mode = o.get("permissionMode") or mode
                    continue
                if t == "ai-title":
                    title = o.get("aiTitle") or title
                    continue
                if t == "custom-title":
                    custom = o.get("customTitle") or custom
                    continue
                if t == "summary":
                    summary = o.get("summary") or summary
                    continue
                if t == "session-owner":
                    if o.get("accountUuid"):
                        # Only a hash is kept, in memory; ids are never written.
                        h = hash(o.get("accountUuid"))
                        self.accounts.add(h)
                        if owner is None:
                            owner = h
                    continue
                ts = parse_ts(o.get("timestamp"))
                if t == "pr-link":
                    num = o.get("prNumber") or o.get("prUrl")
                    if num is not None and (ts is None or self.in_year(ts)):
                        prs.add((o.get("prRepository"), num))
                    continue
                if ts is None or not self.in_year(ts):
                    continue
                self._cover(ts)
                act.add(ts)
                if cwd is None and isinstance(o.get("cwd"), str):
                    cwd = o["cwd"]
                    if re.search(r"[/\\]\.claude[/\\]worktrees[/\\]", cwd):
                        mark_feature(src, "Worktrees", ts)
                pm = o.get("permissionMode")
                if pm:
                    mode = pm
                    if pm == "plan":
                        mark_feature(src, "Plan mode", ts)
                side = o.get("isSidechain") is True
                if t == "assistant":
                    self.last_words = 0
                    cost = self._assistant(o, ts, not side, file_ids, state)
                    real = (o.get("message") or {}).get("model") != "<synthetic>" \
                        if isinstance(o.get("message"), dict) else True
                    if not side and real:
                        last_asst = ts
                        if cur is not None and cur_open:
                            cur["end"] = ts
                        if cur is not None:
                            cur["cost"] += cost
                            cur["words"] += self.last_words
                        if (last_human is not None and ts - last_human >= 3600
                                and 1 <= _local_hour(ts) <= 4):
                            mark_feature(src, "Runs while you sleep", ts)
                    elif turns:
                        i = bisect.bisect_right([x["ts"] for x in turns], ts) - 1
                        if i >= 0:
                            turns[i]["cost"] += cost
                    continue
                if t == "system":
                    st = o.get("subtype")
                    if st == "turn_duration" and not side:
                        last_asst = ts
                        if cur is not None and cur_open:
                            cur["end"] = ts
                    elif st == "compact_boundary":
                        self.compactions += 1
                        src["compactions"].append(ts)
                    if o.get("hookInfos") or o.get("hookCount") or st == "stop_hook_summary":
                        mark_feature(src, "Hooks", ts)
                    continue
                if t == "attachment":
                    a = o.get("attachment")
                    if isinstance(a, dict) and str(a.get("type", "")).startswith("hook_"):
                        mark_feature(src, "Hooks", ts)
                    continue
                if t != "user" or side:
                    continue
                # a resumed session copies the earlier turns: read each user line once
                uid = o.get("uuid")
                dup = False
                hu = None
                if uid:
                    hu = hash(uid)
                    if hu in self.seen_users:
                        dup = True
                        first = self.seen_users[hu]
                        if first is not None:
                            first["solo"] = False   # its session was resumed, so it went on
                    else:
                        self.seen_users[hu] = None
                if o.get("turnOrigin") == "scheduled":
                    mark_feature(src, "Runs while you sleep", ts)
                _org = o.get("origin")
                _okind = _org.get("kind") if isinstance(_org, dict) else None
                _ps = o.get("promptSource")
                if (_okind and _okind != "human") or (_ps and _ps not in _HUMAN_SOURCES):
                    cur_open = False   # an agent, schedule or notification took over
                if o.get("isMeta") or o.get("isCompactSummary") or o.get("isVisibleInTranscriptOnly"):
                    continue
                msg = o.get("message")
                if not isinstance(msg, dict):
                    continue
                content = msg.get("content")
                texts = []
                tool_result = False
                if isinstance(content, str):
                    texts.append(content)
                elif isinstance(content, list):
                    for b in content:
                        if not isinstance(b, dict):
                            continue
                        if b.get("type") == "text":
                            texts.append(b.get("text") or "")
                        elif b.get("type") == "tool_result":
                            tool_result = True
                if any(x.startswith(_INTERRUPT) for x in texts):
                    rec = {"ts": ts, "secs": (ts - cur["ts"]) if cur else None,
                           "next": None}
                    if not dup:
                        src["interrupts"].append(rec)
                    if cur is not None:
                        cur["interrupted"] = True
                    pending = rec
                    continue
                if tool_result:
                    continue
                text = "\n".join(texts).strip()
                if not text:
                    continue
                ps = o.get("promptSource")
                origin = o.get("origin")
                okind = origin.get("kind") if isinstance(origin, dict) else None
                if ps is not None or okind is not None:
                    human = ps in _HUMAN_SOURCES or okind == "human"
                else:
                    human = (not text.startswith("<") and not text.startswith("Caveat:")
                             and o.get("userType", "external") == "external")
                if not human or text.startswith("<") or text.startswith(_CONTINUED):
                    # An agent, schedule or notification took over: the
                    # person's turn ended at its last reply.
                    cur_open = False
                    continue
                wait = None
                if cur is not None and last_asst is not None and last_asst >= cur["ts"]:
                    wait = ts - last_asst
                cur = {"ts": ts, "session": sid, "mode": mode_class(mode),
                       "interrupted": False, "last": False, "cost": 0.0,
                       "wait": wait, "text": text, "words": 0, "end": None,
                       "prev_words": cur["words"] if (cur is not None and wait is not None) else None}
                n_human += 1
                if not dup:
                    turns.append(cur)
                    if hu is not None:
                        self.seen_users[hu] = cur
                # a copied turn still moves the reading position (waits and Esc timing), uncounted
                cur_open = True
                last_human = ts
                if pending is not None:
                    pending["next"] = text
                    pending = None
        if good == 0:
            self.bad_files += 1
        self.seen_ids.update(file_ids)
        act.finish()
        if turns:
            turns[-1]["last"] = True
            # the only turn of a one-prompt session (a resumed session's copied turns count too)
            turns[-1]["solo"] = n_human == 1
            src["turns"].extend(turns)
        proj = common.project_name(cwd, self.home) if cwd else None
        if prs and proj:
            src["prs"].setdefault(proj, set()).update(prs)
        name = custom or title or summary
        if act.first is not None:
            src["sessions"][sid] = {
                "first": act.first, "last": act.last, "active": act.active,
                "spans": act.spans, "prompts": len(turns), "title": name,
                "project": proj, "transcript": True, "owner": owner,
                "last_turn": (turns[-1]["ts"], turns[-1]["end"]) if turns else None,
            }
            if name:
                src["titles"].append((act.first, name))
        return turns

    def read_sub(self, path, sid, turns):
        """Read one subagent transcript: tokens, tools and models only."""
        src = self.src
        self.files += 1
        file_ids = set()
        seen_ts = False
        checked_cwd = False
        turn_ts = [x["ts"] for x in turns] if turns else []
        for o in common.iter_jsonl(path):
            if o.get("type") != "assistant":
                continue
            ts = parse_ts(o.get("timestamp"))
            if not self.in_year(ts):
                continue
            if not checked_cwd and isinstance(o.get("cwd"), str):
                checked_cwd = True
                if re.search(r"[/\\]\.claude[/\\]worktrees[/\\]", o["cwd"]):
                    mark_feature(src, "Worktrees", ts)
            seen_ts = True
            self._cover(ts)
            cost = self._assistant(o, ts, False, file_ids, None)
            if cost and turn_ts:
                i = bisect.bisect_right(turn_ts, ts) - 1
                if i >= 0:
                    turns[i]["cost"] += cost
        self.seen_ids.update(file_ids)
        if seen_ts:
            meta = common.read_json(path[:-6] + ".meta.json", {}) or {}
            atype = meta.get("agentType") if isinstance(meta, dict) else None
            src["subagents"][atype or "unknown"] += 1

    # -------------------------------------------------------------- rig
    def read_config(self):
        src = self.src
        cdir = os.path.join(self.home, ".claude")
        cj = common.read_json(os.path.join(self.home, ".claude.json"), {}) or {}
        if not isinstance(cj, dict):
            cj = {}
        su = cj.get("skillUsage")
        if isinstance(su, dict):
            self.prompt_skills.update(str(k).lower() for k in su)
            src["counters"]["skill_usage"] = {
                k: int((v or {}).get("usageCount") or 0)
                for k, v in su.items() if isinstance(v, dict)}
        if isinstance(cj.get("promptQueueUseCount"), int):
            src["counters"]["queued"] = cj["promptQueueUseCount"]
        first = parse_ts(cj.get("firstStartTime") or cj.get("claudeCodeFirstTokenDate"))
        if first:
            src["counters"]["first_start"] = first

        settings = []
        for name in ("settings.json", "settings.local.json"):
            s = common.read_json(os.path.join(cdir, name), None)
            if isinstance(s, dict):
                settings.append(s)
        hooks = 0
        for s in settings:
            hk = s.get("hooks")
            if isinstance(hk, dict):
                for groups in hk.values():
                    if not isinstance(groups, list):
                        continue
                    for g in groups:
                        if isinstance(g, dict) and isinstance(g.get("hooks"), list):
                            hooks += len(g["hooks"])
                        elif isinstance(g, dict):
                            hooks += 1
        enabled = {}
        for s in settings:
            ep = s.get("enabledPlugins")
            if isinstance(ep, dict):
                enabled.update(ep)

        # Skills: user skill folders plus skills inside enabled plugins.
        skill_names = set()
        for p in glob.glob(os.path.join(cdir, "skills", "*", "SKILL.md")):
            n = os.path.basename(os.path.dirname(p))
            skill_names.add(n)
            self.user_skills.add(n.lower())
        for p in glob.glob(os.path.join(cdir, "commands", "**", "*.md"), recursive=True):
            self.prompt_skills.add(os.path.splitext(os.path.basename(p))[0].lower())
        plugin_skills = set()
        inst = common.read_json(os.path.join(cdir, "plugins", "installed_plugins.json"), {}) or {}
        plugins = inst.get("plugins") if isinstance(inst, dict) else None
        n_plugins = 0
        if isinstance(plugins, dict):
            for pid, entries in plugins.items():
                if enabled and enabled.get(pid) is False:
                    continue
                n_plugins += 1
                if isinstance(entries, dict):
                    entries = [entries]
                if not isinstance(entries, list):
                    continue
                for e in entries[-1:]:
                    ip = e.get("installPath") if isinstance(e, dict) else None
                    if not ip or not os.path.isdir(ip):
                        continue
                    plug = pid.split("@")[0]
                    for p in glob.glob(os.path.join(ip, "skills", "*", "SKILL.md")):
                        plugin_skills.add(plug + ":" + os.path.basename(os.path.dirname(p)))
                    for p in glob.glob(os.path.join(ip, "commands", "*.md")):
                        self.prompt_skills.add(os.path.splitext(os.path.basename(p))[0].lower())

        # MCP servers configured anywhere Claude Code reads them.
        mcp = set()
        if isinstance(cj.get("mcpServers"), dict):
            mcp.update(cj["mcpServers"].keys())
        projects = cj.get("projects") if isinstance(cj.get("projects"), dict) else {}
        for pv in projects.values():
            if isinstance(pv, dict) and isinstance(pv.get("mcpServers"), dict):
                mcp.update(pv["mcpServers"].keys())
        mj = common.read_json(os.path.join(cdir, ".mcp.json"), None)
        if isinstance(mj, dict) and isinstance(mj.get("mcpServers"), dict):
            mcp.update(mj["mcpServers"].keys())

        # CLAUDE.md lines: the global file, its @-includes, and project files.
        md_files = set()
        gmd = os.path.join(cdir, "CLAUDE.md")
        if os.path.isfile(gmd):
            md_files.add(gmd)
            try:
                with open(gmd, "r", encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        m = re.match(r"^\s*@(\S+\.md)\s*$", line)
                        if m:
                            inc = os.path.expanduser(m.group(1)) if m.group(1).startswith("~") \
                                else os.path.join(cdir, m.group(1))
                            if os.path.isfile(inc):
                                md_files.add(inc)
            except OSError:
                pass
        for pp in set(projects.keys()):
            if not isinstance(pp, str) or os.path.normpath(pp) == os.path.normpath(self.home):
                continue
            for rel in ("CLAUDE.md", os.path.join(".claude", "CLAUDE.md"), "CLAUDE.local.md"):
                f = os.path.join(pp, rel)
                if os.path.isfile(f):
                    md_files.add(os.path.realpath(f))
        md_lines = 0
        for f in md_files:
            try:
                with open(f, "rb") as fh:
                    md_lines += sum(1 for _ in fh)
            except OSError:
                pass

        self.prompt_skills.update(n.lower() for n in skill_names)
        self.prompt_skills.update(n.lower() for n in plugin_skills)
        self.prompt_skills.update(n.split(":")[-1].lower() for n in plugin_skills)
        src["rig"] = {
            "hooks": hooks,
            "mcp_servers": sorted(mcp),
            "skills": sorted(skill_names | plugin_skills),
            "plugins": n_plugins,
            "claude_md_lines": md_lines if md_files else None,
        }

    def finish(self):
        src = self.src
        # Sessions known only from history.jsonl (older than the transcripts):
        # active time comes from prompt timestamps alone, a lower bound.
        by_sess = {}
        for p in src["prompts"]:
            by_sess.setdefault(p["session"], []).append(p)
        for sid, ps in by_sess.items():
            s = src["sessions"].get(sid)
            if s is not None:
                s["prompts"] = len([p for p in ps if not p["cmd"]]) or s["prompts"]
                if s.get("project") is None:
                    s["project"] = ps[0]["project"]
                continue
            act = common.Activity()
            for p in sorted(ps, key=lambda x: x["ts"]):
                act.add(p["ts"])
            act.finish()
            src["sessions"][sid] = {
                "first": act.first, "last": act.last, "active": act.active,
                "spans": act.spans, "prompts": len([p for p in ps if not p["cmd"]]),
                "title": None, "project": ps[0]["project"], "transcript": False,
            }
        # Transcript sessions with no history entry and no human turn are
        # headless runs, not the user's sessions.
        for sid in list(src["sessions"]):
            s = src["sessions"][sid]
            if s.get("transcript") and sid not in by_sess and not s["prompts"]:
                s["headless"] = True
        if self.task_types and not src["subagents"]:
            for k, v in self.task_types.items():
                src["subagents"][k] += v
        cov = src["coverage"]
        cov["transcript_files"] = self.files
        cov["unreadable_files"] = self.bad_files
        cov["transcript_turns"] = len(src["turns"])
        cov["agent_tool_calls"] = self.task_calls
        cov["compactions"] = self.compactions
        cov["accounts_seen"] = len(self.accounts)
        if self.oldest is not None:
            cov["oldest_transcript_ts"] = self.oldest
            cov["newest_transcript_ts"] = self.newest
        return src


def collect(home, start, end, notes):
    """Read Claude Code data. Returns a source dict or None if absent."""
    cdir = os.path.join(home, ".claude")
    if not os.path.isdir(cdir) and not os.path.isfile(os.path.join(home, ".claude.json")):
        return None
    r = _Reader(home, start, end, notes)
    r.read_config()      # first: user skill names help date "Custom skills"
    r.read_history()
    r.read_transcripts()
    return r.finish()
