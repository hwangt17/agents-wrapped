/* Agents Wrapped, web edition. Reads the stats from the link's #v1.<data> (never sent to any server) or from a
   dropped my-agents-wrapped.json, then opens the shared viewer with live cards (templates/live.js).
   ?card=<key> starts the story at that card, ?look=<id> in that look (live.js). Music: web/sound.js. Save video: web/video.js.
   The story: the cut Save video makes (AWVideo.pick) with its hold table (AWVideo.hold), held on the first card behind a
   Start screen ("Play with sound" / "Play silently") until a tap, which starts the music inside it; it ends on its last
   card with Share card, Replay and Make yours (templates/viewer.html).
   AI-picked songs: the link's l.songs is cleaned here (AWSound.cleanSongs: an allowlist, bad entries dropped) and looked
   up as soon as the link is read, before any tap (AWSound.resolve); only song titles and artists go to Apple.
   window.AWApp.example({card, look, sound}) opens the example without a reload, so a tap on the landing page can
   start the music (web/landing.js); the URL still says #example, and Back returns to the landing page. */
(function () {
'use strict';
var MAX_LINK = 200000, MAX_JSON = 2000000;
var $ = function (id) { return document.getElementById(id); };

/* ---------- decode ---------- */
function b64urlBytes(s) {
  s = s.replace(/-/g, '+').replace(/_/g, '/'); while (s.length % 4) s += '=';
  var bin = atob(s), out = new Uint8Array(bin.length);
  for (var i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}
function inflate(bytes) {
  var reader = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader(), parts = [], n = 0;
  return (function pump() {
    return reader.read().then(function (r) {
      if (r.done) { var all = new Uint8Array(n), o = 0; parts.forEach(function (p) { all.set(p, o); o += p.length; }); return new TextDecoder().decode(all); }
      n += r.value.length; if (n > MAX_JSON) { reader.cancel(); throw new Error('too big'); }
      parts.push(r.value); return pump();
    });
  })();
}
function decodeLink(data) {
  if (data.length > MAX_LINK || !/^[A-Za-z0-9_-]+$/.test(data)) return Promise.reject(new Error('bad link'));
  /* any bad byte, a cut-off stream or bad JSON ends in the same "looks cut off" message */
  return Promise.resolve(data).then(b64urlBytes).then(inflate).then(JSON.parse);
}
function deflateToLink(obj) {
  var bytes = new TextEncoder().encode(JSON.stringify(obj));
  return new Response(new Blob([bytes]).stream().pipeThrough(new CompressionStream('deflate-raw'))).arrayBuffer().then(function (buf) {
    var b = new Uint8Array(buf), s = ''; for (var i = 0; i < b.length; i++) s += String.fromCharCode(b[i]);
    return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  });
}
/* q: none = full (export), 1 = quick (no stats), 2 = chat-list edition (chat list counts). src (q:2): where the list came from;
   none = 'claude' (older links), anything off the list is rejected */
var SRC = {claude: 'from your Claude.ai chat list', chatgpt: 'from your recent ChatGPT history'};
function valid(p) { return p && p.v === 1 && (p.q == null || p.q === 1 || p.q === 2) && (p.src == null || (typeof p.src === 'string' && Object.prototype.hasOwnProperty.call(SRC, p.src))) && p.s && typeof p.s === 'object' && !Array.isArray(p.s) && (p.l == null || (typeof p.l === 'object' && !Array.isArray(p.l))); }

/* fonts: the Google Fonts CSS, put in the page as a <style> so the PNG export can read and embed the rules */
function loadFonts() {
  var F = (window.AW_MEDIA || {}).fonts;
  if (!F || !F.css) return Promise.resolve();
  return fetch(F.css).then(function (r) { return r.text(); }).then(function (css) {
    var keep = F.subsets || ['latin'], out = [];
    css.replace(/\/\*\s*([a-z-]+)\s*\*\/\s*(@font-face\s*\{[^}]*\})/g, function (_, sub, block) { if (keep.indexOf(sub) > -1) out.push(block); return ''; });
    window.AWLive.addCSS(out.join('\n') + "\n@font-face{font-family:Impact;src:local('Impact')}");
    return document.fonts && document.fonts.ready;
  }).catch(function (e) { console.warn('fonts:', e); });
}

function show(mode, msg) {
  document.body.className = mode;
  if (msg) { $('aw-error').textContent = msg; $('aw-error').hidden = false; }
}
/* l.songs: allowlisted and checked, then looked up right away (the page is still loading fonts), so the first tap can
   play the picked song; anything wrong with it is dropped, it never breaks a link */
function songsOf(p) {
  var S = window.AWSound, raw = p && p.l && typeof p.l === 'object' && Object.prototype.hasOwnProperty.call(p.l, 'songs') ? p.l.songs : null;
  var list = S && S.cleanSongs ? S.cleanSongs(raw) : [];
  if (p && p.l && typeof p.l === 'object') { if (list.length) p.l.songs = list; else delete p.l.songs; } /* only the clean list stays */
  if (list.length && S.ok()) S.resolve(list);
  return list;
}
function read(p) {
  if (!valid(p)) throw new Error('not an Agents Wrapped file');
  songsOf(p);
  return p;
}
function open(p) {
  if (!valid(p)) throw new Error('not an Agents Wrapped file');
  var S = p.s, r = S.range || {}, year = /^\d{4}$/.test(String(S.year)) ? String(S.year) : '';
  var tools = (Array.isArray(S.tools) ? S.tools : []).filter(function (t) { return typeof t === 'string'; });
  var ds = function (s) { var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s || ''); return m ? +m[3] + ' ' + 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ')[+m[2] - 1] : ''; };
  show('wrapped');
  var A = window.AWSound, music = !!(A && A.ok()), snd = music ? A.hooks() : {}, Vid = window.AWVideo;
  var on = music && A.state().on; /* the landing page's tap already started the music: no Start screen */
  var q = new URLSearchParams(location.search), want = q.get('card');
  if (want) { q.delete('card'); try { history.replaceState(null, '', location.pathname + (q.toString() ? '?' + q : '') + location.hash); } catch (e) { /* file:// */ } }
  var V = window.AWLive.start(p, {
    media: window.AWLive.manifestMedia(window.AW_MEDIA), look: 'glow', noHash: true,
    marks: window.AW_MARKS || null, /* the brand looks' company marks (web/brand/marks.json) */
    onCard: snd.onCard, onPause: snd.onPause, onView: snd.onView, onEnd: snd.onEnd,
    makeVideo: Vid && Vid.ok() ? Vid.make : null, /* Save video (web/video.js) */
    /* the story: Save video's cut and hold table, so both show the same cards in the same order */
    cut: Vid ? function (keys) { return Vid.pick(keys); } : null, hold: Vid ? Vid.hold : null, startKey: want || '',
    gate: !on, sound: music,
    onStart: function (withSound, c) { if (!A) return; if (withSound) A.unlock(c.k); else A.silent(); }, /* inside the Start tap */
    onReplay: function (c) { if (A && A.state().on) A.unlock(c.k); }, /* inside the Replay tap: the song starts over */
    makeUrl: './?pick=1', /* the landing page's picker, like the header's Make yours */
    meta: p.q === 1 ? (p.l && p.l.via === 'answers' ? 'Quick edition · from your answers' : p.l && p.l.app === 'grok' ? 'Quick edition · from what Grok remembers' : 'Quick edition · attach your export for the full stats') : p.q === 2 ? 'Chat-list edition · ' + SRC[p.src || 'claude'] : [r.from && r.to ? ds(r.from) + ' – ' + ds(r.to) + ' ' + year : year, tools.join(', ')].filter(Boolean).join(' · '),
    footer: 'Made with Agents Wrapped, an unofficial fan project. Your stats live only in this link: there’s no server, nothing was sent to us. Fonts, GIFs and song previews load from Google, GIPHY and Apple.'
  });
  if (!V) { show('landing', 'That link has no cards in it.'); return; }
  var n = document.querySelectorAll('#grid .tile').length;
  $('meta').textContent += ($('meta').textContent ? ' · ' : '') + n + ' cards';
  if (music) { A.attach({gated: !on}); if (!on && V.card) A.prime(V.card().k); } /* load the first song before the Start tap */
  var mk = $('aw-make'), hd = document.querySelector('#vw .htools') || document.querySelector('header'); /* back to the landing page's picker */
  if (mk && hd) { hd.appendChild(mk); mk.hidden = false; }
}

function start() {
  $('aw-copy').onclick = function () {
    var t = $('aw-prompt').textContent;
    (navigator.clipboard ? navigator.clipboard.writeText(t) : Promise.reject()).then(function () { $('aw-copy').textContent = 'Copied'; setTimeout(function () { $('aw-copy').textContent = 'Copy'; }, 1800); })
      .catch(function () { var r = document.createRange(); r.selectNodeContents($('aw-prompt')); var s = getSelection(); s.removeAllRanges(); s.addRange(r); });
  };
  var drop = $('aw-drop'), input = $('aw-file'), fonts = loadFonts();
  var take = function (file) {
    if (!file) return; if (file.size > MAX_JSON) { show('landing', 'That file is too big to be an Agents Wrapped file.'); return; }
    file.text().then(JSON.parse).then(read).then(function (p) {
      return fonts.then(function () { open(p); }).then(function () { return deflateToLink(p); })
        .then(function (d) { history.replaceState(null, '', location.pathname + location.search + '#v1.' + d); });
    }).catch(function (e) { console.warn(e); show('landing', 'That file isn’t an Agents Wrapped file (my-agents-wrapped.json).'); });
  };
  input.onchange = function () { take(input.files[0]); };
  drop.addEventListener('dragover', function (e) { e.preventDefault(); drop.classList.add('on'); });
  drop.addEventListener('dragleave', function () { drop.classList.remove('on'); });
  drop.addEventListener('drop', function (e) { e.preventDefault(); drop.classList.remove('on'); take(e.dataTransfer.files[0]); });
  window.addEventListener('hashchange', function () { location.reload(); });
  window.AWApp = {
    example: function (o) {
      o = o || {};
      if (document.body.className === 'wrapped') return Promise.resolve(); /* already open (a double tap) */
      if (o.sound && window.AWSound) window.AWSound.unlock(o.card || 'cover'); /* inside the tap */
      var q = new URLSearchParams();
      if (o.look && o.look !== 'glow') q.set('look', o.look);
      if (o.card) q.set('card', o.card);
      history.pushState(null, '', location.pathname + (q.toString() ? '?' + q : '') + '#example');
      window.addEventListener('popstate', function () { location.reload(); }); /* Back: the landing page again */
      window.scrollTo(0, 0);
      return fetch('sample.json').then(function (r) { return r.json(); }).then(read).then(function (p) { return fonts.then(function () { open(p); }); })
        .catch(function (e) { console.warn(e); show('landing', 'Could not load the example.'); });
    }
  };
  var h = location.hash || '';
  if (h.indexOf('#v1.') === 0) {
    decodeLink(h.slice(4)).then(read).then(function (p) { return fonts.then(function () { open(p); }); })
      .catch(function (e) { console.warn('link:', e); show('landing', 'That link looks cut off or broken. Ask the chat for the my-agents-wrapped.json file and drop it below.'); });
  } else if (h === '#example') {
    fetch('sample.json').then(function (r) { return r.json(); }).then(read).then(function (p) { return fonts.then(function () { open(p); }); })
      .catch(function (e) { console.warn(e); show('landing', 'Could not load the example.'); });
  } else show('landing');
}
function canInflate() { try { new DecompressionStream('deflate-raw'); return true; } catch (e) { return false; } }
if (!window.DecompressionStream || !canInflate()) { document.addEventListener('DOMContentLoaded', function () { show('landing', 'This browser is too old to open the cards. Try a current Chrome, Safari, Firefox or Edge.'); }); return; }
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
