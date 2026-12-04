# Agents Wrapped in-chat cards (chat/CHAT.md section C). Needs Pillow. Run this cell as is, then: files = cards(link)
import base64, json, os, re, zipfile, zlib
try: from PIL import Image, ImageDraw, ImageFont
except ImportError: Image = None
W, H, M = 1080, 1920, 96
BG, FG, DIM, LIME, VIO = (12, 11, 20), (246, 245, 250), (150, 147, 170), (233, 255, 107), (109, 91, 255)
NAMES = {"bold": ["LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf", "NotoSans-Bold.ttf", "Arial Bold.ttf", "Arial Unicode.ttf"],
         "reg": ["LiberationSans-Regular.ttf", "DejaVuSans.ttf", "NotoSans-Regular.ttf", "Arial.ttf", "Arial Unicode.ttf"],
         "cjk": ["NotoSansCJK-Bold.ttc", "NotoSansCJKkr-Bold.otf", "NotoSansKR-Bold.ttf", "NanumGothicBold.ttf", "NotoSansCJK-Regular.ttc",
                 "NotoSansKR-Regular.ttf", "NanumGothic.ttf", "AppleSDGothicNeo.ttc", "Arial Unicode.ttf", "DroidSansFallbackFull.ttf", "wqy-zenhei.ttc"]}
DIRS = ["/usr/share/fonts", "/usr/local/share/fonts", "~/.fonts", "~/.local/share/fonts", "/System/Library/Fonts", "/Library/Fonts"]
MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
MONTHS = "January February March April May June July August September October November December".split()
LETTER = {"S": ("Solo", "one chat at a time"), "W": ("Swarm", "many chats at once"), "D": ("Day", "you chat in daylight"), "N": ("Night", "you chat after dark"),
          "C": ("Checks", "you check every answer"), "T": ("Trusts", "you take the answer and go"), "E": ("Essay", "long, detailed messages"), "B": ("Brief", "short, quick messages")}
