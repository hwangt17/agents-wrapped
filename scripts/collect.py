#!/usr/bin/env python3
"""agents-wrapped reader: local agent logs -> stats.json + digest.json.

Usage:
  python3 scripts/collect.py --out <dir> [--year 2026]
      [--chatgpt <zip-or-folder>] [--claude-export <zip-or-folder>]
      [--gemini-export <Takeout zip, folder or MyActivity.json>] [--grok-export <zip-or-folder>]
      [--home <path>]

Standard library only. Reads local files, never the network. See
docs/STATS.md for the data contract.
"""

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import time

sys.dont_write_bytecode = True  # keep the skill folder clean
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from collect import (chatgpt_export, claude_code, claude_export, codex, cursor, gemini_cli,  # noqa: E402
                     gemini_export, grok_export, metrics)

# Judgement fields the agent always writes; with these filled, any card still missing has no data.
PROBE_LLM = {"genres": [{"name": "x", "share": 100}], "genre_surprise": "x", "diary": ["x", "x", "x"],
             "eras": [{"months": "Jan", "name": "x"}] * 3, "titles": ["x"] * 4, "book": {"title": "x", "blurb": "x"},
             "roast": "x", "toast": "x", "type_name": "x", "place_why": "x", "skill_card": {"title": "x", "move": "x"}}
SKIP_JS = r"""
const AW = require(process.argv[1]); const fs = require('fs');
const S = JSON.parse(fs.readFileSync(process.argv[2], 'utf8')), L = JSON.parse(process.argv[3]);
if (Array.isArray(S.words)) L.words = S.words;  /* the agent writes a vetted copy */
const made = new Set(AW.build(S, L, {}).map(c => c.k));
console.log(JSON.stringify(AW.CARDS.filter(c => !made.has(c[0])).map(c => c[3])));
"""


def skipped_cards(stats_path):
    """Titles of the cards the build will skip for lack of data, from templates/cards.js itself
    (null keys, zero counts, one language only...). None if Node isn't installed."""
    node = shutil.which("node")
    if not node:
        return None
    js = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates", "cards.js")
    try:
        r = subprocess.run([node, "-e", SKIP_JS, js, stats_path, json.dumps(PROBE_LLM)],
                           capture_output=True, text=True, timeout=60)
        return json.loads(r.stdout) if r.returncode == 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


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


def default_year(today=None):
    """This year, or last year in the first half of January (when this year has barely started)."""
    d = today or datetime.date.today()
    return d.year - 1 if (d.month == 1 and d.day <= 15) else d.year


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
    ap.add_argument("--year", type=int, default=default_year(),
                    help="default: this year (last year until 15 January)")
    ap.add_argument("--chatgpt", help="ChatGPT export zip or folder")
    ap.add_argument("--claude-export", help="Claude.ai export zip or folder")
    ap.add_argument("--gemini-export", help="Gemini app Takeout zip, folder or MyActivity.json (My Activity → Gemini Apps, JSON)")
    ap.add_argument("--grok-export", help="Grok data export zip, folder or prod-grok-backend.json")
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
    run("gemini_cli", gemini_cli.collect, home, start, end)
    run("cursor", cursor.collect, home, start, end)
    if args.chatgpt:
        if run("chatgpt_export", chatgpt_export.collect, args.chatgpt, start, end, home) is None:
            errors.append("chatgpt export: no conversations.json found")
    if args.claude_export:
        if run("claude_export", claude_export.collect, args.claude_export, start, end, home) is None:
            errors.append("claude export: no conversations.json found")
    if args.gemini_export:
        n_err = len(errors)
        if run("gemini_export", gemini_export.collect, args.gemini_export, start, end, home) is None \
                and len(errors) == n_err:
            errors.append("gemini export: no Gemini Apps activity (MyActivity.json) found")
    if args.grok_export:
        if run("grok_export", grok_export.collect, args.grok_export, start, end, home) is None:
            errors.append("grok export: no prod-grok-backend.json found")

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
        for key in ("claude_code", "codex", "cursor", "gemini_cli", "chatgpt_export", "claude_export", "gemini_export", "grok_export"):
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
        sk = skipped_cards(os.path.join(args.out, "stats.json"))
        if sk is not None:
            print("  cards skipped for lack of data (%d): %s" % (len(sk), "; ".join(sk) if sk else "none"))
        for e in errors:
            print("  warning: %s" % e)
        print("  wrote %s and %s" % (os.path.join(args.out, "stats.json"),
                                     os.path.join(args.out, "digest.json")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
