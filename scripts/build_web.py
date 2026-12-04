#!/usr/bin/env python3
"""Assemble the static web edition into web/dist (no build step at runtime, nothing to install).

  python3 scripts/build_web.py [--out web/dist]

Shared pieces, used as they are: templates/cards.js, templates/cards.css, templates/viewer.html
(through scripts/build.py viewer_html, PAGE_CSS and ICONS) and media/manifest.json.
Also templates/live.js (live cards + style chips, shared with the local page).
Web-only pieces: web/landing.html, web/landing.css, web/landing.js, web/landing/ (its card images),
web/web.css, web/app.js, web/sound.js, web/video.js (Save video) and web/vendor/ (html-to-image, mp4-muxer).
Music: the four song chapters in media/manifest.json are looked up once here (iTunes Search API) and only their
30-second preview links go into media.js; the browser streams them from Apple, nothing is rehosted. If the lookup
fails (offline), the last good links from ~/.cache/agents-wrapped/web-songs.json are used, else the example is silent.
The example (sample.json) is examples/sample-stats.json + sample-llm.json, packed like a chat link.
Brand marks: web/brand/ (each company's own SVG, unaltered; docs/brand-marks.md) is copied to brand/ after svg_problems
finds nothing unsafe in it, and web/brand/marks.json (which file each brand look shows) goes into media.js as AW_MARKS.
"""

import argparse
import importlib.util
import json
import os
import re
import shutil
import sys
import unicodedata
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, 'web')
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
from collect import chat  # noqa: E402


