# Design: the chat-list edition (Claude.ai and ChatGPT, no export)

Status: **built** for Claude.ai on branch `chat-list-edition` (4 Dec 2026), after the probe below. **Extended to ChatGPT** on branch `chatgpt-recent-chats` (4 Dec 2026), after a second probe: see "ChatGPT: probe results (4 Dec 2026)" and "ChatGPT: decisions". Written first as a proposal on branch `no-export-path`. Where the proposal and the build differ, the "Probe results" and "Decisions" sections win; the rest is kept for the research trail.

Where it lives: CHAT.md section L (the flow, the record cell and the compute block; ChatGPT in its subsection "ChatGPT: your recent chats") and section P (What may be shown); `scripts/collect/chat.py` (`list_stats`, `list_genres`, `list_llm`, `list_link`, `coverage_label`, `LIST_PUBLIC`, `LIST_LLM`, and `--list` in `chat/wrapped_chat.py`); `templates/cards.js` (`LIST`, `listStats`, `listLlm`, `coverage`); `web/app.js` (accepts `q: 2`); tests in `tests/test_chat.py` (`ChatListTest`, `ShownRuleTest`).

## The gap

Chat users get one of two editions today (`chat/CHAT.md`):

| Edition | Needs | Gives |
|---|---|---|
| Quick (section Q) | nothing | words only: roast, toast, type, eras, diary, book, titles, genres, 3am-style questions. Any text with a digit is dropped; `S` is wiped to `{year}`. |
| Full | the data export (hours for Claude.ai, days for ChatGPT) | every chat card, with real counts |

The chat-list edition sits between them. In Claude.ai, the assistant pages through the user's own chat list with its past-chat tools. It keeps only each chat's title and timestamp, then computes real counts from them in the code sandbox. There's still no export and no wait, and some of the cards now carry true numbers.

## What the research found

### Claude.ai

**Past-chat tools exist, but Anthropic doesn't publish them.**
- The help center describes "Search and reference chats". The searches run as RAG and "appear as tool calls" in the chat. It names no tool [1].
- The published claude.ai system prompts don't include the tool definitions either. The Opus 5.5 prompt (9 Nov 2026) only names the setting: "Search and reference past chats" [2].
- The names and parameters below come from third-party reverse engineering in 2025 [3][4][5]. **They are reported, not verified, as of 4 Dec 2026.** Memory has been reworked since then (topics instead of summaries [1]), so treat the schema as a guess until the probe below confirms it.

| Tool (reported) | Parameters (reported) | Returns (reported) |
|---|---|---|
| `conversation_search` | `query` (required), `max_results` 1–10, default 5 | `<chat url=… updated_at=…>`, then the title and snippets from the user and the assistant [4][5] |
| `recent_chats` | `n` 1–20 (default 3); `sort_order` `asc`/`desc` (default `desc`); `before` and `after` ISO datetimes, "for cursor-based pagination" | the same format as `conversation_search` [4][5] |

What these reports mean for the design:

- **`before` and `after` filter on *updated* time** ("Return chats updated before this datetime") [5]. Results carry one timestamp, `updated_at` [4].
  - In claude.ai, `updated_at` changes when a chat "receives a new message, is moved into or out of a project, or is deleted"; a rename is not guaranteed to change it. This definition is official, from the Compliance API docs [6].
  - So every number below is about **when a chat was last active**, not when it started. That's the tightest constraint here.
- **At most 20 chats per call** (reported). A year of 500 chats takes 25 calls.
- **No published limit on calls per turn.** None was found.
- **The 2025 reports describe "project filtering" for `recent_chats`, but its schema shows no project parameter** [3][5].

