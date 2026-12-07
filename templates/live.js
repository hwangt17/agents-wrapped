/* Agents Wrapped: live cards for the viewer (templates/viewer.html), shared by the local page (scripts/build.py)
   and the web edition (web/app.js). Draws the cards in the page with cards.js / cards.css in any style, switches
   styles from the chips, and makes 1080x1920 PNGs on Save with html-to-image (vendored, MIT).
   AWLive.start(payload, cfg): payload = {s: stats, l: llm} (heat may be compact, as in a link), or null with
   cfg.built = the cards cards.js already made (the local page: no stats in the folder, only the finished cards);
   cfg = {media, built, fontCSS, look, pngLook, pngs: [{f,k,t}], meta, year, prefix, video, zip, footer, noHash, marks,
   onCard, onPause, onView, onEnd, makeVideo, and the web edition's story: cut, hold (by card key), gate, sound, onStart,
   onReplay, makeUrl, startKey (passed through to the viewer; makeVideo = web/video.js AWVideo.make)}
   The story's card change keeps the outgoing card up while the incoming one is drawn, then sweeps the incoming card's
   accent colour across and reveals it right behind (swap); reduced motion: a plain cut. Once the card is in view its
   content builds up (arm: kicker, headline, a count-up, lists item by item, charts, the roast line by line); the
   viewer starts it after the Start tap (reveal('play')), freezes it with Pause and adds its length to the hold (lead). */
