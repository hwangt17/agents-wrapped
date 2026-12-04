# Design: chat first (the in-chat experience)

Status: **built** on branch `chat-first` (4 Dec 2026). In a chat app the person waits minutes. On ChatGPT most of that wait is the model retyping our code blocks
(its Python has no internet). Drawing the cards takes about a second.

Where it lives: `chat/CHAT.md` (steps 1 to 5, sections C, Q, I and L), `scripts/collect/chat_cards.py` (copied into
CHAT.md as blocks C1 and C2), `scripts/collect/chat.py` (`songs`, `--hero`), and tests in `tests/test_cards.py` and
`tests/test_chat.py` (`SongsTest`).

## The flow

1. **One question:** the city (for the clock and 3am cards), only where counts need it. No style question: the cards
   in the chat have one look, and the page has its own style switch (Glow by default).
2. **Count, then a first look.** As soon as the counts exist, `hero(S)` draws the summary card from the counts alone,
   and the model shows it with one truthful line ("Here's a first look. Writing your roast now…"). Path A:
   `wrapped_chat.py … --hero`. Path B: blocks B1 and C1, then `hero(S)`. Chat list: blocks L4 and C1, then
   `hero(S, SRC)`. Not in the quick and interview editions: they have no counts.
3. **The llm fields**, now with `songs` (below).
4. **The cards:** `cards(...)` draws the summary and up to four story cards. Path B draws them from `{"s": S, "l": llm}`
   before block B2 (the page's extra counts) and the link, so the images come before the last block is typed.
5. **The reply** shows the files `cards()` prints after `SHOW:`, each once. The summary is left out of `SHOW:` when the
   first look already showed it. The contact sheet and the 1200×630 summary go only in the zip.

## The cards

- **The summary:** "My <year>", the handle, then bold tiles: hours (or chats) with a month sparkline, streak (full
  edition only: a chat list's streak is a lower bound), 1–5am, busiest month and day, top genre, agent type, and a
  24-hour clock strip. The quick and interview editions get word tiles instead: type, top genres, eras, book. Two
  formats from the same data: 1080×1920 (Stories, the chat) and 1200×630 (X and link previews, the zip).
- **Four story cards**, picked per edition, the roast last (a 3am or genres card with fewer than 2 lines left to draw
  is skipped and the next one in the order takes its place):
  - full: 3am, genres, type, roast (then titles, diary);
  - chat list: titles, 3am, type, roast (then genres, diary);
  - quick and interview: 3am, diary, type, roast (then titles, genres).
- **Look:** a dark summary, then lime, violet, pink and orange story cards, so no two neighbours share a background.
  Each card has a label, one giant word in the accent colour (3AM, ROAST, the type name, a quote mark), rows at one
  size that fill the frame, and a note. No text under 40 px at 1080×1920 (22 px on the wide summary): a text that
  doesn't fit at 40 px is cut with an ellipsis, never shrunk further.
- **Fonts:** Liberation or DejaVu Sans Bold where found, a CJK font for other scripts (checked glyph by glyph), and
  Pillow's own font as a last resort. A line no font here can draw is left out. Fixed strings are ASCII so the last
  resort draws them.

## What ChatGPT types (bytes of the CHAT.md code blocks)

| Path | Before | First image | All cards | Total |
|---|---|---|---|---|
| B, export | 34,945 | 17,550 (−50%) | 25,375 (−27%) | 30,263 (−13%) |
| L, chat list | 30,361 (39,174 with the old re-run of the count block) | 15,827 (−48%) | 24,751 | 24,751 (−18%; −37% against 39,174) |
| Q and I | 22,606 | – | 17,212 | 17,212 (−24%) |
| C, the cards | 21,176 | – | 17,158 | 17,158 (−19%) |

`tests/test_cards.py` (`BUDGET`) keeps these from creeping up. The totals miss a 40% cut because the cards block now
also carries the bento summary in two formats, the word-tile version and the link code, and path B keeps every count
the page uses (block B2, about 4.8 KB). Dropping B2 would be the one switch that reaches −40% on path B, at the cost of
the page's paste, caught, counters, lazy, ghost, models and phrases cards for ChatGPT exports. Apps with internet
(Claude.ai, Grok) don't type the cards block: they fetch `scripts/collect/chat_cards.py` (CHAT.md section C).

## `l.songs`: the contract with the page

The model writes `songs` in the llm fields; the link carries it as `l.songs` in every edition (full, `q: 1`, `q: 2`).

- A list of up to 4 objects `{"part", "title", "artist"}`.
- `part` is one of `open`, `stack`, `habits`, `end` (the same chapters as `media/manifest.json` `songs.chapters`), at
  most one entry per part. The first entry for a part wins.
- `title` and `artist` are strings, 1 to 60 characters after trimming. Digits are allowed ("7 Rings"), unlike other
  quick-edition text.
- Anything else is dropped (`chat.songs`, and the same rule in `aw_pack` in block C2). An empty list leaves the key out.
- The page looks each song up on iTunes (artist and title) and plays its preview for that chapter. A song it can't find
  falls back to the fixed song for that chapter.
- In the chat, the roast card names up to two of them in its note ("Your soundtrack: Mr. Blue Sky by Electric Light
  Orchestra"). Quick and chat-list cards drop a song with a digit in it, like every other text there.

The page reads it in `web/app.js` (`songsOf`, through `AWSound.cleanSongs`, the same rule with a looser 120-character cap)
and looks the songs up in `web/sound.js` (`resolve`). Only the title and artist go to Apple.

## Only a real run can tell

- Whether ChatGPT shows images from `display()` in the code output inline, and whether it then repeats them.
- Whether Claude.ai presents the `SHOW:` files as images, in order.
- Whether Grok and Claude.ai fetch `chat_cards.py` and run `from chat_cards import *` as asked.
- The real wait per step, and whether the first look lands before the model starts on the llm fields.
- The fonts in each sandbox (the sheets were checked with DejaVu Sans Bold forced, the widest likely case).
