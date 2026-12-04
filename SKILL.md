---
name: agents-wrapped
description: Make the user's "Agents Wrapped": a Spotify-Wrapped-style recap of their year with AI agents (Claude Code, Codex, plus ChatGPT and Claude.ai data exports), with up to 40 shareable 9:16 story cards, a video of about 60 seconds with music, and a local page to watch, save, share and send it. Use when the user asks for their wrapped, recap, year in review or stats of their AI or agent usage.
---

# Agents Wrapped

Everything runs on the user's computer. There's no server: nothing is sent to us. You, the agent running this skill, read a redacted sample of their prompts (`digest.json`) and write the funny parts.

## 1. Check what's here

The user should only have to type one prompt and answer one question (the style). Do the setup for them, and don't quiz them about anything else.

- `python3 --version` must be 3.9 or newer.
- `node --version` must be 22 or newer, with `npx`. Node renders the cards and the video (HyperFrames downloads its own Chrome the first time).
  - If Node or Python is missing or too old, say so in one line and offer to install it: `brew install node` on macOS (or the nodejs.org installer if there's no Homebrew), `winget install OpenJS.NodeJS` on Windows, the distro package or nvm on Linux.
  - Install only after they say yes, then carry on.
  - If they say no, build with `--no-video`; the cards still need Node, so explain that.
- `ffmpeg` is optional; it makes the GIFs move in the video. Don't install it unasked.

**Then ask one question, right after their first prompt: which style?** This is the only question you ask. Use your multiple-choice tool if you have one, otherwise a short numbered list. Show the picture of all styles if you can: https://raw.githubusercontent.com/hwangt17/agents-wrapped/main/docs/demo/styles.png

1. **Glow** (default): dark, with soft colour glows
2. **Recap**: a year-end video recap: red and pastel, big condensed caps, oval titles
3. **Poster**: big bold type, flat colours
4. **Terminal**: amber on black, like a shell window
5. **Editorial**: magazine look, cream paper and red
6. **Claude**, **ChatGPT**, **Codex**, **Gemini** or **Grok**: a nod to that app's colours (an unofficial tribute; on the web page, all but Grok also show the company's logo, small)

They can also answer in their own words ("dark", "like a magazine"); pick the closest. If they don't answer or say "you pick", use Glow. Map the answer to `--look` in step 4. If you can run commands in the background, start step 2 before asking, so no time is lost while they decide.

Don't ask about ChatGPT or Claude.ai exports up front. Claude Code and Codex logs are read automatically. If the user already gave you an export zip, pass it in step 2. Otherwise mention it once at the very end (step 5).

## 2. Read the logs

```bash
python3 "$SKILL_DIR/scripts/collect.py" --out ~/agents-wrapped/data [--chatgpt <zip>] [--claude-export <zip>]
```

`$SKILL_DIR` is the folder this file is in. This writes `stats.json` (counts) and `digest.json` (redacted prompt samples, for you only). Tell the user in one line how many prompts it found per tool and which cards will be skipped for lack of data: the script prints that list as `cards skipped for lack of data`, so use it as is.

## 3. Write the funny parts: `llm.json`

Read `~/agents-wrapped/data/digest.json` and `stats.json`. Then write `~/agents-wrapped/data/llm.json` in the shape of `examples/sample-llm.json`. Every key is optional, but the cards only get their best version with it.

The judgement parts:
- `genres` (top five, with `share`) and `genre_surprise`
- `three_am`: the four 3am questions, `{time, text}`
- `groundhog`: `{bug, times, months}`, the bug fixed the most times. Fill it only from `digest.json` `repeated_bug_candidates`: a real repeated bug, with `times` = its `days` count and its months. If that list is empty or nothing in it is clearly one bug, leave `groundhog` out and the card is skipped. Never invent a count.
- `diary`: four entries from the agent's point of view
- `eras`: six, `{months, name}`
- `titles`: ten session titles
- `type_name`, `skill_card` `{title, move}`, `place_why`
- `book` `{title, blurb}`, `roast`, `toast`
- `songs`: their soundtrack on the page, up to 4 `{part, title, artist}`, one per part of the story (`open`, `stack`, `habits`, `end`). Real, widely known songs whose official title and artist you are sure of, picked to fit this person (mood, habits, the roast); title and artist at most 60 characters; nothing explicit or offensive. The page looks each one up and falls back to its own song. Leave a part out if unsure.

`handle`: the name signed at the bottom of every card instead of "@you". Use the person's own first name or the handle they go by: from this conversation or your memory of them, else the first word of `git config user.name`, else `gh api user -q .login`. Lowercase, no spaces, at most 16 characters, no "@". It's their own name on their own cards, so the no-names rule below doesn't cover it; never use anyone else's name. Leave it out if you can't tell.

Privacy overrides. Cards print project names, prompts and titles only through your overrides; fill `first`, `projects` and the snippet overrides every time.
- `first`: `{text, project}`. The first prompt of the year, paraphrased, and a public alias for its project. No paths, no company or client names.
- `projects`: `{"<real project name>": "<public alias>"}` for every project in `stats.json` `projects`. This is the ONE exception to the no-names rule: real project names may appear only as the keys of `projects`, never in a value or in any other field. Make the aliases fun and vague ("the forever project", "your config shrine"). Never a company or client name, never the real name. Without it the card says "project 1", "project 2".
- Snippets from `stats.json`, rewritten so they're safe to show:
  - `ghost_text`: a short paraphrase of the session opener (`ghost.top`)
  - `esc_after`: what they typed after pressing Esc (`esc.after`)
  - `hits`: `[{text, n}]`, the top three repeated prompts (`hits.top`), and `hits_shortest` (`hits.shortest`)
  - `caught`: `[{text, n}]`, how they called out made-up answers (`caught.top`)
  - `priciest`: the most expensive prompt, paraphrased (`receipt.priciest.text`)
  - `voice_sample` (`voice.sample`) and `lang_sample` (`lang.sample_secondary`)
  - `words` `[{w, n}]`: always write it. Copy `stats.json` `words`, minus any name, company, project or anything private under "What may be shown" below; keep each `n`. Without it the words card shows only a few fixed habit words.
  - `phrases` `[{text, n}]`: only if a phrase in `stats.json` is a name
  - Keep each `n` from `stats.json`.