(function (root) {
'use strict';
var LOOKS = [['glow', 'Glow'], ['recap', 'Recap'], ['poster', 'Poster'], ['term', 'Terminal'], ['edit', 'Editorial'], ['b-claude', 'Claude'],
  ['b-chatgpt', 'ChatGPT'], ['b-codex', 'Codex'], ['b-gemini', 'Gemini'], ['b-grok', 'Grok']];
var IDS = LOOKS.map(function (x) { return x[0]; });

/* heat.d = [first day, [count per day]] -> heat.days (the inverse of scripts/collect/chat.py public_stats) */
function expandHeat(S) {
  var h = S && S.heat;
  if (h && Array.isArray(h.d) && h.d.length === 2 && /^\d{4}-\d{2}-\d{2}$/.test(h.d[0]) && Array.isArray(h.d[1])) {
    var p = h.d[0].split('-'), t = Date.UTC(+p[0], +p[1] - 1, +p[2]), days = {};
    h.d[1].slice(0, 400).forEach(function (v, i) { if (typeof v === 'number' && v > 0) days[new Date(t + i * 864e5).toISOString().slice(0, 10)] = v; });
    h.days = days; delete h.d;
  }
  return S;
}
/* media/manifest.json -> the media map cards.js takes, loading from the original hosts (web edition) */
function manifestMedia(man) {
  var M = {meme: {}, gif: {}, photo: {}}; man = man || {};
  Object.keys(man.memes || {}).forEach(function (k) { var m = man.memes[k]; if (m && m.url) M.meme[k] = {src: m.url, w: m.w, h: m.h}; });
  Object.keys(man.gifs || {}).forEach(function (k) { var g = man.gifs[k]; if (g && g.id && man.gifs.url) M.gif[k] = {src: man.gifs.url.replace('{id}', g.id)}; });
  Object.keys(man.photos || {}).forEach(function (k) { var p = man.photos[k]; if (p && p.url) M.photo[k] = {src: p.url, credit: p.credit || ''}; });
  return M;
}
function addCSS(css) { var st = document.createElement('style'); st.textContent = css; document.head.appendChild(st); }

var STATE = {look: 'glow', year: '', marks: null};
/* The brand looks' company marks (web edition only: cfg.marks = web/brand/marks.json, put in media.js by
   scripts/build_web.py; the local page has none). The owner's own file, unaltered, as an <img> so html-to-image
   embeds it in the PNGs and the video. Small, never the hero, always beside "Unofficial fan project": on the cover a
   row in the top left corner (clear of the story's sound and pause buttons, top right), on the share card the footer's .mk slot. MARK_H is the visible mark's height (4.4cqw = 48 px
   at 1080 wide); a file whose glyph fills only part of its square (m.glyph) gets a bigger box with negative margins. */
var MARK_H = 4.4;
function markImg(m, file, cls) {
  var g = m.glyph > 0 && m.glyph <= 1 ? m.glyph : 1, h = MARK_H / g, pad = (h - MARK_H) / 2;
  return '<img class="' + cls + '" src="brand/' + file + '" alt="' + m.name + ' logo" width="' + Math.round(h * 10) + '" height="' + Math.round(h * 10) + '"' +
    ' style="width:' + h.toFixed(2) + 'cqw;height:' + h.toFixed(2) + 'cqw;margin:-' + pad.toFixed(2) + 'cqw">';
}
function withMark(c, look, M) {
  var m = M && Object.prototype.hasOwnProperty.call(M, look) ? M[look] : null;
  if (!m || !/^[\w.-]+\.svg$/.test(m.cover || '') || !/^[\w.-]+\.svg$/.test(m.share || '') || !/^[\w .-]+$/.test(m.name || '')) return c.html;
  if (c.k === 'cover') return c.html.replace(/^(<div class="wc[^"]*"[^>]*>)/, '$1<div class="bmk">' + markImg(m, m.cover, 'bm') + '<span>Unofficial fan project</span></div>');
  if (c.k === 'summary') return c.html.replace('<div class="foot sf">', '<div class="foot sf hm">').replace('<i class="mk"></i>', markImg(m, m.share, 'mk'));
  return c.html;
}
function wrap(c) { return '<div class="gal" data-look="' + STATE.look + '" style="--aw-year:&quot;' + STATE.year + '&quot;"><div class="awc">' + withMark(c, STATE.look, STATE.marks) + '</div></div>'; }
/* a live card scaled to fill el (the card is 360x640 CSS px inside); every layer in el scales the same */
function fitter(el) {
  var fit = function () { var k = 'scale(' + (el.clientWidth / 360) + ')'; Array.prototype.forEach.call(el.querySelectorAll('.lv'), function (lv) { lv.style.transform = k; }); };
  fit(); if (root.ResizeObserver) { if (el._ro) el._ro.disconnect(); el._ro = new ResizeObserver(fit); el._ro.observe(el); }
}
/* reveal order: each child's --i; the mascot slot (.masc), where a look shows one, pops in last, and leaves the others' order as it was */
function prep(wc) {
  if (!wc) return wc;
  var n = 0, m = null;
  Array.prototype.forEach.call(wc.children, function (ch) { if (ch.classList.contains('masc')) m = ch; else ch.style.setProperty('--i', n++); });
  if (m) m.style.setProperty('--i', n);
  return wc;
}
/* a card drawn in place: story = the story's card (its reveal plays; st = {wait, still}, see mount), else a still
   (All cards, the export): no reveal, the card as it is in the PNG */
function place(el, c, story, st) {
  quit(el);
  el.innerHTML = '<div class="lv">' + wrap(c) + '</div>';
  fitter(el);
  var wc = prep(el.firstChild.querySelector('.wc'));
  if (story) {
    var R = stage(el, wc, c, st);
    if (R && !(st && st.wait)) requestAnimationFrame(function () { if (el._rv === R) R.go(); });
  }
  return wc;
}
/* stop what the last card change left running: its sweep, its reveal (that card snaps to its final state) */
function quit(el) {
  clearTimeout(el._sw); clearTimeout(el._go); el._sw = el._go = null; el._tok = null;
  if (el._rv) { el._rv.stop(); el._rv = null; }
}
function stage(el, wc, c, st) {
  var R = st && st.still ? null : arm(wc, {gate: !!(st && st.wait)});
  /* a look change keeps the card's lead: the story clock keeps going, so its hold (and progress bar) mustn't shrink */
  el._rv = R; c._lead = R ? R.lead : st && st.look ? c._lead || 0 : 0;
  return R;
}
/* the story's change of card: dir 1 forward (the sweep rises from the bottom, like Glow's ripples), -1 back (from the
   top), 0 at once. The outgoing card stays up until the incoming card is laid out and painted (two frames), then the
   incoming card's accent sweeps across and the card follows it in; the outgoing card goes once it's covered. */
function rgb(c) { var m = /rgba?\((\d+),\s*(\d+),\s*(\d+)/.exec(c || ''); return m ? [+m[1], +m[2], +m[3]] : null; }
var REDUCE = root.matchMedia ? root.matchMedia('(prefers-reduced-motion: reduce)') : null;
function swap(el, c, dir, st) {
  var olds = el.querySelectorAll('.lv');
  if (!dir || !olds.length || (REDUCE && REDUCE.matches)) return place(el, c, true, st);
  /* a sweep still running: finish it now, keep its card as the outgoing one (a reveal on it snaps to the end) */
  quit(el);
  Array.prototype.forEach.call(el.querySelectorAll('.lv-sweep'), function (x) { x.remove(); });
  var keep = olds[olds.length - 1];
  Array.prototype.forEach.call(olds, function (x) { if (x !== keep) x.remove(); });
  keep.classList.remove('lv-in', 'run');
  var lv = document.createElement('div'); lv.className = 'lv lv-in'; lv.innerHTML = wrap(c);
  var sw = document.createElement('div'); sw.className = 'lv-sweep';
  var at = dir < 0 ? '0%' : '100%';
  lv.style.setProperty('--sy', at); sw.style.setProperty('--sy', at);
  el.appendChild(sw); el.appendChild(lv); fitter(el);
  var wc = prep(lv.querySelector('.wc')), cs = wc ? getComputedStyle(wc) : null;
  /* the card's reveal is set up now, frozen on its first frame (background, kicker, footer), and starts as the sweep
     lands (RV.START), so it plays where it can be seen */
  var R = wc ? stage(el, wc, c, st) : null;
  /* the incoming accent; where that is nearly the outgoing card's own colour (Claude's cream on cream), the incoming
     card's background, so every change still shows a colour */
  var oc = keep.querySelector('.wc'), from = oc ? rgb(getComputedStyle(oc).backgroundColor) : null;
  var picks = cs ? [cs.getPropertyValue('--c-acc').trim(), cs.backgroundColor, cs.color] : ['#fff'];
  for (var p = 0; p < picks.length; p++) {
    if (!picks[p]) continue;
    sw.style.background = picks[p];
    var to = rgb(getComputedStyle(sw).backgroundColor);
    if (!from || !to || Math.abs(to[0] - from[0]) + Math.abs(to[1] - from[1]) + Math.abs(to[2] - from[2]) > 90) break;
  }
  var token = {}; el._tok = token;
  requestAnimationFrame(function () { requestAnimationFrame(function () {
    if (el._tok !== token) return;
    sw.classList.add('run'); lv.classList.add('run');
    if (R && !(st && st.wait)) el._go = setTimeout(function () { if (el._tok === token && el._rv === R) R.go(); }, RV.START);
    el._sw = setTimeout(function () {
      if (el._tok !== token) return;
      keep.remove(); sw.remove(); lv.classList.remove('lv-in', 'run'); el._sw = null;
    }, 720);
  }); });
  return wc;
}
/* ---------- the story card's reveal: the card's content builds up a bit at a time once the card is in view ----------
   Only the story's card (#slive) gets it; All cards, the PNGs, Save all and Save video draw the card as it is (no rv
   class, numbers at their final value). arm(wc) tags each piece with data-rv (how it enters, cards.css) and --di
   (when, in ms from the start); the card waits frozen on its first frame (rv-hold: background, kicker, footer) until
   go(). One clock: the CSS animations and the count-ups both stop while frozen (sweep, Start screen, Pause).
   Order: kicker (already there), headline, the hero number counting up from 0 and landing with a punch, then lists
   item by item, chart bars from the baseline, grids cell by cell, the roast sentence by sentence and then the toast,
   the share card (summary) tile by tile after its hero number. Behind the Start screen (o.gate) the headline stays up, so the first card isn't empty, and
   lands with a bump after the tap. Reduced motion: no reveal at all. */
var RV = {START: 440, COUNT: 1400, LAND: 1200,
  /* item gaps, ms: [least, most, the whole run spread over at most this] */
  GAP: {list: [220, 380, 1500], tile: [120, 220, 1300], cloud: [60, 140, 1000], gb: [25, 60, 700], gw: [8, 30, 700], gb2: [140, 140, 1e9], gd: [130, 130, 1e9], mt: [350, 350, 1e9], cell: [2, 30, 1100]}};
function rvGap(n, g) { g = RV.GAP[g] || RV.GAP.list; return n < 2 ? 0 : Math.max(g[0], Math.min(g[1], g[2] / (n - 1))); }
/* "1,284" -> {pre: '', n: 1284, dec: 0, comma: true, suf: '', orig}: one plain number, maybe with a short prefix or
   suffix ("$4,812.33", "71%", "×412", "Lv 8"); times ("00:47") and anything with two numbers are left alone */
function countParse(t) {
  var m = /^([^\d:]{0,4}?)(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?([^\d:]{0,8})$/.exec(String(t == null ? '' : t));
  if (!m || (m[2].length > 1 && m[2][0] === '0' && m[2].indexOf(',') < 0)) return null;
  var n = parseFloat(m[2].replace(/,/g, '') + (m[3] ? '.' + m[3] : ''));
  return isFinite(n) && n > 0 ? {pre: m[1], n: n, dec: m[3] ? m[3].length : 0, comma: m[2].indexOf(',') > -1, suf: m[4], orig: String(t)} : null;
}
function easeOut(p) { return 1 - Math.pow(1 - p, 4); }
/* the number at progress p (0..1 of the count): eased, rounded down so the final value shows only at the end, written
   the way the final one is (commas, decimals, prefix, suffix); p >= 1 gives back the original text exactly */
function countText(P, p) {
  if (p >= 1) return P.orig;
  var f = Math.pow(10, P.dec), v = Math.floor(P.n * easeOut(Math.max(0, p)) * f) / f;
  var s = v.toFixed(P.dec), parts = s.split('.');
  if (P.comma) parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  return P.pre + parts.join('.') + P.suf;
}
/* "One. Two." -> ["One. ", "Two."]: joined back they are the text exactly */
function sentences(t) {
  var out = [], cur = '';
  String(t).split(/(\s+)/).forEach(function (w) {
    cur += w;
    if (/\S/.test(w) && /[.!?…][”’"')\]]*$/.test(w)) { out.push(cur); cur = ''; }
    else if (!/\S/.test(w) && out.length && !cur.replace(/\s/g, '')) { out[out.length - 1] += w; cur = ''; }
  });
  if (cur) out.push(cur);
  return out;
}
/* the timeline, pure: steps [{t, n, g, parts}] -> {at: [ms each step starts], gap: [ms between its items], end: ms
   the last piece has landed}, or null with reduced motion (o.reduce). t: 'k' (there from the start), 'head', 'cu'
   (count-up), 'punch', 'text', 'type' (the typed quote), 'art', 'list' (n items, gap kind g), 'chart' (n steps, g),
   'roast' (parts = sentences per part) */
function plan(steps, o) {
  if (o && o.reduce) return null;
  var c = 100, at = [], gap = [], end = 0, land = function (x) { if (x > end) end = x; };
  steps.forEach(function (s) {
    var a = c, g = 0;
    if (s.t === 'k') { a = 0; land(0); }
    else if (s.t === 'head') { c += 260; land(a + 550); }
    else if (s.t === 'cu') { c += 450; land(a + 80 + RV.COUNT + 550); }
    else if (s.t === 'punch') { c += 420; land(a + 750); }
    else if (s.t === 'type') { c += 380; land(a + 900); }
    else if (s.t === 'art') { c += 260; land(a + 800); }
    else if (s.t === 'list') { g = rvGap(s.n, s.g); c += s.g === 'list' ? (s.n - 1) * g + 240 : (s.n - 1) * g / 2 + 160; land(a + (s.n - 1) * g + 500); }
    else if (s.t === 'chart') { g = rvGap(s.n, s.g); c += 360; land(a + 150 + (s.n - 1) * g + 800); }
    else if (s.t === 'roast') {
      g = 380; var t = a;
      (s.parts || []).forEach(function (k) { var last = t + 180 + Math.max(0, k - 1) * g; land(last + 500); t = last + 520; });
      c = t;
    } else { c += 200; land(a + 500); }
    at.push(a); gap.push(g);
  });
  return {at: at, gap: gap, end: end};
}
/* which pieces of a card enter how; containers whose items come one at a time: [class, items, gap kind, item entrance,
   the container's own entrance] */
var RV_LISTS = [['rk', ':scope>li', 'list', 'item'], ['cnt', ':scope>p', 'list', 'item'], ['diary', ':scope>p', 'list', 'item'],
  ['book', ':scope>*', 'list', 'item'], ['bars', ':scope>div', 'list', 'item'], ['tc', '.tc-in>:not(.tc-st),.tc-st>p', 'tile', 'item', 'pop'],
  ['rcpt', ':scope>*', 'tile', 'item'], ['axes', ':scope>p', 'tile', 'item'], ['sg', '.sr>div', 'tile', 'pop'], ['tiles', ':scope>div', 'tile', 'pop'],
  ['cal', ':scope>div', 'tile', 'pop'], ['code', ':scope>div', 'tile', 'pop'], ['chk', ':scope>span', 'tile', 'pop'], ['stubs', ':scope>.stub', 'tile', 'pop'],
  ['legend', ':scope>span', 'tile', 'pop'], ['colbars', ':scope>div', 'tile', 'pop'], ['stack', ':scope>span', 'tile', 'growx'],
  ['cloud', ':scope>span', 'cloud', 'pop'], ['heat', ':scope>i', 'cell', 'cell']];
var RV_PARTS = ['gb', 'gb2', 'gw', 'gd', 'mt'];
function rvTag(el, kind, ms) { el.setAttribute('data-rv', kind); el.style.setProperty('--di', Math.round(ms) + 'ms'); }
function arm(wc, o) {
  if ((o && o.reduce) || (REDUCE && REDUCE.matches) || !wc) return null;
  var steps = [], hero = false;
  Array.prototype.forEach.call(wc.children, function (ch) {
    var cl = ch.classList, s = null;
    if (cl.contains('k') || cl.contains('foot') || cl.contains('sp') || cl.contains('bgph') || cl.contains('mcr') || cl.contains('masc') || cl.contains('bmk')) s = cl.contains('k') ? {t: 'k'} : null;
    else if (cl.contains('big')) { var P = ch.children.length ? null : countParse(ch.textContent); s = P ? {t: 'cu', P: P} : {t: 'punch'}; hero = true; }
    /* the share card: its top (My 2026) is there from the start, its hero tile pops in and the number inside counts up */
    else if (cl.contains('sh')) { var nb = ch.querySelector('.shn'), P2 = nb && !nb.children.length ? countParse(nb.textContent) : null; s = P2 ? {t: 'cu', P: P2, num: nb} : {t: 'tile'}; hero = true; }
    else if (cl.contains('st')) s = {t: 'k'};
    else if (cl.contains('h')) s = {t: hero ? 'text' : 'head'};
    else if (cl.contains('q')) s = {t: 'type'};
    else if (cl.contains('split')) {
      var parts = Array.prototype.map.call(ch.querySelectorAll(':scope>div'), function (d) {
        var p = d.querySelector(':scope>p'), ss = [];
        if (p && !p.children.length) {
          p.innerHTML = sentences(p.textContent).map(function (x) { return '<span class="rv-s">' + x.replace(/&/g, '&amp;').replace(/</g, '&lt;') + '</span>'; }).join('');
          ss = Array.prototype.slice.call(p.children);
        } else if (p) ss = [p];
        return {d: d, ss: ss};
      });
      s = {t: 'roast', parts: parts.map(function (x) { return Math.max(1, x.ss.length); }), els: parts};
    } else {
      for (var i = 0; i < RV_LISTS.length && !s; i++) if (cl.contains(RV_LISTS[i][0])) {
        var L = RV_LISTS[i], items = Array.prototype.slice.call(ch.querySelectorAll(L[1]));
        if (items.length) s = {t: L[2] === 'cell' ? 'chart' : 'list', n: items.length, g: L[2], items: items, kind: L[3], own: L[4]};
      }
      if (!s) {
        var bits = ch.querySelectorAll('.' + RV_PARTS.join(',.')), n = 0, kinds = {};
        Array.prototype.forEach.call(bits, function (b) { var j = parseFloat(b.style.getPropertyValue('--j')) || 0; if (j + 1 > n) n = j + 1; RV_PARTS.forEach(function (k) { if (b.classList.contains(k)) kinds[k] = 1; }); });
        var gk = kinds.gb ? 'gb' : kinds.gw ? 'gw' : kinds.gb2 ? 'gb2' : kinds.gd ? 'gd' : 'mt';
        if (bits.length) s = {t: 'chart', n: Math.max(1, n), g: gk, bits: bits};
        else if (cl.contains('art') || ch.tagName.toLowerCase() === 'svg' || cl.contains('ph')) s = {t: cl.contains('art') && !ch.querySelector('.ph') ? 'art' : 'fade'};
        else s = {t: 'text'};
      }
    }
    if (s) { s.el = ch; steps.push(s); }
  });
  var T = plan(steps, o);
  if (!T) return null;
  var cus = [];
  steps.forEach(function (s, i) {
    var a = T.at[i], g = T.gap[i], el = s.el;
    if (s.t === 'k') return;
    if (s.t === 'cu') {
      if (s.num) { rvTag(el, 'pop', a); el = s.num; }
      rvTag(el, 'cu', a); el.classList.add('rv-cu'); rvOrigin(el);
      el.textContent = countText(s.P, 0); cus.push({el: el, P: s.P, at: a + 80, done: false});
    } else if (s.t === 'list' || (s.t === 'chart' && s.items)) {
      if (s.own) rvTag(el, s.own, a);
      s.items.forEach(function (it, j) {
        var t = a + (s.own ? 160 : 0) + j * g;
        rvTag(it, s.kind, t);
        var bar = it.querySelector(':scope>i');
        if (bar && cl2(el, 'colbars')) rvTag(bar, 'growh', t + 80);
        else if (bar && cl2(el, 'bars')) rvTag(bar, 'barw', t + 80);
      });
    } else if (s.t === 'chart') {
      rvTag(el, 'fade', a);
      Array.prototype.forEach.call(s.bits, function (b) {
        var k = RV_PARTS.filter(function (x) { return b.classList.contains(x); })[0], j = parseFloat(b.style.getPropertyValue('--j')) || 0;
        rvTag(b, {gb: 'gy', gb2: 'gx', gw: 'dot', gd: 'dot', mt: 'dot'}[k], a + 150 + j * rvGap(s.n, k));
      });
    } else if (s.t === 'roast') {
      var t = a;
      s.els.forEach(function (x) {
        rvTag(x.d, 'item', t);
        x.ss.forEach(function (sp, j) { rvTag(sp, 'sent', t + 180 + j * g); });
        t += 180 + Math.max(0, x.ss.length - 1) * g + 520;
      });
    } else if ((s.t === 'head' || s.t === 'punch') && o && o.gate) { rvTag(el, 'land', a); rvOrigin(el); }
    else rvTag(el, s.t === 'head' ? 'head' : s.t === 'punch' ? 'punch' : s.t === 'tile' ? 'pop' : s.t === 'type' ? 'type' : s.t === 'art' ? 'art' : s.t === 'fade' ? 'fade' : 'rise', a);
    if (s.t === 'art' || s.t === 'fade' || s.t === 'chart') Array.prototype.forEach.call(el.querySelectorAll('.ph .cap'), function (cp) { rvTag(cp, 'punch', a + 450); });
  });
  Array.prototype.forEach.call(wc.querySelectorAll('.ph img,.bgph img'), function (im) { rvTag(im, 'ken', 0); });
  wc.classList.add('rv', 'rv-hold');
  return new Reveal(wc, cus, Math.max(0, RV.START + T.end - RV.LAND));
}
function rvOrigin(el) { var al = getComputedStyle(el).textAlign; el.style.transformOrigin = (al === 'center' ? '50%' : al === 'right' || al === 'end' ? '100%' : '0') + ' 60%'; }
function cl2(el, c) { return el.classList.contains(c); }
/* one card's reveal: frozen until go(), hold(true) freezes it again (Pause), stop() ends it at the final state */
function Reveal(wc, cus, lead) { this.wc = wc; this.cus = cus; this.lead = lead; this.e = 0; this.live = false; this.paused = false; this.dead = false; this.raf = 0; }
Reveal.prototype.go = function () { if (this.dead || this.live) return; this.live = true; this.sync(); };
Reveal.prototype.hold = function (on) { if (this.dead) return; this.paused = !!on; this.sync(); };
Reveal.prototype.sync = function () {
  var run = this.live && !this.paused;
  this.wc.classList.toggle('rv-hold', !run);
  cancelAnimationFrame(this.raf); this.raf = 0;
  if (run && this.cus.some(function (x) { return !x.done; })) { this.last = performance.now(); this.tick(); }
};
Reveal.prototype.tick = function () {
  var R = this;
  R.raf = requestAnimationFrame(function (now) {
    if (R.dead || !R.live || R.paused) return;
    R.e += Math.max(0, now - R.last); R.last = now;
    if (R.step(R.e)) R.tick();
  });
};
/* the count-ups at e ms into the reveal; true while one is still counting */
Reveal.prototype.step = function (e) {
  var more = false;
  this.cus.forEach(function (x) {
    if (x.done) return;
    var p = (e - x.at) / RV.COUNT;
    if (p >= 1) { x.el.textContent = x.P.orig; x.el.classList.remove('rv-cu'); x.el.classList.add('rv-land'); x.done = true; return; }
    more = true; if (p > 0) x.el.textContent = countText(x.P, p);
  });
  return more;
};
Reveal.prototype.stop = function () {
  if (this.dead) return; this.dead = true; cancelAnimationFrame(this.raf);
  this.cus.forEach(function (x) { x.el.textContent = x.P.orig; x.el.classList.remove('rv-cu'); });
  this.wc.classList.remove('rv', 'rv-hold');
};

/* the next card's pictures (memes, GIFs, photos), fetched while this one holds, so it doesn't arrive empty */
function preload(c) {
  if (!c || !c.html || c._pre) return; c._pre = 1;
  c.html.replace(/<img[^>]*\ssrc="([^"]+)"/g, function (_, u) { var im = new Image(); im.decoding = 'async'; im.src = u.replace(/&amp;/g, '&'); return ''; });
}

/* ---------- PNG export: one at a time, from an off-screen 360x640 node, at x3 ---------- */
/* the fonts to embed, per set of font families a card uses: html-to-image embeds only the families in the node it's
   given, so one cache for every card would leave a card in another look (or with another font) in a fallback font */
var fontCSS = {}, queue = Promise.resolve();
function usedFonts(node) {
  var s = {};
  (function walk(n) { String(getComputedStyle(n).fontFamily || '').split(',').forEach(function (f) { s[f.trim().replace(/["']/g, '')] = 1; }); Array.prototype.forEach.call(n.children, walk); })(node);
  return Object.keys(s).sort().join('|');
}
function imagesReady(node) {
  return Promise.all(Array.prototype.map.call(node.querySelectorAll('img'), function (im) {
    return im.complete ? null : new Promise(function (ok) { im.onload = im.onerror = ok; });
  }));
}
/* the wide share card (1200x630, for X and link previews): the share card's own pieces in two columns, in the same
   look: on the left its top (My 2026, type, handle), the zinger, any note, the strip and the footer (site address, mark,
   "Unofficial fan project"); on the right the hero tile and the tiles. Made only as a file. */
var WIDE = {w: 400, h: 210};
function widen(gal) {
  var wc = gal.querySelector('.wc.sc'); if (!wc) return false;
  var l = document.createElement('div'), r = document.createElement('div');
  l.className = 'scl'; r.className = 'scr';
  Array.prototype.slice.call(wc.children).forEach(function (ch) {
    if (ch.classList.contains('sh') || ch.classList.contains('sg')) r.appendChild(ch); else l.appendChild(ch);
  });
  wc.appendChild(l); wc.appendChild(r);
  wc.classList.add('scw'); gal.querySelector('.awc').classList.add('aww');
  return true;
}
function cardFile(c, name, wide) {
  var job = queue.then(function () {
    var host = document.getElementById('aw-export');
    if (!host) { host = document.createElement('div'); host.id = 'aw-export'; host.setAttribute('aria-hidden', 'true'); document.body.appendChild(host); }
    host.innerHTML = wrap(c);
    var W = wide ? WIDE.w : 360, H = wide ? WIDE.h : 640;
    host.style.width = W + 'px'; host.style.height = H + 'px';
    if (wide && !widen(host.firstChild)) { host.innerHTML = ''; throw new Error('no share card'); }
    var node = host.firstChild;
    return imagesReady(node).then(function () {
      var key = usedFonts(node);
      return fontCSS[key] || (fontCSS[key] = root.htmlToImage.getFontEmbedCSS(node));
    }).then(function (css) {
      var bg = getComputedStyle(node.querySelector('.wc')).backgroundColor;
      return root.htmlToImage.toBlob(node, {width: W, height: H, pixelRatio: 3, fontEmbedCSS: css, backgroundColor: bg, cacheBust: false});
    }).then(function (blob) { host.innerHTML = ''; if (!blob) throw new Error('no image'); return new File([blob], name, {type: 'image/png'}); });
  });
  queue = job.catch(function () {});
  return job;
}

/* ---------- save all as a .zip (stored: PNGs are already compressed) ---------- */
var CRC = (function () { var t = new Uint32Array(256); for (var n = 0; n < 256; n++) { var c = n; for (var k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();
function crc32(b) { var c = 0xFFFFFFFF; for (var i = 0; i < b.length; i++) c = CRC[(c ^ b[i]) & 0xFF] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; }
function zip(files) {
  var parts = [], central = [], off = 0, enc = new TextEncoder();
  files.forEach(function (f) {
    var nm = enc.encode(f.name), crc = crc32(f.data), h = new DataView(new ArrayBuffer(30));
    h.setUint32(0, 0x04034b50, true); h.setUint16(4, 20, true); h.setUint32(14, crc, true);
    h.setUint32(18, f.data.length, true); h.setUint32(22, f.data.length, true); h.setUint16(26, nm.length, true);
    parts.push(h.buffer, nm, f.data);
    var c = new DataView(new ArrayBuffer(46));
    c.setUint32(0, 0x02014b50, true); c.setUint16(4, 20, true); c.setUint16(6, 20, true); c.setUint32(16, crc, true);
    c.setUint32(20, f.data.length, true); c.setUint32(24, f.data.length, true); c.setUint16(28, nm.length, true); c.setUint32(42, off, true);
    central.push(c.buffer, nm);
    off += 30 + nm.length + f.data.length;
  });
  var size = central.reduce(function (a, b) { return a + b.byteLength; }, 0), e = new DataView(new ArrayBuffer(22));
  e.setUint32(0, 0x06054b50, true); e.setUint16(8, files.length, true); e.setUint16(10, files.length, true); e.setUint32(12, size, true); e.setUint32(16, off, true);
  return new Blob(parts.concat(central, [e.buffer]), {type: 'application/zip'});
}
function download(blob, name) {
  var u = URL.createObjectURL(blob), a = document.createElement('a');
  a.href = u; a.download = name; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(function () { URL.revokeObjectURL(u); }, 5000);
}

/* ---------- start ---------- */
function start(p, cfg) {
  var S = p ? expandHeat(p.s || {}) : {}, L = p ? p.l || {} : {};
  STATE.year = /^\d{4}$/.test(String(cfg.year || S.year)) ? String(cfg.year || S.year) : '';
  var q = new URLSearchParams(location.search).get('look');
  STATE.look = IDS.indexOf(q) > -1 ? q : IDS.indexOf(cfg.look) > -1 ? cfg.look : 'glow';
  STATE.marks = cfg.marks && typeof cfg.marks === 'object' ? cfg.marks : null;
  if (cfg.fontCSS && typeof cfg.fontCSS === 'string') addCSS(cfg.fontCSS);
  /* p.q = 1: the quick edition (no export yet): words only, no stats; p.q = 2: the chat-list edition (chat list counts; p.src 'claude' or 'chatgpt') */
  var live = cfg.built || root.AgentsWrapped.build(S, L, {media: cfg.media || {}, quick: !!p && p.q === 1, list: !!p && p.q === 2, src: p && p.src}), byK = {};
  live.forEach(function (c) { byK[c.k] = c; });
  var list;
  if (cfg.pngs && cfg.pngs.length) {
    /* local page: the build's card list; a card the live data can't draw keeps its PNG in every style */
    list = cfg.pngs.map(function (x) { return {f: x.f, k: x.k, t: x.t, html: byK[x.k] ? byK[x.k].html : null}; });
  } else {
    list = live.map(function (c, i) { return {f: ('0' + (i + 1)).slice(-2) + '-' + c.k + '.png', k: c.k, t: c.t, html: c.html}; });
  }
  if (!list.length) return null;
  var png = cfg.pngLook || null, prefix = cfg.prefix || 'agents-wrapped' + (STATE.year ? '-' + STATE.year : '');
  var isLive = function (c) { return !!c.html && STATE.look !== png; };
  var keys = list.map(function (c) { return c.k; }), at = cfg.startKey ? keys.indexOf(cfg.startKey) : -1;
  var storyEl = null;
  var V = root.awViewer({
    cards: list, meta: cfg.meta || '', video: cfg.video || '', year: STATE.year, prefix: prefix, zip: cfg.zip, footer: cfg.footer, noHash: cfg.noHash,
    onCard: cfg.onCard, onPause: cfg.onPause, onView: cfg.onView, onEnd: cfg.onEnd, makeVideo: cfg.makeVideo,
    cut: cfg.cut || null, hold: cfg.hold ? function (c) { return cfg.hold(c.k); } : null, start: at > -1 ? at : 0,
    gate: !!cfg.gate, sound: cfg.sound, onStart: cfg.onStart, onReplay: cfg.onReplay, makeUrl: cfg.makeUrl, preload: preload,
    looks: LOOKS, look: function () { return STATE.look; },
    setLook: function (id) {
      if (IDS.indexOf(id) < 0) return;
      STATE.look = id;
      try { var u = new URL(location.href); if (id === (cfg.look || 'glow')) u.searchParams.delete('look'); else u.searchParams.set('look', id); history.replaceState(null, '', u.pathname + u.search + u.hash); } catch (e) { /* file:// pages can't change their URL */ }
    },
    live: isLive,
    /* st = {wait: behind the Start screen (the reveal waits for reveal('play')), still: paused or ended (no reveal), look:
       only the look changed} */
    mount: function (el, c, dir, st) { storyEl = el; return swap(el, c, dir, st); },
    reveal: function (a) { var R = storyEl && storyEl._rv; if (R) { if (a === 'end') { R.stop(); storyEl._rv = null; } else if (a === 'play') R.go(); else R.hold(a === 'pause'); } },
    lead: function (c) { return c._lead || 0; },
    thumb: function (c) { return '<div class="lvbox" data-th="' + c.k + '"></div>'; },
    painted: function (grid) {
      Array.prototype.forEach.call(grid.querySelectorAll('[data-th]'), function (el) {
        var c = list.filter(function (x) { return x.k === el.dataset.th; })[0]; if (c) place(el, c, false);
      });
    },
    file: function (c, name) { return cardFile(c, name); },
    wide: function (c, name) { return cardFile(c, name, true); },
    saveAll: function (toast, fetchPng) {
      if (STATE.look === png && cfg.zip) { var a = document.createElement('a'); a.href = cfg.zip; a.download = cfg.zip; document.body.appendChild(a); a.click(); a.remove(); return; }
      var out = [], i = 0;
      toast('Making ' + list.length + ' images…');
      (function next() {
        if (i >= list.length) {
          var done = function () { download(zip(out), prefix + '-' + STATE.look + '-cards.zip'); toast('Saved ' + prefix + '-' + STATE.look + '-cards.zip'); };
          /* plus the wide share card (1200x630), when there is a live share card */
          var sc = list.filter(function (x) { return x.k === 'summary' && x.html; })[0]; if (!sc) return done();
          return cardFile(sc, 'summary-1200x630.png', true).then(function (f) { return f.arrayBuffer(); })
            .then(function (buf) { out.push({name: prefix + '/summary-1200x630.png', data: new Uint8Array(buf)}); done(); }, done);
        }
        var c = list[i++];
        (isLive(c) ? cardFile(c, c.f) : fetchPng(c)).then(function (f) { return f.arrayBuffer(); }).then(function (buf) {
          out.push({name: prefix + '/' + c.f, data: new Uint8Array(buf)}); if (i % 5 === 0) toast(i + ' of ' + list.length + '…'); next();
        }).catch(function (e) { if (root.console) console.warn('save all:', e); toast('Could not make card ' + i + '. Try again.'); });
      })();
    }
  });
  return V;
}

root.AWLive = {start: start, expandHeat: expandHeat, manifestMedia: manifestMedia, addCSS: addCSS, LOOKS: LOOKS, withMark: withMark, widen: widen,
  reveal: {RV: RV, parse: countParse, text: countText, sentences: sentences, plan: plan, arm: arm, still: place}};
})(typeof window !== 'undefined' ? window : this);
