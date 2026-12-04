# Brand marks in the brand looks

The five brand looks (Claude, ChatGPT, Codex, Gemini, Grok) borrow each tool's colours and type. They carry **no company
logo**. We checked each company's own trademark or brand page on 4 Dec 2026 to see whether an unofficial fan project may
show its mark on the cover and the share card. Four companies' terms require their permission first, so we left those
marks out. We couldn't open xAI's page or its logo kit from our tools, so the Grok mark is out too for now.

| Look | Mark we'd use | Owner's terms | Decision |
|---|---|---|---|
| Claude | Claude spark | [Anthropic Trademark Guidelines](https://www.anthropic.com/legal/trademark-guidelines) (effective 1 Aug 2024): "You may only use our trademarks as specifically permitted by us and only in materials we approve beforehand." It also says no changes to colour are allowed. Logo files come from Anthropic on request (marketing@anthropic.com), for existing business relationships. | **Left out.** Needs Anthropic's prior approval. |
| ChatGPT | OpenAI Blossom | [OpenAI brand guidelines](https://openai.com/brand/): "Don't use the logo without permission or outside OpenAI's terms." Use it "only when it directly relates to OpenAI services." Requests go to partnercomms@openai.com. | **Left out.** Needs OpenAI's permission. |
| Codex | OpenAI Blossom (the brand page has no separate Codex mark) | Same OpenAI terms as above. | **Left out.** Same reason. |
| Gemini | Gemini sparkle | Google's [How to show Google's brand](https://partnermarketinghub.withgoogle.com/brands/google/branding-guidelines/how-to-show-googles-brand/): "To use a Google product icon in your work, create a Partner Marketing Hub account" and "request permission through our approval form." Google's [trademark guidelines](https://partnermarketinghub.withgoogle.com/brands/google/trademarks-and-terms/trademark-guidelines-for-proper-usage/) add: "Use only Google-approved artwork." | **Left out.** Needs Google's approval. |
| Grok | Grok mark | [xAI brand guidelines](https://x.ai/legal/brand-guidelines) returned 403 Forbidden to our fetch tools, so we couldn't read the page or reach its logo kit. Others quote it as allowing the marks "only to accurately refer to us or our services," with the logo used "exactly as provided at the download link." We didn't verify that wording. | **Not added yet.** It may be allowed, but only from xAI's own kit. |

## Adding a mark later

Do this only once the owner allows it, in writing for the first four, or once xAI's guidelines are read in full for Grok.

1. Save the owner's own file, unchanged, as `web/marks/<look>.svg`. Use the mono black or white version the guideline
   allows, and don't hotlink it.
2. Record the source URL and the terms in the table above.
3. Show it in two places. On the cover, put it small in a corner. On the share card, put it in the footer next to
   agents-wrapped.vercel.app: the footer's `.mk` slot (`templates/cards.css`, `.sc .sf .mk`) is hidden today. Keep
   "Unofficial fan project" in small text next to it, never make the mark the hero, and don't animate it.
4. Check that the Content-Security-Policy in `scripts/build_web.py` still loads it (`img-src 'self'`) and that the PNG
   and video exports include it.
