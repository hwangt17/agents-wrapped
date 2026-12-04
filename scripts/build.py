#!/usr/bin/env python3
"""Render an agents-wrapped recap: 1080x1920 PNG cards, a ~60 s MP4 reel and a viewer page.

    python3 scripts/build.py --stats <dir>/stats.json [--llm <dir>/llm.json] --out <folder> [--look glow] [--no-video]

Python standard library only. Node.js 22+ (with npx) renders the cards and the video through HyperFrames.
ffmpeg is optional: with it the GIFs move in the video; without it they show as stills.
Media (songs, memes, GIFs, photos, fonts) are fetched from the links in media/manifest.json into
~/.cache/agents-wrapped (override with AGENTS_WRAPPED_CACHE) on first use.
"""
import argparse
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import zipfile
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TPL = os.path.join(ROOT, 'templates')
MANIFEST = os.path.join(ROOT, 'media', 'manifest.json')
HF_VERSION = os.environ.get('AGENTS_WRAPPED_HYPERFRAMES', 'hyperframes@0.10.10')
LOOKS = ['glow', 'recap', 'poster', 'term', 'edit', 'b-claude', 'b-chatgpt', 'b-codex', 'b-gemini', 'b-grok']
UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
CONF_KEYS = {'cover', 'first', 'hours', 'level', 'summary'}
CONF_COLS = ['#B6A6FF', '#FF9C8A', '#D4F26A', '#8FD0FF', '#FF9FD6', '#3DF5A0']
TIN = [('y', 140), ('scale', 1.12), ('x', 260), ('y', -140)]
PREVIEW_SECONDS = 29.5
# the card background per look (and palette), so slide-ins in the video don't flash another colour
LOOK_BG = {'glow': '#0B0A10', 'term': '#0C0D0B', 'edit': '#F6F4EE', 'b-claude': '#F4F0E8', 'b-chatgpt': '#FFFFFF', 'b-codex': '#0B0B0C', 'b-gemini': '#0F1324', 'b-grok': '#000000', 'recap': '#FF2D4B'}
LOOK_PAL_BG = {'poster': {1: '#F5C142', 2: '#6D5BFF', 3: '#1A1612', 4: '#FF7A45', 5: '#F49AC8', 6: '#2FB3F0'},
               'b-claude': {2: '#D97757', 3: '#262522', 6: '#262522'}, 'b-chatgpt': {3: '#212121', 6: '#212121'},
               'recap': {1: '#FFE7A1', 2: '#CDEBFF', 3: '#FF2D4B', 4: '#DCCDFF', 5: '#FFC2D9', 6: '#C9F5DF'}}


# the share card (summary) sets its own ground in these looks (templates/cards.css .wc.sc)
SHARE_BG = {'poster': '#1A1612', 'b-chatgpt': '#FFFFFF'}


def scene_bg(look, pal, key=None):
    return (key == 'summary' and SHARE_BG.get(look)) or LOOK_PAL_BG.get(look, {}).get(pal) or LOOK_BG.get(look, '#0B0A10')


def log(*a):
    print('[agents-wrapped]', *a, flush=True)


def die(msg):
    print('agents-wrapped: ' + msg, file=sys.stderr)
    sys.exit(1)


# ---------------------------------------------------------------- downloads
def fetch(url, dest, accept=None):
    """Download url to dest once. Returns dest, or None if it failed (the card then goes without it)."""
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return dest
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    req = urllib.request.Request(url, headers={'User-Agent': UA, **({'Accept': accept} if accept else {})})
    try:
        with urllib.request.urlopen(req, timeout=60) as r, open(dest + '.part', 'wb') as f:
            shutil.copyfileobj(r, f)
        os.replace(dest + '.part', dest)
        return dest
    except Exception as e:  # network, 404, ...
        log('could not download', url, '-', e)
        try:
            os.remove(dest + '.part')
        except OSError:
            pass
        return None


