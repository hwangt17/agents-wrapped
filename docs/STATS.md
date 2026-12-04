# Data contract

Two files go between the reader and the renderer.

- **`stats.json`** is written by `scripts/collect.py`. It holds counts, shares and short redacted snippets. The shape is in `examples/sample-stats.json`, and that sample is fake data. Any key that can't be measured honestly is `null`, and its card is skipped.
- **`llm.json`** is written by the agent running the skill. The agent reads `digest.json` and writes the funny, judgement-based parts: genres, the 3am picks, the diary, eras, the roast and the punchlines. The shape is in `examples/sample-llm.json`. Every field is optional; the renderer has plain fallbacks.
- **`digest.json`** is also written by the reader. It holds redacted prompt samples for the agent to read, so the agent's model sees them. It is never rendered and never goes into a link.

All times are the user's local time. "The year" is 1 Jan to today. Cards that only have recent data say so (see `sources`).

## Where the data lives

| Tool | Files | Covers |
|---|---|---|
| Claude Code | `~/.claude/history.jsonl` (`display`, `timestamp` ms, `project`, `pastedContents`) | every typed prompt, all year |
| | `~/.claude/projects/*/*.jsonl` (transcripts: `message.model`, `message.usage`, tool_use names and inputs, `isSidechain`, `[Request interrupted by user]`, `ai-title` / summary lines, `permissionMode`, timestamps) | only the last `cleanupPeriodDays` (default 30) |
| | `~/.claude.json` (`skillUsage`, `toolUsage`, `promptQueueUseCount`, `numStartups`, `claudeCodeFirstTokenDate`) | lifetime counters |
| | `~/.claude/settings.json` (hooks), `~/.claude/skills`, plugins, MCP config, `CLAUDE.md` files | the rig |
| Codex | `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl` (`session_meta`, `turn_context` with model and approval policy, `response_item`, `event_msg` with `token_count`) and `~/.codex/history.jsonl` | sessions it still keeps |
| ChatGPT | data export zip → `conversations.json` (`mapping` → `message.author.role`, `create_time`, `content.parts`, `metadata.model_slug`) | whatever the user exported |
| Claude.ai | data export zip → `conversations.json` (`chat_messages` with `sender`, `text`, `created_at`) | whatever the user exported |

## Definitions that aren't obvious from the sample

