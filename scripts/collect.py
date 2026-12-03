#!/usr/bin/env python3
"""agents-wrapped reader: local agent logs -> stats.json + digest.json.

Usage:
  python3 scripts/collect.py --out <dir> [--year 2026]
      [--chatgpt <zip-or-folder>] [--claude-export <zip-or-folder>] [--home <path>]

Standard library only. Reads local files, never the network. See
docs/STATS.md for the data contract.
"""

import argparse
import datetime
import json
import os
import sys
import time

sys.dont_write_bytecode = True  # keep the skill folder clean
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from collect import chatgpt_export, claude_code, claude_export, codex, metrics  # noqa: E402

# Agent tools whose config folder marks them as installed (for rig.harnesses).
HARNESS_DIRS = [
    ("Claude Code", (".claude", ".claude.json")),
    ("Codex", (".codex",)),
    ("Gemini CLI", (".gemini",)),
    ("Cursor", (".cursor",)),
    ("opencode", (os.path.join(".config", "opencode"), os.path.join(".local", "share", "opencode"))),
    ("Aider", (".aider.conf.yml", ".aider.chat.history.md")),
    ("Amp", (os.path.join(".config", "amp"),)),
    ("Goose", (os.path.join(".config", "goose"),)),
    ("Copilot CLI", (".copilot",)),
]


def detect_harnesses(home):
    found = []
    for name, rels in HARNESS_DIRS:
        if any(os.path.exists(os.path.join(home, r)) for r in rels):
            found.append(name)
    return found


def year_bounds(year):
    start = time.mktime((year, 1, 1, 0, 0, 0, 0, 0, -1))
    end = time.mktime((year + 1, 1, 1, 0, 0, 0, 0, 0, -1))
    return start, end


def null_keys(stats):
    out = []
    for k, v in stats.items():
        if v is None:
            out.append(k)
        elif isinstance(v, dict) and k not in ("sources",):
            for k2, v2 in v.items():
                if v2 is None:
                    out.append("%s.%s" % (k, k2))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Read local agent logs into stats.json and digest.json.")
    ap.add_argument("--out", required=True, help="output folder")
    ap.add_argument("--year", type=int, default=datetime.date.today().year)
    ap.add_argument("--chatgpt", help="ChatGPT export zip or folder")
    ap.add_argument("--claude-export", help="Claude.ai export zip or folder")
    ap.add_argument("--home", help="home folder to read (default: yours)")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    t0 = time.time()
    home = os.path.abspath(os.path.expanduser(args.home or "~"))
    home_user = os.path.basename(os.path.normpath(home))
    start, end = year_bounds(args.year)
    now = min(time.time(), end - 1)

    sources = []
    errors = []

    def run(name, fn, *a):
        try:
            s = fn(*a)
        except Exception as e:  # a reader failure must not stop the others
            errors.append("%s reader failed: %s: %s" % (name, type(e).__name__, e))
            s = None
        if s is not None:
            sources.append(s)
        return s

    run("claude_code", claude_code.collect, home, start, end, errors)
    run("codex", codex.collect, home, start, end, args.year)
    if args.chatgpt:
        if run("chatgpt_export", chatgpt_export.collect, args.chatgpt, start, end, home) is None:
            errors.append("chatgpt export: no conversations.json found")
    if args.claude_export:
        if run("claude_export", claude_export.collect, args.claude_export, start, end, home) is None:
            errors.append("claude export: no conversations.json found")

    stats, digest = metrics.build(sources, args.year, start, end, now, home_user,
                                  detect_harnesses(home))
    if stats.get("sources") is not None:
        stats["sources"]["prices_date"] = claude_code.PRICES_DATE
        if errors:
            stats["sources"]["notes"] = sorted(set(stats["sources"].get("notes", []) + errors))

    os.makedirs(args.out, exist_ok=True)
    for name, obj in (("stats.json", stats), ("digest.json", digest)):
        tmp = os.path.join(args.out, name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=1)
            fh.write("\n")
        os.replace(tmp, os.path.join(args.out, name))

    if not args.quiet:
        print("agents-wrapped collect: %d in %.1fs" % (args.year, time.time() - t0))
        src = stats.get("sources") or {}
        for key in ("claude_code", "codex", "chatgpt_export", "claude_export"):
            d = src.get(key)
            if d is None:
                print("  %-15s not found" % key)
            else:
                extra = ""
                if key == "claude_code":
                    extra = ", transcripts from %s (%s days)" % (d.get("oldest_transcript"),
                                                                 d.get("transcript_days"))
                print("  %-15s %d prompts, %d sessions%s" % (key, d.get("prompts", 0),
                                                            d.get("sessions", 0), extra))
        nk = null_keys(stats)
        print("  null keys: %s" % (", ".join(nk) if nk else "none"))
        for e in errors:
            print("  warning: %s" % e)
        print("  wrote %s and %s" % (os.path.join(args.out, "stats.json"),
                                     os.path.join(args.out, "digest.json")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
