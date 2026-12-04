/* Agents Wrapped: live cards for the viewer (templates/viewer.html), shared by the local page (scripts/build.py)
   and the web edition (web/app.js). Draws the cards in the page with cards.js / cards.css in any style, switches
   styles from the chips, and makes 1080x1920 PNGs on Save with html-to-image (vendored, MIT).
   AWLive.start(payload, cfg): payload = {s: stats, l: llm} (heat may be compact, as in a link), or null with
   cfg.built = the cards cards.js already made (the local page: no stats in the folder, only the finished cards);
   cfg = {media, built, fontCSS, look, pngLook, pngs: [{f,k,t}], meta, year, prefix, video, zip, footer, noHash,
   onCard, onPause, onView, onEnd, makeVideo, and the web edition's story: cut, hold (by card key), gate, sound, onStart,
   onReplay, makeUrl, startKey (passed through to the viewer; makeVideo = web/video.js AWVideo.make)}
   The story's card change keeps the outgoing card up while the incoming one is drawn, then sweeps the incoming card's
   accent colour across and reveals it right behind (swap); reduced motion: a plain cut. */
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

var STATE = {look: 'glow', year: ''};
function wrap(c) { return '<div class="gal" data-look="' + STATE.look + '" style="--aw-year:&quot;' + STATE.year + '&quot;"><div class="awc">' + c.html + '</div></div>'; }
/* a live card scaled to fill el (the card is 360x640 CSS px inside); every layer in el scales the same */
function fitter(el) {
  var fit = function () { var k = 'scale(' + (el.clientWidth / 360) + ')'; Array.prototype.forEach.call(el.querySelectorAll('.lv'), function (lv) { lv.style.transform = k; }); };
  fit(); if (root.ResizeObserver) { if (el._ro) el._ro.disconnect(); el._ro = new ResizeObserver(fit); el._ro.observe(el); }
}
function prep(wc, animate) { if (wc) { Array.prototype.forEach.call(wc.children, function (ch, i) { ch.style.setProperty('--i', i); }); if (animate) wc.classList.add('go'); } return wc; }
function place(el, c, animate) {
  clearTimeout(el._sw); el._sw = null; el._tok = null;
  el.innerHTML = '<div class="lv">' + wrap(c) + '</div>';
  fitter(el);
  return prep(el.firstChild.querySelector('.wc'), animate);
}
/* the story's change of card: dir 1 forward (the sweep rises from the bottom, like Glow's ripples), -1 back (from the
   top), 0 at once. The outgoing card stays up until the incoming card is laid out and painted (two frames), then the
   incoming card's accent sweeps across and the card follows it in; the outgoing card goes once it's covered. */
function rgb(c) { var m = /rgba?\((\d+),\s*(\d+),\s*(\d+)/.exec(c || ''); return m ? [+m[1], +m[2], +m[3]] : null; }
var REDUCE = root.matchMedia ? root.matchMedia('(prefers-reduced-motion: reduce)') : null;
function swap(el, c, dir) {
  var olds = el.querySelectorAll('.lv');
  if (!dir || !olds.length || (REDUCE && REDUCE.matches)) return place(el, c, true);
  /* a sweep still running: finish it now, keep its card as the outgoing one */
  clearTimeout(el._sw);
  Array.prototype.forEach.call(el.querySelectorAll('.lv-sweep'), function (x) { x.remove(); });
  var keep = olds[olds.length - 1];
  Array.prototype.forEach.call(olds, function (x) { if (x !== keep) x.remove(); });
  keep.classList.remove('lv-in', 'run');
  var lv = document.createElement('div'); lv.className = 'lv lv-in'; lv.innerHTML = wrap(c);
  var sw = document.createElement('div'); sw.className = 'lv-sweep';
  var at = dir < 0 ? '0%' : '100%';
  lv.style.setProperty('--sy', at); sw.style.setProperty('--sy', at);
  el.appendChild(sw); el.appendChild(lv); fitter(el);
  var wc = prep(lv.querySelector('.wc'), false), cs = wc ? getComputedStyle(wc) : null;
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
    sw.classList.add('run'); lv.classList.add('run'); if (wc) wc.classList.add('go');
    el._sw = setTimeout(function () {
      if (el._tok !== token) return;
      keep.remove(); sw.remove(); lv.classList.remove('lv-in', 'run'); el._sw = null;
    }, 720);
  }); });
  return wc;
}
/* the next card's pictures (memes, GIFs, photos), fetched while this one holds, so it doesn't arrive empty */
function preload(c) {
  if (!c || !c.html || c._pre) return; c._pre = 1;
  c.html.replace(/<img[^>]*\ssrc="([^"]+)"/g, function (_, u) { var im = new Image(); im.decoding = 'async'; im.src = u.replace(/&amp;/g, '&'); return ''; });
}

/* ---------- PNG export: one at a time, from an off-screen 360x640 node, at x3 ---------- */
var fontCSS = null, queue = Promise.resolve();
function imagesReady(node) {
  return Promise.all(Array.prototype.map.call(node.querySelectorAll('img'), function (im) {
    return im.complete ? null : new Promise(function (ok) { im.onload = im.onerror = ok; });
  }));
}
function cardFile(c, name) {
  var job = queue.then(function () {
    var host = document.getElementById('aw-export');
    if (!host) { host = document.createElement('div'); host.id = 'aw-export'; host.setAttribute('aria-hidden', 'true'); document.body.appendChild(host); }
    host.innerHTML = wrap(c);
    var node = host.firstChild;
    return imagesReady(node).then(function () {
      return fontCSS || (fontCSS = root.htmlToImage.getFontEmbedCSS(node));
    }).then(function (css) {
      var bg = getComputedStyle(node.querySelector('.wc')).backgroundColor;
      return root.htmlToImage.toBlob(node, {width: 360, height: 640, pixelRatio: 3, fontEmbedCSS: css, backgroundColor: bg, cacheBust: false});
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
    mount: function (el, c, dir) { return swap(el, c, dir); },
    thumb: function (c) { return '<div class="lvbox" data-th="' + c.k + '"></div>'; },
    painted: function (grid) {
      Array.prototype.forEach.call(grid.querySelectorAll('[data-th]'), function (el) {
        var c = list.filter(function (x) { return x.k === el.dataset.th; })[0]; if (c) place(el, c, false);
      });
    },
    file: function (c, name) { return cardFile(c, name); },
    saveAll: function (toast, fetchPng) {
      if (STATE.look === png && cfg.zip) { var a = document.createElement('a'); a.href = cfg.zip; a.download = cfg.zip; document.body.appendChild(a); a.click(); a.remove(); return; }
      var out = [], i = 0;
      toast('Making ' + list.length + ' images…');
      (function next() {
        if (i >= list.length) { download(zip(out), prefix + '-' + STATE.look + '-cards.zip'); toast('Saved ' + prefix + '-' + STATE.look + '-cards.zip'); return; }
        var c = list[i++];
        (isLive(c) ? cardFile(c, c.f) : fetchPng(c)).then(function (f) { return f.arrayBuffer(); }).then(function (buf) {
          out.push({name: prefix + '/' + c.f, data: new Uint8Array(buf)}); if (i % 5 === 0) toast(i + ' of ' + list.length + '…'); next();
        }).catch(function (e) { if (root.console) console.warn('save all:', e); toast('Could not make card ' + i + '. Try again.'); });
      })();
    }
  });
  return V;
}

root.AWLive = {start: start, expandHeat: expandHeat, manifestMedia: manifestMedia, addCSS: addCSS, LOOKS: LOOKS};
})(typeof window !== 'undefined' ? window : this);
