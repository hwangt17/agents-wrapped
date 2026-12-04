/* Agents Wrapped, web edition: the music for the story, like the local reel's four song chapters.
   Songs are iTunes 30-second previews; they stream straight from Apple in one <audio> element, nothing is rehosted.
   Each card's act picks its chapter (media/manifest.json songs.acts); a chapter change dips the old song out and the
   new one in, and a chapter longer than its preview goes round again from its start point.
   The fixed songs: the four that scripts/build_web.py looked up (window.AW_MEDIA.songs). AI-picked songs: a link may
   carry l.songs, up to 4 {part: open|stack|habits|end, title, artist}; cleanSongs() keeps only that, resolve() looks each
   one up on the iTunes Search API at view time (only the title and artist go to Apple, nothing else) and, when the
   artist and title match (match()), that preview replaces the chapter's fixed song. No match, or no network: the fixed
   song plays. A song that resolves after the music started takes over at its next chapter. Save video (web/video.js)
   reads the same live map (chapters()).
   Browsers only allow sound after a tap, so:
     AWSound.unlock(cardKey)  call inside a tap: turns the sound on and starts that card's song right away
     AWSound.silent()         the story started without sound: the mute button then offers it
     AWSound.prime(cardKey)   before the tap: load that card's song, so the tap plays at once
     AWSound.hooks()          {onCard, onPause, onView, onEnd} for AWLive.start (templates/viewer.html calls them)
     AWSound.attach(o)        after the viewer opens: a mute button, and "Play with sound" when a play() was refused;
                              o.gated: the viewer's Start screen is up (it has its own sound choice)
   iOS ignores volume changes, so there the dips and the ending fade are cuts and mute uses .muted.
   In node (tests/test_web.py) only the pure parts load: norm, cleanSongs, match, searchUrl. */
