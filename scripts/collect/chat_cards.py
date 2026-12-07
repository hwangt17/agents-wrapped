# Agents Wrapped in-chat cards, block C1 of chat/CHAT.md: fonts, drawing, hero(S). Needs Pillow.
import base64, datetime, json, os, re, zipfile, zlib
try: from PIL import Image, ImageDraw, ImageFont
except ImportError: Image = None
INK, WHITE, LIME, VIO, PINK, ORANGE, SKY = (16, 14, 26), (250, 249, 255), (233, 255, 107), (109, 91, 255), (255, 92, 170), (255, 136, 56), (120, 220, 255)
NAMES = {"bold": ["LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf"], "cjk": ["NotoSansCJK-Bold.ttc", "NotoSansKR-Bold.ttf", "NanumGothicBold.ttf", "AppleSDGothicNeo.ttc", "Arial Unicode.ttf"]}
MON = "January February March April May June July August September October November December".split()
FONTS, BOXES, _F, CUR = {}, [], {}, ["", 40]
def find_fonts():
    seen = {}
    try: import matplotlib; m = [os.path.dirname(matplotlib.__file__) + "/mpl-data/fonts/ttf"]
    except Exception: m = []
    for d in ["/usr/share/fonts", "/usr/local/share/fonts", "/System/Library/Fonts", "/Library/Fonts"] + m:
        for r, _, fs in os.walk(d): seen = dict({f: os.path.join(r, f) for f in fs}, **seen)
    return {k: next((seen[n] for n in v if n in seen), None) for k, v in NAMES.items()}
def font(p, z):
    if (p, z) not in _F:
        try: _F[p, z] = ImageFont.truetype(p, z) if p else ImageFont.load_default(z)
        except TypeError: _F[p, z] = ImageFont.load_default()
    return _F[p, z]
def covers(p, t):  # a missing glyph draws the same box as U+FFFF
    ink = lambda c: (lambda im: (ImageDraw.Draw(im).text((8, 8), c, font=font(p, 40), fill=255), im.tobytes())[1])(Image.new("L", (96, 72)))
    return all(_F[p, c] if (p, c) in _F else _F.setdefault((p, c), ink(c) != ink("\uffff")) for c in set(t) - {" "})
def pick(t):  # (text, font), or (None, None) when no font here draws it: the line is left out
    t = re.sub(r"\s+", " ", re.sub("[\U0001F000-\U0001FFFF\u2600-\u27bf\ufe0f\u200d]", "", str(t)[:600])).strip(); o = re.search("[^\x00-\u052f\u2010-\u2027\u2192]", t)
    p = FONTS.get("cjk") if o else FONTS.get("bold") or FONTS.get("cjk")
    return (t, p) if t and (covers(p, t) if o and p else p or not re.search("[^\x00-\xff]", t)) else (None, None)
def wrap(t, f, w):
    out, cur = [], ""
    for k in re.findall(r"\S+\s*", t):
        if f.getlength((cur + k).rstrip()) > w:
            out += [cur.rstrip()] * bool(cur.strip()); cur = ""
            while len(k) > 1 and f.getlength(k.rstrip()) > w and len(out) < 40:
                i = max(1, int(len(k) * w / f.getlength(k)))
                while i > 1 and f.getlength(k[:i]) > w: i -= 1
                out.append(k[:i]); k = k[i:]
        cur += k
    return out + [cur.rstrip()] * bool(cur.strip())