SHIFT = {"6-12": "Morning Builder.", "12-18": "Day Shift.", "18-24": "Night Shift.", "0-6": "Vampire Hours."}
FOOT = {"claude": "From your Claude.ai chat list (chats in Projects not included)", "chatgpt": "From your recent ChatGPT history (the last chats ChatGPT shows)"}
EMOJI = re.compile("[\U0001F000-\U0001FFFF\u2600-\u27bf\ufe0e\ufe0f\u200d]")
FOLD = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-", "\u2026": "...", "\u00b7": "-"})
FLEX, FONTS, BOXES, _F, _G, CUR = "flex", {}, [], {}, {}, [""]
def find_fonts():  # file name -> path, from the usual font folders (and matplotlib's own DejaVu)
    seen, dirs = {}, [os.path.expanduser(d) for d in DIRS]
    try:
        import matplotlib; dirs.append(os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf"))
    except Exception: pass
    for d in dirs:
        for root, _, files in os.walk(d):
            for f in files: seen.setdefault(f, os.path.join(root, f))
    return {k: next((seen[n] for n in v if n in seen), None) for k, v in NAMES.items()}
def font(path, size):
    if (path, size) not in _F:
        try: _F[path, size] = ImageFont.truetype(path, size) if path else ImageFont.load_default(size=size)
        except TypeError: _F[path, size] = ImageFont.load_default()
    return _F[path, size]
def covers(path, text):  # a missing glyph draws the same box as U+FFFF
    ink = lambda ch: (lambda im: (ImageDraw.Draw(im).text((8, 8), ch, font=font(path, 40), fill=255), im.tobytes())[1])(Image.new("L", (96, 72)))
    for ch in set(text) - set(" "):
        if (path, ch) not in _G: _G[path, ch] = ink(ch) != ink("\uffff")
        if not _G[path, ch]: return False
    return True
def pick(text, weight="bold"):  # (text, font) that draws every glyph; (None, None) drops the line rather than draw boxes
    text = re.sub(r"\s+", " ", EMOJI.sub("", str(text)[:1000])).strip()  # no card shows more than this
    paths = [p for p in dict.fromkeys([FONTS.get(weight), FONTS.get("bold"), FONTS.get("cjk")]) if p] or [None]
    for t in (text, text.translate(FOLD)):
        for p in paths:
            if t and covers(p, t): return t, p
    return None, None
def wrap(t, f, width, most=99):  # stops after most + 1 lines: enough to know the text gets cut
    lines, cur = [], ""
    for tok in re.findall(r"\S+\s*", t):
        if len(lines) > most: break
        if f.getlength((cur + tok[:400]).rstrip()) <= width and len(tok) <= 400: cur += tok; continue
        if cur.strip(): lines.append(cur.rstrip())
        while len(lines) <= most and f.getlength(tok[:400].rstrip()) > width:  # too wide alone (CJK, a long word): break it by character
            i, hi = 1, min(len(tok), 400)  # the longest start that fits (at least one character), by halving
            while i < hi: mid = (i + hi + 1) // 2; i, hi = (mid, hi) if f.getlength(tok[:mid]) <= width else (i, mid - 1)
            lines.append(tok[:i]); tok = tok[i:]
        cur = tok
    return lines + ([cur.rstrip()] if cur.strip() else [])
def put(d, xy, t, f, fill, anchor="la"):
    d.text(xy, t, font=f, fill=fill, anchor=anchor); BOXES.append((CUR[0], t, d.textbbox(xy, t, font=f, anchor=anchor)))
def Txt(text, size, color=FG, weight="bold", gap=0, lines=3, lh=1.14, right=None, bar=None):
    # text that wraps, shrinks to fit, then ends in an ellipsis; right: a value at the right edge; bar: a violet bar under it (0-1)
    def item(d, s, y):
        t, p = pick(text, weight) if text else (None, None)
        if not t: return 0
        z, g, rf = max(14, int(size * s)), int(gap * s), font(FONTS.get("bold"), max(14, int(size * s)))
        wd = W - 2 * M - (int(rf.getlength(right)) + 40 if right else 0)
        while z > 24 and max(font(p, z).getlength(w) if len(w) <= 14 else 0 for w in t.split()) > wd: z = int(z * 0.92)
        while z > max(24, size * s * 0.6) and len(wrap(t, font(p, z), wd, lines)) > lines: z = int(z * 0.92)  # too many lines: smaller first, then cut
        f = font(p, z); ls = wrap(t, f, wd, lines); step = int(z * lh); e = "\u2026" if covers(p, "\u2026") else "..."
        if len(ls) > lines:
            ls = ls[:lines]
            while ls[-1] and f.getlength(ls[-1] + e) > wd: ls[-1] = ls[-1][:-1]
            ls[-1] = ls[-1].rstrip(" ,.;:") + e
        if d:
            for i, ln in enumerate(ls): put(d, (M, y + g + i * step), ln, f, color)
            if right: put(d, (W - M, y + g), right, rf, LIME, "ra")
            if bar is not None: d.rectangle([M, y + g + step * len(ls) + int(10 * s), M + max(12, (W - 2 * M) * bar), y + g + step * len(ls) + int(24 * s)], fill=VIO)
        return g + step * len(ls) + (int(36 * s) if bar is not None else 0)
    return item
def Bars(vals, labels, hi, h=300):
    def item(d, s, y):
        hh, n, mx = int(h * s), len(vals), max(vals) or 1
        if d:
            gap = 12 if n <= 12 else 6; bw = (W - 2 * M - gap * (n - 1)) / n; f = font(FONTS.get("reg"), max(14, int(26 * s)))
            for i, v in enumerate(vals):
                x = M + i * (bw + gap)
                d.rectangle([x, min(y + 24 + (hh - 70) * (1 - v / mx), y + hh - 50), x + bw, y + hh - 46], fill=LIME if i == hi else VIO)
                if labels[i]: put(d, (x + bw / 2, y + hh - 34), labels[i], f, DIM, "ma")
        return hh
    return item
def Grid(tiles, cols=2, hi=0, vs=72, rh=190):  # (label, value) tiles under a violet rule; a value shrinks to fit (or is cut)
    def item(d, s, y):
        cw = (W - 2 * M - 48 * (cols - 1)) // cols
        for i, (k, v) in enumerate(tiles):
            x, yy, (t, p), z = M + (i % cols) * (cw + 48), y + (i // cols) * int(rh * s), pick(v), int(vs * s)
            if d and t:
                d.line([x, yy, x + cw, yy], fill=VIO, width=4)
                put(d, (x, yy + int(24 * s)), k.upper(), font(FONTS.get("bold"), max(14, int(24 * s))), DIM)
                while z > 20 and font(p, z).getlength(t) > cw: z -= 4
                put(d, (x, yy + int(68 * s)), t if font(p, z).getlength(t) <= cw else wrap(t, font(p, z), cw)[0], font(p, z), LIME if i == hi or hi < 0 else FG)
        return int(rh * s) * ((len(tiles) + cols - 1) // cols)
    return item
def draw(name, items, foot, out):
    CUR[0] = name; avail = H - 2 * M - 134
    for s in [1 - 0.05 * i for i in range(11)]:  # shrink the whole card until it fits
        hs = [0 if it == FLEX else it(None, s, 0) for it in items]
        if sum(hs) <= avail: break
    im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
    d.rectangle([M, M, M + 120, M + 12], fill=VIO)
    if name.endswith("cover"): d.ellipse([W - 470, 1060, W + 70, 1600], fill=VIO)
    flex = max(0, avail - sum(hs)) / max(1, items.count(FLEX)); y = M + 44
    for it, h in zip(items, hs):
        if it == FLEX: y += flex
        elif y + h <= H - M - 90: it(d, s, int(y)); y += h  # a block that would reach the footer is left out
    (t, p), (u, pu) = pick(foot[0]), pick("@" + foot[1])
    put(d, (M, H - M), t, font(p, 30), LIME, "ls"); put(d, (W - M, H - M), u, font(pu, 30), DIM, "rs")
    path = os.path.join(out, name + ".png"); im.save(path, optimize=True); return path
def cards(link, out=None, fonts=None, show=True):
    # link: the Agents Wrapped link (or its payload). Writes 1080x1920 PNG cards, a contact sheet and a zip; returns their paths.
    if Image is None: print("Pillow is missing: no cards. Give the link instead."); return []
    p = link if isinstance(link, dict) else link.strip().split("#v1.", 1)[-1]
    p = p if isinstance(p, dict) else json.loads(zlib.decompress(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)), -15))
    S, L, q = p.get("s") or {}, p.get("l") or {}, p.get("q") or 0  # q: 0 full, 1 quick (and interview), 2 chat list
    FONTS.clear(); FONTS.update(fonts if fonts is not None else find_fonts()); BOXES[:] = []; _F.clear(); _G.clear()
    ok = lambda v: pick(v)[0] if isinstance(v, str) and v.strip() and not (q and re.search(r"\d", v)) else None  # drawable, and no digits in q 1 and 2
    g = lambda o, *k: o if not k else g(o.get(k[0]), *k[1:]) if isinstance(o, dict) else None
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    fmt = lambda n: "{:,}".format(int(round(n)))
    day = lambda s: "%d %s" % (int(s[8:10]), MON[int(s[5:7]) - 1]) if isinstance(s, str) and re.match(r"\d{4}-\d\d-\d\d", s) else ""
    year, r, tot, clk, C = S.get("year") or "", S.get("range") or {}, S.get("totals") or {}, S.get("clock") or {}, {}
    since, src = r.get("since") if q == 2 else None, FOOT.get(p.get("src"), FOOT["claude"])
    cov = "Your last %s chat%s, since %s" % (fmt(tot["chats"]), "" if tot["chats"] == 1 else "s", day(since)) if since and num(tot.get("chats")) else None
    note = [Txt((cov + ". " if cov else "") + src, 26, DIM, "reg", 30, 3)] if q == 2 else []  # the chat list's counted cards say what they count
    guess = " (from your answers)" if q == 1 and L.get("via") == "answers" else " (our guess)" if q else ""
    tz = "(%s)" % r["tz"] if isinstance(r.get("tz"), str) and re.match(r"^[A-Za-z0-9+:\-]{1,9}$", r["tz"]) else "(local time)"
    handle = re.sub(r"[^\w.\-]+", "", str(L.get("handle") or "").lstrip("@"))[:16] or "you"
    handle = handle if pick("@" + handle)[0] == "@" + handle else "you"
    K = lambda t: Txt(t, 44, DIM, "bold", 0, 2)
    big, mon = (tot.get("chats"), tot.get("chats_by_month")) if q == 2 else (tot.get("hours"), tot.get("hours_by_month"))
    mon = mon if isinstance(mon, list) and len(mon) == 12 and all(num(x) for x in mon) and max(mon) > 0 else None
    hr = clk.get("hourly") if isinstance(clk.get("hourly"), list) and len(clk["hourly"]) == 24 and max(clk["hourly"]) > 0 else None
    hd = g(S, "heat", "d"); hd = hd[1] if isinstance(hd, list) and len(hd) == 2 and isinstance(hd[1], list) else []
    kick = "Quick edition" if q == 1 else cov or "Chat-list edition" if q == 2 else "%s \u2013 %s" % (day(r.get("from")), day(r.get("to"))) if r.get("from") else str(year)
    sub = "Quick edition \u00b7 " + ("from your answers" if guess == " (from your answers)" else "from what your AI already knows about you") if q == 1 else \
        "Chat-list edition \u00b7 from " + src[5:].split(" (")[0] if q == 2 else " \u00b7 ".join(x for x in S.get("tools") or [] if ok(x))
    C["cover"] = [K(kick), FLEX, Txt("Your", 190), Txt("%s," % year, 190, LIME), Txt("wrapped.", 190), FLEX, Txt(sub, 36, DIM, "reg", 0, 3)]
    if q != 1 and num(big):
        bars = []
        if mon:
            m0 = next(i for i, v in enumerate(mon) if v); m1 = int(r["to"][5:7]) if re.match(r"\d{4}-\d\d", str(r.get("to"))) else 12
            v = mon[m0:max(m1, m0 + 1)]; hi = v.index(max(v))
            bars = [FLEX, Bars(v, [MON[m0 + i][:1 if len(v) > 6 else 3] for i in range(len(v))], hi),
                    Txt("Peak: %s%s in %s" % (fmt(v[hi]), "" if q == 2 else "h", MONTHS[m0 + hi]), 32, DIM, "reg", 12, 1)]
            if len(v) < 4 and hd and max(hd) > 0:  # a short window: chats per week (or per day)
                per = 7 if len(hd) > 21 else 1; wk = [sum(hd[i:i + per]) for i in range(0, len(hd), per)]
                bars = [FLEX, Bars(wk, [""] * len(wk), wk.index(max(wk))), Txt("Busiest %s: %s" % ("week" if per == 7 else "day", fmt(max(wk))), 32, DIM, "reg", 12, 1)]
        meta = ("Counted from the times ChatGPT shows for your recent chats." if p.get("src") == "chatgpt" else "Counted by when each chat was last active.") if q == 2 else " \u00b7 ".join("%s %s" % (fmt(tot[k]), k) for k in ("prompts", "sessions") if num(tot.get(k)))
        C["hours"] = [K("Since %s you were in" % day(since) if since else "This year you were in" if q == 2 else "This year you and your agents spent"), FLEX,
                      Txt(fmt(big), 330, LIME, lh=1.12), Txt(("chat" if big == 1 else "chats") if q == 2 else "hours together", 80), Txt(meta, 34, DIM, "reg", 20, 2)] + bars + note
    b = clk.get("buckets") or {}
    if q != 1 and all(num(b.get(k)) for k in SHIFT):
        top, pk = max(SHIFT, key=lambda k: b[k]), g(clk, "peak", "dow"); hi = hr.index(max(hr)) if hr else g(clk, "peak", "hour")
        C["clock"] = [K("Your %s clock %s" % ("chat" if q == 2 else "prompt", tz)), FLEX, Txt(SHIFT[top], 120, lh=1.05), FLEX,
                      Grid([(k.replace("-", "\u2013"), "%d%%" % b[k]) for k in SHIFT], 2, list(SHIFT).index(top), 110, 220)] + \
            ([FLEX, Bars(hr, [str(i) if i % 6 == 0 else "" for i in range(24)], hi, 260)] if hr else []) + \
            [Txt(" ".join(x for x in ["Busiest day: %s." % pk if isinstance(pk, str) else "", "Busiest hour: %02d:00." % hi if num(hi) else ""] if x), 34, DIM, "reg", 16, 2), FLEX] + note
    am = [(ok(x if isinstance(x, str) else g(x, "text")), g(x, "time") if q != 1 and re.match(r"^\d{1,2}:\d\d$", str(g(x, "time"))) else "") for x in L.get("three_am") or []]
    am, n3 = [x for x in am if x[0]][:4], g(S, "night", "count")
    if am and (len(am) >= 2 if q == 1 else num(n3) and n3 >= 3):
        tail = "" if q == 1 else " You were in %s chats that late." % fmt(n3) if q == 2 else " You made %s." % fmt(n3)
        C["3am"] = [K("Your 3am energy" if q == 1 else "Your chats between 1 and 5am" + (" (UTC)" if tz == "(UTC)" else "") if q == 2 else "Between 1 and 5am %s you asked about" % tz), FLEX] + \
            [Txt(t, 72, FG, "bold", 44, 3, right=re.sub(r"^0(\d:)", r"\1", tm) or None) for t, tm in am] + [FLEX, Txt("Nobody makes good decisions at 3am." + tail, 36, DIM, "reg", 0, 3)] + note
    gs = [(ok(g(x, "name")), g(x, "share") if q != 1 and num(g(x, "share")) and 0 <= g(x, "share") <= 100 else None) for x in L.get("genres") or []]
    gs = [x for x in gs if x[0]][:5]; gmax = max([x[1] or 0 for x in gs] + [1])
    if gs:
        C["genres"] = [K("Your top %s genres%s" % ("chat" if q == 2 else "task", guess if q == 1 else "")), FLEX] + \
            [Txt(t, (88 if i == 0 else 66) + (16 if v is None else 0), LIME if i == 0 else FG, "bold", 44, 2, right=v is not None and "%d%%" % v or None, bar=v is not None and v / gmax or None) for i, (t, v) in enumerate(gs)] + \
            [FLEX, Txt("The genre you didn't know you had: %s." % ok(L.get("genre_surprise")) if ok(L.get("genre_surprise")) else "", 38, FG, "reg", 0, 3),
             Txt("" if all(v is None for _, v in gs) else "Shares of the chats seen, sorted by your agent." if q == 2 else "Shares are your agent's rough guess.", 26, DIM, "reg", 24, 2)] + note
    code, why = str(g(S, "type", "code") or L.get("type_code") or "").upper(), L.get("type_why") if isinstance(L.get("type_why"), list) else []
    why = [ok(why[i]) if i < len(why) else None for i in range(4)]
    if re.match(r"^[WS][ND][TC][BE]$", code):
        C["type"] = [K("Your agent type" + (guess or ("" if g(S, "type", "code") else " (our guess)"))), FLEX, Txt(ok(L.get("type_name")) or "Type " + code, 130, lines=2, lh=1.05), FLEX,
                     Grid([(LETTER[c][0], c) for c in code], 4, -1, 170, 260)] + [FLEX] + \
            [Txt("%s \u00b7 %s.%s" % (LETTER[c][0], LETTER[c][1], " " + why[i] if why[i] else ""), 34, FG if why[i] else DIM, "reg", 22, 3) for i, c in enumerate(code)] + [FLEX]
    if ok(L.get("roast")):
        C["roast"] = [K("We asked your agent to be honest"), FLEX, Txt("ROAST", 34, LIME), Txt(ok(L["roast"]), 76, FG, "bold", 16, 9, 1.16)] + \
            ([Txt("TOAST", 34, VIO, "bold", 70), Txt(ok(L["toast"]), 56, FG, "reg", 16, 4)] if ok(L.get("toast")) else []) + [FLEX]
    eras = [(ok(g(x, "months")) or "", ok(g(x, "name"))) for x in L.get("eras") or []]; eras = [x for x in eras if x[1]][:6]
    if len(eras) >= 2: C["eras"] = [K("Your %s, in eras" % ("chats" if cov else year)), FLEX] + sum([[Txt(m.upper(), 30, LIME, "bold", 48, 1), Txt(e, 76, FG, "bold", 8 if m else 48, 2)] for m, e in eras], []) + [FLEX]
    di = [ok(x) for x in L.get("diary") or [] if ok(x)][:3]
    if di: C["diary"] = [K("From your agent's diary"), FLEX] + [Txt("\u201c%s\u201d" % x, 62, FG, "reg", 64, 5, 1.2) for x in di] + [FLEX]
    ti = [ok(x) for x in L.get("titles") or [] if ok(x)][:8]
    if len(ti) >= 3: C["titles"] = [K("Your recent chat titles" if cov else "Your year, in chat titles" if q == 2 else "Your year, in session titles" + guess), FLEX] + [Txt(x, 72, LIME if i % 2 else FG, "bold", 34, 2) for i, x in enumerate(ti)] + [FLEX]
    bk = ok(g(L, "book", "title"))
    if bk: C["book"] = [K("If your %s a book" % ("chats were" if cov else "year were")), FLEX, Txt("A NOVEL", 30, LIME), Txt(bk, 140, FG, "bold", 24, 4, 1.05), Txt(ok(g(L, "book", "blurb")), 40, DIM, "reg", 40, 4), Txt("by you & your agent", 32, VIO, "bold", 40), FLEX]
    tm = [x for x in g(S, "models", "top") or [] if isinstance(x, dict) and ok(x.get("name")) and x["name"] != "others"][:1]
    if q == 2: tl = [("Chats", fmt(big) if num(big) else None), ("Days in a chat", fmt(sum(1 for x in hd if x)) if hd else None), ("Busiest month", MONTHS[mon.index(max(mon))] if mon else None), ("Busiest hour", "%02d:00" % hr.index(max(hr)) if hr else None)]
    else: tl = [(k.title(), fmt(tot[k]) if num(tot.get(k)) and tot[k] else None) for k in ("hours", "prompts")] + [("Top model", tm and tm[0]["name"] + (" \u00b7 %d%%" % tm[0]["share"] if num(tm[0].get("share")) else ""))]
    tl += [("Top genre", gs and gs[0][0]), ("Late-night " + ("chats" if q == 2 else "prompts"), fmt(n3) if num(n3) else None)] + \
        [("Longest streak", "%d days" % S["heat"]["streak"] if q == 0 and num(g(S, "heat", "streak")) and S["heat"]["streak"] > 1 else None)]
    tl = [x for x in tl if x[1]]; tl = tl[:len(tl) - len(tl) % 2]
    if q != 1 and num(big) and len(tl) >= 4:
        C["summary"] = [K("Your chats, wrapped" if cov else "Your %s, wrapped" % year), FLEX, Txt(ok(L.get("type_name")), 96, FG, "bold", 0, 2, 1.05), FLEX, Grid(tl)] + \
            ([Txt("Your %s as a book" % ("chats" if cov else "year"), 26, DIM, "bold", 30), Txt(bk, 48, FG, "bold", 8, 2)] if bk else []) + [FLEX] + note
    keys = [k for k in (["cover", "genres", "3am", "type", "diary", "eras", "titles", "book", "roast"] if q == 1 else ["cover", "hours", "clock", "3am", "genres", "type", "roast"]) if k in C]
    keys += [k for k in (["titles", "book", "eras", "diary"] if q == 2 else ["book", "eras", "diary", "titles"]) if k in C and k not in keys][:max(0, 8 - len(keys))]
    keys = keys[:9 - ("summary" in C)] + ["summary"] * ("summary" in C)
    out = out or os.path.join(next((d for d in ("/mnt/user-data/outputs", "/mnt/data") if os.path.isdir(d)), "."), "agents-wrapped")
    os.makedirs(out, exist_ok=True)
    files = [draw("%02d-%s" % (i + 1, k), C[k], ("AGENTS WRAPPED \u2019%s" % str(year)[-2:], handle), out) for i, k in enumerate(keys)]
    cols = 4 if len(files) in (4, 7, 8) else 3; rows = (len(files) + cols - 1) // cols  # the contact sheet: every card at a glance
    sheet = Image.new("RGB", (cols * 270 + (cols + 1) * 24, rows * 480 + (rows + 1) * 24), BG)
    for i, f in enumerate(files): sheet.paste(Image.open(f).resize((270, 480), Image.LANCZOS), (24 + (i % cols) * 294, 24 + (i // cols) * 504))
    files.insert(0, os.path.join(out, "00-all-cards.png")); sheet.save(files[0], optimize=True)
    with zipfile.ZipFile(os.path.join(out, "agents-wrapped-cards.zip"), "w") as z:
        for f in files: z.write(f, os.path.basename(f))
    files.append(os.path.join(out, "agents-wrapped-cards.zip"))
    try:
        if show and get_ipython():  # noqa: F821 - a notebook sandbox (ChatGPT): show every image in the output
            from IPython.display import Image as IImage, display
            for f in files[:-1]: display(IImage(filename=f))
    except Exception: pass
    print("\n".join(files)); return files
