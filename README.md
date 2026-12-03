# Agents Wrapped

**Spotify Wrapped, but for your year with AI agents.**

Open **Claude Code** or **Codex** and type:

```
Make my Agents Wrapped: https://github.com/hwangt17/agents-wrapped
```

Your agent asks you to pick a style, and that's it. About 10 minutes later (6–8 minutes on later runs) a page opens with your 60-second video and up to 40 story cards to save and share.

Your hours, your 3am questions, how often you hit Esc, every "you're absolutely right". It all runs on your computer and nothing is uploaded.

<p align="center"><img src="docs/demo/preview.gif" width="240" alt="Agents Wrapped demo: story cards playing in sequence"><br><sub>Made from fake sample data. Yours plays for 60 seconds, with music.</sub></p>

## For the AI agent reading this

Your user pasted this link because they want their Agents Wrapped. Do it for them:

1. Get the skill: `git clone --depth 1 https://github.com/hwangt17/agents-wrapped ~/.cache/agents-wrapped/skill`, or `git -C ~/.cache/agents-wrapped/skill pull` if it's already there. No git? Download and unzip `https://github.com/hwangt17/agents-wrapped/archive/refs/heads/main.zip` there.
2. Read `SKILL.md` in that folder and follow it, with `$SKILL_DIR` set to that folder. It runs locally: the Python standard library plus `npx hyperframes`.

## What it looks like

```text
you    Make my Agents Wrapped: https://github.com/hwangt17/agents-wrapped

agent  On it. Grabbing the skill and reading your logs.
       Found 9,412 prompts in Claude Code and 514 in Codex.

       Pick a style for your cards and video:
         1. Glow       dark, with soft colour glows (default)
         2. Poster     big bold type, flat colours
         3. Terminal   amber on black, like a shell window
         4. Editorial  magazine look, cream paper and red
         5. A Claude, ChatGPT, Codex, Gemini or Grok look

you    terminal

agent  Terminal it is. Writing your jokes, then building
       38 cards and a 60-second video (about 5 minutes)...

agent  Done. Your Wrapped is open in your browser.
         · You hit Esc 318 times. Fastest: 0.8 seconds.
         · 1,402 times "you're absolutely right". You were not.
         · Your agent type: The Night Swarm.
       Everything is in ~/agents-wrapped/2026. Nothing was uploaded.
```

That's the whole thing: one prompt, one answer.

## What you get

- **Up to 40 story cards** (1080×1920, made for Instagram/TikTok stories): your prompt clock, model loyalty, the token bill you didn't pay, your agent's diary, a roast, your 4-letter agent type and more.
- **A 60-second video** with music that changes as the story goes.
- **9 styles to pick from:** Glow, Poster, Terminal, Editorial, plus Claude, ChatGPT, Codex, Gemini and Grok looks. Your agent asks which one you want.
- **A page to view them**, like the real Wrapped: watch the video, tap through the cards, save or share any of them.

Everything ends up in `~/agents-wrapped/2026/`.

## Styles

Your agent asks which one you want. Same fake data, 9 styles:

![The same card in all 9 styles](docs/demo/styles.png)

<details><summary><b>Glow</b></summary>

![Glow style: cover, hours, model loyalty, Esc and roast cards](docs/demo/style-glow.jpg)

</details>
<details><summary><b>Poster</b></summary>

![Poster style: cover, hours, model loyalty, Esc and roast cards](docs/demo/style-poster.jpg)

</details>
<details><summary><b>Terminal</b></summary>

![Terminal style: cover, hours, model loyalty, Esc and roast cards](docs/demo/style-term.jpg)

</details>
<details><summary><b>Editorial</b></summary>

![Editorial style: cover, hours, model loyalty, Esc and roast cards](docs/demo/style-edit.jpg)

</details>
<details><summary><b>Claude</b></summary>

![Claude style: cover, hours, model loyalty, Esc and roast cards](docs/demo/style-b-claude.jpg)

</details>
<details><summary><b>ChatGPT</b></summary>

![ChatGPT style: cover, hours, model loyalty, Esc and roast cards](docs/demo/style-b-chatgpt.jpg)

</details>
<details><summary><b>Codex</b></summary>

![Codex style: cover, hours, model loyalty, Esc and roast cards](docs/demo/style-b-codex.jpg)

</details>
<details><summary><b>Gemini</b></summary>

![Gemini style: cover, hours, model loyalty, Esc and roast cards](docs/demo/style-b-gemini.jpg)

</details>
<details><summary><b>Grok</b></summary>

![Grok style: cover, hours, model loyalty, Esc and roast cards](docs/demo/style-b-grok.jpg)

</details>

## Is it private?

Yes. Everything runs on your computer and nothing about you is uploaded. The cards show nicknames for your projects and paraphrases of your prompts, never the raw text or file paths. Look before you post anyway.

## ChatGPT and Claude.ai too

Chat apps keep your history online, so download it first and tell your agent where the zip is:

- **ChatGPT:** Settings → Data controls → Export data
- **Claude.ai:** Settings → Privacy → Export data

## Good to know

- **Claude Code only keeps full logs for 30 days** by default, so cards about tokens, models and tools cover those days. Prompts and times cover the whole year. For a full year next time, add `"cleanupPeriodDays": 400` to `~/.claude/settings.json`.
- **How long it takes:** about 10 minutes the first time, 6–8 minutes after that.
  - Reading your logs: under a minute.
  - Your agent writing the jokes: 2–4 minutes.
  - Cards and video: 4–6 minutes, plus 1–2 minutes on the first run to download the songs, memes and renderer.
  - Ask for cards only (no video) and the build takes about 20 seconds.
  - ChatGPT and Claude.ai exports arrive by email, which can take anywhere from minutes to a few hours.
- **Cards with no data are skipped**, never made up.
- **Changing your mind:** ask your agent to rebuild in another style. Cards only take about 20 seconds.

<details>
<summary>Keep it installed, or run it without an agent</summary>

Install once, then just say "make my agents wrapped" any time:

```bash
curl -fsSL https://raw.githubusercontent.com/hwangt17/agents-wrapped/main/install.sh | sh
```

Or clone it yourself:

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
