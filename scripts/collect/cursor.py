"""Cursor reader (the editor's agent and chat panel).

Cursor keeps its history in SQLite (VS Code's ``state.vscdb``), under the app's user folder:
macOS ``~/Library/Application Support/Cursor/User``, Linux ``~/.config/Cursor/User``, Windows
``%APPDATA%/Cursor/User``. Nothing here is documented by Cursor; it's read from the files:

- ``globalStorage/state.vscdb``, table ``cursorDiskKV``:
  - ``composerData:<composerId>``: one chat ("composer"): ``createdAt`` / ``lastUpdatedAt`` (ms),
    ``name``, ``unifiedMode`` (agent, chat, edit, background), ``modelConfig.modelName``,
    ``fullConversationHeadersOnly`` (the bubble ids in order), ``subComposerIds``; older ones
    hold the bubbles inline in ``conversation``.
  - ``bubbleId:<composerId>:<bubbleId>``: one message: ``type`` (1 = the person, 2 = the AI),
    ``text``, ``createdAt`` (ISO, newer builds) or ``timingInfo.clientStartTime`` /
    ``clientEndTime`` (ms), ``tokenCount`` {inputTokens, outputTokens}, ``modelInfo.modelName``,
    ``images``.
- ``globalStorage/state.vscdb``, table ``ItemTable``: ``aiCodeTracking.dailyStats.v1.5.<date>``
  (``composerAcceptedLines``, ``tabAcceptedLines`` per day).
- ``workspaceStorage/<id>/state.vscdb`` (``composer.composerData`` → ``allComposers``) and
  ``workspace.json`` (``folder``): which project each chat belongs to.
- ``~/.cursor/mcp.json``, ``~/.cursor/skills``, ``~/.cursor/hooks.json``: the rig.

The databases are opened read-only and immutable, so a running Cursor is never disturbed.
Cursor records no interrupts and no approvals here, so it adds nothing to the Esc, trust and
patience cards. Tokens are kept, unpriced. Sub-composers (best-of-N copies, the agent's own
helpers) count as subagents, not as the person's prompts.
"""

import glob
import json
import os
import sqlite3
import sys
import time
from urllib.parse import unquote, urlparse

from . import common
from .common import mark_feature, parse_ts

SOURCE_KEY = "cursor"
TOOL = "Cursor"



def _n(v):
    """A count from Cursor's data, or 0 when it is missing or not a number."""
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0

def user_dir(home):
    cands = [os.path.join(home, "Library", "Application Support", "Cursor", "User"),
             os.path.join(home, ".config", "Cursor", "User"),
             os.path.join(home, "AppData", "Roaming", "Cursor", "User")]
    if os.environ.get("APPDATA") and home == os.path.abspath(os.path.expanduser("~")):
        cands.append(os.path.join(os.environ["APPDATA"], "Cursor", "User"))
    for c in cands:
        if os.path.isfile(os.path.join(c, "globalStorage", "state.vscdb")):
            return c
    return None


def open_ro(path):
    uri = "file:%s?mode=ro&immutable=1" % path.replace("?", "%3f").replace("#", "%23")
    con = sqlite3.connect(uri, uri=True, timeout=1)
    con.text_factory = lambda b: b.decode("utf-8", "replace")
    return con


def _json(v):
    if v is None:
        return None
    try:
        return json.loads(v)
    except (ValueError, TypeError):
        return None


def _ts(b):
    """Epoch seconds a bubble was sent, or None."""
    t = parse_ts(b.get("createdAt"))
    if t is None and isinstance(b.get("timingInfo"), dict):
        t = parse_ts(b["timingInfo"].get("clientStartTime"))
    return t


def _end(b):
    ti = b.get("timingInfo") if isinstance(b.get("timingInfo"), dict) else {}
    return parse_ts(ti.get("clientEndTime") or ti.get("clientSettleTime"))


def _model(name):
    return name if isinstance(name, str) and name and name not in ("default", "auto") else None