def load_build():
    spec = importlib.util.spec_from_file_location('aw_build', os.path.join(ROOT, 'scripts', 'build.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read(*p):
    with open(os.path.join(*p), encoding='utf-8') as fh:
        return fh.read()


# The link preview (Open Graph and X cards). og.jpg is the 1200x630 README hero; "?v=2" makes platforms that
# cached the earlier, imageless preview fetch it again.
PREVIEW = {
    'title': 'Agents Wrapped: Spotify Wrapped, but for your AI',
    'desc': 'Story cards and a video about your year with Claude Code, Codex, ChatGPT or Claude.ai. '
            'One prompt, free and open source, no server.',
    'img': 'https://agents-wrapped.vercel.app/og.jpg?v=2',
    'alt': 'Your year with AI, wrapped: a fan of story cards',
}


def page(build):
    h = build.viewer_html({'__CARDS__': '[]', '__META__': '""', '__HASVIDEO__': 'false', '__VIDEO__': '', '__ZIP__': '#',
                           '__PREFIX__': 'agents-wrapped', '__YEAR__': '', '__REELTEXT__': '', '<!--aw:libs-->': ''})
    # the local build ships two font files next to the page; the web loads the same fonts from Google Fonts
    h = re.sub(r'@font-face\{[^}]*url\(assets/[^}]*\}\n?', '', h)
    # the web page starts the viewer itself (app.js), once the link is decoded
    h = re.sub(r'/\*aw:start\*/.*?/\*aw:end\*/', '', h, flags=re.S)
    h = h.replace('<title>Your , wrapped</title>', '<title>Agents Wrapped</title>')
    # no video on the web: drop the Watch tab and its section, so nothing asks for video/ or cards/
    h = re.sub(r'\s*<button role="tab"[^>]*data-v="watch">Watch</button>', '', h)
    h = re.sub(r'\s*<section class="view" id="v-watch">.*?</section>', '', h, flags=re.S)
    h = h.replace('<button role="tab" aria-selected="false" data-v="story">', '<button role="tab" aria-selected="true" data-v="story">')
    h = h.replace('href="#" download>', '>')
    # the viewer's script goes to its own file (viewer.js), so the page's CSP can say script-src 'self'
    m = re.search(r'<script>\n(/\* The viewer\..*?)</script>\n?', h, re.S)
    viewer_js = m.group(1)
    h = h.replace(m.group(0), '')
    # and its styles to viewer.css, so the page carries no inline <style> either
    m = re.search(r'<style>\n?(.*?)</style>\n?', h, re.S)
    viewer_css = m.group(1)
    h = h.replace(m.group(0), '<link rel="stylesheet" href="viewer.css">\n')
    head = ('<meta name="description" content="Spotify Wrapped, but for your year with ChatGPT, Claude and other AI agents.">\n'
            '<meta name="referrer" content="no-referrer">\n'
            '<link rel="icon" href="favicon.svg" type="image/svg+xml"><link rel="apple-touch-icon" href="apple-touch-icon.png">\n'
            '<meta property="og:type" content="website"><meta property="og:url" content="https://agents-wrapped.vercel.app/">\n'
            '<meta property="og:title" content="%(title)s">\n'
            '<meta property="og:description" content="%(desc)s">\n'
            '<meta property="og:image" content="%(img)s"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">\n'
            '<meta property="og:image:alt" content="%(alt)s">\n'
            '<meta name="twitter:card" content="summary_large_image">\n'
            '<meta name="twitter:title" content="%(title)s"><meta name="twitter:description" content="%(desc)s">\n'
            '<meta name="twitter:image" content="%(img)s"><meta name="twitter:image:alt" content="%(alt)s">\n'
            '<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
            '<link rel="stylesheet" href="cards.css">\n<link rel="stylesheet" href="page.css">\n<link rel="stylesheet" href="web.css">\n') % PREVIEW
    h = h.replace('</head>', head + '</head>', 1)
    h = h.replace('<body>', '<body class="landing">\n' + read(WEB, 'landing.html'), 1)
    tail = ('<script src="viewer.js"></script>\n<script src="vendor/html-to-image.js"></script>\n<script src="media.js"></script>\n'
            '<script src="cards.js"></script>\n<script src="live.js"></script>\n<script src="sound.js"></script>\n'
            '<script src="vendor/mp4-muxer.js"></script>\n<script src="video.js"></script>\n<script src="app.js"></script>\n')
    h = h.replace('</body>', tail + '</body>', 1)
    assert '__' not in h.replace('__proto__', ''), 'unfilled placeholder'
    assert '<script>' not in h and '<style' not in h and 'video/' not in h, 'inline script, style or video link left in the page'
    return h, viewer_js, viewer_css


SONG_CACHE = os.path.join(os.path.expanduser('~'), '.cache', 'agents-wrapped', 'web-songs.json')
AUDIO_HOSTS = ['https://audio-ssl.itunes.apple.com']  # where iTunes preview clips stream from
SEARCH_HOSTS = ['https://itunes.apple.com']  # the iTunes Search API: web/sound.js looks up a link's AI-picked songs (CORS fetch)


def _norm(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '', s)


def songs(man):
    """{acts: {act: chapter}, chapters: {chapter: {url, offset, title, artist}}}: the preview link for each chapter,
    picked like scripts/build.py gather_songs (artist must match, exact title first), without downloading anything."""
    sm = man.get('songs') or {}
    try:
        with open(SONG_CACHE, encoding='utf-8') as fh:
            cache = json.load(fh)
    except (OSError, ValueError):
        cache = {}
    out = {}
    for ch, s in (sm.get('chapters') or {}).items():
        key = s['title'] + ' / ' + s['artist']
        url = None
        try:
            req = urllib.request.Request(sm['search'].format(term=urllib.parse.quote(s['term'])), headers={'User-Agent': 'agents-wrapped-build'})
            with urllib.request.urlopen(req, timeout=12) as r:
                res = json.loads(r.read().decode('utf-8')).get('results', [])
            want_t, want_a = _norm(s['title']), _norm(s['artist'])
            ok = [x for x in res if x.get('previewUrl') and want_a in _norm(x.get('artistName'))]
            exact = [x for x in ok if _norm(x.get('trackName')) == want_t]
            near = [x for x in ok if _norm(x.get('trackName')).startswith(want_t) and not re.search(r'remix|live|karaoke|instrumental', x.get('trackName', ''), re.I)]
            pick = (exact or near or [None])[0]
            url = pick and pick['previewUrl']
        except Exception as e:  # offline or the API changed: fall back to the last good link
            print('song lookup failed for %s (%s)' % (key, e), file=sys.stderr)
        url = url or cache.get(key)
        if not url or not any(url.startswith(h + '/') for h in AUDIO_HOSTS):
            print('no preview for %s; that chapter is silent' % key, file=sys.stderr)
            continue
        cache[key] = url
        out[ch] = {'url': url, 'offset': s.get('offset', 0), 'title': s['title'], 'artist': s['artist']}
    try:
        os.makedirs(os.path.dirname(SONG_CACHE), exist_ok=True)
        with open(SONG_CACHE, 'w', encoding='utf-8') as fh:
            json.dump(cache, fh, indent=1)
    except OSError:
        pass
    return {'acts': sm.get('acts') or {}, 'chapters': out}


BRAND = os.path.join(WEB, 'brand')


def svg_problems(text):
    """What would make a brand mark unsafe to serve: anything but one plain <svg> image with no script, no event
    handler, no foreignObject, no entity, and no link or url() out of the file (only #id and data:image/ inside it).
    The page shows the marks as <img>, which never runs scripts or loads outside files anyway; this keeps the files clean."""
    out = []
    body = re.sub(r'^\ufeff?\s*(<\?xml[^>]*\?>\s*)?', '', text)
    if not body.startswith('<svg') or not body.rstrip().endswith('</svg>') or body.count('<svg') != 1:
        out.append('not a single <svg> element')
    if re.search(r'<\s*script', text, re.I):
        out.append('<script>')
    if re.search(r'<\s*foreignObject', text, re.I):
        out.append('<foreignObject>')
    if re.search(r'<!(DOCTYPE|ENTITY)', text, re.I):
        out.append('DOCTYPE or ENTITY')
    if re.search(r'\son[a-z]+\s*=', text, re.I):
        out.append('event handler attribute')
    for v in re.findall(r'\b(?:xlink:)?href\s*=\s*["\']([^"\']*)', text, re.I):
        if not (v.startswith('#') or v.startswith('data:image/')):
            out.append('link out of the file: ' + v[:60])
    for v in re.findall(r'url\(\s*["\']?([^)"\']*)', text, re.I):
        if not v.startswith('#'):
            out.append('url() out of the file: ' + v[:60])
    if re.search(r'@import|javascript:', text, re.I):
        out.append('@import or javascript:')
    return out


def brand_marks():
    """web/brand/marks.json, checked: every look's files exist and pass svg_problems."""
    marks = json.loads(read(BRAND, 'marks.json'))
    for look, m in marks.items():
        assert re.fullmatch(r'b-[a-z]+', look), look
        assert re.fullmatch(r'[\w .-]+', m['name']) and 0 < m['glyph'] <= 1, look
        for f in (m['cover'], m['share']):
            assert re.fullmatch(r'[\w.-]+\.svg', f), f
            bad = svg_problems(read(BRAND, f))
            assert not bad, '%s: %s' % (f, ', '.join(bad))
    return marks


def csp(man):
    """Content-Security-Policy: only this site, Google Fonts, and the media hosts in media/manifest.json
    (images load from them, and the PNG export fetches them again, hence connect-src). The song previews are in
    connect-src too: Save video (web/video.js) fetches and decodes them to put the music in the file. The iTunes Search API is
    in connect-src alone: web/sound.js looks up a link's AI-picked songs with fetch (Apple sends CORS headers), no script."""
    hosts = sorted(set(re.findall(r'https://([^/"]+)/', json.dumps({k: man[k] for k in ('memes', 'gifs', 'photos')}))))
    media = ' '.join('https://' + h for h in hosts)
    return '; '.join([
        "default-src 'self'", "script-src 'self'",
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",  # cards set CSS variables in style attributes
        "font-src 'self' data: https://fonts.gstatic.com",
        "img-src 'self' data: blob: " + media,
        "connect-src 'self' data: blob: https://fonts.googleapis.com https://fonts.gstatic.com " + media + ' ' + ' '.join(AUDIO_HOSTS + SEARCH_HOSTS),
        "media-src 'self' " + ' '.join(AUDIO_HOSTS),  # song previews stream straight from Apple (web/sound.js)
        "object-src 'none'", "base-uri 'none'", "form-action 'none'", "frame-ancestors 'none'"])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out', default=os.path.join(WEB, 'dist'))
    a = ap.parse_args()
    build = load_build()
    out = a.out
    if os.path.isdir(out):
        # empty it in place rather than delete it, so a local server started in web/dist keeps serving
        for f in os.listdir(out):
            p = os.path.join(out, f)
            shutil.rmtree(p) if os.path.isdir(p) and not os.path.islink(p) else os.remove(p)
    os.makedirs(os.path.join(out, 'vendor'), exist_ok=True)
    html, viewer_js, viewer_css = page(build)
    with open(os.path.join(out, 'index.html'), 'w', encoding='utf-8') as fh:
        fh.write(html)
    with open(os.path.join(out, 'viewer.js'), 'w', encoding='utf-8') as fh:
        fh.write('/* templates/viewer.html, the viewer script (moved out of the page for the CSP) */\n' + viewer_js)
    with open(os.path.join(out, 'viewer.css'), 'w', encoding='utf-8') as fh:
        fh.write('/* templates/viewer.html, the viewer styles (moved out of the page) */\n' + viewer_css)
    with open(os.path.join(out, 'page.css'), 'w', encoding='utf-8') as fh:
        fh.write('/* scripts/build.py PAGE_CSS: live cards on a page */\n' + build.PAGE_CSS.strip() + '\n')
    for src, dst in ((('templates', 'cards.js'), 'cards.js'), (('templates', 'cards.css'), 'cards.css'), (('templates', 'live.js'), 'live.js'),
                     (('web', 'app.js'), 'app.js'), (('web', 'sound.js'), 'sound.js'), (('web', 'video.js'), 'video.js'), (('web', 'web.css'), 'web.css'),
                     (('web', 'landing.css'), 'landing.css'), (('web', 'landing.js'), 'landing.js'),
                     (('web', 'favicon.svg'), 'favicon.svg'), (('web', 'apple-touch-icon.png'), 'apple-touch-icon.png'), (('web', 'og.jpg'), 'og.jpg')):
        shutil.copy2(os.path.join(ROOT, *src), os.path.join(out, dst))
    shutil.copytree(os.path.join(WEB, 'landing'), os.path.join(out, 'landing'))  # landing card images (shown until the live cards draw)
    marks = brand_marks()
    os.makedirs(os.path.join(out, 'brand'))
    for f in sorted({m[k] for m in marks.values() for k in ('cover', 'share')}):
        shutil.copy2(os.path.join(BRAND, f), os.path.join(out, 'brand', f))
    for f in os.listdir(os.path.join(WEB, 'vendor')):
        shutil.copy2(os.path.join(WEB, 'vendor', f), os.path.join(out, 'vendor', f))
    man = json.loads(read(ROOT, 'media', 'manifest.json'))
    media = {k: man[k] for k in ('memes', 'gifs', 'photos', 'fonts')}
    media['songs'] = songs(man)
    with open(os.path.join(out, 'media.js'), 'w', encoding='utf-8') as fh:
        fh.write('/* links from media/manifest.json; loaded from their original hosts */\nwindow.AW_MEDIA=' +
                 json.dumps(media, ensure_ascii=False, separators=(',', ':')) + ';\n'
                 '/* web/brand/marks.json: the company mark each brand look shows (docs/brand-marks.md) */\nwindow.AW_MARKS=' +
                 json.dumps(marks, separators=(',', ':')) + ';\n')
    S = json.loads(read(ROOT, 'examples', 'sample-stats.json'))
    L = json.loads(read(ROOT, 'examples', 'sample-llm.json'))
    # the example is made-up data, so it keeps every card (a real link only carries chat.PUBLIC)
    payload, _ = chat.pack(S, L, public=False)
    _, data = chat.pack(S, L)
    with open(os.path.join(out, 'sample.json'), 'w', encoding='utf-8') as fh:
        json.dump(payload, fh, ensure_ascii=False, separators=(',', ':'))
    with open(os.path.join(out, 'vercel.json'), 'w') as fh:
        json.dump({"cleanUrls": True, "headers": [{"source": "/(.*)", "headers": [
            {"key": "Referrer-Policy", "value": "no-referrer"},
            {"key": "X-Content-Type-Options", "value": "nosniff"},
            {"key": "Content-Security-Policy", "value": csp(man)}]}]}, fh, indent=1)
    n = sum(len(fs) for _, _, fs in os.walk(out))
    print('wrote %s (%d files); example link is %d characters; %d of 4 songs' % (os.path.relpath(out, ROOT), n, len(chat.BASE + '#v1.' + data), len(media['songs']['chapters'])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
