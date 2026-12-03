# Agents Wrapped

**Spotify Wrapped, but for your year with AI agents.**

Your hours with Claude Code and Codex, your 3am questions, how often you hit Esc, every "you're absolutely right": turned into story cards and a 60-second video with music, ready to post.

## Get yours: nothing to install

Paste this into **Claude Code** or **Codex**:

```
Make my Agents Wrapped: https://github.com/hwangt17/agents-wrapped
```

That's it. Your agent grabs the skill, reads your logs, writes the jokes and builds everything. About 5 minutes later a page opens with your video and cards, each with Save, Share and Send.

You need [Node 22+](https://nodejs.org) and Python 3 on your computer; most Macs already have Python. If something's missing, your agent will tell you what to install.

<sub>Want it saved for next time? Run `curl -fsSL https://raw.githubusercontent.com/hwangt17/agents-wrapped/main/install.sh | sh` once, then just say "make my agents wrapped".</sub>

## What you get

- **Up to 40 story cards** (1080×1920, made for Instagram/TikTok stories): your prompt clock, model loyalty, the token bill you didn't pay, your agent's diary, a roast, your 4-letter agent type and more.
- **A 60-second video** with music that changes as the story goes.
- **A page to view them**, like the real Wrapped: watch the video, tap through the cards, save or share any of them.

Everything ends up in `~/agents-wrapped/2026/`.

## Is it private?

Yes. Everything runs on your computer and nothing about you is uploaded. The cards show nicknames for your projects and paraphrases of your prompts, never the raw text or file paths. Look before you post anyway.

## ChatGPT and Claude.ai too

Chat apps keep your history online, so download it first and tell your agent where the zip is:

- **ChatGPT:** Settings → Data controls → Export data
- **Claude.ai:** Settings → Privacy → Export data

## Good to know

- **Claude Code only keeps full logs for 30 days** by default, so cards about tokens, models and tools cover those days. Prompts and times cover the whole year. For a full year next time, add `"cleanupPeriodDays": 400` to `~/.claude/settings.json`.
- **Cards with no data are skipped**, never made up.
- **Want a different style?** Ask for one of these: *poster*, *terminal*, *editorial*, or a *Claude*, *ChatGPT*, *Codex*, *Gemini* or *Grok* look.

<details>
<summary>For AI agents: how to run this from the link</summary>

If your user pasted this repo's link and asked for their Agents Wrapped:

1. Get the skill: `git clone --depth 1 https://github.com/hwangt17/agents-wrapped ~/.cache/agents-wrapped/skill`, or `git -C ~/.cache/agents-wrapped/skill pull` if it's already there. No git? Download and unzip `https://github.com/hwangt17/agents-wrapped/archive/refs/heads/main.zip` to the same place.
2. Read `SKILL.md` in that folder and follow it, with `$SKILL_DIR` set to that folder. Everything runs locally; the scripts use only the Python standard library and `npx hyperframes`.

</details>

<details>
<summary>Install by hand, or run without an agent</summary>

```bash
git clone https://github.com/hwangt17/agents-wrapped ~/.claude/skills/agents-wrapped   # Claude Code
git clone https://github.com/hwangt17/agents-wrapped ~/.codex/skills/agents-wrapped    # Codex
```

Without an agent (the jokes then use plain fallback lines):

```bash
cd ~/.claude/skills/agents-wrapped
python3 scripts/collect.py --out ~/agents-wrapped/data
python3 scripts/build.py --stats ~/agents-wrapped/data/stats.json --out ~/agents-wrapped/2026
```

</details>

---

Not affiliated with Spotify, Anthropic, OpenAI or anyone else. Meme templates, GIFs and song previews belong to their owners. They're downloaded for your own non-commercial recap and aren't part of this repo. MIT licence.