class _Reader(object):
    def __init__(self, home, udir, start, end):
        self.home = home
        self.udir = udir
        self.start = start
        self.end = end
        self.src = common.new_source(SOURCE_KEY, TOOL)
        self.projects = {}
        self.composers = 0
        self.subs = 0
        self.oldest = None
        self.dbs = 0

    def in_year(self, ts):
        return ts is not None and self.start <= ts < self.end

    def read_workspaces(self):
        for wdir in glob.glob(os.path.join(self.udir, "workspaceStorage", "*")):
            folder = None
            w = common.read_json(os.path.join(wdir, "workspace.json"), None)
            if isinstance(w, dict) and isinstance(w.get("folder"), str):
                u = urlparse(w["folder"])
                folder = unquote(u.path) if u.scheme == "file" else None
                if folder and sys.platform.startswith("win") and folder[:1] == "/" and folder[2:3] == ":":
                    folder = folder[1:]
            db = os.path.join(wdir, "state.vscdb")
            if not folder or not os.path.isfile(db):
                continue
            try:
                con = open_ro(db)
                row = con.execute("select value from ItemTable where key = 'composer.composerData'").fetchone()
                con.close()
            except sqlite3.Error:
                continue
            self.dbs += 1
            d = _json(row[0]) if row else None
            proj = common.project_name(folder, self.home)
            for c in (d or {}).get("allComposers") or []:
                if isinstance(c, dict) and isinstance(c.get("composerId"), str):
                    self.projects[c["composerId"]] = proj

    def read_global(self):
        db = os.path.join(self.udir, "globalStorage", "state.vscdb")
        try:
            con = open_ro(db)
            con.execute("select 1 from cursorDiskKV limit 1")
        except sqlite3.Error:
            return
        self.dbs += 1
        try:
            subs = set()
            metas = []
            for key, val in con.execute("select key, value from cursorDiskKV where key >= 'composerData:' and key < 'composerData;'"):
                d = _json(val)
                if not isinstance(d, dict):
                    continue
                cid = d.get("composerId") or key.split(":", 1)[1]
                subs.update(x for x in d.get("subComposerIds") or [] if isinstance(x, str))
                metas.append((cid, {k: d.get(k) for k in ("createdAt", "lastUpdatedAt", "name", "unifiedMode",
                                                          "modelConfig", "fullConversationHeadersOnly",
                                                          "conversation", "isBestOfNSubcomposer")}))
                del d
            for cid, meta in metas:
                if cid in subs or meta.get("isBestOfNSubcomposer"):
                    self.subs += 1
                    if self.in_year(parse_ts(meta.get("createdAt"))):
                        self.src["subagents"]["cursor-subcomposer"] += 1
                        mark_feature(self.src, "Subagents", parse_ts(meta.get("createdAt")))
                    continue
                self.read_composer(con, cid, meta)
            self.read_lines(con)
        finally:
            con.close()

    def bubbles(self, con, cid, meta):
        if isinstance(meta.get("conversation"), list):
            for b in meta["conversation"]:
                if isinstance(b, dict):
                    yield b
            return
        order = [h.get("bubbleId") for h in meta.get("fullConversationHeadersOnly") or [] if isinstance(h, dict)]
        pre = "bubbleId:%s:" % cid
        rows = {}
        for key, val in con.execute("select key, value from cursorDiskKV where key >= ? and key < ?",
                                    (pre, pre[:-1] + ";")):
            rows[key[len(pre):]] = val
        seen = set()
        for bid in order + sorted(rows):
            if bid in seen or bid not in rows:
                continue
            seen.add(bid)
            b = _json(rows.pop(bid))
            if isinstance(b, dict):
                yield b

    def read_composer(self, con, cid, meta):
        src = self.src
        self.composers += 1
        key = "cursor:%s" % cid
        proj = self.projects.get(cid)
        mc = meta.get("modelConfig") if isinstance(meta.get("modelConfig"), dict) else {}
        cmodel = _model(mc.get("modelName"))
        mode = meta.get("unifiedMode")
        cur_ts = parse_ts(meta.get("createdAt"))
        act = common.Activity()
        n = 0
        last_turn = None
        for b in self.bubbles(con, cid, meta):
            t = b.get("type")
            ts = _ts(b)
            if t == 1:
                ts = ts or cur_ts
                cur_ts = ts or cur_ts
                txt = b.get("text").strip() if isinstance(b.get("text"), str) else ""
                imgs = len(b.get("images") or [])
                if not self.in_year(ts) or not (txt or imgs):
                    continue
                if self.oldest is None or ts < self.oldest:
                    self.oldest = ts
                act.add(ts)
                n += 1
                end = _end(b)
                last_turn = (ts, end if end and end >= ts else None)
                if end and end >= ts:
                    act.add(end)
                src["prompts"].append({"ts": ts, "text": txt, "session": key, "project": proj,
                                       "pasted": 1 if imgs else 0, "images": imgs,
                                       "cmd": common.is_bare_command(txt)})
                if mode == "background":
                    mark_feature(src, "Runs while you sleep", ts)
            elif t == 2:
                if ts is not None:
                    cur_ts = max(cur_ts or ts, ts)
                if not self.in_year(ts or cur_ts):
                    continue
                if ts is not None:
                    act.add(ts)
                mi = b.get("modelInfo") if isinstance(b.get("modelInfo"), dict) else {}
                model = _model(mi.get("modelName")) or cmodel or "cursor"
                txt = b.get("text") if isinstance(b.get("text"), str) else ""
                if txt.strip():
                    src["replies"][model] += 1
                    common.count_phrases(src, txt)
                tc = b.get("tokenCount") if isinstance(b.get("tokenCount"), dict) else {}
                if tc.get("inputTokens") or tc.get("outputTokens"):
                    tok = src["tokens"].setdefault(model, {
                        "input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "web_searches": 0,
                        "cost_input": 0.0, "cost_output": 0.0, "cost_cache": 0.0, "cost_web": 0.0, "priced": False})
                    tok["input"] += _n(tc.get("inputTokens"))
                    tok["output"] += _n(tc.get("outputTokens"))
        act.finish()
        if act.first is None or not n:
            return
        title = meta.get("name") if isinstance(meta.get("name"), str) and meta["name"].strip() else None
        src["sessions"][key] = {"first": act.first, "last": act.last, "active": act.active,
                                "spans": act.spans, "prompts": n, "title": title, "project": proj,
                                "transcript": True, "last_turn": last_turn}
        if title:
            src["titles"].append((act.first, title.strip()))

    def read_lines(self, con):
        """Lines of AI code accepted this year (agent + Tab), from Cursor's own daily counters."""
        agent = tab = 0
        found = False
        y = str(time.localtime(self.start).tm_year)
        for key, val in con.execute("select key, value from ItemTable where key >= 'aiCodeTracking.dailyStats.' "
                                    "and key < 'aiCodeTracking.dailyStats/'"):
            d = _json(val)
            if not isinstance(d, dict) or not str(d.get("date") or key.rsplit(".", 1)[-1]).startswith(y):
                continue
            found = True
            agent += _n(d.get("composerAcceptedLines"))
            tab += _n(d.get("tabAcceptedLines"))
        if found:
            self.src["coverage"]["ai_lines"] = {"agent_accepted": agent, "tab_accepted": tab}

    def read_rig(self):
        cdir = os.path.join(self.home, ".cursor")
        mcp = common.read_json(os.path.join(cdir, "mcp.json"), None)
        hooks = common.read_json(os.path.join(cdir, "hooks.json"), None)
        n_hooks = 0
        if isinstance(hooks, dict) and isinstance(hooks.get("hooks"), dict):
            n_hooks = sum(len(v) for v in hooks["hooks"].values() if isinstance(v, list))
        skills = set(os.path.basename(os.path.dirname(p))
                     for p in glob.glob(os.path.join(cdir, "skills", "*", "SKILL.md")))
        self.src["rig"] = {"mcp_servers": sorted((mcp or {}).get("mcpServers") or {}) if isinstance(mcp, dict) else [],
                           "skills": sorted("cursor:" + s for s in skills), "hooks": n_hooks}

    def finish(self):
        cov = self.src["coverage"]
        cov["databases"] = self.dbs
        cov["composers"] = self.composers
        cov["subagent_sessions"] = self.subs
        cov["unpriced_models"] = sorted(self.src["tokens"])
        if self.oldest is not None:
            cov["oldest_session_ts"] = self.oldest
        return self.src


def collect(home, start, end):
    udir = user_dir(home)
    if udir is None:
        return None
    r = _Reader(home, udir, start, end)
    r.read_rig()
    r.read_workspaces()
    r.read_global()
    return r.finish()
