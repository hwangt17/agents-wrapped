"""Gemini CLI reader.

Sources (under the home folder, or ``$GEMINI_CLI_HOME/.gemini``), per the gemini-cli source
(packages/core/src/services/chatRecordingTypes.ts, chatRecordingService.ts, core/logger.ts,
config/projectRegistry.ts):

- ``.gemini/tmp/<project>/chats/session-*.jsonl``: one session per file. The first line is the
  metadata (``sessionId``, ``projectHash``, ``startTime``, ``kind``); then message records
  (``id``, ``timestamp``, ``type`` user|gemini|info|error|warning, ``content``, ``displayContent``;
  gemini messages add ``model``, ``tokens`` {input, output, cached, thoughts, tool, total} and
  ``toolCalls``), plus ``$set`` / ``$patch`` / ``$rewindTo`` control lines.
- ``.gemini/tmp/<project>/chats/session-*.json``: the older whole-file format (the same metadata
  and a ``messages`` array).
- ``.gemini/tmp/<project>/chats/<parent-session>/<id>.jsonl``: subagent sessions.
- ``.gemini/tmp/<project>/logs.json``: every typed prompt (``sessionId``, ``timestamp``,
  ``type`` "user", ``message``); used only for sessions whose chat file is gone.
- ``.gemini/tmp/<project>/.project_root``: the project folder (newer slug-named folders).

Every prompt the person sent counts, including ones later rewound or dropped from the history:
``$rewindTo`` and ``$patch.removeIds`` change what the model remembers, not what was typed.
Gemini CLI records no interrupts and no approval mode, so it adds nothing to the Esc, trust and
patience cards, and no model switches. Tokens are kept, unpriced.
"""

import glob
import os

from . import common
from .common import mark_feature, parse_ts

SOURCE_KEY = "gemini_cli"
TOOL = "Gemini CLI"

# gemini-cli's isIgnoredUserContent (utils/sessionUtils.ts): slash commands, ? help and injected context
_IGNORED = ("/", "?", "<session_context>", "<hook_context>")


def gemini_dir(home):
    base = os.environ.get("GEMINI_CLI_HOME")
    if base and home == os.path.abspath(os.path.expanduser("~")):
        return os.path.join(base, ".gemini")
    return os.path.join(home, ".gemini")


def _text(content):
    """Typed text of a PartListUnion: a string, a part {text} or a list of them. Tool results
    (functionResponse parts) and files have no text and give ''."""
    if isinstance(content, str):
        return content
    if isinstance(content, dict):
        return content["text"] if isinstance(content.get("text"), str) and not content.get("thought") else ""
    if isinstance(content, list):
        return "".join(_text(p) for p in content)
    return ""


def _has_file(content):
    parts = content if isinstance(content, list) else [content]
    return sum(1 for p in parts if isinstance(p, dict) and ("inlineData" in p or "fileData" in p))


def read_session_file(path):
    """(metadata, [message records]) from a .json or .jsonl session file. Messages are deduped by
    id (the first version of a user message, the last of a gemini one); nothing is ever removed."""
    meta = {}
    order = []
    by_id = {}

    def add(m):
        if not isinstance(m, dict) or not isinstance(m.get("id"), str) or "$patch" in m:
            return
        mid = m["id"]
        if mid not in by_id:
            order.append(mid)
            by_id[mid] = m
        elif m.get("type") == "gemini":
            by_id[mid] = m

    if path.endswith(".jsonl"):
        first = True
        for o in common.iter_jsonl(path):
            if first and "sessionId" in o and "id" not in o:
                meta.update(o)
            first = False
            if isinstance(o.get("$set"), dict):
                s = o["$set"]
                for m in s.get("messages") or []:
                    add(m)
                meta.update({k: v for k, v in s.items() if k != "messages"})
            elif isinstance(o.get("$patch"), dict):
                p = o["$patch"]
                for u in ([p] if isinstance(p.get("id"), str) else []) + [u for u in p.get("updates") or []]:
                    cur = by_id.get(u.get("id")) if isinstance(u, dict) else None
                    if cur is not None and cur.get("type") == "gemini" and "content" in u:
                        cur["content"] = u["content"]
            elif "$rewindTo" in o:
                continue
            elif "sessionId" in o and "id" not in o:
                meta.update(o)
            else:
                add(o)
    else:
        d = common.read_json(path, None)
        if not isinstance(d, dict):
            return None, []
        meta = {k: v for k, v in d.items() if k != "messages"}
        for m in d.get("messages") or []:
            add(m)
    return meta, [by_id[i] for i in order]


