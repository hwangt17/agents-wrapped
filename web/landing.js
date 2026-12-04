/* Agents Wrapped, web edition: landing-page behaviour (web/landing.html).
   - the picker ("Where do you talk to AI?"): buttons that show one path; never touches the URL hash,
     because app.js reloads the page on every hashchange
   - copy buttons (app.js owns #aw-copy; the rest use data-lp-copy)
   - live cards: the example year drawn with cards.js into every [data-card] slot, and the hero deck playing through it
   - opening the example in place (AWApp.example in app.js) so a tap can start the music; plain links otherwise
   - "Open <app> with the prompt" links: copy the prompt, then open a new chat with it filled in (docs/design/open-in-app.md) */
(function () {
'use strict';

/* ---------- open in the app: pure helpers, also loaded by tests/test_web.py in node ---------- */
var PROMPT = 'Make my Agents Wrapped: https://github.com/hwangt17/agents-wrapped';
/* q: the query parameter that fills a new chat's message box; null when the app has none (open a plain new chat).
   ChatGPT sends it right away, Claude leaves it in the box, Grok asks first (docs/design/open-in-app.md). */
var APPS = {
  gpt: { name: 'ChatGPT', url: 'https://chatgpt.com/', q: 'q' },
  cai: { name: 'Claude', url: 'https://claude.ai/new', q: 'q' },
  grok: { name: 'Grok', url: 'https://grok.com/', q: 'q' },
  gem: { name: 'Gemini', url: 'https://gemini.google.com/app', q: null }
};
function openUrl(app, prompt) {
  var a = APPS[app]; if (!a) return '';
  var t = String(prompt == null ? PROMPT : prompt).replace(/\s+/g, ' ').trim();
  return a.q && t ? a.url + '?' + a.q + '=' + encodeURIComponent(t) : a.url;
}
/* phones and tablets: open in the same tab, so an https link the app claims can hand off to the installed app */
function isMobile(ua, touchPoints) {
  ua = String(ua || '');
  return /Android|iPhone|iPad|iPod|Mobile|Silk|Kindle/i.test(ua) || (/Macintosh/.test(ua) && (touchPoints || 0) > 1);
}
var OPENIN = { PROMPT: PROMPT, APPS: APPS, openUrl: openUrl, isMobile: isMobile };
if (typeof module === 'object' && module.exports) module.exports = OPENIN;
if (typeof document === 'undefined') return;

var $ = function (id) { return document.getElementById(id); };
var $$ = function (sel) { return Array.prototype.slice.call(document.querySelectorAll(sel)); };
var reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
var onLanding = function () { return document.body.className === 'landing'; };

function say(t) { var l = $('lp-live'); if (l) { l.textContent = ''; setTimeout(function () { l.textContent = t; }, 30); } }

/* ---------- copy ---------- */
function done(btn) {
  btn.classList.add('is-done'); btn.textContent = 'Copied'; say('Copied to the clipboard');
  clearTimeout(btn.lpT); btn.lpT = setTimeout(function () { btn.classList.remove('is-done'); btn.textContent = 'Copy'; }, 1800);
}
function selectText(el) { var r = document.createRange(); r.selectNodeContents(el); var s = getSelection(); s.removeAllRanges(); s.addRange(r); }
$$('[data-lp-copy]').forEach(function (b) {
  b.addEventListener('click', function () {
    var src = $(b.getAttribute('data-lp-copy')); if (!src) return;
    var t = src.textContent.replace(/\s+/g, ' ').trim();
    (navigator.clipboard ? navigator.clipboard.writeText(t) : Promise.reject()).then(function () { done(b); })
      .catch(function () { selectText(src); say('Selected. Press Ctrl+C or Cmd+C to copy.'); });
  });
});
/* #aw-copy is wired by app.js, which only swaps its text: mirror that into the done style */
var awc = $('aw-copy');
if (awc && window.MutationObserver) new MutationObserver(function () {
  var on = awc.textContent === 'Copied';
  if (on !== awc.classList.contains('is-done')) { awc.classList.toggle('is-done', on); if (on) say('Copied to the clipboard'); }
}).observe(awc, { childList: true, characterData: true, subtree: true });

/* ---------- open in the app with the prompt ready ----------
   Each is a real link to the prefill URL (it works with no JS). The click copies the prompt and lets the link go:
   a new tab on computers; the same tab on phones, so iOS universal links and Android app links can open the app.
   The navigation is never delayed behind the clipboard promise: popup blockers and the app hand-off need the tap. */
function copyText(t) {
  var fallback = function () {
    var ta = document.createElement('textarea');
    ta.value = t; ta.setAttribute('readonly', ''); ta.setAttribute('aria-hidden', 'true');
    ta.style.cssText = 'position:fixed;top:0;left:0;width:1px;height:1px;opacity:0;pointer-events:none';
    document.body.appendChild(ta); ta.select();
    var ok = false; try { ok = document.execCommand('copy'); } catch (e) { /* old browsers */ }
    ta.remove();
    return ok;
  };
  if (navigator.clipboard && navigator.clipboard.writeText) {
    return navigator.clipboard.writeText(t).then(function () { return true; }, function () { return fallback(); });
  }
  return Promise.resolve(fallback());
}
var toastT = null;
function toast(t) {
  var el = $('lp-toast'); if (!el) { say(t); return; }
  el.textContent = t; el.classList.add('on');
  clearTimeout(toastT); toastT = setTimeout(function () { el.classList.remove('on'); }, 5200);
}
var mobile = isMobile(navigator.userAgent, navigator.maxTouchPoints);
$$('a[data-lp-app]').forEach(function (a) {
  var app = a.getAttribute('data-lp-app'), src = a.getAttribute('data-lp-prompt');
  var text = function () { var el = src && $(src); return el ? el.textContent.replace(/\s+/g, ' ').trim() : PROMPT; };
  a.href = openUrl(app, text());
  if (mobile) a.removeAttribute('target'); else { a.target = '_blank'; a.rel = 'noopener'; }
  a.addEventListener('click', function () {
    var t = text(), filled = !!APPS[app].q;
    a.href = openUrl(app, t);  /* in case the prompt text changed since load */
    copyText(t).then(function (ok) {
      toast(ok ? (filled ? 'Prompt copied. Paste it if it isn’t there already.' : 'Prompt copied. Paste it in the new chat.')
               : 'Couldn’t copy the prompt. Copy it from the box below.');
    });
  });
});

/* ---------- scroll links, without touching the hash ---------- */
function scrollToEl(el) {
  el.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' });
  if (el.focus) el.focus({ preventScroll: true });
}
document.addEventListener('click', function (e) {
  var a = e.target.closest && e.target.closest('a[data-lp-scroll]');
  if (!a || e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
  var el = $(a.getAttribute('href').slice(1)); if (!el) return;
  e.preventDefault(); scrollToEl(el);
});

/* ---------- the picker ---------- */
var picks = $$('.lp-pick');
function pick(id, focusPath) {
  picks.forEach(function (b) {
    var on = b.getAttribute('data-path') === id;
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
    var p = $(b.getAttribute('aria-controls')); if (p) p.hidden = !on;
  });
  var path = $('lp-path-' + id);
  if (path && focusPath) path.focus({ preventScroll: true });
}
picks.forEach(function (b) {
  b.addEventListener('click', function () {
    var id = b.getAttribute('data-path');
    if (b.getAttribute('aria-pressed') === 'true') return;
    pick(id);
    var path = $('lp-path-' + id);
    /* on a phone the path opens below the fold: bring its first line up */
    if (path && path.getBoundingClientRect().top > innerHeight * 0.72) path.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'center' });
  });
});
$$('[data-lp-go]').forEach(function (b) {
  b.addEventListener('click', function () { pick(b.getAttribute('data-lp-go'), true); });
});
/* "Make yours" in the viewer links to ./?pick=1: land on the picker, then tidy the URL */
(function () {
  var q = new URLSearchParams(location.search);
  if (!q.has('pick')) return;
  q.delete('pick');
  try { history.replaceState(null, '', location.pathname + (q.toString() ? '?' + q : '') + location.hash); } catch (e) { /* file:// */ }
  var go = function () { if (onLanding() && $('lp-pick')) scrollToEl($('lp-pick')); };
  if (document.readyState === 'complete') setTimeout(go, 60); else addEventListener('load', function () { setTimeout(go, 60); });
})();

/* ---------- open the example in place (keeps the tap, so the music may start) ---------- */
function openExample(o) {
  if (!window.AWApp || !window.AWApp.example) return false;
  window.AWApp.example(o);
  return true;
}
/* phones and tablets: the looks spread. Cards turn along an arc as the row scrolls; the middle one stands up,
   gets named, and opens on tap. Tapping any other card brings it to the middle first. */
var fanMQ = window.matchMedia ? window.matchMedia('(max-width:1099px)') : null;
var hand = document.querySelector('.lp-hand'), handRAF = 0, handMid = null;
function handLayout() {
  handRAF = 0;
  if (!hand || !fanMQ || !fanMQ.matches) return;
  var hr = hand.getBoundingClientRect(), cx = hr.left + hr.width / 2, best = null, bestD = 1e9;
  Array.prototype.forEach.call(hand.children, function (li) {
    var r = li.getBoundingClientRect(), w = r.width || 1;
    var d = ((r.left + r.right) / 2 - cx) / (w * 0.58);
    var ad = Math.min(Math.abs(d), 6);
    li.style.setProperty('--r', (Math.max(-6, Math.min(6, d)) * 8) + 'deg');
    li.style.setProperty('--y', (ad * ad * w * 0.05 - Math.max(0, 1 - ad) * w * 0.14) + 'px');
    li.style.setProperty('--s', (1 + Math.max(0, 1 - ad) * 0.08).toFixed(3));
    li.style.setProperty('--z', String(100 - Math.round(ad * 10)));
    if (Math.abs(d) < bestD) { bestD = Math.abs(d); best = li; }
  });
  if (best && best !== handMid) {
    if (handMid) handMid.classList.remove('on');
    handMid = best; best.classList.add('on');
    var cap = $('lp-hand-cap');
    if (cap) { cap.textContent = best.querySelector('b').textContent; var sm = document.createElement('small'); sm.textContent = 'Tap it to see your year in this look.'; cap.appendChild(sm); }
  }
}
function handTo(li, smooth) {
  var hr = hand.getBoundingClientRect(), r = li.getBoundingClientRect();
  var x = hand.scrollLeft + (r.left + r.right) / 2 - (hr.left + hr.right) / 2;
  if (smooth) hand.scrollTo({ left: x, behavior: 'smooth' }); else hand.scrollLeft = x;
}
function handQueue() { if (!handRAF) handRAF = requestAnimationFrame(handLayout); }
if (hand) {
  hand.addEventListener('scroll', handQueue, { passive: true });
  window.addEventListener('resize', handQueue);
  var mid = hand.children[Math.floor(hand.children.length / 2)];
  var centre = function () { if (fanMQ && fanMQ.matches && mid) handTo(mid, false); handLayout(); };
  if (document.readyState === 'complete') centre(); else window.addEventListener('load', centre);
  setTimeout(centre, 60);
}
document.addEventListener('click', function (e) {
  var a = e.target.closest && e.target.closest('.lp-hand a.lp-look');
  if (!a || !fanMQ || !fanMQ.matches) return;
  var li = a.parentNode;
  if (li === handMid) return;
  e.preventDefault(); e.stopImmediatePropagation();
  handTo(li, true);
}, true);
document.addEventListener('click', function (e) {
  var a = e.target.closest && e.target.closest('a[data-lp-open]');
  if (!a || e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
  if (openExample({ card: a.getAttribute('data-card') || '', look: a.getAttribute('data-look') || '', sound: true })) e.preventDefault();
});
var playBtn = $('lp-play');
if (playBtn) playBtn.addEventListener('click', function () {
  if (!openExample({ sound: true })) location.href = '#example';
});

/* ---------- live cards ---------- */
var CARDS = {}, ready = null;
function mount(slot, key, look, animate) {
  var c = CARDS[key]; if (!c) return false;
  var lv = document.createElement('div');
  lv.className = 'lp-lv';
  var gal = document.createElement('div');
  gal.className = 'gal'; gal.setAttribute('data-look', look || 'glow');
  gal.style.setProperty('--aw-year', '"' + CARDS._year + '"');
  gal.innerHTML = '<div class="awc">' + c.html + '</div>';
  lv.appendChild(gal);
  var wc = gal.querySelector('.wc');
  if (wc) {
    Array.prototype.forEach.call(wc.children, function (ch, i) { ch.style.setProperty('--i', i); });
    if (animate && !reduce) wc.classList.add('go');
  }
  Array.prototype.slice.call(slot.children).forEach(function (ch) { if (ch.tagName === 'IMG' || ch.classList.contains('lp-lv')) ch.remove(); });
  slot.insertBefore(lv, slot.firstChild);
  fit(slot);
  return true;
}
function fit(slot) {
  var lv = slot.querySelector('.lp-lv'); if (!lv) return;
  var w = slot.clientWidth; if (w) lv.style.transform = 'scale(' + (w / 360) + ')';
}
var ro = window.ResizeObserver ? new ResizeObserver(function (es) { es.forEach(function (e) { fit(e.target); }); }) : null;

function loadCards() {
  if (ready) return ready;
  ready = fetch('sample.json').then(function (r) { return r.json(); }).then(function (p) {
    if (!window.AgentsWrapped || !window.AWLive) throw new Error('cards.js not loaded');
    var S = window.AWLive.expandHeat(p.s || {});
    var list = window.AgentsWrapped.build(S, p.l || {}, { media: window.AWLive.manifestMedia(window.AW_MEDIA), quick: p.q === 1, list: p.q === 2 });
    list.forEach(function (c) { CARDS[c.k] = c; });
    CARDS._year = /^\d{4}$/.test(String(S.year)) ? String(S.year) : '';
    return list;
  });
  return ready;
}

/* the hero deck: the example story, playing silently with its own progress bars */
var DECK = ['cover', 'hours', '3am', 'models', 'army', 'esc', 'phrases', 'roast', 'summary'], deckAt = 0, deckT = null;
function deckStep() {
  var deck = $('lp-deck'), prog = $('lp-prog'); if (!deck || !prog) return;
  var bars = prog.children;
  for (var j = 0; j < bars.length; j++) bars[j].className = j < deckAt ? 'done' : '';
  mount(deck, DECK[deckAt], 'glow', true);
  if (reduce) return;
  void bars[deckAt].offsetWidth; bars[deckAt].className = 'on';
  clearTimeout(deckT);
  deckT = setTimeout(function () {
    if (!onLanding()) return;
    deckAt = (deckAt + 1) % DECK.length; deckStep();
  }, 3400);
}
function startDeck() {
  var prog = $('lp-prog'); if (!prog) return;
  DECK = DECK.filter(function (k) { return CARDS[k]; });
  if (!DECK.length) return;
  prog.innerHTML = DECK.map(function () { return '<i><b></b></i>'; }).join('');
  deckStep();
  /* pause the deck while the hero is off screen */
  if (window.IntersectionObserver && !reduce) new IntersectionObserver(function (es) {
    es.forEach(function (e) {
      if (!e.isIntersecting) { clearTimeout(deckT); deckT = null; var on = prog.querySelector('.on'); if (on) on.className = ''; }
      else if (!deckT && onLanding()) deckStep();
    });
  }).observe($('lp-deck'));
}

function drawAll() {
  $$('#landing [data-card]').forEach(function (slot) {
    if (slot.id === 'lp-deck') return;
    var draw = function () { if (mount(slot, slot.getAttribute('data-card'), slot.getAttribute('data-look') || 'glow', false) && ro) ro.observe(slot); };
    /* off-screen slots draw when they come near, so the first screen stays quick */
    if (window.IntersectionObserver) {
      var io = new IntersectionObserver(function (es) { if (es.some(function (e) { return e.isIntersecting; })) { io.disconnect(); draw(); } }, { rootMargin: '600px' });
      io.observe(slot);
    } else draw();
  });
  if (ro && $('lp-deck')) ro.observe($('lp-deck'));
}

function boot() {
  var h = location.hash || '';
  if (!onLanding() || h === '#example' || h.indexOf('#v1.') === 0) return;
  loadCards().then(function () { drawAll(); startDeck(); }).catch(function (e) { console.warn('landing cards:', e); });
}
/* app.js decides landing or viewer on DOMContentLoaded; this file is deferred, so run after it */
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', function () { setTimeout(boot, 0); }); else setTimeout(boot, 0);
})();