def fetch_text(url, accept=None):
    req = urllib.request.Request(url, headers={'User-Agent': UA, **({'Accept': accept} if accept else {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode('utf-8')


def h10(s):
    return hashlib.md5(s.encode()).hexdigest()[:10]


def norm(s):
    return re.sub(r'[^a-z0-9]', '', (s or '').lower())


def gather_media(man, cache, ffmpeg):
    """Fetch everything in the manifest. Returns {kind: {key: info}} with absolute cache paths."""
    md = os.path.join(cache, 'media')
    out = {'meme': {}, 'gif': {}, 'photo': {}, 'fonts': None, 'gsap': None, 'songs': {}}
    for k, m in man['memes'].items():
        if not isinstance(m, dict):
            continue
        p = fetch(m['url'], os.path.join(md, 'meme-%s-%s.jpg' % (k, h10(m['url']))))
        out['meme'][k] = {'path': p, 'w': m['w'], 'h': m['h']}
    for k, g in man['gifs'].items():
        if not isinstance(g, dict):
            continue
        url = man['gifs']['url'].format(id=g['id'])
        p = fetch(url, os.path.join(md, 'gif-%s-%s.gif' % (k, h10(url))))
        info = {'path': p, 'mp4': None, 'poster': None}
        if p and ffmpeg:
            mp4, poster = p[:-4] + '.mp4', p[:-4] + '.png'
            if not os.path.exists(mp4):
                subprocess.run([ffmpeg, '-loglevel', 'error', '-y', '-ignore_loop', '0', '-i', p, '-t', '6', '-movflags', '+faststart', '-pix_fmt', 'yuv420p',
                                '-vf', "scale='min(720,trunc(iw/2)*2)':-2,fps=30", '-an', mp4])
            if not os.path.exists(poster):
                subprocess.run([ffmpeg, '-loglevel', 'error', '-y', '-i', p, '-frames:v', '1', poster])
            info['mp4'] = mp4 if os.path.exists(mp4) else None
            info['poster'] = poster if os.path.exists(poster) else None
        out['gif'][k] = info
    for k, ph in man['photos'].items():
        if not isinstance(ph, dict):
            continue
        ext = os.path.splitext(urllib.parse.urlparse(ph['url']).path)[1] or '.jpg'
        p = fetch(ph['url'], os.path.join(md, 'photo-%s-%s%s' % (k, h10(ph['url']), ext)))
        out['photo'][k] = {'path': p, 'credit': ph.get('credit', '')}
    out['gsap'] = fetch(man['scripts']['gsap'], os.path.join(md, 'gsap-' + h10(man['scripts']['gsap']) + '.js'))
    out['fonts'] = gather_fonts(man['fonts'], os.path.join(cache, 'fonts'))
    out['songs'] = gather_songs(man['songs'], os.path.join(cache, 'music'))
    return out


def gather_fonts(fm, fd):
    """Google Fonts CSS -> local woff2 files (latin + latin-ext). Returns (css with 'FONTDIR/x.woff2' urls, [files])."""
    cssp = os.path.join(fd, 'fonts-%s.css' % h10(fm['css']))
    if not os.path.exists(cssp):
        try:
            css = fetch_text(fm['css'], accept='text/css,*/*;q=0.1')
        except Exception as e:
            log('could not fetch fonts:', e, '(cards fall back to system fonts)')
            return ('', [])
        os.makedirs(fd, exist_ok=True)
        open(cssp, 'w').write(css)
    css = open(cssp).read()
    keep, files = [], []
    for sub, block in re.findall(r'/\*\s*([a-z-]+)\s*\*/\s*(@font-face\s*\{[^}]*\})', css):
        if sub not in fm.get('subsets', ['latin']):
            continue
        m = re.search(r'url\((https://[^)]+)\)', block)
        if not m:
            continue
        name = h10(m.group(1)) + '.woff2'
        if fetch(m.group(1), os.path.join(fd, name)):
            files.append(name)
            keep.append(block.replace(m.group(1), 'FONTDIR/' + name))
    return ('\n'.join(keep), files)


def gather_songs(sm, md):
    out = {}
    for ch, s in sm['chapters'].items():
        dest = os.path.join(md, '%s-%s.m4a' % (ch, h10(s['title'] + s['artist'])))
        if not os.path.exists(dest):
            url = None
            try:
                res = json.loads(fetch_text(sm['search'].format(term=urllib.parse.quote(s['term'])))).get('results', [])
                want_t, want_a = norm(s['title']), norm(s['artist'])
                ok = [r for r in res if r.get('previewUrl') and want_a in norm(r.get('artistName'))]
                exact = [r for r in ok if norm(r.get('trackName')) == want_t]
                near = [r for r in ok if norm(r.get('trackName')).startswith(want_t) and not re.search(r'remix|live|karaoke|instrumental', r.get('trackName', ''), re.I)]
                pick = (exact or near or [None])[0]
                url = pick and pick['previewUrl']
            except Exception as e:
                log('song search failed for', s['title'], '-', e)
            if not url:
                log('no preview found for', s['title'], '/', s['artist'], '(that chapter is silent)')
                continue
            if not fetch(url, dest):
                continue
        out[ch] = {'path': dest, 'offset': s.get('offset', 0), 'title': s['title'], 'artist': s['artist']}
    return out


# ---------------------------------------------------------------- assets into a project folder
def install_assets(media, proj, for_video):
    """Copy the cached media into <proj>/assets and return the media map for cards.js (project-relative paths)."""
    ad = os.path.join(proj, 'assets')
    os.makedirs(os.path.join(ad, 'media'), exist_ok=True)
    os.makedirs(os.path.join(ad, 'fonts'), exist_ok=True)

    def put(path, sub='media', name=None):
        if not path:
            return None
        name = name or os.path.basename(path)
        dst = os.path.join(ad, sub, name)
        if not os.path.exists(dst) or os.path.getsize(dst) != os.path.getsize(path):
            shutil.copy2(path, dst)
        return 'assets/%s/%s' % (sub, name)

    M = {'meme': {}, 'gif': {}, 'photo': {}}
    for k, m in media['meme'].items():
        M['meme'][k] = {'src': put(m['path']), 'w': m['w'], 'h': m['h']}
    gifmp4 = {}
    for k, g in media['gif'].items():
        still = g['poster'] or g['path']
        if for_video and g['mp4']:
            gifmp4[k] = put(g['mp4'])
        src = put(still)
        if src:
            M['gif'][k] = {'src': src}
    for k, p in media['photo'].items():
        src = put(p['path'])
        if src:
            M['photo'][k] = {'src': src, 'credit': p['credit']}
    fcss, ffiles = media['fonts']
    cache_fonts = os.path.join(CACHE, 'fonts')
    for f in ffiles:
        put(os.path.join(cache_fonts, f), 'fonts')
    fcss = fcss.replace('FONTDIR/', 'assets/fonts/')
    fcss += "\n@font-face{font-family:Impact;src:local('Impact')}\n"
    gsap = put(media['gsap'], name='gsap.min.js')  # the HyperFrames linter looks for this file name
    music = {}
    if for_video:
        os.makedirs(os.path.join(ad, 'music'), exist_ok=True)
        for ch, s in media['songs'].items():
            music[ch] = dict(s, src=put(s['path'], 'music'))
    return M, gifmp4, fcss, gsap, music


# ---------------------------------------------------------------- cards via node
def render_cards(node, S, L, M, work):
    inp = os.path.join(work, 'cards-input.json')
    json.dump({'S': S, 'L': L, 'media': M}, open(inp, 'w'), ensure_ascii=False)
    js = ("const A=require(process.argv[1]);const d=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8'));"
          "const c=A.build(d.S,d.L,{media:d.media});process.stdout.write(JSON.stringify({cards:c,reel:A.reel(c).map(x=>x.k)}));")
    r = subprocess.run([node, '-e', js, os.path.join(TPL, 'cards.js'), inp], capture_output=True, text=True)
    if r.returncode != 0:
        die('cards.js failed:\n' + r.stderr[-2000:])
    return json.loads(r.stdout)


# ---------------------------------------------------------------- pages
PAGE_CSS = '''
.awc .wc{border-radius:0!important;width:360px;box-shadow:none!important;transition:none!important}
.scale3{position:absolute;left:0;top:0;width:360px;height:640px;transform:scale(3);transform-origin:0 0}
'''


def card_wrap(look, year, inner):
    return '<div class="gal" data-look="%s" style="--aw-year:&quot;%s&quot;"><div class="awc">%s</div></div>' % (look, year, inner)


def write_stage(work, cards, look, year, fcss, cards_css):
    tiles = ''.join('<div class="tile" data-k="%s">%s</div>' % (c['k'], card_wrap(look, year, c['html'])) for c in cards)
    page = '''<!DOCTYPE html><html><head><meta charset="utf-8"><title>agents-wrapped card stage</title>
<style>%s</style><style>%s</style><style>%s
html,body{margin:0;padding:0;background:#000;width:1080px;height:1920px;overflow:hidden}
#st{position:absolute;left:0;top:0;width:360px;height:640px;transform:scale(3);transform-origin:0 0}
#st .tile{display:none}#st .tile.on{display:block}
</style></head><body><div id="st">%s</div>
<script>function show(k){document.querySelectorAll('.tile').forEach(function(e){e.classList.toggle('on',e.dataset.k===k)});}
show(location.hash.slice(1)||'cover');window.addEventListener('hashchange',function(){show(location.hash.slice(1))});</script>
</body></html>''' % (fcss, cards_css, PAGE_CSS, tiles)
    p = os.path.join(work, 'stage.html')
    open(p, 'w').write(page)
    return p


HF_JSON = {"$schema": "https://hyperframes.heygen.com/schema/hyperframes.json",
           "paths": {"blocks": "compositions", "components": "compositions/components", "assets": "assets"},
           "media": {"autoProxy": True}}


def head(title, fcss, css, gsap):
    return '''<!doctype html>
<html lang="en" data-resolution="portrait">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1080, height=1920" />
    <title>%s</title>
    <script src="%s"></script>
    <style>
%s
    </style>
    <style>
%s
      html, body { margin:0; width:1080px; height:1920px; overflow:hidden; background:#0B0A10; }
      #root { position:relative; width:100%%; height:100%%; }
    </style>
  </head>''' % (title, gsap or 'https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js', fcss, css)


def write_stills_project(proj, cards, look, year, fcss, cards_css, gsap):
    os.makedirs(proj, exist_ok=True)
    json.dump(HF_JSON, open(os.path.join(proj, 'hyperframes.json'), 'w'), indent=2)
    hosts = []
    for i, c in enumerate(cards):
        hosts.append('<div id="s-%s" class="clip" data-start="%d" data-duration="1" data-track-index="1" style="position:absolute;inset:0;background:%s">'
                     '<div class="scale3">%s</div></div>' % (re.sub(r'[^a-z0-9]', '', c['k']) or 'x', i, scene_bg(look, c['pal'], c['k']), card_wrap(look, year, c['html'])))
    css = cards_css + PAGE_CSS + '.wc .art *,.wc svg.chart *{animation:none!important}'
    page = head('agents-wrapped stills', fcss, css, gsap) + '''
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="%d" data-width="1080" data-height="1920">
      %s
    </div>
    <script>
      window.__timelines = window.__timelines || {};
      window.__timelines["main"] = gsap.timeline({ paused: true });
    </script>
  </body>
</html>
''' % (len(cards), '\n      '.join(hosts))
    open(os.path.join(proj, 'index.html'), 'w').write(page)


COUNTUP = '''(function(){var el=document.querySelector("#%(k)s-mov .wc>.big");if(!el)return;var txt=el.textContent.trim();var m=txt.match(/^([^\\d]*)([\\d][\\d,]*(?:\\.\\d+)?)(.*)$/);if(!m||/^0/.test(m[2])||/^:/.test(m[3])||/[a-zA-Z]$/.test(m[1]))return;var N=parseFloat(m[2].replace(/,/g,'')),dec=(m[2].split('.')[1]||'').length,com=m[2].indexOf(',')>-1;var o={v:0};
 tl.fromTo(o,{v:0},{v:N,duration:0.9,ease:"power2.out",onUpdate:function(){var v=dec?o.v.toFixed(dec):String(Math.round(o.v));if(com)v=v.replace(/\\B(?=(\\d{3})+(?!\\d))/g,',');el.textContent=m[1]+v+m[3];}},0.25);%(shake)s})();'''
SHAKE = '''
 tl.fromTo("#%s-mov",{x:0},{keyframes:[{x:-14,duration:0.05},{x:12,duration:0.05},{x:-8,duration:0.05},{x:0,duration:0.06}]},1.15);'''
MOTION = '''(function(){var q=function(s){return Array.prototype.slice.call(document.querySelectorAll(s));};var M="%(M)s";
 var rects=q(M+".art svg:not(.meme) rect");if(rects.length)tl.fromTo(rects,{scaleY:0,transformOrigin:"50%% 100%%"},{scaleY:1,duration:0.55,ease:"back.out(1.6)",stagger:Math.min(0.035,0.9/rects.length)},0.3);
 var dots=q(M+".art svg:not(.meme) circle");if(dots.length)tl.fromTo(dots,{scale:0,transformOrigin:"50%% 50%%"},{scale:1,duration:0.4,ease:"back.out(2.2)",stagger:Math.min(0.03,1/dots.length)},0.45);
 q(M+".art svg:not(.meme) path,"+M+"svg.chart path").forEach(function(p){if(p.getAttribute("fill")!=="none"||!p.getTotalLength)return;var L=p.getTotalLength();if(L<60)return;tl.fromTo(p,{strokeDasharray:L,strokeDashoffset:L},{strokeDashoffset:0,duration:1.1,ease:"power2.inOut"},0.35);});
 var cd=q(M+"svg.chart circle");if(cd.length)tl.fromTo(cd,{scale:0,transformOrigin:"50%% 50%%"},{scale:1,duration:0.35,ease:"back.out(2.2)",stagger:0.22},0.45);
 var ct=q(M+"svg.chart text");if(ct.length)tl.fromTo(ct,{opacity:0},{opacity:1,duration:0.3,stagger:0.22},0.55);
 var mt=q(M+"svg.meme text");if(mt.length)tl.fromTo(mt,{opacity:0,scale:0.5,transformOrigin:"50%% 50%%"},{opacity:1,scale:1,duration:0.45,ease:"back.out(2)",stagger:0.35},0.55);
 var cap=q(M+".ph .cap");if(cap.length)tl.fromTo(cap,{opacity:0,scale:0.6},{opacity:1,scale:1,duration:0.45,ease:"back.out(2)"},0.6);
 var ph=q(M+".ph img,"+M+".ph video,"+M+"svg.meme image");if(ph.length)tl.fromTo(ph,{scale:1.14,transformOrigin:"50%% 50%%"},{scale:1,duration:%(D)s,ease:"none"},0);
})();'''


def write_video_project(proj, cards, reel_keys, look, year, fcss, cards_css, gsap, gifmp4, music, man):
    os.makedirs(os.path.join(proj, 'compositions'), exist_ok=True)
    for f in os.listdir(os.path.join(proj, 'compositions')):
        if f.endswith('.html'):
            os.remove(os.path.join(proj, 'compositions', f))
    json.dump(HF_JSON, open(os.path.join(proj, 'hyperframes.json'), 'w'), indent=2)
    acts = man['songs']['acts']
    css = cards_css.replace('infinite', '6') + PAGE_CSS + '''
.wc svg.chart,.wc .art *,.wc .tc-bot *,.wc svg.chart *,.wc .ph img,.wc .ph video,.wc .ph .cap{animation:none!important}
.wc .ph video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;max-width:none}
.mov{position:absolute;left:0;top:0;width:1080px;height:1920px;overflow:hidden}
.cfx{position:absolute;inset:0;pointer-events:none;overflow:hidden;z-index:5}
.cfx i{position:absolute;top:-60px;width:26px;height:42px;border-radius:6px}
'''
    order = [c for c in cards if c['k'] in reel_keys]
    t, hosts, timing = 0.0, [], []
    for i, c in enumerate(order):
        ck = c['k']
        k = 'c-' + (re.sub(r'[^a-z0-9]', '', ck) if not ck[0].isdigit() else 'n' + ck)
        D = float(c['dur'])
        h = c['html']

        def gv(m, k=k, D=D):
            src = gifmp4.get(m.group(1))
            if not src:
                return m.group(0)
            return '<video id="%s-v-%s" class="clip" data-start="0" data-duration="%s" data-track-index="2" src="%s" muted playsinline></video>' % (k, m.group(1), D, src)
        h = re.sub(r'<img class="gifm" data-gif="([^"]+)"[^>]*>', gv, h)
        if i > 0:
            h = h.replace('class="wc"', 'class="wc go"', 1)
        rnd_seed = zlib.crc32(k.encode()) + i
        rnd = __import__('random').Random(rnd_seed)
        conf = ''
        if ck in CONF_KEYS:
            conf = '<div class="cfx" data-layout-allow-overlap>' + ''.join('<i id="%s-c%d" style="left:%dpx;background:%s"></i>' % (k, j, rnd.randint(40, 1040), CONF_COLS[j % 6]) for j in range(46)) + '</div>'
        prop, amt = TIN[i % 4]
        js = ['const tl = gsap.timeline({ paused: true });',
              ('tl.fromTo("#%s-mov",{scale:1.06},{scale:1,duration:0.8,ease:"power2.out"},0);' % k) if i == 0 else
              'tl.fromTo("#%s-mov",{%s:%s,opacity:0.25},{%s:%s,opacity:1,duration:0.45,ease:"power3.out"},0);' % (k, prop, amt, prop, 1 if prop == 'scale' else 0),
              COUNTUP % {'k': k, 'shake': '' if prop == 'x' else SHAKE % k},
              MOTION % {'M': '#%s-mov ' % k, 'D': D}]
        if conf:
            for j in range(46):
                x = rnd.randint(-160, 160); rot = rnd.randint(-540, 540); dl = 0.15 + rnd.random() * 0.5; du = 1.6 + rnd.random() * 1.0
                js.append('tl.fromTo("#%s-c%d",{y:0,x:0,rotation:0},{y:%d,x:%d,rotation:%d,duration:%.2f,ease:"power1.in"},%.2f);' % (k, j, 2050 + rnd.randint(0, 200), x, rot, du, dl))
        js.append('window.__timelines["%s"] = tl;' % k)
        scene = '''<template>
  <style>
    #%(k)s { position:absolute; inset:0; background:%(bg)s; overflow:hidden; }
  </style>
  <div id="%(k)s" data-composition-id="%(k)s" data-width="1080" data-height="1920">
    <div id="%(k)s-mov" class="mov" data-layout-allow-overflow>
      <div class="scale3">%(h)s</div>
    </div>
    %(conf)s
  </div>
  <script>
    %(js)s
  </script>
</template>
''' % dict(k=k, bg=scene_bg(look, c['pal'], c['k']), h=card_wrap(look, year, h), conf=conf, js='\n    '.join(js))
        open(os.path.join(proj, 'compositions', k + '.html'), 'w').write(scene)
        hosts.append('<div id="%s" data-composition-id="%s" data-composition-src="compositions/%s.html" data-start="%.2f" data-duration="%.2f" data-track-index="1" data-track-kind="graphics" data-width="1080" data-height="1920"></div>' % (k, k, k, t, D))
        timing.append((ck, c['act'], round(t, 2), D))
        t += D
    total = round(t, 2)
    chapters = []
    for ck, a, s0, D in timing:
        g = acts.get(a, 'end')
        if chapters and chapters[-1][0] == g:
            chapters[-1][2] = round(s0 + D - chapters[-1][1], 2)
        else:
            chapters.append([g, s0, D])
    aud = []
    for j, (g, s0, Lh) in enumerate(chapters):
        s = music.get(g)
        if not s or not s.get('src'):
            continue
        last = j == len(chapters) - 1
        dur = Lh if last else Lh + 0.6
        off = s['offset']
        if dur > PREVIEW_SECONDS - off:  # a long chapter starts the preview earlier instead of going silent
            off = max(0, int(PREVIEW_SECONDS - dur))
            if dur > PREVIEW_SECONDS - off:
                log('chapter "%s" runs %.1fs, longer than its %.0fs preview; it ends early' % (g, dur, PREVIEW_SECONDS))
                dur = PREVIEW_SECONDS - off
        aud.append('<audio id="m-%s" class="clip" src="%s" data-start="%.2f" data-duration="%.2f" data-media-start="%s" data-volume="0.9" data-fade-in="%s" data-fade-out="%s" data-track-index="%d"></audio>'
                   % (g, s['src'], s0, dur, off, '0.05' if j == 0 else '0.6', '1.4' if last else '0.6', 10 + j % 2))
    page = head('agents-wrapped %s' % year, fcss, css, gsap) + '''
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="%s" data-width="1080" data-height="1920">
      %s
      %s
    </div>
    <script>
      window.__timelines = window.__timelines || {};
      window.__timelines["main"] = gsap.timeline({ paused: true });
    </script>
  </body>
</html>
''' % (total, '\n      '.join(hosts), '\n      '.join(aud))
    open(os.path.join(proj, 'index.html'), 'w').write(page)
    return {'order': timing, 'chapters': chapters, 'total': total}


# ---------------------------------------------------------------- HyperFrames
def hf(npx, args, cwd, label, fatal=True):
    cmd = [npx, '--yes', HF_VERSION] + args
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    open(os.path.join(cwd, label + '.log'), 'w').write(r.stdout + '\n' + r.stderr)
    if r.returncode != 0:
        tail = '\n'.join((r.stdout + r.stderr).strip().splitlines()[-25:])
        msg = 'HyperFrames %s failed (full log: %s):\n%s' % (label, os.path.join(cwd, label + '.log'), tail)
        if fatal:
            die(msg)
        log(msg)
        return None
    return r.stdout


def shoot_stills(npx, proj, cards, out_cards):
    tmp = os.path.join(proj, 'shots')
    shutil.rmtree(tmp, ignore_errors=True)
    ats = ['%g' % (i + 0.5) for i in range(len(cards))]
    hf(npx, ['snapshot', '--at', ','.join(ats), '--no-end', '--keep', '--output', tmp, '.'], proj, 'snapshot')
    os.makedirs(out_cards, exist_ok=True)
    for f in os.listdir(out_cards):
        if f.endswith('.png'):
            os.remove(os.path.join(out_cards, f))
    names = []
    for i, (a, c) in enumerate(zip(ats, cards)):
        src = os.path.join(tmp, 'at-%ss.png' % a)
        if not os.path.exists(src):
            die('snapshot did not write %s' % src)
        name = '%02d-%s.png' % (i + 1, c['k'])
        shutil.move(src, os.path.join(out_cards, name))
        names.append(name)
    shutil.rmtree(tmp, ignore_errors=True)
    return names


# ---------------------------------------------------------------- output folder
ICONS = {'SAVE': '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/>',
         'SHARE': '<path d="M12 15V3"/><path d="m7 8 5-5 5 5"/><path d="M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7"/>',
         'SEND': '<path d="M22 2 11 13"/><path d="M22 2 15 22l-4-9-9-4z"/>',
         'PAUSE': '<path d="M9 5v14M15 5v14"/>', 'PLAY': '<path d="M7 4v16l13-8z"/>',
         'VIDEO': '<rect x="3" y="5" width="13" height="14" rx="2"/><path d="m16 10 5-3v10l-5-3z"/>',
         'CLOSE': '<path d="M18 6 6 18M6 6l12 12"/>'}
COMMAND = '''#!/bin/zsh
# Opens your Agents Wrapped recap in the browser (sharing needs it served, not opened as a file).
cd "$(dirname "$0")"
PORT=$(python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])')
python3 -m http.server "$PORT" --bind 127.0.0.1 >/dev/null 2>&1 &
PID=$!
sleep 0.6; open "http://127.0.0.1:$PORT/index.html"
echo "Agents Wrapped is open at http://127.0.0.1:$PORT  (close this window to stop it)"
trap "kill $PID" EXIT; wait $PID
'''


def viewer_html(rep):
    """templates/viewer.html with its icons and placeholders filled (also used by scripts/build_web.py)."""
    h = open(os.path.join(TPL, 'viewer.html'), encoding='utf-8').read()
    for k, v in ICONS.items():
        h = h.replace('ICON_' + k, '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + v + '</svg>')
    for k, v in rep.items():
        h = h.replace(k, v)
    return h


def write_output(out, S, cards, names, year, video_name, reel_info, media, look='glow'):
    prefix = 'agents-wrapped-%s' % year
    os.makedirs(os.path.join(out, 'assets'), exist_ok=True)
    L = [{'f': n, 'k': c['k'], 't': c['t']} for n, c in zip(names, cards)]
    zname = prefix + '-cards.zip'
    with zipfile.ZipFile(os.path.join(out, zname), 'w', zipfile.ZIP_STORED) as z:
        for n in names:
            z.write(os.path.join(out, 'cards', n), prefix + '/' + n)
    # the viewer's two fonts: Geist and Bricolage Grotesque, latin
    fcss = media['fonts'][0]
    for fam, dst in (('Geist', 'geist.woff2'), ('Bricolage Grotesque', 'bricolage.woff2')):
        for blk in re.findall(r'@font-face\s*\{[^}]*\}', fcss):
            if "font-family: '%s'" % fam in blk and 'U+0000-00FF' in blk:
                m = re.search(r'url\(FONTDIR/([^)]+)\)', blk)
                if m:
                    shutil.copy2(os.path.join(CACHE, 'fonts', m.group(1)), os.path.join(out, 'assets', dst))
                break
    r = S.get('range') or {}
    def dshort(s):
        m = re.match(r'(\d{4})-(\d{2})-(\d{2})', s or '')
        return '%d %s' % (int(m.group(3)), 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()[int(m.group(2)) - 1]) if m else ''
    tools = [t for t in (S.get('tools') or []) if t]
    tl = ', '.join(tools[:-1]) + ' and ' + tools[-1] if len(tools) > 1 else (tools[0] if tools else '')
    secs = int(round(reel_info['total'])) if reel_info else 0
    meta = ' · '.join(x for x in [
        ('%s – %s %s' % (dshort(r.get('from')), dshort(r.get('to')), year)) if r.get('from') and r.get('to') else str(year),
        tl,
        '%d cards' % len(names) + (' and a %d-second reel' % secs if reel_info else '')] if x)
    songs = len(media['songs'])
    reeltext = ('%d seconds, %d cards%s. Mostly the same core cards for everyone (spare cards fill in where yours have no data), so you can compare.' % (secs, len(reel_info['order']), ', %s songs' % ['no', 'one', 'two', 'three', 'four'][min(songs, 4)] if songs else '')) if reel_info else ''
    rep = {'__CARDS__': json.dumps(L, ensure_ascii=False).replace('</', '<\\/'), '__META__': json.dumps(meta, ensure_ascii=False),
           '__HASVIDEO__': 'true' if video_name else 'false', '__VIDEO__': video_name or '', '__ZIP__': zname,
           '__PREFIX__': prefix, '__YEAR__': html.escape(str(year)), '__REELTEXT__': html.escape(reeltext)}
    # live cards on the page, so the style chips work: the finished card HTML (no stats), its media and fonts,
    # templates/live.js and the vendored PNG maker. The PNGs in cards/ stay the build style and the offline copy.
    M, _, lfcss, _, _ = install_assets(media, out, False)
    for src, dst in (((TPL, 'cards.css'), 'cards.css'), ((TPL, 'live.js'), 'live.js'),
                     ((ROOT, 'web', 'vendor', 'html-to-image.js'), 'html-to-image.js'),
                     ((ROOT, 'web', 'vendor', 'html-to-image.LICENSE'), 'html-to-image.LICENSE')):
        shutil.copy2(os.path.join(*src), os.path.join(out, 'assets', dst))
    with open(os.path.join(out, 'assets', 'data.js'), 'w', encoding='utf-8') as fh:
        fh.write('window.AW_LOCAL=' + json.dumps({'look': look, 'fontCSS': lfcss, 'cards': [{'k': c['k'], 't': c['t'], 'html': c['html']} for c in cards]},
                                                 ensure_ascii=False).replace('</', '<\\/') + ';\n')
    rep['<!--aw:libs-->'] = ('<link rel="stylesheet" href="assets/cards.css">\n<style>%s</style>\n<script src="assets/html-to-image.js"></script>\n'
                             '<script src="assets/live.js"></script>\n<script src="assets/data.js"></script>' % PAGE_CSS.strip())
    open(os.path.join(out, 'index.html'), 'w').write(viewer_html(rep))
    p = os.path.join(out, 'Open Agents Wrapped.command')
    open(p, 'w').write(COMMAND)
    os.chmod(p, 0o755)


# ---------------------------------------------------------------- main
CACHE = os.path.expanduser(os.environ.get('AGENTS_WRAPPED_CACHE', '~/.cache/agents-wrapped'))


def main():
    ap = argparse.ArgumentParser(description='Render an agents-wrapped recap (cards, reel, viewer).')
    ap.add_argument('--stats', required=True, help='stats.json from scripts/collect.py')
    ap.add_argument('--llm', help='llm.json written by the agent (optional)')
    ap.add_argument('--out', required=True, help='output folder')
    ap.add_argument('--look', default='glow', choices=LOOKS)
    ap.add_argument('--no-video', action='store_true', help='cards and viewer only')
    a = ap.parse_args()
    t0 = time.time()

    S = json.load(open(a.stats, encoding='utf-8'))
    L = json.load(open(a.llm, encoding='utf-8')) if a.llm else {}
    year = S.get('year') or time.localtime().tm_year
    man = json.load(open(MANIFEST))

    node, npx = shutil.which('node'), shutil.which('npx')
    if not node or not npx:
        die('Node.js 22 or newer (with npx) is needed to render the cards and the video. Install it from https://nodejs.org, then run this again.')
    v = subprocess.run([node, '--version'], capture_output=True, text=True).stdout.strip()
    mv = re.match(r'v(\d+)', v)
    if not mv or int(mv.group(1)) < 22:
        die('HyperFrames needs Node.js 22 or newer (found %s). Update from https://nodejs.org, then run this again.' % (v or 'unknown'))
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        log('ffmpeg not found: GIFs show as stills and do not move in the video')

    out = os.path.abspath(os.path.expanduser(a.out))
    work = os.path.join(CACHE, 'work', '%s-%s' % (year, a.look))
    os.makedirs(work, exist_ok=True)
    os.makedirs(out, exist_ok=True)
    log('fetching media into', CACHE)
    media = gather_media(man, CACHE, ffmpeg)

    cards_css = open(os.path.join(TPL, 'cards.css')).read()
    # stills
    sproj = os.path.join(work, 'stills')
    M, _, fcss, gsap, _ = install_assets(media, sproj, False)
    res = render_cards(node, S, L, M, work)
    cards = res['cards']
    log('%d cards have data; reel: %d cards' % (len(cards), len(res['reel'])))
    write_stage(sproj, cards, a.look, year, fcss, cards_css)
    write_stills_project(sproj, cards, a.look, year, fcss, cards_css, gsap)
    log('rendering %d stills' % len(cards))
    names = shoot_stills(npx, sproj, cards, os.path.join(out, 'cards'))

    reel_info, video_name = None, None
    if not a.no_video:
        vproj = os.path.join(work, 'video')
        M2, gifmp4, fcss2, gsap2, music = install_assets(media, vproj, True)
        vcards = render_cards(node, S, L, M2, work)['cards']
        reel_info = write_video_project(vproj, vcards, set(res['reel']), a.look, year, fcss2, cards_css, gsap2, gifmp4, music, man)
        json.dump(reel_info, open(os.path.join(work, 'reel.json'), 'w'), indent=1)
        video_name = 'agents-wrapped-%s.mp4' % year
        os.makedirs(os.path.join(out, 'video'), exist_ok=True)
        log('rendering the %.1f s reel (a minute or two)' % reel_info['total'])
        if hf(npx, ['render', '--quality', 'looks', '--output', os.path.join(out, 'video', video_name), '.'], vproj, 'render', fatal=False) is None:
            log('no video this time%s; the cards and the page are still made' % ('' if ffmpeg else ' (HyperFrames needs FFmpeg to render video: install it and run again)'))
            video_name, reel_info = None, None
    write_output(out, S, cards, names, year, video_name, reel_info, media, a.look)
    log('done in %.0f s: %s' % (time.time() - t0, out))
    log('stage page:', os.path.join(sproj, 'stage.html'))
    if not a.no_video:
        log('video project:', os.path.join(work, 'video'))


if __name__ == '__main__':
    main()
