#!/bin/sh
# Installs the agents-wrapped skill for Claude Code and Codex (whichever you have).
set -e
REPO="https://github.com/hwangt17/agents-wrapped"
for d in "$HOME/.claude/skills" "$HOME/.codex/skills"; do
  parent=$(dirname "$d")
  [ -d "$parent" ] || continue
  mkdir -p "$d"
  if [ -d "$d/agents-wrapped/.git" ]; then git -C "$d/agents-wrapped" pull --ff-only -q; echo "updated $d/agents-wrapped"
  else git clone -q --depth 1 "$REPO" "$d/agents-wrapped"; echo "installed $d/agents-wrapped"; fi
done
echo 'Now ask your agent: "make my agents wrapped"'