class _Reader(object):
    def __init__(self, home, start, end):
        self.home = home
        self.gdir = gemini_dir(home)
        self.start = start
        self.end = end
        self.src = common.new_source(SOURCE_KEY, TOOL)
        self.known = set()
        self.kinds = {"main": 0, "subagent": 0}
        self.oldest = None
        self.files = 0

    def in_year(self, ts):
        return ts is not None and self.start <= ts < self.end

    def project_of(self, pdir):
        try:
            with open(os.path.join(pdir, ".project_root"), "r", encoding="utf-8", errors="replace") as fh:
                return common.project_name(fh.read().strip(), self.home)
        except OSError:
            return None

    def read_all(self):
        for pdir in sorted(glob.glob(os.path.join(self.gdir, "tmp", "*"))):
            chats = os.path.join(pdir, "chats")
            if not os.path.isdir(chats):
                continue
            proj = self.project_of(pdir)
            for f in sorted(glob.glob(os.path.join(chats, "session-*.json")) + glob.glob(os.path.join(chats, "session-*.jsonl"))):
                self.read_file(f, proj, sub=False)
            for f in sorted(glob.glob(os.path.join(chats, "*", "*.jsonl")) + glob.glob(os.path.join(chats, "*", "*.json"))):
                self.read_file(f, proj, sub=True)

    def read_file(self, path, proj, sub):
        meta, msgs = read_session_file(path)
        if meta is None:
            return
        self.files += 1
        src = self.src
        sid = meta.get("sessionId") or os.path.basename(path)
        if sub or meta.get("kind") == "subagent":
            self.kinds["subagent"] += 1
            if any(self.in_year(parse_ts(m.get("timestamp"))) for m in msgs):
                src["subagents"]["gemini-subagent"] += 1
                mark_feature(src, "Subagents", min(parse_ts(m.get("timestamp")) for m in msgs
                                                   if self.in_year(parse_ts(m.get("timestamp")))))
            return
        self.kinds["main"] += 1
        self.known.add(sid)
        key = "gemini:%s" % sid
        act = common.Activity()
        n = 0
        last_turn = None
        fallback = parse_ts(meta.get("startTime"))
        for m in msgs:
            ts = parse_ts(m.get("timestamp")) or fallback
            if not self.in_year(ts):
                continue
            if self.oldest is None or ts < self.oldest:
                self.oldest = ts
            t = m.get("type")
            if t == "user":
                shown = m.get("displayContent")
                txt = _text(shown if shown is not None else m.get("content")).strip()
                if not txt or txt.startswith(_IGNORED):
                    continue       # tool results, slash commands, injected context
                act.add(ts)
                n += 1
                last_turn = (ts, None)
                files = _has_file(m.get("content"))
                src["prompts"].append({"ts": ts, "text": txt, "session": key, "project": proj,
                                       "pasted": 1 if files else 0, "images": files,
                                       "cmd": common.is_bare_command(txt)})
            elif t == "gemini":
                act.add(ts)
                if last_turn is not None:
                    last_turn = (last_turn[0], ts)
                txt = _text(m.get("content")).strip()
                if txt or m.get("toolCalls"):
                    src["replies"][m.get("model") or "gemini"] += 1
                if txt:
                    common.count_phrases(src, txt)
                if isinstance(m.get("tokens"), dict):
                    self._add_tokens(m.get("model"), m["tokens"])
                for tc in m.get("toolCalls") or []:
                    if not isinstance(tc, dict):
                        continue
                    if tc.get("name") == "activate_skill":
                        args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
                        name = args.get("name") or args.get("skill") or args.get("skillName")
                        if isinstance(name, str) and name:
                            src["skills"][name] += 1
                            first = src["skill_first"].get(name)
                            if first is None or ts < first:
                                src["skill_first"][name] = ts
                            mark_feature(src, "Custom skills", ts)
                    elif tc.get("name") == "google_web_search":
                        self._tok(m.get("model"))["web_searches"] += 1
        act.finish()
        if act.first is None or not n:
            return
        title = meta.get("summary") if isinstance(meta.get("summary"), str) and meta["summary"].strip() else None
        src["sessions"][key] = {"first": act.first, "last": act.last, "active": act.active,
                                "spans": act.spans, "prompts": n, "title": title, "project": proj,
                                "transcript": True, "last_turn": last_turn}
        if title:
            src["titles"].append((act.first, title.strip()))

    def _tok(self, model):
        return self.src["tokens"].setdefault(model or "gemini", {
            "input": 0, "output": 0, "cache_read": 0, "cache_write": 0,
            "web_searches": 0, "cost_input": 0.0, "cost_output": 0.0, "cost_cache": 0.0,
            "cost_web": 0.0, "priced": False})

    def _add_tokens(self, model, t):
        num = lambda k: t.get(k) if isinstance(t.get(k), (int, float)) else 0
        tok = self._tok(model)
        tok["input"] += max(0, num("input") - num("cached"))   # input counts the cached part too
        tok["cache_read"] += num("cached")
        tok["output"] += num("output") + num("thoughts")
        # No list price is kept for Gemini models; their tokens stay unpriced, as Codex's do.

    def read_logs(self):
        """Prompts from logs.json for sessions with no chat file left."""
        groups = {}
        for path in sorted(glob.glob(os.path.join(self.gdir, "tmp", "*", "logs.json"))):
            proj = self.project_of(os.path.dirname(path))
            d = common.read_json(path, None)
            for o in d if isinstance(d, list) else []:
                if not isinstance(o, dict) or o.get("type") != "user":
                    continue
                sid = o.get("sessionId")
                ts = parse_ts(o.get("timestamp"))
                txt = o.get("message")
                if not self.in_year(ts) or not isinstance(txt, str) or not txt.strip():
                    continue
                if sid in self.known or txt.strip().startswith(_IGNORED):
                    continue
                key = "gemini:%s" % (sid or "h%d" % int(ts // 1800))
                groups.setdefault((key, proj), []).append((ts, txt.strip()))
        for (key, proj), items in groups.items():
            items.sort()
            act = common.Activity()
            for ts, txt in items:
                act.add(ts)
                self.src["prompts"].append({"ts": ts, "text": txt, "session": key, "project": proj,
                                            "pasted": 0, "images": 0, "cmd": common.is_bare_command(txt)})
            act.finish()
            self.src["sessions"][key] = {"first": act.first, "last": act.last, "active": act.active,
                                         "spans": act.spans, "prompts": len(items), "title": None,
                                         "project": proj, "transcript": False}

    def read_rig(self):
        mcp, hooks = set(), 0
        d = common.read_json(os.path.join(self.gdir, "settings.json"), None)
        if isinstance(d, dict):
            if isinstance(d.get("mcpServers"), dict):
                mcp.update(d["mcpServers"])
            if isinstance(d.get("hooks"), dict):
                hooks = sum(len(v) for v in d["hooks"].values() if isinstance(v, list))
        skills = set(os.path.basename(os.path.dirname(p))
                     for p in glob.glob(os.path.join(self.gdir, "skills", "*", "SKILL.md")))
        self.src["rig"] = {"mcp_servers": sorted(mcp), "skills": sorted("gemini:" + s for s in skills),
                           "hooks": hooks}

    def finish(self):
        cov = self.src["coverage"]
        cov["session_files"] = self.files
        cov["sessions_main"] = self.kinds["main"]
        cov["subagent_sessions"] = self.kinds["subagent"]
        cov["unpriced_models"] = sorted(self.src["tokens"])
        if self.oldest is not None:
            cov["oldest_session_ts"] = self.oldest
        return self.src


def collect(home, start, end):
    """None unless Gemini CLI chat files or prompt logs exist (Antigravity CLI also writes to
    ~/.gemini, so the folder alone doesn't mean Gemini CLI)."""
    gdir = gemini_dir(home)
    tmp = os.path.join(gdir, "tmp")
    if not (glob.glob(os.path.join(tmp, "*", "chats")) or glob.glob(os.path.join(tmp, "*", "logs.json"))):
        return None
    r = _Reader(home, start, end)
    r.read_rig()
    r.read_all()
    r.read_logs()
    return r.finish()