- **`totals.hours`** is time a person was there, not time a session was open. Only human-started prompts count: turns started by an agent, a schedule, a task notification or a workflow, Codex `exec` runs and subagents add nothing. Each prompt covers the time until the next prompt in the same session, capped at 10 minutes. The last prompt covers the agent's reply time, also capped at 10 minutes, or 0 where no transcript is left. Sessions that ran side by side, in any tool, count once: the covered stretches are merged before they are added up.
- **`totals.hours_by_month`** uses the same merged stretches, cut at each month start, so it sums to `hours` (up to rounding).
- **`heat.longest_session`** uses the same rule within one session (no merging), and a session is split at any gap over 30 minutes between prompts.
- **Prompts** are what the person typed. Bare commands (`/clear`), bash-mode lines (`!git status`) and built-in slash commands with arguments (`/model opus`) are commands: they count as presence for `hours`, never as prompts. A skill or custom command with words after it (`/review the diff`) is a prompt, including a project's own (`<project>/.claude/commands`, `<project>/.claude/skills`). In Codex's VS Code extension, the prompt is the text after "## My request for Codex:"; the IDE context above it is dropped.
- **Codex sessions** count by the time of each event, not the folder date, so a session started on 31 Dec adds its 1 Jan prompts to the new year.
- **Resumed Claude Code sessions** copy earlier turns into a new file; turns and interrupts are read once each (by uuid), like replies (by message id).
- **`wasted`** is a share of replies (turns), not tokens. `interrupted`: replies the person cut off with Esc. `ghosted`: the only reply of a session with a single human turn, which was never answered (a session resumed later doesn't count). The last reply of a longer session is where the work ended, so it counts as kept. `cost` is what the interrupted replies cost at list prices.
- **`skills`**: with Claude Code's lifetime `skillUsage` counter, the counts are all-time (`all_time: true`): the lifetime count, or the transcript count where that is higher. `first` is the first use seen in this year's logs.
- **`rage`** needs at least 10 "please" prompts in every 5-minute bin, or it is null.
- **Chat-list edition** (Claude.ai, no export; link `q: 2`; `scripts/collect/chat.py` `list_stats`, CHAT.md section L): every count is by a chat's **last-active time** (`updated_at`), because the chat list has no start times. `totals.chats` is the number of chats last active in the year and `totals.chats_by_month` splits it by month. `clock`, `night` and `heat` count chats, not prompts. A chat shows only on its last-active day, so `heat.streak` is a lower bound and `heat.longest_break` an upper bound. `range.since` is set when the call budget (10 calls, about 200 chats) ran out before 1 January; the counted cards then say "Your last N chats, since <date>". Only `LIST_PUBLIC` goes into the link. **ChatGPT** (link `src: "chatgpt"`, `list_stats(..., src="chatgpt")`): the rows are the recent chats ChatGPT shows the model (about 40), with compact local times such as `20261204T11:23` or `20261120T13` (hour only). They are not converted (already local, so no city means no "(UTC)" label), exact duplicates (same time and title) are dropped, rows are sorted by time, hour-only rows count for their hour, day and month, and `range.since` is always set: the list is only ever the most recent window. Whether ChatGPT's time is a chat's start or its last activity is not known, so those cards don't say "last active".
- **`range.tz`** is set only by the chat edition, to `"UTC"`, when no time zone was given or the name wasn't recognised; the cards then say "(UTC)" instead of "local time".
- Cards built only on Claude Code transcripts (`sources.transcript_only_keys`, plus project PR counts) carry a "since <date>" note when the transcripts start after the range does.
- **`context`**: `count` is the number of context compactions (Claude Code `compact_boundary`, Codex `ContextCompaction`); `per_week` is that count over the weeks since the oldest transcript.
- **`accounts`**: `count` is the number of distinct Claude Code session owners seen in transcripts; `swaps` is how often the owner changes between consecutive sessions in time order. Only counts are written, never ids.
- **`patience.agent_words`** is the median word count of the agent reply just before each measured wait.
- **`ghost.longest_wait_days`** is the age in days of the oldest session that got only one message.
- **`lang.by_state[].en`** is the primary language's share in that state.
- **`clock.peak`** is the busiest weekday-and-hour pair. The clock card highlights the busiest hour of `clock.hourly` instead, which can be a different hour; `peak.dow` is used only in its text.
- **`lazy.prompts_by_month`** counts typed prompts per month. The card names a month in its headline only if it has 50 or more.
- **`caught`** counts complaints that the agent made something up, sent after the agent had replied. Instructions ("make sure you don't hallucinate", "double-check") don't count.
- **`models.switches`** counts user-visible model switches (Claude Code transcripts only; exports don't record them). **`models.switches_after_midnight`** is how many of them were between 00:00 and 05:59. **`models.after_midnight_to`** is the model family those after-midnight switches went to most often (`Opus`, `Sonnet`, `GPT`…), or null; the model card's "at 2am" joke appears only when it names a different family from the top one.
- **`counters.wtf_after_23`** is true when most "wtf"s (at least 5) were typed between 23:00 and 05:59, false when most were earlier, null with fewer than 5.
- **`words`** are the top tokens from the person's own prompts, so they can be names. They never go into a chat link; the words card shows `llm.json` `words` (the agent's vetted copy) or, without it, only fixed habit words.
- **`place.kind`** is one of `kitchen-night`, `office-morning`, `desk-day`, `couch-evening` (busiest clock bucket). `templates/cards.js` `PLACES` and the `place-<kind>` photos in `media/manifest.json` use the same names.
- Raw text in `stats.json` (prompts, titles, project names) reaches a card only through the agent's overrides in `llm.json`, or through a strict filter in `templates/cards.js` (no paths, `@`, links, long numbers, project names or capitalised words mid-sentence). Project names never appear: the card uses `llm.json` `projects` aliases or "project 1", "project 2".
- `sources.coverage` says what each number is based on, and which keys only cover the transcript window.

## Rules

- Use only the Python standard library, Python 3.9 or newer, macOS / Linux / Windows paths.
- Never send anything over the network.
- Redact snippets before writing them: emails, API keys and tokens, long hex or base64 strings, URLs with queries, phone numbers, exact money amounts ("$16,326", "₩3.4M"), home-directory usernames in paths. Snippets are at most 60 characters. Tool, skill, app, plugin, MCP server and model names are kept: they may be shown (chat/CHAT.md, section P "What may be shown").
- Prices in `receipt` use public list prices per model family, in a table in the code with its date, and are labelled "at list prices".
