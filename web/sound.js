/* Agents Wrapped, web edition: the music for the story, like the local reel's four song chapters.
   Songs are the iTunes 30-second previews that scripts/build_web.py looked up (window.AW_MEDIA.songs); they stream
   straight from Apple in one <audio> element, nothing is rehosted. Each card's act picks its chapter
   (media/manifest.json songs.acts); a chapter change dips the old song out and the new one in, and a chapter longer
   than its preview goes round again from its start point. Browsers only allow sound after a tap, so:
     AWSound.unlock(cardKey)  call inside a tap: turns the sound on and starts that card's song right away
     AWSound.hooks()          {onCard, onPause, onView, onEnd} for AWLive.start (templates/viewer.html calls them)
     AWSound.attach()         after the viewer opens: adds "Play with sound" (until it's on) and a mute button
   iOS ignores volume changes, so there the dips are cuts and mute uses .muted. */
(function () {
'use strict';
var SONGS = (window.AW_MEDIA || {}).songs || {}, CH = SONGS.chapters || {}, ACTS = SONGS.acts || {};
var el = null, on = false, muted = false, curKey = 'cover', playing = null, view = 'story', userPaused = false, ended = false, timer = null, fadeId = 0;
var VOL = 0.85; /* same level as the video reel */

function ok() { return Object.keys(CH).length > 0; }
function actOf(k) {
  var C = (window.AgentsWrapped || {}).CARDS || [];
  for (var i = 0; i < C.length; i++) if (C[i][0] === k) return C[i][1];
  return '';
}
function chapterOf(k) { return ACTS[actOf(k)] || 'end'; }
function audio() {
  if (el) return el;
  el = document.createElement('audio');
  el.id = 'aw-music'; el.preload = 'auto'; el.setAttribute('playsinline', '');
  /* a chapter longer than its 30-second clip goes round again from the song's start point */
  el.addEventListener('ended', function () {
    var s = CH[playing];
    if (!on || !s || ended || userPaused || view !== 'story') return;
    try { el.currentTime = +s.offset || 0; } catch (e) {}
    var pr = el.play(); if (pr && pr.catch) pr.catch(function () {});
  });
  el.addEventListener('error', function () { console.warn('music: could not load', el.currentSrc); });
  document.body.appendChild(el);
  return el;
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
function start(ch) {
  var s = CH[ch];
  playing = ch;
  if (!s) { el.pause(); return; } /* a chapter with no song stays quiet */
  var src = s.url + '#t=' + (+s.offset || 0);
  if (el.getAttribute('src') !== src) el.setAttribute('src', src);
  el.muted = muted;
  try { el.volume = 0; } catch (e) {}
  var pr = el.play();
  if (pr && pr.catch) pr.catch(function (e) { console.warn('music:', e && e.name); showButtons(); });
  fade(VOL, 700);
}
/* bring the music in line with the story: right chapter, playing only while the story is */
function sync() {
  timer = null;
  if (!on || !el) return;
  var want = view === 'story' && !userPaused && !ended;
  if (!want) { fade(0, 250, function () { el.pause(); }); return; }
  var ch = chapterOf(curKey);
  if (ch !== playing) {
    if (playing && !el.paused) fade(0, 400, function () { start(ch); }); else start(ch);
  } else if (el.paused && CH[ch]) { var pr = el.play(); if (pr && pr.catch) pr.catch(function () {}); fade(VOL, 300); }
}
function later() { clearTimeout(timer); timer = setTimeout(sync, 40); }

/* inside a tap: start now, so the browser counts it as the user's doing */
function unlock(key) {
  if (!ok()) return false;
  audio();
  on = true; ended = false; userPaused = false; view = 'story';
  if (key) curKey = key;
  playing = null;
  start(chapterOf(curKey));
  showButtons();
  return true;
}
function setMuted(m) {
  muted = m; if (el) el.muted = m;
  var b = document.getElementById('aw-mute');
  if (b) { b.setAttribute('aria-pressed', m ? 'true' : 'false'); b.setAttribute('aria-label', m ? 'Sound on' : 'Mute'); b.innerHTML = m ? ICON_OFF : ICON_ON; }
}
var ICON_ON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9h4l5-4v14l-5-4H4z" fill="currentColor"/><path d="M16 8.5a5 5 0 0 1 0 7M18.5 6a8.5 8.5 0 0 1 0 12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>';
var ICON_OFF = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9h4l5-4v14l-5-4H4z" fill="currentColor"/><path d="M16.5 9.5l5 5M21.5 9.5l-5 5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>';

function showButtons() {
  var big = document.getElementById('aw-snd'), m = document.getElementById('aw-mute');
  if (big) { big.hidden = on; big.classList.toggle('on-cover', curKey === 'cover'); }
  if (m) m.hidden = !on;
}
function attach() {
  var frame = document.getElementById('sframe');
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
  m.addEventListener('click', function (e) { e.stopPropagation(); setMuted(!muted); });
  frame.appendChild(big); frame.appendChild(m);
  setMuted(muted);
  showButtons();
}

function hooks() {
  return {
    onCard: function (i, c) { curKey = c && c.k || curKey; ended = false; later(); showButtons(); },
    onPause: function (p) { userPaused = p; later(); },
    onView: function (v) { view = v; later(); },
    onEnd: function () { ended = true; if (on && el) fade(0, 1400, function () { el.pause(); }); }
  };
}

window.AWSound = { ok: ok, unlock: unlock, hooks: hooks, attach: attach, chapterOf: chapterOf, setMuted: setMuted,
  state: function () { return { on: on, muted: muted, chapter: playing, card: curKey, paused: el ? el.paused : true, time: el ? el.currentTime : 0, src: el ? el.currentSrc : '' }; } };
})();
