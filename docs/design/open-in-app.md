# Open in the app with the prompt ready

The landing page's ChatGPT, Claude.ai and Grok sections each have one main link: **Open ChatGPT (Claude, Grok) with the prompt**.
When you tap it, the page:

1. copies the exact prompt (`Make my Agents Wrapped: https://github.com/hwangt17/agents-wrapped`), using `navigator.clipboard.writeText` or, if that fails, a hidden textarea and `execCommand('copy')`;
2. opens the app's new-chat URL with the prompt URL-encoded in `q`;
3. shows a toast, "Prompt copied. Paste it if it isn't there already." The toast is `role="status"`, so screen readers announce it.

The code is in `web/landing.js`: `APPS`, `openUrl()` and `isMobile()` at the top, and the click wiring under "open in the app". Tests are `OpenInAppTest` in `tests/test_web.py`.

## How the link opens

- **The link is a real `<a href>` pointing at the prefill URL.** It works with no JS, and middle-click and keyboard both work.
- **The click handler starts the copy and never calls `preventDefault`.** The navigation is not held back until the clipboard promise settles, because popup blockers and the iOS/Android app hand-off both need the navigation to happen inside the tap.
- **On computers, the link has `target="_blank"`,** so it opens a new tab.
- **On phones and tablets, the `target` is removed,** so the link opens in the same tab. Phones and tablets are detected by user agent, and iPadOS is caught by "Macintosh" plus touch points.
  - This is the same as setting `location.href`, but iOS sees a user tap on a link, which is the most reliable way to trigger a universal link.
  - If the app is installed, the OS opens it. Otherwise the web app loads in that tab.
- **Claude Code, Codex, Gemini CLI, Cursor, Gemini and "Something else" stay copy-only.** Claude Code and Codex are terminal tools. The other four sections are "coming soon" or "not yet".

## Per app (checked 4 Dec 2026)

| App | URL used | Prefill | Sends by itself? | Opens the installed app from an https link? |
|---|---|---|---|---|
| ChatGPT | `https://chatgpt.com/?q=<prompt>` | yes | **Yes**, seen 4 Dec 2026 (see below) | iOS: yes, the AASA claims `/` with `?q=`. Android: `com.openai.chatgpt` has `handle_all_urls` |
| Claude.ai | `https://claude.ai/new?q=<prompt>` | expected, not observed (undocumented on https; sign-in blocked the check) | No: documented prefill only (for `claude://claude.ai/new?q=`) | iOS: yes, the AASA claims `/new`. Android: `com.anthropic.claude` has `handle_all_urls` |
| Grok | `https://grok.com/?q=<prompt>` | yes | No: Grok shows "Send this message?" with Cancel / Send, seen 4 Dec 2026 | iOS: yes, the AASA gives `ai.x.GrokApp` `/*`. Android: `ai.x.grok` has `handle_all_urls` |
| Gemini | `https://gemini.google.com/app` only | **no** parameter exists | n/a | iOS: no, plain `/app` isn't in the AASA. Android: maybe, through the Google app |
| Perplexity | not used (no Perplexity section) | `perplexity.ai/search?q=`, not checked | not checked | iOS: `/search` is claimed |

### ChatGPT

- **The pattern:** `?q=` (and `?prompt=`) fills the composer. `hints=search` turns on web search; we don't use it, because the run needs code, not search. ([OpenAI forum](https://community.openai.com/t/url-to-pass-prompt-into-gpt/574003), [OpenAI forum](https://community.openai.com/t/query-parameters-in-chatgpt/1027747))
  - OpenAI doesn't document it as a supported integration ([OpenAI forum](https://community.openai.com/t/how-to-open-chatgpt-with-a-predefined-prompt-already-in-the-chat-box/998558)), so it could change.
