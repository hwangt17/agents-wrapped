---
name: agents-wrapped
description: Make the user's "Agents Wrapped": a Spotify-Wrapped-style recap of their year with AI agents (Claude Code, Codex, plus ChatGPT and Claude.ai data exports), with up to 40 shareable 9:16 story cards, a video of about 60 seconds with music, and a local page to watch, save, share and send it. Use when the user asks for their wrapped, recap, year in review or stats of their AI or agent usage.
---

# Agents Wrapped

Everything runs on the user's computer. Their prompts never leave it. You, the agent running this skill, write the funny parts.

## 1. Check what's here

The user should only have to type one prompt and answer one question (the style). Do the setup for them, and don't quiz them about anything else.

- `python3 --version` must be 3.9 or newer.
- `node --version` must be 22 or newer, with `npx`. Node renders the cards and the video (HyperFrames downloads its own Chrome the first time).
  - If Node or Python is missing or too old, say so in one line and offer to install it: `brew install node` on macOS (or the nodejs.org installer if there's no Homebrew), `winget install OpenJS.NodeJS` on Windows, the distro package or nvm on Linux.
  - Install only after they say yes, then carry on.
  - If they say no, build with `--no-video`; the cards still need Node, so explain that.
- `ffmpeg` is optional; it makes the GIFs move in the video. Don't install it unasked.

**Then ask one question, right after their first prompt: which style?** This is the only question you ask. Use your multiple-choice tool if you have one, otherwise a short numbered list. If you can show images, show this picture of all 9 styles: https://raw.githubusercontent.com/hwangt17/agents-wrapped/main/docs/demo/styles.png

1. **Glow** (default): dark, with soft colour glows
2. **Poster**: big bold type, flat colours
3. **Terminal**: amber on black, like a shell window
4. **Editorial**: magazine look, cream paper and red
5. **Claude**, **ChatGPT**, **Codex**, **Gemini** or **Grok**: a nod to that app's colours (no logos)

They can also answer in their own words ("dark", "like a magazine"); pick the closest. If they don't answer or say "you pick", use Glow. Map the answer to `--look` in step 4. If you can run commands in the background, start step 2 before asking, so no time is lost while they decide.

Don't ask about ChatGPT or Claude.ai exports up front. Claude Code and Codex logs are read automatically. If the user already gave you an export zip, pass it in step 2. Otherwise mention it once at the very end (step 5).

## 2. Read the logs

```bash
python3 "$SKILL_DIR/scripts/collect.py" --out ~/agents-wrapped/data [--chatgpt <zip>] [--claude-export <zip>]
```

`$SKILL_DIR` is the folder this file is in. This writes `stats.json` (counts) and `digest.json` (redacted prompt samples, for you only). Tell the user in one line how many prompts it found per tool and which cards will be skipped for lack of data.

## 3. Write the funny parts: `llm.json`

Read `~/agents-wrapped/data/digest.json` and `stats.json`. Then write `~/agents-wrapped/data/llm.json` in the shape of `examples/sample-llm.json`. Every key is optional, but the cards only get their best version with it.

The judgement parts:
- `genres` (top five, with `share`) and `genre_surprise`
- `three_am`: the four 3am questions, `{time, text}`
- `groundhog`: `{bug, times, months}`, the bug fixed the most times
- `diary`: four entries from the agent's point of view
- `eras`: six, `{months, name}`
- `titles`: ten session titles
- `type_name`, `skill_card` `{title, move}`, `place_why`
- `book` `{title, blurb}`, `roast`, `toast`

Privacy overrides. Cards print project names, prompts and titles only through your overrides; fill `first`, `projects` and the snippet overrides every time.
- `first`: `{text, project}`. The first prompt of the year, paraphrased, and a public alias for its project. No paths, no company or client names.
- `projects`: `{"<real project name>": "<public alias>"}` for every project in `stats.json` `projects`. Make the aliases fun and vague ("the forever project", "your config shrine"). Never a company or client name, never the real name. Without it the card says "project 1", "project 2".
- Snippets from `stats.json`, rewritten so they're safe to show:
  - `ghost_text`: the one-word session opener (`ghost.top`)
  - `esc_after`: what they typed after pressing Esc (`esc.after`)
  - `hits`: `[{text, n}]`, the top three repeated prompts (`hits.top`), and `hits_shortest` (`hits.shortest`)
  - `caught`: `[{text, n}]`, how they called out made-up answers (`caught.top`)
  - `priciest`: the most expensive prompt, paraphrased (`receipt.priciest.text`)
  - `voice_sample` (`voice.sample`) and `lang_sample` (`lang.sample_secondary`)
  - `words` `[{w, n}]` and `phrases` `[{text, n}]`: only if a word or phrase in `stats.json` is a name
  - Keep each `n` from `stats.json`.
- Without an override, the card shows the raw snippet only if it passes a strict filter, and otherwise hides it.

Headlines (`heads`, at most 6 words each): `heads.rage` and `heads.lazy`.

`lines`: one punchline per card, 12 words or fewer. The keys are `first`, `hours`, `clock`, `3am`, `genres`, `projects`, `rig`, `models`, `level`, `limits`, `wasted`, `trust`, `patience`, `esc`, `ghost`, `paste`, `groundhog`, `rage`, `voice`, `cloud`, `hits`, `lazy`, `phrases`, `caught`, `type` and `place`. The clock card highlights the busiest hour in `clock.hourly`, so name that hour in `lines.clock`, not `clock.peak.hour`. The place card shows a photo for `place.kind`. Four of them show as big headlines, so keep those to 6 words or fewer: `wasted`, `paste`, `groundhog` and `place` (the place's name, like "A 2am kitchen with one light on").

Tone: spicy, dry and specific, like a friend who read their logs. Uncomfortable-funny is the goal; never cruel about the person, their body, their job or other people. Every joke must rest on a real number or snippet from the files. Never invent stats.

Privacy:
- Quote at most 60 characters.
- Never write secrets, names of other people, company or client names, project names, emails or paths anywhere in `llm.json` (aliases only).
- If a snippet looks private, paraphrase it.
- Write in the language the user writes to you in.

## 4. Build it

```bash
python3 "$SKILL_DIR/scripts/build.py" --stats ~/agents-wrapped/data/stats.json --llm ~/agents-wrapped/data/llm.json --out ~/agents-wrapped/<year>
```

Add `--look <name>` for the style they picked in step 1 (Glow needs no flag):
- default: glow
- Poster → `poster`, Terminal → `term`, Editorial → `edit`
- Claude → `b-claude`, ChatGPT → `b-chatgpt`, Codex → `b-codex`, Gemini → `b-gemini`, Grok → `b-grok`

Add `--no-video` for cards only. The first run downloads the songs, memes, GIFs and fonts (links in `media/manifest.json`) and takes a few minutes.

## 5. Show it

Open the result with `open "$HOME/agents-wrapped/<year>/Open Agents Wrapped.command"` on macOS, or by serving the folder with `python3 -m http.server` and opening `index.html`. Sharing files needs it served, not opened as a file.

Then tell the user:
- where the folder is: `cards/` holds 1080×1920 PNGs, `video/` the MP4, and `index.html` the page
- the three best cards in one line each
- that nothing was uploaded anywhere
- that if they also use ChatGPT or Claude.ai, they can export their data (ChatGPT: Settings → Data controls → Export; Claude.ai: Settings → Privacy → Export data) and send you the zip to add it

Don't paste the stats into the chat.