(function (root) {
'use strict';
var PARTS = ['open', 'stack', 'habits', 'end'];
var SEARCH = 'https://itunes.apple.com/search?media=music&entity=song&limit=10&term=';
var AUDIO_HOST = 'https://audio-ssl.itunes.apple.com/'; /* the only place previews may stream from (the page's CSP says so too) */
var MAXLEN = 120;

/* ---------- pure: the l.songs allowlist and the matcher ---------- */
/* case-, accent- and punctuation-insensitive; letters of any script stay (an all-Hangul title must not become "") */
function norm(s) {
  return String(s == null ? '' : s).normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '');
}
function str(v) {
  if (typeof v !== 'string') return null;
  v = v.replace(/[\u0000-\u001f\u007f]+/g, ' ').replace(/\s+/g, ' ').trim();
  return v && v.length <= MAXLEN && norm(v) ? v : null;
}
/* l.songs -> [{part, title, artist}]: at most 4, one per part, the first wins; anything else is dropped, never fatal */
function cleanSongs(v) {
  var out = [], seen = {};
  if (!Array.isArray(v)) return out;
  for (var i = 0; i < v.length && i < 16 && out.length < 4; i++) {
    var x = v[i];
    if (!x || typeof x !== 'object' || Array.isArray(x)) continue;
    var part = Object.prototype.hasOwnProperty.call(x, 'part') ? x.part : null;
    if (typeof part !== 'string' || PARTS.indexOf(part) < 0 || seen[part]) continue;
    var title = str(Object.prototype.hasOwnProperty.call(x, 'title') ? x.title : null);
    var artist = str(Object.prototype.hasOwnProperty.call(x, 'artist') ? x.artist : null);
    if (!title || !artist) continue;
    seen[part] = 1;
    out.push({part: part, title: title, artist: artist});
  }
  return out;
}
function searchUrl(song) { return SEARCH + encodeURIComponent(song.title + ' ' + song.artist); }
/* the iTunes result to use for want = {title, artist}, or null: like scripts/build_web.py songs(), the artist must match
   and so must the title, the exact title first, then a title that starts with it (not a remix, live take, karaoke or
   instrumental); only previews on Apple's audio host */
function match(results, want) {
  var wt = norm(want && want.title), wa = norm(want && want.artist);
  if (!wt || !wa || !Array.isArray(results)) return null;
  var ok = results.filter(function (x) {
    return x && typeof x.previewUrl === 'string' && x.previewUrl.indexOf(AUDIO_HOST) === 0 && norm(x.artistName).indexOf(wa) > -1;
  });
  var exact = ok.filter(function (x) { return norm(x.trackName) === wt; });
  var near = ok.filter(function (x) { return norm(x.trackName).indexOf(wt) === 0 && !/remix|live|karaoke|instrumental/i.test(String(x.trackName || '')); });
  return exact[0] || near[0] || null;
}

var PURE = {norm: norm, cleanSongs: cleanSongs, match: match, searchUrl: searchUrl, PARTS: PARTS, SEARCH: SEARCH, AUDIO_HOST: AUDIO_HOST};
if (typeof module === 'object' && module.exports) { module.exports = PURE; return; }

/* ---------- the player ---------- */
var SONGS = (root.AW_MEDIA || {}).songs || {}, ACTS = SONGS.acts || {}, CH = {};
Object.keys(SONGS.chapters || {}).forEach(function (k) { CH[k] = SONGS.chapters[k]; }); /* the live map: fixed songs, then AI-picked ones */
var el = null, on = false, wanted = false, started = false, gated = false, muted = false, curKey = 'cover', playing = null, playingUrl = '';
var view = 'story', userPaused = false, ended = false, timer = null, fadeId = 0, tail = null, pending = Promise.resolve();
var VOL = 0.85; /* same level as the video reel */
var TAIL = 8000, TAIL_FADE = 2500; /* the ending: the song plays on about 8 s under the last card, then fades out */

function ok() { return Object.keys(CH).length > 0; }
function actOf(k) {
  var C = (root.AgentsWrapped || {}).CARDS || [];
  for (var i = 0; i < C.length; i++) if (C[i][0] === k) return C[i][1];
  return '';
}
function chapterOf(k) { return ACTS[actOf(k)] || 'end'; }
function chapters() { return CH; }
function audio() {
  if (el) return el;
  el = document.createElement('audio');
  el.id = 'aw-music'; el.preload = 'auto'; el.setAttribute('playsinline', '');
  /* a chapter longer than its 30-second clip goes round again from the song's start point */
  el.addEventListener('ended', function () {
    var s = CH[playing];
    if (!on || !s || ended || userPaused || view !== 'story') return;
    try { el.currentTime = +s.offset || 0; } catch (e) {}
    play();
  });
  el.addEventListener('error', function () { console.warn('music: could not load', el.currentSrc); });
  document.body.appendChild(el);
  return el;
}
/* every play() goes through here: if the browser refuses it, the sound is off again and "Play with sound" comes back */
function play() {
  var pr = el.play();
  if (pr && pr.catch) pr.catch(function (e) {
    if (e && e.name === 'AbortError') return; /* a newer src or pause() took over: not a refusal */
    console.warn('music:', e && e.name);
    on = false; playing = null; playingUrl = '';
    showButtons();
  });
}
function fade(to, ms, then) {
  var id = ++fadeId, from = el.volume, t0 = performance.now();
  (function step(now) {
    if (id !== fadeId) return;
    var p = Math.min(1, ((now || performance.now()) - t0) / ms);
    try { el.volume = Math.max(0, Math.min(1, from + (to - from) * p)); } catch (e) { /* read-only on iOS */ }
    if (p < 1) requestAnimationFrame(step); else if (then) then();
  })();
}
function srcOf(s) { return s.url + '#t=' + (+s.offset || 0); }
function start(ch) {
  var s = CH[ch];
  playing = ch; playingUrl = s ? s.url : '';
  if (!s) { el.pause(); return; } /* a chapter with no song stays quiet */
  var src = srcOf(s);
  if (el.getAttribute('src') !== src) el.setAttribute('src', src);
  else { try { el.currentTime = +s.offset || 0; } catch (e) {} }
  el.muted = muted;
  try { el.volume = 0; } catch (e) {}
  play();
  fade(VOL, 700);
}
function clearTail() { if (tail) { clearTimeout(tail); tail = null; } }
/* bring the music in line with the story: right chapter, playing only while the story is */
function sync() {
  timer = null;
  if (!on || !el) return;
  if (ended) return; /* the ending runs its own tail (hooks.onEnd) */
  var want = view === 'story' && !userPaused;
  if (!want) { fade(0, 250, function () { el.pause(); }); return; }
  var ch = chapterOf(curKey);
  if (ch !== playing) {
    if (playing && !el.paused) fade(0, 400, function () { start(ch); }); else start(ch);
  } else if (el.paused && CH[ch]) { play(); fade(VOL, 300); }
}
function later() { clearTimeout(timer); timer = setTimeout(sync, 40); }

/* inside a tap: start now, so the browser counts it as the user's doing */
function unlock(key) {
  if (!ok()) return false;
  audio();
  clearTail();
  on = true; wanted = true; started = true; gated = false; ended = false; userPaused = false; view = 'story';
  if (key) curKey = key;
  playing = null;
  start(chapterOf(curKey));
  showButtons();
  return true;
}
function silent() { started = true; gated = false; showButtons(); }
/* before any tap: point the element at that card's song so it is loading when the tap comes */
function prime(key) {
  if (!ok() || on) return;
  if (key) curKey = key;
  var s = CH[chapterOf(curKey)];
  if (!s) return;
  audio();
  var src = srcOf(s);
  if (el.getAttribute('src') !== src) el.setAttribute('src', src);
}

/* ---------- AI-picked songs ---------- */
function lookup(song) {
  if (!root.fetch) return Promise.resolve(null);
  var ctl = root.AbortController ? new AbortController() : null, t = setTimeout(function () { if (ctl) ctl.abort(); }, 6000);
  return fetch(searchUrl(song), {credentials: 'omit', referrerPolicy: 'no-referrer', signal: ctl ? ctl.signal : undefined})
    .then(function (r) { if (!r.ok) throw new Error('search ' + r.status); return r.json(); })
    .then(function (d) { return match(d && d.results, song); })
    .catch(function (e) { console.warn('song lookup:', song.title, '-', song.artist, e && (e.name || e.message)); return null; })
    .finally(function () { clearTimeout(t); });
}
/* songs = cleanSongs(l.songs); -> Promise<{part: {url, offset, title, artist, ai}}> of the ones that matched */
function resolve(songs) {
  songs = cleanSongs(songs);
  if (!songs.length) return pending = Promise.resolve({});
  pending = Promise.all(songs.map(function (s) {
    return lookup(s).then(function (hit) {
      if (!hit) return null;
      CH[s.part] = {url: hit.previewUrl, offset: 0, title: s.title, artist: s.artist, ai: true};
      if (!on && s.part === chapterOf(curKey)) prime(curKey); /* not playing yet: load the new song for the first tap */
      return s.part;
    });
  })).then(function (parts) {
    var got = {}; parts.forEach(function (p) { if (p) got[p] = CH[p]; });
    return got;
  });
  return pending;
}

/* ---------- buttons ---------- */
function setMuted(m) {
  muted = m; if (el) el.muted = m;
  showButtons();
}
var ICON_ON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9h4l5-4v14l-5-4H4z" fill="currentColor"/><path d="M16 8.5a5 5 0 0 1 0 7M18.5 6a8.5 8.5 0 0 1 0 12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>';
var ICON_OFF = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9h4l5-4v14l-5-4H4z" fill="currentColor"/><path d="M16.5 9.5l5 5M21.5 9.5l-5 5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>';

function showButtons() {
  var big = document.getElementById('aw-snd'), m = document.getElementById('aw-mute');
  /* "Play with sound": the sound was asked for but isn't playing (a refused play()), or there was no Start screen to ask */
  if (big) { big.hidden = gated || on || (started && !wanted); big.classList.toggle('on-cover', curKey === 'cover'); }
  if (m) {
    var off = !on || muted;
    m.hidden = gated || !started || (!on && !big.hidden);
    m.setAttribute('aria-pressed', off ? 'true' : 'false'); m.setAttribute('aria-label', off ? 'Sound on' : 'Mute'); m.innerHTML = off ? ICON_OFF : ICON_ON;
  }
}
function attach(o) {
  var frame = document.getElementById('sframe');
  if (o && o.gated != null) gated = !!o.gated && !on;
  if (!ok() || !frame || document.getElementById('aw-snd')) { showButtons(); return; }
  var big = document.createElement('button');
  big.type = 'button'; big.id = 'aw-snd'; big.className = 'aw-snd';
  big.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l11-6.5z" fill="currentColor"/></svg>Play with sound';
  big.addEventListener('click', function (e) {
    e.stopPropagation();
    unlock(curKey);
    var p = document.getElementById('spause'); /* the story was paused: play it again */
    if (p && p.getAttribute('aria-label') === 'Play') p.click();
  });
  var m = document.createElement('button');
  m.type = 'button'; m.id = 'aw-mute'; m.className = 'aw-mute';
  m.addEventListener('click', function (e) {
    e.stopPropagation();
    if (!on) { /* started silently: this turns the sound on (on the last card, just for the ending's tail) */
      var atEnd = ended; muted = false; unlock(curKey);
      if (atEnd) { ended = true; endTail(); }
      return;
    }
    setMuted(!muted);
  });
  frame.appendChild(big); frame.appendChild(m);
  showButtons();
}

/* the ending: the song plays on under the last card, then fades out (or ends with its clip, if that comes first) */
function endTail() {
  clearTail();
  if (!on || !el) return;
  var left = isFinite(el.duration) && el.duration > 0 ? (el.duration - el.currentTime) * 1000 : Infinity;
  var wait = Math.max(0, Math.min(TAIL, left - TAIL_FADE));
  tail = setTimeout(function () { tail = null; if (ended) fade(0, TAIL_FADE, function () { if (ended) el.pause(); }); }, wait);
}
function hooks() {
  return {
    onCard: function (i, c) { curKey = c && c.k || curKey; if (ended) { ended = false; clearTail(); } later(); showButtons(); },
    onPause: function (p) { userPaused = p; if (p) clearTail(); later(); },
    onView: function (v) { view = v; if (v !== 'story') { clearTail(); if (ended && on && el) fade(0, 250, function () { el.pause(); }); } later(); },
    onEnd: function () { ended = true; endTail(); }
  };
}

root.AWSound = { ok: ok, unlock: unlock, silent: silent, prime: prime, resolve: resolve, ready: function () { return pending; }, chapters: chapters,
  hooks: hooks, attach: attach, chapterOf: chapterOf, setMuted: setMuted, norm: norm, cleanSongs: cleanSongs, match: match,
  state: function () { return { on: on, wanted: wanted, started: started, gated: gated, muted: muted, ended: ended, chapter: playing, card: curKey, paused: el ? el.paused : true, time: el ? el.currentTime : 0, src: el ? el.currentSrc : '', url: playingUrl, songs: CH }; } };
})(typeof window !== 'undefined' ? window : this);
