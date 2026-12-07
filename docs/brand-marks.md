# Brand marks in the brand looks

The five brand looks (Claude, ChatGPT, Codex, Gemini, Grok) borrow each tool's colours and type. On the web edition,
four of them also show the company's own mark, small, on the cover and on the share card.

## The owner's decision (4 Dec 2026)

We checked each company's trademark or brand page on 4 Dec 2026 (the table below). Anthropic, OpenAI and Google
ask for permission or approval before anyone uses their marks. The project owner was told about that risk. They
decided to add the marks anyway, without asking the companies, because Agents Wrapped is a free, open-source,
non-commercial fan project. In return, the marks follow four rules:

- we use the official marks, unaltered: the company's own file, byte for byte, in a colour it ships;
- they stay small and are never the hero: 48 px tall on a 1080 px wide card;
- they always sit beside the words "Unofficial fan project";
- nothing on the card suggests the company made, endorsed or sponsored it.

## Where the files come from

All files were downloaded on 4 Dec 2026 and are stored unchanged in `web/brand/`. `web/brand/marks.json` says which
look shows which file.

| Look | File in `web/brand/` | Source | Owner's terms |
|---|---|---|---|
| Claude | `claude-spark-clay.svg` (Claude Spark, Clay: the only colour the kit ships) | Anthropic newsroom "Download press kit", [anthropic.com/press-kit](https://www.anthropic.com/press-kit), which redirects to the zip on assets.claude.com: `Anthropic logos/Claude logos/3 Claude Spark/SVG/Claude Spark - Clay.svg` | [Anthropic Trademark Guidelines](https://www.anthropic.com/legal/trademark-guidelines) (effective 1 Aug 2024): "You may only use our trademarks as specifically permitted by us and only in materials we approve beforehand." No changes to colour are allowed. |
| ChatGPT | `openai-blossom-white.svg` (cover, dark) and `openai-blossom-black.svg` (share card, white) | OpenAI brand page [openai.com/brand](https://openai.com/brand/), "openai-logos.zip" at cdn.openai.com/brand/openai-logos.zip: `SVGs/OAI_OpenAI-Blossom_White.svg` and `SVGs/OAI_OpenAI-Blossom_Black.svg` | [OpenAI brand guidelines](https://openai.com/brand/): "Don't use the logo without permission or outside OpenAI's terms." Use it "only when it directly relates to OpenAI services." |
| Codex | `openai-blossom-white.svg` (both cards are dark) | Same OpenAI kit. The brand page and its kit have no separate Codex mark, so Codex uses the Blossom. | Same OpenAI terms. |
| Gemini | `gemini-sparkle.svg` (the full-colour sparkle) | Google's own logo file for Gemini, as gemini.google.com declares it in its `og:logo` tag: www.gstatic.com/lamda/images/gemini_sparkle_aurora_33f86dc0c0257da337c63.svg. **This file isn't from a logo kit.** Google's kit is in the Partner Marketing Hub, which needs an account, so the owner may want to swap or drop this one. The file carries its colour gradient as an embedded JPEG (a `data:image/jpeg` inside the SVG); it links to nothing outside itself. | Google's [How to show Google's brand](https://partnermarketinghub.withgoogle.com/brands/google/branding-guidelines/how-to-show-googles-brand/): "To use a Google product icon in your work, create a Partner Marketing Hub account" and "request permission through our approval form." The [trademark guidelines](https://partnermarketinghub.withgoogle.com/brands/google/trademarks-and-terms/trademark-guidelines-for-proper-usage/) add: "Use only Google-approved artwork." |
| Grok | none | **Skipped.** [xAI brand guidelines](https://x.ai/legal/brand-guidelines) and x.ai/brand and x.ai/legal returned 403 Forbidden to curl and our fetch tool, and a Cloudflare "you have been blocked" page to a real browser, on 4 Dec 2026, so we couldn't reach the logo kit. Others quote the page as asking for the logo "exactly as provided at the download link", so we didn't use grok.com's favicon or a third-party copy, and we didn't redraw it. | Not read in full. |

## How they're shown

- **Cover:** a row in the top left corner, above the date line: the mark, then "Unofficial fan project". (The top
  right is where the story shows its sound and pause buttons.)
- **Share card:** the footer's `.mk` slot, just before agents-wrapped.vercel.app, with "Unofficial fan project" on
  the same line. With a mark, that footer's text is a little smaller, so it stays on one line.
- **Wide share card (1200×630):** it is the share card laid out in two columns (`widen` in `templates/live.js`),
  so it keeps the same footer: the mark, the site address and "Unofficial fan project".
- `templates/live.js` (`withMark`) adds both when it draws a card in a brand look that has a mark. Every draw goes
  through it: the story, All cards, the PNG export, Save all and Save video (which is made from the PNGs). It adds
  nothing to any other card or look.
- The mark is an `<img src="brand/….svg">`, so it never runs a script or loads another file. html-to-image embeds it in
  the PNG. It loads from the site itself (`img-src 'self'`); nothing is hotlinked.
- Its visible height is 4.4cqw (48 px at 1080 wide). The Blossom fills only half of its square, so its box is twice as
  big with negative margins; the file's viewBox is never cropped.
- No animation, filter or opacity touches the mark. The share card's footer usually fades to 80% opacity; with a mark
  it fades the text colour instead, so the mark stays at full strength.
- The web edition only. The local page (`scripts/build.py`) shows no marks.

## Checks

- `scripts/build_web.py` (`svg_problems`) refuses to build if a mark file has a script, an event handler, a
  foreignObject, an entity, or a link or `url()` that leaves the file (only `#id` and `data:image/` are allowed).
- `tests/test_web.py` (`BrandMarkTest`) checks that each look in `marks.json` has its files and that those files are
  clean. It also checks that only the cover and share card of those looks get a mark, always beside "Unofficial fan
  project", that other looks get none, and that nothing animates the mark.

## The mascots

A brand look gets a mascot only when the company has a real one of its own. The owner decided this on 7 Dec 2026:
no characters of our own, and no mascot for a brand that has none.

| Look | Mascot |
|---|---|
| Claude | Clawd, the pixel creature on Claude Code's start-up banner |
| ChatGPT, Codex, Gemini, Grok | none (none of them has a mascot) |

- **Clawd is redrawn from the banner itself:** Claude Code draws him in the terminal with quarter-block characters
  (`▐▛███▜▌`, `▝▜█████▛▘`, `▘▘ ▝▝`). `scripts/mascots.py` keeps that art as a pixel grid, with each pixel twice as
  tall as wide like a terminal cell, in Claude Code's own `clawd_body` colour (#D77757). The eyes, holes in the
  banner, are drawn black so they read on the light Claude look too. Anthropic publishes no Clawd file, so there is
  no source file to save in `web/brand/`.
- **Where he is:** the cover (beside "Your", above the headline), the share card (its top right corner, to the right of
  "My 2026") and the quick and chat-list editions' last card. He never sits on the mark row.
- **How it's drawn:** `scripts/mascots.py` writes the mascots into `templates/cards.css` as CSS images (between the
  MASCOTS markers). The cards carry an empty `<i class="masc">` slot, which only looks listed in `MASCOTS` show, so
  the mascot appears everywhere a card is drawn: the story, All cards, the PNGs, Save video and the local page. It
  isn't in the in-chat images.
- **Checks:** `tests/test_web.py` (`MascotTest`) checks that the CSS is current, that only Claude has a mascot, that
  its SVG is clean, and that only the three cards get the slot.

If a brand later ships a mascot of its own, add it to `MASCOTS` in `scripts/mascots.py`, run it, then look at a
contact sheet (`python3 scripts/mascots.py --sheet /tmp/mascots.html`) and an exported cover and share card in that
look.

## Adding or changing a mark

1. Download the owner's own file from its brand page, press page or logo kit. Save it unchanged in `web/brand/`, and
   don't hotlink it.
2. Add the look to `web/brand/marks.json`: `name`, the `cover` and `share` files (pick the version the owner ships for
   that card's background), and `glyph` (how much of the file's square the mark fills, so it shows at 48 px).
3. Record the source URL, the date and the terms in the table above.
4. Run `python3 -m unittest discover -s tests` and `python3 scripts/build_web.py`, then export a cover and a share
   card PNG in that look and look at them.