def fit(d, t, box, col, big, al="l", lh=1.1, low=0):  # biggest size that fits (x, y, w, h), else cut; draws if d; low: at the bottom
    t, p = pick(t) if t else (None, None); x, y, w, h = box; z = max(big, CUR[1])
    if not t or h < CUR[1]: return 0, 0
    while 1:
        n = max(1, int((h - z) // int(z * lh)) + 1); f = font(p, z); u = t[:int(4 * w * (n + 1) / z)]; ls = wrap(u, f, w)
        if len(ls) <= n and z <= h and max([f.getlength(x) for x in t.split() if len(x) < 15] + [0]) <= w or z <= CUR[1]: break
        z = max(CUR[1], int(z * 0.92))
    if len(ls) > n or u != t:
        ls = ls[:n]
        while ls[-1] and f.getlength(ls[-1] + "\u2026") > w: ls[-1] = ls[-1][:-1]
        ls[-1] = ls[-1].rstrip(" ,.;:") + "\u2026"
    st = int(z * lh); u = st * (len(ls) - 1) + z; y += (h - u) * low
    for i, s in enumerate(ls if d else []):
        a = (x, x + w, x + w / 2)["lrm".index(al)], y + i * st
        d.text(a, s, font=f, fill=col, anchor=al + "a"); BOXES.append((CUR[0], s, d.textbbox(a, s, font=f, anchor=al + "a"), z))
    return u, z
def on(bg): return WHITE if bg in (INK, VIO) else INK
def num(v): return isinstance(v, (int, float)) and not isinstance(v, bool)
def fmt(n): return "{:,}".format(int(round(n)))
def bars(d, box, v, col, hi):
    x, y, w, h = box; m = max(v) or 1; b = (w + 6) / len(v)
    for i, n in enumerate(v): d.rectangle([x + i * b, y + h - max(6, h * n / m), x + i * b + b - 6, y + h], fill=hi if n == m else col)
def facts(S, L, q, src=None):
    g = lambda o, *k: o if not k else g(o.get(k[0]), *k[1:]) if isinstance(o, dict) else None
    ok = lambda v: pick(v)[0] if isinstance(v, str) and v.strip() and not (q and re.search(r"\d", v)) else None
    tot = g(S, "totals") or {}; big, mon = tot.get("chats" if q == 2 else "hours"), tot.get("chats_by_month" if q == 2 else "hours_by_month")
    v12 = lambda v, n: v if isinstance(v, list) and len(v) == n and all(map(num, v)) and max(v) > 0 else None
    n3, st, dw, si, tz = g(S, "night", "count"), g(S, "heat", "streak"), g(S, "clock", "peak", "dow"), g(S, "range", "since"), g(S, "range", "tz")
    gs, tn = [x for x in (ok(g(x, "name")) for x in L.get("genres") or []) if x][:3], ok(L.get("type_name"))
    c = str(g(S, "type", "code") or L.get("type_code") or "").upper(); c = c if re.match(r"^[WS][ND][TC][BE]$", c) else ""; ty = tn and tn + " \u00b7 " * bool(c) + c or c and "Type " + c
    if q == 1: t = [("Your type", ty), ("Top genres", " \u00b7 ".join(gs)), ("Your eras", ", ".join(x for x in (ok(g(x, "name")) for x in L.get("eras") or []) if x)), ("Your book", ok(g(L, "book", "title")))]
    else: t = [("Chats" if q == 2 else "Hours together", num(big) and big > 0 and fmt(big)), ("Streak", q == 0 and num(st) and st > 1 and "%d days" % st),
               ("1-5am", num(n3) and n3 > 0 and fmt(n3) + (" chats" if q == 2 else " prompts")), ("Busiest month", v12(mon, 12) and MON[mon.index(max(mon))]),
               ("Busiest day", dw in [x + "day" for x in "Mon Tues Wednes Thurs Fri Satur Sun".split()] and dw), ("Top genre", gs and gs[0]), ("Your type", ty)]
    note = "Quick edition, " + ("from your answers" if L.get("via") == "answers" else "our guess from what your AI knows") if q == 1 else " \u00b7 ".join(x for x in S.get("tools") or [] if ok(x))
    if q == 2: note = ("Your last %s chats, since %d %s. " % (fmt(big), int(si[8:10]), MON[int(si[5:7]) - 1][:3]) if num(big) and re.match(r"\d{4}-\d\d-\d\d", str(si)) else "") + ("From your recent ChatGPT history (the last chats ChatGPT shows)" if src == "chatgpt" else "From your Claude.ai chat list, by last activity (chats in Projects not included)")
    return {"year": S.get("year") or "", "tiles": [x for x in t if x[1] and (x[0] != "Top genre" or sum(1 for y in t if y[1]) < 7)] if q == 1 or num(big) and big > 0 else [], "note": note, "mon": v12(mon, 12), "hr": v12(g(S, "clock", "hourly"), 24),
            "code": c, "n3": n3, "tz": "(%s)" % tz if isinstance(tz, str) and re.match(r"^[A-Za-z0-9+:\-]{1,9}$", tz) else "(local time)"}
def bento(F, path, wide, handle=""):
    W, H, M, s = (1200, 630, 44, 0.55) if wide else (1080, 1920, 72, 1); t, i, G, P = F["tiles"], 0, int(28 * s), int(34 * s)
    CUR[:] = [path, int(40 * s)]; im = Image.new("RGB", (W, H), INK); d = ImageDraw.Draw(im)
    a = (M, M, 380, 270, 150, 330, 380, 100) if wide else (M, M, W - 2 * M, 250, 250, 330, 396, 130)
    fit(d, "My %s" % F["year"], a[:4], WHITE, a[4], lh=0.95); fit(d, ("@" + handle + "  \u00b7  ") * bool(handle) + "AGENTS WRAPPED", (M, a[5], a[2], 44 * s), LIME, int(44 * s))
    fit(d, F["note"], (M, a[6], a[2], a[7]), (190, 186, 210), int(40 * s))
    if F["hr"]: bars(d, (M, 510, 380, 76) if wide else (M, H - M - 120, W - 2 * M, 120), F["hr"], (56, 52, 76), LIME)
    A = H - M - 550 - 130 * bool(F["hr"]); n = len(t) // 2 + 1
    rows, x0, w0, y = ([(240, 2), (146, 2), (146, 2)], 460, W - 504, M) if wide else ([(A * (0.36 if n > 1 else 1), 1)] + [(A * 0.64 / max(1, n - 1), 2)] * (n - 1), M, W - 2 * M, 550)
    for rh, k in rows:
        x, k = x0, min(k, len(t) - i)
        for _ in range(k):
            (lab, v), bg, w, sp = t[i], [LIME, PINK, VIO, ORANGE, SKY, WHITE, PINK][i], (w0 - G * (k - 1)) / k, i == 0 and F["mon"]
            d.rounded_rectangle([x, y, x + w, y + rh - G], int(36 * s), fill=bg); fit(d, lab.upper(), (x + P, y + P, w - 2 * P, 44 * s), on(bg), int(40 * s))
            fit(d, v, (x + P, y + P + 76 * s, w - 2 * P, rh - G - 2 * P - 76 * s - 100 * s * bool(sp)), on(bg), int((240 if i == 0 else 130) * s), lh=1.0, low=1)
            if sp: bars(d, (x + P, y + rh - G - P - 76 * s, w - 2 * P, 76 * s), F["mon"], tuple((a + b) // 2 for a, b in zip(on(bg), bg)), on(bg))
            x += w + G; i += 1
        y += rh
    im.save(path); return path
def out_dir(out=None):
    out = out or next((d for d in ("/mnt/user-data/outputs", "/mnt/data") if os.path.isdir(d)), ".") + "/agents-wrapped"
    os.makedirs(out, exist_ok=True); return out
def show(fs):
    try:
        if get_ipython():  # noqa: F821 - a notebook (ChatGPT): the images appear in the output
            from IPython.display import Image as I, display
            for f in fs: display(I(filename=f))
    except Exception: pass
def hero(S, src=None, out=None, fonts=None, display=True):
    if Image is None: return print("Pillow is missing: no first look.")
    FONTS.clear(); FONTS.update(find_fonts() if fonts is None else fonts); BOXES[:] = []; F = facts(S, {}, 2 if "chats" in (S.get("totals") or {}) else 0, src)
    if not F["tiles"]: return print("No counts: no first look.")
    f = bento(F, out_dir(out) + "/00-first-look.png", 0)
    if display: show([f])
    print("SHOW:", f); return f
# Block C2 of chat/CHAT.md: the story cards and the link. Run C1 first.
LETTER = dict(zip("SWDNCTEB", "Solo|One chat at a time,Swarm|Many chats at once,Day|Daylight hours,Night|After dark,Checks|Checks every answer,Trusts|Takes the answer and goes,Essay|Long messages,Brief|Short messages".split(",")))
def story(path, pal, label, deco, items, note, foot, big, alt):
    bg, fg, ac = pal; CUR[:] = [path, 40]; im = Image.new("RGB", (1080, 1920), bg); d = ImageDraw.Draw(im); M, W = 84, 912
    fit(d, label, (M, M, W, 110), fg, 50); y = M + 150 + fit(d, deco, (M - 8, M + 150, W, 360), ac, 400, lh=0.92)[0]
    nh = fit(None, note, (M, 0, W, 200), fg, 44)[0]; h = 1700 - nh - y; n = len(items); sh = (h - 40 * n) / n
    z = min(fit(None, t, (0, 0, W, sh - 58 * bool(k)), fg, big)[1] for k, t in items); hs = [fit(None, t, (0, 0, W, sh - 58 * bool(k)), fg, z)[0] + 58 * bool(k) for k, t in items]
    sp = min(110, (h - sum(hs)) / max(1, n - 1)); y += 40 + (h - sum(hs) - sp * (n - 1)) / 2
    for i, (k, t) in enumerate(items):
        a = "lr"[alt and i % 2]; fit(d, k, (M, y, W, 50), ac, 44, a); fit(d, t, (M, y + 58 * bool(k), W, hs[i] - 58 * bool(k)), ac if a == "r" else fg, z, a); y += hs[i] + sp
    fit(d, note, (M, 1752 - nh, W, nh), fg, 44); fit(d, foot[0], (M, 1792, 520, 44), ac, 40); fit(d, "@" + foot[1], (620, 1792, 376, 44), fg, 40, "r")
    im.save(path); return path
def cards(link, out=None, fonts=None, display=True):
    if Image is None: return print("Pillow is missing: no cards. Give the link instead.") or []
    p = link if isinstance(link, dict) else link.strip().split("#v1.", 1)[-1]
    p = p if isinstance(p, dict) else json.loads(zlib.decompress(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)), -15))
    S, L, q = p.get("s"), p.get("l"), p.get("q") or 0
    S, L = S if isinstance(S, dict) else {}, L if isinstance(L, dict) else {}
    FONTS.clear(); FONTS.update(find_fonts() if fonts is None else fonts); BOXES[:] = []
    ok = lambda v: pick(v)[0] if isinstance(v, str) and v.strip() and not (q and re.search(r"\d", v)) else None
    ls = lambda k, f=ok: [x for x in map(f, L.get(k) if isinstance(L.get(k), list) else []) if x]
    tx = lambda x: ok(x if isinstance(x, str) else x.get("text") if isinstance(x, dict) else None)
    F, C, cov = facts(S, L, q, p.get("src")), {}, q == 2 and (S.get("range") or {}).get("since")
    gu = " (from your answers)" if L.get("via") == "answers" and q == 1 else " (our guess)"
    am = ls("three_am", lambda x: tx(x) and (q != 1 and isinstance(x, dict) and re.match(r"^\d{1,2}:\d\d$", str(x.get("time"))) and re.sub("^0(\\d)", r"\1", x["time"]) or None, tx(x)))[:4]
    if len(am) > 1 and (q == 1 or num(F["n3"]) and F["n3"] >= 3):
        C["3am"] = ("Your 3am energy" if q == 1 else "Between 1 and 5am " + F["tz"], "3AM", am, "Nobody makes good decisions at 3am." + ("" if q == 1 else " You were in %s chats that late." % fmt(F["n3"]) if q == 2 else " You made %s." % fmt(F["n3"])), 120)
    gs = ls("genres", lambda x: isinstance(x, dict) and ok(x.get("name")) and (q != 1 and num(x.get("share")) and 0 <= x["share"] <= 100 and "%d%%" % x["share"] or None, ok(x["name"])))[:5]
    sur = ok(L.get("genre_surprise"))
    if len(gs) > 1: C["genres"] = ("Your top genres" + gu * (q == 1), None, gs, sur and "The genre you didn't know you had: %s." % sur, 130)
    why = ls("type_why", lambda x: [ok(x)]) + [[None]] * 4
    if F["code"]: C["type"] = ("Your agent type" + gu * (not (S.get("type") or {}).get("code")), ok(L.get("type_name")) or "Type " + F["code"],
                               [(c + " \u00b7 " + LETTER[c].split("|")[0].upper(), LETTER[c].split("|")[1] + ". " + (why[i][0] or "")) for i, c in enumerate(F["code"])], None, 80)
    sg = ls("songs", lambda x: isinstance(x, dict) and ok(x.get("title")) and ok(x.get("artist")) and "%s by %s" % (x["title"], x["artist"]))[:2]
    if ok(L.get("roast")): C["roast"] = ("We asked your agent to be honest", "ROAST", [(None, ok(L["roast"]))] + [("TOAST", ok(L.get("toast")))] * bool(ok(L.get("toast"))), sg and "Your soundtrack: " + ", ".join(sg), 120)
    if len(ls("titles")) > 2: C["titles"] = ("Your recent chat titles" if cov else "Your year, in chat titles", None, [(None, x) for x in ls("titles")[:6]], None, 120)
    if ls("diary"): C["diary"] = ("From your agent's diary", "\u201c", [(None, x) for x in ls("diary")[:3]], None, 90)
    k = [k for k in {1: "3am diary type titles genres", 2: "titles 3am type genres diary"}.get(q, "3am genres type titles diary").split() if k in C][:4 - ("roast" in C)] + ["roast"] * ("roast" in C)
    out, h = out_dir(out), re.sub(r"[^\w.\-]+", "", str(L.get("handle") or ""))[:16] or "you"; h = h if pick("@" + h)[0] == "@" + h else "you"
    pal = [(LIME, INK, VIO), (VIO, WHITE, LIME), (PINK, INK, WHITE), (ORANGE, INK, INK)]
    fs = [bento(F, out + "/01-summary.png", 0, h)] if F["tiles"] else []
    fs += [story("%s/%02d-%s.png" % (out, i + len(fs) + 1, x), pal[i], *C[x][:4], ("AGENTS WRAPPED '%s" % str(F["year"])[-2:], h), C[x][4], x == "titles") for i, x in enumerate(k)]
    rest = ([bento(F, out + "/summary-1200x630.png", 1, h)] if F["tiles"] else []) + [out + "/00-all-cards.png", out + "/agents-wrapped-cards.zip"]
    sheet = Image.new("RGB", (len(fs) * 294 + 24, 528), INK)
    for i, f in enumerate(fs): sheet.paste(Image.open(f).resize((270, 480)), (24 + i * 294, 24))
    sheet.save(rest[-2])
    with zipfile.ZipFile(rest[-1], "w") as z:
        for f in fs + rest[:-1]: z.write(f, os.path.basename(f))
    sh = fs[bool(F["tiles"] and q != 1 and os.path.exists(out + "/00-first-look.png")):]
    if display: show(sh)
    print("\n".join(["SHOW:"] + sh + ["ZIP: " + rest[-1]])); return fs + rest
def aw_nod(v):
    if isinstance(v, str): return None if re.search(r"\d", v) else v
    if isinstance(v, list): return [x for x in map(aw_nod, v) if x not in (None, {}, [])]
    if isinstance(v, dict): return {k: y for k, y in ((k, aw_nod(x)) for k, x in v.items() if k not in ("share", "time", "n")) if y not in (None, {}, [])}
def aw_pack(q, s, llm, keys=(), more=None, src=None):
    strip = lambda o: {k: strip(v) for k, v in o.items() if v is not None} if isinstance(o, dict) else [strip(v) for v in o] if isinstance(o, list) else o
    so, w, g = {}, llm.get("type_why"), llm.get("songs")
    for x in g if isinstance(g, list) else []:
        t = [x.get(k).strip() if isinstance(x, dict) and isinstance(x.get(k), str) else "" for k in ("title", "artist")]
        if all(0 < len(y) <= 60 for y in t) and x.get("part") in ("open", "stack", "habits", "end"): so.setdefault(x["part"], dict(part=x["part"], title=t[0], artist=t[1]))
    w = [x.strip() if isinstance(x, str) and not re.search(r"\d", x) else "" for x in (w if isinstance(w, list) else [])[:4]]
    l = dict({k: aw_nod(llm.get(k)) for k in keys}, type_why=w if any(w) else None, **(more or {})) if q else strip(llm)
    l = {k: v for k, v in dict(l, songs=list(so.values())).items() if not q and k != "songs" or v not in (None, {}, [], "")}
    p = dict({k: v for k, v in (("v", 1), ("q", q), ("src", src)) if v}, s=strip(s), l=l)
    with open(next((d for d in ("/mnt/user-data/outputs", "/mnt/data") if os.path.isdir(d)), ".") + "/my-agents-wrapped.json", "w") as fh: json.dump(p, fh, ensure_ascii=False, separators=(",", ":"))
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    return "https://agents-wrapped.vercel.app/#v1." + base64.urlsafe_b64encode(c.compress(json.dumps(p, ensure_ascii=False, separators=(",", ":")).encode()) + c.flush()).decode().rstrip("=")
def quick_link(llm, year=None):
    d = datetime.date.today(); k = "handle genres genre_surprise three_am type_name type_code diary eras titles book roast toast via app x_posts".split()
    return aw_pack(1, {"year": year or d.year - (d.month == 1 and d.day <= 15)}, llm, k)