**Who has it** [1]:
- Searching past chats is on paid plans only: Pro, Max, Ultra, Team and Enterprise, on web, desktop and mobile.
- It is on by default once rolled out. The toggle is Settings → Your Claude → "Search and reference chats" (Settings → Memory in the older layout).
- It is not available on the Free plan, even though memory itself is on by default for Free.
- Team and Enterprise: owners control memory. Memory starts on for organisations created on or after 31 Oct 2026 and off for older ones. Chat search can't be used with customer-managed encryption keys.
- Claude doesn't search past chats *from* a chat that was started with memory turned off. The user has to start the chat with memory on (see Failure modes).
- What it can't see:
  - Incognito chats are never searched.
  - Personal Finance chats aren't searched.
  - Outside a project it sees only chats outside projects. Inside a project it sees only that project's chats.

**Skills** [7]:
- Custom skills are available on every plan, Free included, and need code execution. You upload them as a ZIP in Customize → Skills.
- The article doesn't say a skill can call other tools. *Inference:* a skill is instructions plus scripts that the model runs in the sandbox, so it can't call `recent_chats` itself. The model still makes the calls.
- What a skill could do is ship the paging rules and the counting script. That makes the run repeatable, and nothing has to be downloaded (path A's `curl` can fail).
- It also adds an install step, so it's an option for later, not the main path.

**Compliance API (Enterprise admins only)** [6]:
- `GET /v1/compliance/apps/chats` returns, per chat, `created_at`, `updated_at`, `name`, `model` and `project_id`. A page holds up to 1000 chats.
- Only an organisation's compliance key can call it, so it's out of scope for consumers.
- It is worth a note, though: an admin-run "team edition" could get real start times and models.

### ChatGPT

> **Superseded (4 Dec 2026).** The conclusion below ("ChatGPT stays on quick or full") was written before probing. The probe found the list already sits in the model's context, with no tool: see "ChatGPT: probe results". The rest is kept for the research trail.

**ChatGPT has no tool the model can use to list or enumerate past chats.**
- "Reference chat history" lets ChatGPT "use relevant information from past conversations to personalize future responses". Controls are in Settings → Personalization → Memory and "can vary by plan, region, platform, and workspace settings" [8].
- "Sources" under a reply can point to a past chat that shaped it [8]. That's provenance for one answer, not a list.
- The sidebar search finds chats by keyword in the title and content [9]. It belongs to the app's UI, not to the model, and the model can't read it.
- Projects have their own memory. The "project-only" option limits context to chats in the same project, so it narrows what the model can see rather than giving it a list [10][11].
- Apps and connectors receive "relevant conversation content" for a request. No help article says an app can read the user's chat history, and a developer reports finding no such access in the Apps SDK [12][13]. None found.
- Apart from the data export (Settings → Data controls → Export data), no official way was found to get the history out.

What ChatGPT can do without an export is what it does today: the quick edition from memory and chat-history context, with no numbers. Asking it to estimate counts would produce invented numbers, which the project never shows. **ChatGPT stays on quick or full.**

## Probe results (4 Dec 2026, the owner's paid Claude.ai account)

These replace the reported schema above.

- **Tool:** `recent_chats`, shown to the model as `mcp__claude_ai__recent_chats`.
- **Parameters:** `n`, an integer 1–20 (`n=50` fails: "Input should be less than or equal to 20"); `before` / `after`, ISO-8601 datetimes on last-updated time, newest first. No `sort_order` was needed.
- **Paging:** `before` = the oldest `updated_at` seen. Pages had no overlap and no gaps: `before` excludes the boundary and times go to microseconds. At the end it returns "No recent conversations found."; a short page means the end is near.
- **Each entry:** `<chat url='https://claude.ai/chat/<uuid>' updated_at='2026-11-28T14:11:11.904752+00:00'>Title: ...\nSummary: ...</chat>`.
  - Summaries are written by a model, 1,500–2,000 characters on average, cut at about 3,500.
  - Older (2025) chats have a raw `Content:` excerpt with H:/A: turns instead of a summary.
  - Some entries have an empty title and summary.
  - No created time, no project field, no page token.
- **Size:** one 20-chat call is about 30–35k characters, roughly 8–9k tokens.
- **Scope:** outside a project it does not return chats that live inside Projects.
- **Volume:** the owner had 49 chats from Jan 2025 to Nov 2026, with a gap from Aug 2025 to Jan 2026.
- **Privacy:** summaries can hold money, health, names and work details. The owner's first summary mentioned card spending and his name.

Not probed: how many calls the model makes in one turn (the build caps it at 10), whether the sandbox keeps state between runs (the build writes rows to a file and the compute block re-reads it), and how the current chat shows up in the list (the model skips the newest entry).

## ChatGPT: probe results (4 Dec 2026, the owner's ChatGPT account, new chat, nothing attached)

- **In context, no tool call:** ChatGPT's hidden chat-history context shows the model the user's last **40** chats, each a title plus a compact timestamp.
  - Formats seen: `20261204T11:23` and `20261120T13`, so some timestamps have only the hour. They are already in the user's local zone (ChatGPT said UTC+09:00).
  - Mostly newest first, but **not strictly sorted** (one 20 Nov chat was listed before a 22 Nov chat).
  - **Duplicates happen:** the same title and timestamp appeared twice.
  - The probe covered 23 Sep to 4 Dec, 72 days. The newest entry was the current chat.
  - Titles are a mix of Korean and English.
- **More context:** excerpts of the user's own messages, attachment placeholders, and long-term memory summaries in 16 categories, some of them sensitive (relationships, family, business plans and the like).
- **Tool:** `personal_context.search({query})` returns relevant snippets. It has no pagination, date range or count, so it can't be used for counting.
- **Not available:** conversation ids, per-message timestamps or a lifetime count. Nothing says whether the timestamp is a chat's start or its last activity.
- **Setting:** the OpenAI Help Center ("Memory in ChatGPT", fetched 4 Dec 2026) names it **Reference chat history**, under Settings → Personalization → Memory. It doesn't list plans; it says controls "can vary by plan, region, platform, and workspace settings" [8].

## ChatGPT: decisions (as built)

1. **Trigger:** in ChatGPT with no zip, if the model can *see* a list of recent chats with times in its own context, it offers the recent-chats version in one short message. If it can't, or it sees fewer than 10, it runs quick (Q) with one line about Reference chat history.
2. **Same rows file and compute block** as Claude.ai, with `SRC = "chatgpt"` in the block's first line (`list_stats(..., src="chatgpt")`, `--src chatgpt` in the bundle). Rows are `["", time as shown, title as shown, genre tag]`: no ids exist, and the model never invents one.
3. **Copied, never filled in:** the model copies the rows exactly as seen. It never adds rows or counts from `personal_context.search`, memory or the user's excerpts.
4. **Clean-up in code:** the current chat is left out by the model (identified as this conversation, not by position, since the list isn't sorted). The block drops exact duplicates (same time string and title; a row with no id is keyed on both), sorts by time, skips and reports unreadable times, and doesn't run the "out of order" check.
5. **Times:** compact local times are parsed by a regex (`YYYYMMDDTHH[:MM]`, also `HHMM`) and never converted. Hour-only rows count for the hour, day and month. The late-night printout shows them as an hour, and the model leaves `time` out of those `three_am` items (no invented minutes). Without a city, no "(UTC)" label is set, because the times are local anyway; the model still asks for or confirms the city once.
6. **Coverage:** `range.since` is always set for ChatGPT, even when a chat is older than 1 January, so every counted card says "Your last 39 chats, since 23 Sep".
7. **Link:** `{"v":1,"q":2,"src":"chatgpt",...}`. The page allowlists `src` (`claude`, `chatgpt`); a link with no `src` is a Claude.ai link (older links), and any other value is rejected by `valid()` in `web/app.js` (the cards fall back to Claude.ai text too).
8. **Wording:** the footnote is "From your recent ChatGPT history (the last chats ChatGPT shows)"; the cover and the page meta say "from your recent ChatGPT history". Because the meaning of the timestamp is unknown, the hours, clock and place cards don't say "last active" for ChatGPT. The heat bounds ("at least", "up to") still hold either way.
9. **Jokes:** roast, toast, eras, diary, book and genre surprise may use memory and the visible user excerpts, under section P. Relationships and dating, health, children and their names, and confidential business are never used. Section P now lists dating, children and confidential business explicitly.
10. **Chart on the chats card:** the old code only charted months, from the first month reached. A 72-day window drew four wide bars with partial months at both ends, and a busy user's 40 chats in two weeks drew two giant bars. So a partial window now charts **days** (up to 31 days) or **weeks** (up to 16 weeks), summed in the page from `heat.days` (already in the link, no new stats field). Weeks end on the last day, so only the oldest week can be partial. Longer windows and complete lists keep months. This applies to Claude.ai partial lists too. Value labels near a chart edge are now anchored to the edge instead of being cut off.
11. **Ship order:** as before, the site must deploy before or with CHAT.md reaching `main`, or a new ChatGPT link shows the Claude.ai footnote on the old page.

Only a real ChatGPT run can confirm: that the model sees the list in a fresh chat on other accounts and plans, that it copies all ~40 rows faithfully, that it leaves the current chat out, whether the timestamp is start or last activity, and how it handles Projects and temporary chats.

## Decisions (as built)

1. **Call budget: 10 calls**, about 200 chats and about 90k tokens. No ask-to-continue. If the budget runs out before 1 January, `range.since` is set and every counted card says "Your last N chats, since 3 Jun"; the hours card says "Since 3 Jun you were in" and charts only the months it reaches. No card claims the year.
2. **Completeness is decided in code:** the list is complete when the tool said "No recent conversations found." (`END = True`) or a recorded chat is older than local 1 January. So the model records every entry of a page, including out-of-year ones.
3. **What the model records:** `[uuid, updated_at, title, genre tag]` per chat, in `~/aw-chatlist.jsonl`, never the summaries. The genre tag (one or two words the model picks from the title and summary) is the one addition to the brief's "uuid, time, title": it makes genre shares a real count over the chats seen instead of a recollection of 200 summaries at the end. Shares are over the tagged chats of the year.
4. **Counts are by last-active time** and the cards say so ("Counted by when each chat was last active", "Chats by hour (last active)"). Streak is shown as "at least N days", the longest break as "up to N days".
5. **Titles word for word** by default (owner, 4 Dec), under section P "What may be shown": tool, app, skill, MCP and model names and general places are fine; people's names, companies/clients/employers, exact addresses, exact money amounts, health, legal and relationship details, and account IDs, emails, keys and URLs with IDs get a light generic rewording or are left out. The same rule now covers the Claude Code and Codex paths (SKILL.md points at it; `redact.py` hides exact amounts; the cards' snippet filter lets tool names through and no longer hides skill or MCP names). It covers text only, never computed stats.
6. **Digits:** the quick edition's rule still applies to every llm text in `q: 2` (any text with a digit is dropped, a title too). The only numbers are the allowlisted stats, `genres[].share` (0–100) and `three_am[].time` (HH:MM). This replaces the proposal's "digits are allowed in this edition": a stray digit in a summary-derived line is more likely an amount, an address or a date than a count. The model writes numbers in words when it needs one.
7. **Link:** `{"v":1,"q":2,"s":LIST_PUBLIC stats,"l":LIST_LLM fields}`. The page ignores anything else in a `q: 2` link (a sneaked `totals.hours`, `models` or `esc` draws nothing). Old full and `q: 1` links decode as before; `q: 3` is rejected.
8. **Cards:** cover, hours (chats), clock, heat, 3am, genres, diary, eras, titles, type (a guess, as in quick), place, book, roast, summary (Chats, Days in a chat, Busiest month, Busiest hour, Top genre, Late-night chats, trimmed to an even count), more. Each counted card (hours, clock, heat, 3am, genres, place, summary) carries "From your Claude.ai chat list (chats in Projects not included)", after the coverage label when the list is partial.
9. **Too few chats:** under 5 in the year, the block says to use the quick edition. Otherwise every counted card shows, with real (small) numbers.
10. **Ship order:** the site (`web/app.js` accepting `q: 2`) must deploy before or with CHAT.md section L reaching `main`, or a `q: 2` link is rejected.

## The flow (proposal sketch; as built in CHAT.md section L)

**Trigger.** It runs in Claude.ai with no zip attached. Check whether `recent_chats` or the equivalent is available:
- If it is, offer the chat-list edition instead of plain Q, in one short message. For example: "I can count your chats from your Claude.ai chat list (titles and times only) for real numbers now, or you can wait for the export for the full stats."
- If it isn't, run quick (Q) as today, adding one line on how to turn it on (paid plans).

1. **Ask** the style and the city, as in step 1 of CHAT.md. The time zone is needed here because hour and late-night counts depend on it.
2. **Page.** Call `recent_chats(n=20)` (built: no `sort_order`, see Probe results). Then repeat with `before=<oldest updated_at seen>` until either:
   - the oldest `updated_at` falls before 1 January of the year; or
   - the call budget runs out (below).

   Skip the current chat, which has the newest `updated_at`.
3. **Record in code, not in the model's head.** After each page, or every two pages, append the rows to `/mnt/data/chatlist.jsonl` in the sandbox. Each row is `{url, title, updated_at}`. The model transcribes them from the tool result, because sandbox code can't read tool results.

   Checks in code:
   - rows added equals results returned;
   - timestamps parse and are non-increasing;
   - dedupe by URL (the page edges can overlap on equal timestamps).

   A failed check means the model re-reads that page; it never guesses.
4. **Compute.** A fixed block in CHAT.md, like path B, turns `chatlist.jsonl` + `TZ` + `YEAR` into `S`. It keeps rows with `updated_at` in the year and converts each one to local time. Then:
   - `totals.chats` and `totals.chats_by_month`, a 12-element list;
   - `clock.buckets`, a share by 6-hour block, with `hourly[24]` and `peak.dow`;
   - `heat.d` as days (the existing compact form), plus `heat.streak`, `heat.streak_end` and `heat.longest_break`;
   - `night.count`, the chats last active 01:00–04:59;
   - `place.kind`, from the busiest bucket, as `metrics.py` does today;
   - `range` `{from, to, days, tz}`, and `range.since` when the budget ran out.
5. **Write `llm`** from the titles, plus memory and `conversation_search` if needed:
   - `titles`: 4–8 picked from the real list. See the privacy rule below.
   - `three_am`: up to 4 of `{time, text}`. The time is the real last-active time; the text is a short paraphrase of that chat's title.
   - `genres` with `share`: the agent sorts every title in code (a keyword map it writes) and counts. The share is a real count of the agent's sorting, and the card already says "Shares are your agent's rough guess."
   - The rest as the quick edition: `roast`, `toast`, `type_name`/`type_code`, `eras`, `diary`, `book`, `genre_surprise`. They may now cite the real counts.
6. **Link.** Use `{"v":1,"q":2,"s":S_public,"l":llm}`. The new `q: 2` marks the chat-list edition (see "Changes needed").
7. **Reply** as in step 5 of CHAT.md, adding one line: "Counted from your Claude.ai chat list (titles and last-active times only). The export adds hours, prompts and more."

### Call budget

- **Built: 10 calls** (Decisions 1). The proposal was 25 calls (about 500 chats at 20 per call), a guess before the probe.
- Proposal (not built): stop and ask once, "That's 500 chats back to 12 Jun. Keep going?" Built: no ask, the cards say what they cover (Decisions 1).
- If they say no, set `range.since` to the oldest date reached. Every counted card then says "since 12 Jun", the way Claude Code cards already say "since <date>" (`win()` in `templates/cards.js`).
- **Context:** if each result carries snippets, 25 calls × 20 chats is roughly 50–80k tokens. Probe step 6 decides whether a smaller cap is needed.

## Cards: fill, relabel or skip

The keys are the ones `templates/cards.js` reads today. "Label" is the card's kicker or note in this edition. **Every counted card also gets one small note: "from your Claude.ai chat list".**

| Card | This edition | Data | Label / change |
|---|---|---|---|
| `cover` | fill | `range`, `year` | kicker "Chat-list edition"; sub "From your Claude.ai chat list · titles and times only" |
| `hours` | **relabel → chats** | `totals.chats`, `totals.chats_by_month` | `F.hours` returns null without `totals.hours`. Add a branch: big number = chats; "chats this year"; the chart is "Chats per month (by last activity)". Never show hours. |
| `clock` | relabel | `clock.*` | "Your chat clock (local time)". The sub reads "When your chats were last active", not "prompts". |
| `heat` | relabel | `heat.d`, `streak`, `longest_break` | "Days you were in a chat". Streak reads "at least N days in a row"; break reads "longest break: up to N days". Both are bounds, because a chat touched on many days shows only its last day. |
| `3am` | fill, relabelled | `night.count`, `L.three_am` with real times | "Chats you were in between 1 and 5am", with each chat's real last-active time and a paraphrased title. The fallback line uses `night.count` chats, not prompts. |
| `titles` | fill | `L.titles` | "Your year, in chat titles". Not "(our guess)": they're real titles. |
| `genres` | fill | `L.genres` with share | "Your top chat genres", with the existing tiny "rough guess" note. |
| `place` | fill | `place.kind`, `clock.buckets` | `place_why` says "of your chats", not "of your prompts". |
| `type` | quick-style | `L.type_code` | The agent's guess, as in quick. Only the night/day letter could be real (from `clock`). Keep it a guess and say so. |
| `eras`, `diary`, `book`, `roast` | fill | `L.*` | Built: the quick digit rule still applies to every text (Decisions 6); numbers in words only. |
| `summary` | relabel | `totals.chats`, top genre, busiest month/hour | Tiles: Chats, Busiest month, Busiest hour, Top genre. No Hours or Prompts tiles. |
| `more` | fill | — | "That was the chat-list edition. Attach your export for hours, prompts, your first prompt and your greatest hits." |
| `first` | **skip** | — | The first chat of the year can't be known from last-active times. A chat started on 1 Jan and continued in March shows only March. Fill it only if the probe finds a created time; even then the first prompt's text needs `conversation_search` and paraphrasing. |
| `hits`, `cloud`, `receipts`, `lazy`, `rage`, `phrases`, `caught`, `lang`, `patience`, `paste`, `ghost`, `voice` | skip | — | Need every prompt or the replies. |
| `models`, `receipt`, `esc`, `trust`, `wasted`, `limits`, `army`, `rig`, `level`, `skills`, `mcp`, `projects`, `groundhog` | skip | — | Not in chat data at all (`CHAT_NULL` in `scripts/collect/chat.py`), or not in the list. |

These are the only numbers Claude.ai can honestly give without an export:
- the number of chats last active this year, and per month;
- the hour of day, the busiest weekday and the 6-hour blocks;
- the days with a chat, plus streak and break bounds;
- the late-night chats, with their real times;
- real chat titles;
- genre shares counted over those titles.

All of them count chats, not prompts, and all are by last activity.

## Changes needed (when built)

1. **`web/app.js`.** `valid()` accepts only `q` null or 1, and it sets the meta line from `p.q`. Let it accept `q: 2`, with the meta "Chat-list edition · from your Claude.ai chat list". **Ship the site before CHAT.md**, or a `q: 2` link gets rejected.
2. **`templates/cards.js`.**
   - Add a `LIST` card list, like `QUICK`.
   - Set `X.list = opt.list`.
   - Add the relabel branches in `F.cover`, `F.hours`, `F.clock`, `F.heat`, `F['3am']`, `F.titles`, `F.place`, `F.summary` and `F.more`.
   - Add the "from your Claude.ai chat list" note, shown just above the footer the way `wnote` is today.
   - Don't run the quick edition's digit filter in this mode.
3. **`scripts/collect/chat.py`.**
   - Add a `LIST_PUBLIC` whitelist: `year`; `range` (from, to, days, tz, since); `totals.chats`; `totals.chats_by_month`; `clock`; `heat` (d, streak, streak_end, longest_break); `night.count`; `place`.
   - Add `list_link()` and a `--list chatlist.jsonl` option, so path A can compute the same `S` from the JSONL.
   - Add tests in `tests/test_chat.py`:
     - a fixture JSONL with DST edges and a chat crossing New Year;
     - duplicate rows at page edges;
     - the whitelist holds no free text.
4. **`chat/CHAT.md`.** Add section L (the flow above), the compute block (path B style, "do not edit below this line"), and the trigger line in the intro.
5. **`docs/STATS.md`.** Define `totals.chats` and `chats_by_month`, and say that every chat-list count is by last activity.
6. **README and landing.** Add one line under the quick version, on Claude.ai paid plans only: "With past-chat search on, it can also count your chats."

## Privacy

Chat titles are the user's own text, and Claude.ai titles often name people, clients or health topics. So:
- `F.titles` shows only the agent's picks (`L.titles`), and `LIST_PUBLIC` bars free text from `S`.
- Titles reach a card only through `L.titles` and `L.three_am`, picked by the agent and shown word for word unless CHAT.md section P says to reword or drop them. The genre tags reach the genres card, so they follow section P too. Raw rows stay in the sandbox file and never enter the link.
- The JSONL in `/mnt/data` holds only titles, timestamps and URLs. The reply should say it can be deleted.

**Owner decision (4 Dec 2026):** titles are shown word for word unless they hold something private under CHAT.md section P; see Decisions 5. The reply tells the person that some cards show real chat titles.

## Failure modes

| Case | Detect | Do |
|---|---|---|
| Free plan, or search toggled off | no past-chat tool in the tool list, or the call errors | Quick edition, plus one line: "On a paid plan, turning on Settings → Your Claude → Search and reference chats lets me count your chats." |
| The current chat was started with memory off | no past-chat tool, or the tool refuses | Ask them to turn memory on and start a new chat, else run quick. |
| Code execution off | the sandbox call fails | As step 0 today: say how to turn it on. Never count in the model's head. |
| Too few chats (under 20 in the year, or under 3 months with any) | `totals.chats` in code | Fill `titles`, `3am` and `genres` only, and say the counts are too thin to chart. If there are under 5 chats, use the plain quick edition. |
| The budget runs out | the call count | Ask to continue, else set `range.since` and show the "since" note. |
| Paging returns overlaps or gaps | the block's `unique` and `out of order` counts | The probe saw neither (`before` excludes the boundary, microsecond times). The model fixes the rows file; it never subtracts a second, which would skip chats. |
| The tool stops early on its own (behaviour, not a cap) | fewer calls than asked | As for the budget. Never extrapolate. |
| Run inside a project | the chats seen are that project's only | Say so and suggest running in a chat outside projects. Label the cards "from this project's chats". |
| The schema differs from the reports | the probe, or the first call | The flow uses whatever timestamp field exists. With no timestamp at all, fall back to quick. |
| Incognito, deleted or Personal Finance chats | can't detect | A fixed line in the "more" card: "Incognito and deleted chats aren't on your list." |

## Grok and Grok Bot (4 Dec 2026 probe; follow-up)

- **Grok:** no memory, no past chats, no chat-history tool, no X data; runs Python and reads raw GitHub. Routes to
  the interview edition (CHAT.md section I).
- **Grok Bot:** one ongoing conversation (the older part condensed into an undated prose summary), about 14 dated
  memory notes, timestamped recent messages, keyword search over past conversation (no listing or paging), code and
  links, public X posts (likes only with a connected X account). Routes to the quick edition: no dated list of
  chats, so no chat-list edition, and keyword search is never used for counts. Opt-in `x_posts` card (themes of
  public posts about AI, paraphrased, never likes).
- **Export (follow-up, not built):** accounts.x.ai/data (also grok.com → Settings → Data Controls) gives a zip of JSON,
  `prod-grok-backend.json`: `conversations[]` of `{conversation: {id, title, create_time, modify_time}, responses:
  [{response: {sender: human|assistant, message, model, create_time}}]}`, response times as Mongo
  `{"$date": {"$numberLong": ms}}`. `scripts/collect/grok_export.py` already reads it for the local skill; the chat
  edition would need it in `chat.py`'s `detect`/`collect_export`, the generated `wrapped_chat.py` and CHAT.md's path B
  block (kept equal to the bundle by the tests). Until then CHAT.md says a Grok zip isn't read yet.

## Open questions

1. ~~Can verbatim titles be shown?~~ Yes, under section P (Decisions 5).
2. ~~The cap?~~ 10 calls, no ask-to-continue (Decisions 1).
3. Should `type` get a real night/day letter from `clock`, or stay a pure guess? Built as a guess.
4. Should we ship the skill ZIP as a second, install-once path after the plain prompt works?

## Sources

1. Anthropic Help Center, "Use Claude's chat search and memory to build on previous context". Fetched 4 Dec 2026, page marked "Updated yesterday". https://support.claude.com/en/articles/11817273-use-claude-s-chat-search-and-memory-to-build-on-previous-context
2. Claude Opus 5.5 system prompts (9 Nov 2026 entry). https://platform.claude.com/docs/en/release-notes/system-prompts/claude-opus-5-5
3. Simon Willison, "Claude Memory: A Different Philosophy" (link post), 12 Sep 2025. https://simonwillison.net/2025/Sep/12/claude-memory/
4. Manthan Gupta, "Claude memory", 14 Dec 2025 (third-party; "not official Anthropic documentation"). https://manthanguptaa.in/posts/claude_memory
5. Shlok Khemani, "Claude Memory: A Different Philosophy", 11 Sep 2025 (tool schemas as reverse-engineered). https://www.shloked.com/writing/claude-memory
6. Claude Platform docs, Compliance API, "List chats" (the meaning of `updated_at`; `created_at`, `name`, `model` fields). https://platform.claude.com/docs/en/api/compliance/apps/chats/list
7. Anthropic Help Center, "Use skills in Claude". https://support.claude.com/en/articles/12512180-use-skills-in-claude
8. OpenAI Help Center, "Memory in ChatGPT" (Reference chat history, Sources). Fetched 4 Dec 2026, page marked "Updated: 2 days ago". https://help.openai.com/en/articles/8590148-memory-faq
9. OpenAI Help Center, "How do I search my chat history in ChatGPT?" (search result only, not fetched). https://help.openai.com/en/articles/10056348-how-do-i-search-my-chat-history-in-chatgpt
10. OpenAI Academy, "Projects" (project-only memory; search result only). https://openai.com/academy/projects
11. TechRadar, "ChatGPT Project-only memory is live" (search result only). https://www.techradar.com/ai-platforms-assistants/chatgpt/chatgpt-project-only-memory-is-live-and-it-might-change-how-you-work-with-ai
12. OpenAI Help Center, "Connectors in ChatGPT" / app data sharing (search result only). https://help.openai.com/en/articles/11487775-connectors-in-chatgpt
13. OpenAI developer forum, "Retrieving conversation history" (third-party; search result only). https://community.openai.com/t/retrieving-conversation-history/1364494