- Without an override, the card shows the raw snippet only if it passes a strict filter, and otherwise hides it. The filter lets tool, app, model, skill and MCP names through and hides exact money amounts. Skill and MCP server names are shown as they are.

Headlines (`heads`, at most 6 words each): `heads.rage` and `heads.lazy`.

`lines`: one punchline per card, 12 words or fewer. The keys are `first`, `hours`, `clock`, `3am`, `genres` (not shown when `genre_surprise` is set), `projects`, `rig`, `models`, `level`, `limits`, `wasted`, `trust`, `patience`, `esc`, `ghost`, `paste`, `groundhog`, `rage`, `voice`, `cloud`, `hits`, `lazy`, `phrases`, `caught`, `type` and `place`. The clock card highlights the busiest hour in `clock.hourly`, so name that hour in `lines.clock`, not `clock.peak.hour`. The place card shows a photo for `place.kind`. Four of them show as big headlines, so keep those to 6 words or fewer: `wasted`, `paste`, `groundhog` and `place` (the place's name, like "A 2am kitchen with one light on").

Tone: spicy, dry and specific, like a friend who read their logs. Uncomfortable-funny is the goal; never cruel about the person, their body, their job or other people. Every joke must rest on a real number or snippet from the files. Never invent stats.

Say what the numbers really are:
- The cards in `sources.transcript_only_keys` (models, army, MCP, limits, receipt, wasted, trust, patience, Esc, phrases, session titles) come from Claude Code transcripts, which only reach back to `sources.coverage.transcript_since` (often 30 to 60 days), plus Codex. When that date is after the range start, don't call those numbers "this year" or "all year"; the cards add a "since" note.
- `wasted` is a share of replies the person cut off, not of tokens; its `cost` is what those cut-off replies cost at list prices.
- `trust.auto` is the share of turns that ran with no permission prompt at all, not commands they approved.
- `patience.agent_words` and `patience.median_seconds` are medians: a typical reply and a typical answer, not totals.
- Skill counts are all-time when `skills.all_time` is true.
- Write dates day first ("29 Jan"), as the cards do, in the diary too.

Privacy: follow **What may be shown**, section P of `$SKILL_DIR/chat/CHAT.md` (the same rule for every edition). In short:
- Fine word for word: general places (cities, countries, "the gym"); tool, skill, app, plugin, MCP server and model names ("legalize-kr", "Figma plugin", "/swap skill"); money in general ("budget spreadsheet").
- Private, so reword it generically or leave it out: people's names (their own `handle` aside); companies, clients and employers; project names (aliases only); exact addresses; exact money amounts ("$16,326", "₩3.4M"); health, legal and relationship details; account IDs, emails, keys, URLs with IDs; secrets and paths. Never even paraphrased or as a joke: pick a different prompt for that card, or leave the field out.
- It covers text only (titles, snippets, phrases, session names). Computed stats such as hours, counts and the receipt stay as they are.
- Quote at most 60 characters. If a snippet looks private, paraphrase it.
- Write in the language the user writes to you in.

## 4. Build it

```bash
python3 "$SKILL_DIR/scripts/build.py" --stats ~/agents-wrapped/data/stats.json --llm ~/agents-wrapped/data/llm.json --out ~/agents-wrapped/<year>
```

Add `--look <name>` for the style they picked in step 1 (Glow needs no flag):
- default: glow
- Recap → `recap`, Poster → `poster`, Terminal → `term`, Editorial → `edit`
- Claude → `b-claude`, ChatGPT → `b-chatgpt`, Codex → `b-codex`, Gemini → `b-gemini`, Grok → `b-grok`

Add `--no-video` for cards only. The first run downloads the songs, memes, GIFs and fonts (links in `media/manifest.json`) and takes a few minutes.

## 5. Show it

Open the result with `open "$HOME/agents-wrapped/<year>/Open Agents Wrapped.command"` on macOS. It starts a small local web server for the folder (Share needs the page served, not opened as a file) and opens the page; closing that Terminal window stops the server. Elsewhere, serve the folder with `python3 -m http.server` and open `index.html`.

Then tell the user:
- where the folder is: `cards/` holds 1080×1920 PNGs, `video/` the MP4, and `index.html` the page
- the three best cards in one line each
- that there's no server, so nothing was sent to us (you read a redacted sample of their prompts to write the jokes)
- that they can switch the cards to another style with the chips at the top of the page (Save and Share use the style they pick), and that you can re-render the video in another style if they ask ("make my wrapped video in Poster")
- that if they also use ChatGPT or Claude.ai, they can export their data (ChatGPT: https://chatgpt.com/settings/data-controls → Export data, emailed and can take a few days; Claude.ai: https://claude.ai/new#settings/data-privacy-controls → Export data, emailed within a few hours, up to 12) and send you the zip to add it

Don't paste the stats into the chat.