- **Auto-send, what the sources say:**
  - Tenable (TRA-2025-22, July 2025) reported that `?q=` filled the box and submitted it. OpenAI then added "auto-submit protections based on the sec-fetch-site header". ([Tenable](https://www.tenable.com/security/research/tra-2025-22))
  - A userscript from 31 Jan 2026 says `?q=` fills the box but does not send. ([Greasy Fork](https://greasyfork.org/de/scripts/564702-chatgpt-auto-submit-query))
- **What we saw (4 Dec 2026):** a tap on the landing link, from `127.0.0.1` (a cross-site link), signed out, with an iPhone user agent, **sent the prompt straight away**. The chat moved to `/uc/<id>` with the prompt as the first message.
  - On desktop, Cloudflare's human check stopped the page first, so desktop couldn't be checked.
- **What the page says:** it treats ChatGPT as sending, as the brief asks: "Opens a new chat and sends the prompt right away, for the quick version. It's copied too."
- **Why the link sits by the quick version:** a chat that sends at once can't carry an attached export. The export steps keep their own Copy box.

### Claude.ai

- **The documented form is the desktop deep link:** Anthropic documents `claude://claude.ai/new?q=...`, where "the prompt field is prefilled with that text so you can review and send it". Values must be URL-encoded, and `q` is cut at about 14,000 characters. ([Claude Help: Open Claude Desktop with a link](https://support.claude.com/en/articles/14729294-open-claude-desktop-with-a-link), updated 30 Jun 2026)
- **The mobile article covers only Claude Code links:** it documents universal links for `https://claude.ai/code/new?q=` and says "If the app is installed, the operating system opens it; otherwise the link opens in the browser". ([Claude Help: Open the Claude mobile app with a link](https://support.claude.com/en/articles/14898120-open-the-claude-mobile-app-with-a-link), updated 6 May 2026)
- **The https form `claude.ai/new?q=` is not in the docs, but it is in use:**
  - A PopClip extension, last updated 14 Sep 2026, opens it. ([PopClip](https://www.popclip.app/extensions/x/69v3ms))
  - In October 2025 a user reported that it no longer *submits*, so it now just waits. ([anthropics/claude-code#8827](https://github.com/anthropics/claude-code/issues/8827))
  - So we expect a prefilled box and no auto-send, and the clipboard covers the case where the box is empty.
- **The query survives sign-in:** signed out, the link redirected to `/login?...&returnTo=/new?q=...` (seen 4 Dec 2026).

### Grok

- **The pattern:** `https://grok.com/?q=` is the common one. ([PopClip Grok extension](https://www.popclip.app/extensions/x/j2wxmc), [searcher R package](https://rdrr.io/github/coatless/searcher/man/ask_grok.html))
- **What we saw (4 Dec 2026, signed out, desktop):** a dialog, "Send this message? The link you opened pre-filled this message. Grok will only receive it if you send it.", with the prompt and Cancel / Send. The note under the link says to choose Send.
- **Grok on X (`x.com/i/grok`):** it has no documented prefill parameter. We don't link it.
- **Grok Bot:** it has an official `grokbot://app/v1/prompt?text=` deep link. It only prefills, and it "does nothing if you haven't set" a primary Bot. ([Grok Bot deep links](https://docs.grok.com/grok-bot/deep-links)) It's a custom scheme and fails without the app, so we don't use it.

### Gemini (no link)

- **Google documents no prefill parameter.** The `?q=` and `?prompt=` you find online come from browser extensions that type into the page. ([gemini-url-prompt](https://github.com/elliot79313/gemini-url-prompt), [Google AI forum](https://discuss.ai.google.dev/t/can-the-gemini-api-enable-a-website-to-open-the-gemini-site-with-a-text-prompt-pre-filled-by-that-website/73828))
- **The landing's Gemini section says "Coming very soon"** and points to ChatGPT or Claude.ai, so it gets no button.
- **When Gemini support lands,** `APPS.gem` already builds the plain `https://gemini.google.com/app` (copy, then paste). Add a link with `data-lp-app="gem"`, and the toast becomes "Prompt copied. Paste it in the new chat."

## App links: what the association files say (fetched 4 Dec 2026)

These come from each site's `/.well-known/apple-app-site-association` (iOS) and `/.well-known/assetlinks.json` (Android).

- **chatgpt.com:** iOS `com.openai.chat` claims `{"/": "/", "?": {"q": "?*"}}`, plus `prompt`, `hints` and `mode`. Android `com.openai.chatgpt` has `handle_all_urls`.
- **claude.ai:** iOS `com.anthropic.claude` claims `{"/": "/new"}`. That rule comes before the catch-all `{"?": "?*", "exclude": true}`, so `/new?q=` still matches. It is excluded only when the link has a fragment. Android `com.anthropic.claude` has `handle_all_urls`.
- **grok.com:** iOS `ai.x.GrokApp` claims `/*`, with exclusions for marketing, billing and `/build` pages. Android `ai.x.grok` and `com.twitter.android` have `handle_all_urls`.
- **gemini.google.com:** iOS `com.google.gemini` claims `/app` only with `target=agent|spark|daily_brief` or `thread_id`, so plain `/app` stays in Safari. Android lists the Google app and `com.google.android.apps.bard`.

## Needs a signed-in browser

No signed-in sessions were used, so on a computer, signed in, check:

- **ChatGPT on desktop:** Cloudflare's human check stopped the page, so the desktop behaviour wasn't seen at all.
- **ChatGPT signed in:** does it send at once, as it did signed out, or only fill the box?
- **Claude.ai on the web:** does `/new?q=` fill the box after sign-in?

## Needs a real phone

The association files show which links the OS hands to an installed app. They don't show whether the app reads `q` once it opens. On an iPhone and an Android phone with each app installed and signed in, check:

- **ChatGPT:** does it open, and does it send, or only fill the box, when signed in?
- **Claude:** does the app fill the box from `/new?q=`?
- **Grok:** does the app fill the box from `?q=`, and does it ask before sending?
- **The clipboard on iOS Safari:** does it still hold the prompt after the hand-off?
- **No app installed:** does the web app load in the same tab?
