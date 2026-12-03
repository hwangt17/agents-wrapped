/* agents-wrapped cards.
   Every card is a function of (S, L): S is stats.json, L is llm.json. It returns the card's inner markup, or null to skip it.
   Works in Node (module.exports) and in a browser (window.AgentsWrapped).
   build(S, L, opt) -> [{k, act, t, pal, dur, html}] for the cards that have data, in story order.
   opt.media: {meme: {key: {src, w, h}}, gif: {key: {src}}, photo: {key: {src, credit}}} (local paths from scripts/build.py). */
(function (root) {
'use strict';

/* ---------- small helpers ---------- */
var MON = ['J', 'F', 'M', 'A', 'M', 'J', 'J', 'A', 'S', 'O', 'N', 'D'];
var MSHORT = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
var MLONG = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
var LANG = {EN: 'English', KO: 'Korean', JA: 'Japanese', ZH: 'Chinese', ES: 'Spanish', FR: 'French', DE: 'German', PT: 'Portuguese', IT: 'Italian', RU: 'Russian', HI: 'Hindi', AR: 'Arabic', NL: 'Dutch', TR: 'Turkish', VI: 'Vietnamese', ID: 'Indonesian', PL: 'Polish', SV: 'Swedish', TH: 'Thai', UK: 'Ukrainian', HE: 'Hebrew'};
var A = 'var(--c-acc)', FG = 'currentColor';

function esc(s) {
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
function num(v) { return typeof v === 'number' && isFinite(v); }
function has(v) { return num(v) && v > 0; } /* a count worth a card */
function arr(v) { return Array.isArray(v) ? v : []; }
function get(o, path) { var p = path.split('.'); for (var i = 0; i < p.length; i++) { if (o == null) return null; o = o[p[i]]; } return o == null ? null : o; }
/* 1234567 -> "1,234,567"; keeps given decimals */
function fmt(n, dec) {
  if (!num(n)) return esc(n);
  var s = dec != null ? n.toFixed(dec) : String(Math.round(n) === n ? n : n);
  var parts = s.split('.');
  parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  return parts.join('.');
}
function money(n) { return '$' + fmt(n, 2); }
function bigTok(n) {
  if (!num(n)) return '';
  if (n >= 1e9) return (n / 1e9).toFixed(1).replace(/\.0$/, '') + 'B';
  if (n >= 1e6) return (n / 1e6).toFixed(1).replace(/\.0$/, '') + 'M';
  if (n >= 1e3) return (n / 1e3).toFixed(1).replace(/\.0$/, '') + 'K';
  return String(n);
}
function maxOf(a) { var m = 0; a.forEach(function (v) { if (num(v) && v > m) m = v; }); return m; }
function pct(v, m) { return m > 0 ? Math.round(v / m * 100) : 0; }
function ymd(s) { var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s || ''); return m ? [+m[1], +m[2], +m[3]] : null; }
function dShort(s) { var d = ymd(s); return d ? d[2] + ' ' + MSHORT[d[1] - 1] : ''; }
function dLong(s) { var d = ymd(s); return d ? d[2] + ' ' + MLONG[d[1] - 1] : ''; }
function ym(s) { var m = /^(\d{4})-(\d{2})/.exec(s || ''); return m ? +m[2] - 1 : null; }
function hm(t) { return String(t || '').replace(/^0(\d:)/, '$1'); }
function cap1(s) { s = String(s || ''); return s.charAt(0).toUpperCase() + s.slice(1); }
function seed(n) { var x = Math.sin(n * 9301 + 49297) * 233280; return x - Math.floor(x); }
function line(L, k, fallback) { var v = get(L, 'lines.' + k); return v ? esc(v) : fallback; }
function head(L, k, fallback) { var v = get(L, 'heads.' + k); return v ? esc(v) : fallback; }
/* "1 time", "2 times" */
function times(n, word) { return fmt(n) + ' ' + (word || 'time') + (n === 1 ? '' : 's'); }

/* ---------- privacy ----------
   Raw text from stats.json (prompts, titles, project names) only reaches a card through safeText().
   The agent's own llm.json overrides are preferred everywhere; this is the fallback. */
var CJK = /[぀-ヿ㐀-鿿가-힯豈-﫿]/;
var URLISH = /https?:|www\.|\b[a-z0-9-]+\.(?:com|net|org|io|ai|app|dev|co|me|so|sh|xyz|gg|kr|jp|cn|uk|de|fr|us|ca|au|in)\b/i;
var GENERIC = {tmp: 1, temp: 1, src: 1, app: 1, code: 1, home: 1, test: 1, tests: 1, demo: 1, desktop: 1, downloads: 1, documents: 1, project: 1, projects: 1, repo: 1, repos: 1, work: 1, dev: 1, scratch: 1};
function reEsc(s) { return String(s).replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }
/* words that are common in project names but say nothing about whose project it is */
var COMMONW = ('apps website site page pages landing image images server client frontend backend mobile android web3 docs data tools tool core admin dashboard folder untitled main blog notes test tests demo config configs setup scripts script stuff playground sandbox example examples template templates starter project projects repo personal work home desktop downloads documents code source new old copy final draft '
  + 'game games chat store shop audio video photo photos music agent agents skill skills plugin plugins prompt prompts').split(' ').reduce(function (o, w) { o[w] = 1; return o; }, {});
/* name -> its distinctive words (4+ letters, not common), so "acme-website" is also caught as "acme" */
function nameTokens(n) {
  return String(n).split(/[\s_\-.]+/).filter(function (t) { t = t.toLowerCase(); return t.length >= 4 && !GENERIC[t] && !COMMONW[t] && !/^\d+$/.test(t); });
}
/* a regex that finds any real project name (any spacing of - _ and blanks) or a distinctive word from one */
function namesRe(names) {
  var ok = names.filter(function (n) { n = String(n || '').trim(); return n.length >= 3 && n !== '~' && !GENERIC[n.toLowerCase()]; });
  var parts = ok.map(function (n) { return String(n).trim().split(/[\s_\-]+/).filter(Boolean).map(reEsc).join('[\\s_\\-]*'); });
  ok.forEach(function (n) { nameTokens(n).forEach(function (t) { var e = reEsc(t); if (parts.indexOf(e) < 0) parts.push(e); }); });
  parts.sort(function (x, y) { return y.length - x.length; });
  return parts.length ? new RegExp('(^|[^\\p{L}\\p{N}_])(' + parts.join('|') + ')(?=$|[^\\p{L}\\p{N}_])', 'giu') : null;
}
/* a strict check for a raw snippet: no paths, @, links, long numbers, project names, or capitalised words mid-sentence */
function safeText(s, X) {
  if (s == null) return null; s = String(s).trim(); if (!s) return null;
  if (/[\/\\~@]/.test(s) || URLISH.test(s) || /\d{6,}/.test(s)) return null;
  if (X && X.pre) { X.pre.lastIndex = 0; if (X.pre.test(s)) return null; }
  if (CJK.test(s) && /\s/.test(s)) return null; /* names can't be told apart in these scripts: single words only */
  var w = s.split(/\s+/);
  for (var i = 0; i < w.length; i++) {
    var t = w[i].replace(/^[“"'‘(\[«¿¡*_]+/, '');
    if (!/^\p{Lu}/u.test(t)) continue;
    if (i === 0 || /[.!?…]["”’)\]]*$/.test(w[i - 1])) continue;
    if (/^I(?:$|['’](?:m|ll|ve|d)\b)/.test(t)) continue;
    return null;
  }
  return s;
}
/* keep the items whose text passes safeText */
function safeList(list, X, key) { return arr(list).filter(function (x) { return x && safeText(key ? x[key] : x, X); }); }
/* first non-empty override from L, else the first safe item */
function pickL(v) { return typeof v === 'string' && v.trim() ? v.trim() : null; }

/* ---------- art helpers (ported from the approved prototype) ---------- */
function V(inner, vb) { return '<svg viewBox="' + (vb || '0 0 200 120') + '" aria-hidden="true">' + inner + '</svg>'; }
function bars(vals, labs, o) {
  o = o || {}; vals = vals.map(function (v) { return num(v) ? v : 0; });
  var n = vals.length, mx = maxOf(vals) || 1, H = o.h || 120, top = o.title ? 30 : 16, bot = H - 15, gw = 192 / n,
    bw = Math.max(2, gw - (o.gap == null ? 3 : o.gap)), hi = o.hi == null ? vals.indexOf(maxOf(vals)) : o.hi, s = '';
  vals.forEach(function (v, i) {
    var h = Math.max(1.5, (bot - top) * v / mx), x = 4 + i * gw + (gw - bw) / 2, y = bot - h, r = Math.min(2.5, bw / 2);
    s += '<path class="gb" style="--j:' + i + '" d="M' + x.toFixed(1) + ' ' + bot + 'V' + (y + r).toFixed(1) + 'Q' + x.toFixed(1) + ' ' + y.toFixed(1) + ' ' + (x + r).toFixed(1) + ' ' + y.toFixed(1) + 'H' + (x + bw - r).toFixed(1) + 'Q' + (x + bw).toFixed(1) + ' ' + y.toFixed(1) + ' ' + (x + bw).toFixed(1) + ' ' + (y + r).toFixed(1) + 'V' + bot + 'Z" fill="' + A + '" opacity="' + (i === hi ? 1 : .42) + '"/>';
    if (labs && labs[i] && i % (o.step || 1) === 0) s += '<text x="' + (x + bw / 2).toFixed(1) + '" y="' + (H - 3) + '" font-size="9" text-anchor="middle" opacity=".65">' + labs[i] + '</text>';
    if (i === hi && o.val) s += '<text x="' + Math.min(186, Math.max(14, x + bw / 2)).toFixed(1) + '" y="' + (y - 5).toFixed(1) + '" font-size="11" text-anchor="middle">' + o.val + '</text>';
  });
  return V((o.title ? '<text x="2" y="9" font-size="9" opacity=".7">' + o.title + '</text>' : '') + '<path d="M2 ' + bot + 'H198" stroke="currentColor" stroke-opacity=".3"/>' + s, '0 0 200 ' + H);
}
function waffle(groups, cols) {
  var s = '', i = 0, sz = 8, g = 2;
  groups.forEach(function (gp) {
    for (var k = 0; k < gp[0]; k++) {
      s += '<rect class="gw" style="--j:' + i + '" x="' + (i % cols) * (sz + g) + '" y="' + Math.floor(i / cols) * (sz + g) + '" width="' + sz + '" height="' + sz + '" rx="1.6" fill="' + gp[1] + '" opacity="' + (gp[2] || 1) + '"/>'; i++;
    }
  });
  return V(s, '0 0 ' + (cols * (sz + g) - g) + ' ' + Math.max(sz, Math.ceil(i / cols) * (sz + g) - g));
}
function timeline(pts, o) {
  o = o || {}; var s = '<path d="M8 60H192" stroke="currentColor" stroke-opacity=".35" stroke-width="1.5"/>';
  MON.forEach(function (m, i) { var x = 8 + i * (184 / 11); s += '<path d="M' + x.toFixed(1) + ' 57V63" stroke="currentColor" stroke-opacity=".35"/><text x="' + x.toFixed(1) + '" y="76" font-size="9" text-anchor="middle" opacity=".6">' + m + '</text>'; });
  pts.forEach(function (p, i) {
    var x = 8 + p[0] * (184 / 11);
    s += '<circle class="gd" style="--j:' + i + '" cx="' + x.toFixed(1) + '" cy="60" r="5" fill="' + A + '" stroke="var(--c-bg)" stroke-width="2"/>';
    if (p[1]) s += '<text class="gd" style="--j:' + i + '" x="' + x.toFixed(1) + '" y="' + (i % 2 ? 100 : 34) + '" font-size="9" text-anchor="middle">' + p[1] + '</text><path class="gd" style="--j:' + i + '" d="M' + x.toFixed(1) + ' ' + (i % 2 ? 67 : 53) + 'V' + (i % 2 ? 90 : 40) + '" stroke="currentColor" stroke-opacity=".35"/>';
  });
  return V(s, '0 0 200 ' + (o.h || 108));
}
function cols(rows, unit) {
  return '<div class="colbars">' + rows.map(function (a) { return '<div><b>' + a[1] + (unit || '') + '</b><i style="--h:' + a[2] + '%"></i><span>' + a[0] + '</span></div>'; }).join('') + '</div>';
}
function heat(days, year) {
  var vals = Object.keys(days || {}).map(function (k) { return days[k]; }).filter(num).sort(function (a, b) { return a - b; });
  var ref = vals.length ? vals[Math.floor((vals.length - 1) * .9)] || vals[vals.length - 1] : 1, h = '';
  MON.forEach(function (m, r) {
    h += '<u>' + m + '</u>';
    for (var d = 0; d < 31; d++) {
      var key = year + '-' + ('0' + (r + 1)).slice(-2) + '-' + ('0' + (d + 1)).slice(-2), n = days[key];
      var v = num(n) && n > 0 ? Math.max(.18, Math.min(1, n / (ref || 1))) : 0;
      h += '<i style="--v:' + Math.round(v * 100) + '%"></i>';
    }
  });
  return '<div class="heat">' + h + '</div>';
}

/* a meme: an imgflip template with our own captions (labels: [text, x%, y%, size%, 'bub'?, widthCap?]) */
function MEME(M, k, labels) {
  var m = get(M, 'meme.' + k); if (!m) return null;
  var W = m.w, H = m.h, s = m.src ? '<image href="' + esc(m.src) + '" width="' + W + '" height="' + H + '" preserveAspectRatio="xMidYMid slice"/>' : '<rect width="' + W + '" height="' + H + '" fill="#222"/>';
  labels.forEach(function (l, i) {
    var lines = String(l[0]).split('\n'), bub = l[4] === 'bub', mx = Math.max.apply(null, lines.map(function (t) { return t.length; }).concat([1])),
      fs = Math.min(l[3] * W / 100, (l[5] || (bub ? 44 : 90)) * W / 100 / (mx * (bub ? .62 : .5))), y0 = l[2] * H / 100 - (lines.length - 1) * fs * .55;
    s += '<text class="' + (bub ? 'mt mb' : 'mt') + '" style="--j:' + i + '" x="' + (l[1] * W / 100).toFixed(1) + '" y="' + y0.toFixed(1) + '" font-size="' + fs.toFixed(1) + '" text-anchor="middle" dominant-baseline="middle"' + (bub ? '' : ' stroke-width="' + (fs / 9).toFixed(1) + '" paint-order="stroke" stroke-linejoin="round"') + '>' +
      lines.map(function (t, j) { return '<tspan x="' + (l[1] * W / 100).toFixed(1) + '" dy="' + (j ? fs * 1.08 : 0).toFixed(1) + '">' + esc(t) + '</tspan>'; }).join('') + '</text>';
  });
  return '<svg class="meme" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="Meme">' + s + '</svg>';
}
function GIF(M, k, capt) {
  var g = get(M, 'gif.' + k); if (!g || !g.src) return null;
  return '<div class="ph"><img class="gifm" data-gif="' + esc(k) + '" src="' + esc(g.src) + '" alt="" decoding="async">' + (capt ? '<b class="cap">' + esc(capt) + '</b>' : '') + '<small class="cr">via GIPHY</small></div>';
}
function PH(M, k, capt) {
  var p = get(M, 'photo.' + k); if (!p || !p.src) return null;
  return '<div class="ph"><img src="' + esc(p.src) + '" alt="" decoding="async">' + (capt ? '<b class="cap">' + esc(capt) + '</b>' : '') + '<small class="cr">' + esc(p.credit || '') + '</small></div>';
}
function art(s, sm) { return s ? '<div class="art' + (sm ? ' s' : '') + '">' + s + '</div>' : '<div class="sp"></div>'; }
var SP = '<div class="sp"></div>';
function stack(parts) { return '<div class="stack">' + parts.map(function (p) { return '<span style="width:' + p[0] + '%;background:' + p[1] + '"></span>'; }).join('') + '</div>'; }
function legend(parts) { return '<div class="legend">' + parts.map(function (p) { return '<span style="--d:' + p[1] + '">' + p[2] + '</span>'; }).join('') + '</div>'; }
function rk(items) { return '<ol class="rk">' + items.map(function (it, i) { return '<li><b>' + (it.n || i + 1) + '</b><span>' + it.name + '</span><em>' + it.em + '</em></li>'; }).join('') + '</ol>'; }

/* the type card's background dots: decorative, the same for everyone (not other users' data) */
var CLOUD = [[91.8,71.3],[92.8,53.1],[70.2,55.3],[135.6,69.3],[133.2,65.5],[112.6,64.1],[46.7,78.8],[116.2,71],[45.9,21.6],[71.5,49.7],[109.8,59],[116.7,45.9],[109.9,68.7],[78.8,97.8],[117.8,86.3],[80.1,43.7],[89,57.7],[120.2,65.5],[85.7,38.9],[83.3,86.9],[74.1,65.4],[113.6,27.2],[101.6,88.7],[35.5,52.9],[96.6,42],[115.9,58.6],[53.1,78.2],[121.4,80.8],[146.1,68],[103.8,31.4],[119.7,46.5],[85.5,32.2],[69,48.3],[141.2,15.3],[53.4,65.3],[146.2,72.7],[39.2,4.6],[111.4,43.8],[64.2,81.5],[135.3,63.5],[107.9,69.6],[151,73.6],[116.6,72.1],[49.8,88.2],[130.6,71.7],[36.8,46.1],[127,20.2],[94.1,82.4],[58,95.4],[117.7,56.7],[110.4,74.3],[103.9,85.2],[78.8,50.9],[133.3,60.6],[71.8,80.8],[146.9,50.2],[55.8,57],[95.2,53.4],[145,37.4],[140.3,32.1],[74.8,73.9],[136.1,78.9],[111,63.1],[104.9,72.7],[94.4,66.1],[118.3,60],[124.4,72.4],[164.3,67.1],[86.3,51.8],[99.6,80.3],[89.2,68.5],[158.8,3.6],[64,65.4],[112.7,65.2],[86.2,74.4],[109,48.5],[177.8,67.8],[82.3,57.8],[92.8,58.6],[12.7,49.3],[132.3,34.3],[97.9,81],[127.4,92.8],[45.6,52.2],[89.1,73.7],[134.9,1],[134.8,28.2],[121.9,27.2],[105.6,86.3],[95.2,64.2],[125.5,63.1],[97.2,93.7],[133.6,53.5],[187.9,34.8],[129.3,54.2],[104.2,75.5],[107.1,74.1],[51.1,26.8],[119.7,38.8],[67.1,27.7],[140.5,76.4],[147.1,39.4],[100,34.9],[124.5,95],[71.5,94.3],[131.6,56.1],[36.9,90.9],[96.9,46.7],[112.8,69],[147.9,37.6],[136.4,92.7],[146.5,56],[76.2,82.4],[103.7,62.7],[145.6,54.2],[26.5,51.5],[40.7,78],[110.1,46.6],[99.7,78.3],[102.5,89.2],[98,82.9],[147.7,95.4],[78.5,79.4],[40,36.2],[37.2,83.5],[60.6,59.7],[93.8,59.4],[81.1,65.1],[157.3,61],[117,82],[93.7,32.3],[82.2,83.6],[47.3,46.8],[132.2,77.4],[100.2,77.7],[105.3,34.1],[50,45.9],[129.5,47.6],[71.1,43],[51,57.4]];

/* ---------- the cards ---------- */
/* [key, act, palette, title]; order is story order */
var CARDS = [
  ['cover', 'open', 3, 'Cover'], ['first', 'open', 1, 'First prompt of the year'], ['hours', 'open', 2, 'Hours together'],
  ['clock', 'when', 4, 'Prompt clock'], ['heat', 'when', 5, 'Your year, day by day'], ['3am', 'when', 6, 'Your 3am questions'],
  ['genres', 'stack', 1, 'Top task genres'], ['projects', 'stack', 2, 'Top projects'], ['skills', 'stack', 3, 'Top skill'], ['mcp', 'stack', 4, 'Top MCP servers'], ['models', 'stack', 5, 'Model loyalty'], ['army', 'stack', 6, 'Your agent army'],
  ['rig', 'rig', 1, 'Your rig'], ['level', 'rig', 2, 'Your pilot level'], ['limits', 'rig', 4, 'Usage limits hit'], ['receipt', 'rig', 5, 'Token receipt'], ['wasted', 'rig', 6, 'Wasted usage'],
  ['trust', 'habits', 1, 'Trust meter'], ['patience', 'habits', 2, 'Patience'], ['esc', 'habits', 3, 'The Esc key'], ['ghost', 'habits', 4, 'Ghosted sessions'], ['paste', 'habits', 5, 'The paste reflex'], ['groundhog', 'habits', 6, 'Groundhog bug'], ['rage', 'habits', 2, 'Rage curve'], ['voice', 'habits', 3, 'Voice prompts'],
  ['cloud', 'words', 4, 'Your words'], ['hits', 'words', 5, 'Greatest hits'], ['receipts', 'words', 6, 'The little things'], ['lazy', 'words', 1, 'The laziness curve'], ['lang', 'words', 2, 'Language switch'],
  ['phrases', 'agent', 3, 'Its catchphrases'], ['caught', 'agent', 4, 'Caught it making things up'], ['diary', 'agent', 5, 'Your agent’s diary'],
  ['eras', 'you', 6, 'Your eras'], ['titles', 'you', 1, 'Your year in session titles'], ['type', 'you', 2, 'Your 4-letter agent type'], ['place', 'you', 3, 'Where you prompt'], ['book', 'you', 4, 'Your year as a book'], ['roast', 'you', 5, 'Roast and toast'],
  ['summary', 'end', 6, 'Your summary']
];
var ACTS = ['open', 'when', 'stack', 'rig', 'habits', 'words', 'agent', 'you', 'end'];
var CORE = ['cover', 'hours', 'clock', 'genres', 'skills', 'models', 'level', 'wasted', 'esc', 'rage', 'receipts', 'phrases', 'type', 'roast', 'summary'];
var WILD = ['first', '3am', 'ghost', 'groundhog', 'caught'];
/* cards that fill a reel slot when a core or wild card has no data, best first */
var POOL = ['hits', 'lang', 'patience', 'paste', 'lazy', 'trust', 'limits', 'receipt', 'voice', 'heat', 'projects', 'mcp', 'army', 'rig', 'cloud', 'diary', 'eras', 'titles', 'place', 'book'];
function dur(k) { return k === 'cover' ? 2.5 : k === 'summary' ? 4.5 : 3; }

function typeName(S, L) { return L.type_name ? esc(L.type_name) : get(S, 'type.code') ? 'Type ' + esc(S.type.code) : null; }
/* skills and MCP servers, minus any named after one of your projects */
function named(list, X) { return arr(list).filter(function (x) { if (!x || !x.name) return false; if (X.pre) { X.pre.lastIndex = 0; if (X.pre.test(x.name)) return false; } return true; }); }
function topModel(S) { var t = arr(get(S, 'models.top')).filter(function (m) { return m && m.name && m.name !== 'others'; }); return t[0] || null; }

var F = {};

F.cover = function (S, L, X) {
  var r = S.range || {}, y = X.year;
  var k = r.from && r.to ? esc(dShort(r.from)) + ' – ' + esc(dShort(r.to)) + (num(r.days) ? ' · ' + times(r.days, 'day') : '') : esc(y);
  var tools = arr(S.tools).map(esc).join(' · ');
  return '<p class="k">' + k + '</p>' + SP + '<p class="big" style="font-size:17cqw;line-height:.95">Your<br>' + esc(y) + ',<br>compacted.</p>' + SP + (tools ? '<p class="sub">' + tools + '</p>' : '') + X.foot;
};

F.first = function (S, L, X) {
  var f = S.first; if (!f || !f.time) return null;
  var d = ymd(f.date), fb = 'Your first prompt of the year.';
  if (d && d[1] === 1 && d[2] === 1) {
    var p = String(f.time).split(':'), mins = (+p[0]) * 60 + (+p[1]);
    if (mins < 1) fb = 'Within a minute of the new year, you were already asking for help.'; else if (mins < 60) fb = times(mins, 'minute') + ' into the new year, you were already asking for help.';
    else if (mins < 360) fb = 'A few hours into the new year, you were already asking for help.';
  }
  /* L.first = {text, project} is the agent's paraphrase; the raw prompt only shows if it passes the strict check, the raw project never */
  var lf = typeof L.first === 'string' ? {text: L.first} : (L.first && typeof L.first === 'object' ? L.first : {});
  var text = pickL(lf.text) || safeText(f.text, X);
  var quote = text ? '<p class="q">' + esc(text) + '</p>' : (f.text ? '<p class="q hid">(we’ll keep that one between you and your agent)</p>' : '');
  var where = [f.tool ? esc(f.tool) : '', pickL(lf.project) ? 'project “' + esc(lf.project) + '”' : ''].filter(Boolean).join(' · ');
  return '<p class="k">Your ' + esc(X.year) + ' started at</p><p class="big">' + esc(f.time) + '</p><p class="sub">' + (f.date ? esc(dLong(f.date)) + ', local time. ' : '') + line(L, 'first', fb) + '</p>' +
    art(GIF(X.M, 'first')) + quote + (where ? '<p class="tiny">' + where + '</p>' : '') + X.foot;
};

F.hours = function (S, L, X) {
  var t = S.totals || {}; if (!has(t.hours)) return null;
  var meta = [has(t.prompts) ? times(t.prompts, 'prompt') : '', has(t.sessions) ? times(t.sessions, 'session') : '', has(t.projects) ? times(t.projects, 'project') : ''].filter(Boolean).join(' · ');
  var hm_ = arr(t.hours_by_month), chart = null;
  if (hm_.length === 12 && maxOf(hm_) > 0) { var hi = hm_.indexOf(maxOf(hm_)); chart = bars(hm_, MON, {hi: hi, val: fmt(Math.round(hm_[hi])) + 'h in ' + MLONG[hi], title: 'Hours per month'}); }
  var days = Math.round(t.hours / 24);
  return '<p class="k">This year you and your agents spent</p><p class="big">' + fmt(Math.round(t.hours)) + '</p><p class="h">' + (Math.round(t.hours) === 1 ? 'hour' : 'hours') + ' together</p>' + (meta ? '<p class="sub">' + meta + '</p>' : '') +
    art(chart) + '<p class="sub">' + line(L, 'hours', days >= 2 ? 'That’s ' + fmt(days) + ' days, around the clock.' : 'Time well spent. Probably.') + '</p>' + X.foot;
};

var SHIFT = {'6-12': 'Morning Builder.', '12-18': 'Day Shift.', '18-24': 'Night Shift.', '0-6': 'Vampire Hours.'};
F.clock = function (S, L, X) {
  var c = S.clock || {}, b = c.buckets; if (!b) return null;
  var keys = ['6-12', '12-18', '18-24', '0-6'].filter(function (k) { return num(b[k]); }); if (!keys.length) return null;
  var top = keys.reduce(function (a, k) { return b[k] > b[a] ? k : a; }, keys[0]);
  var stubs = '<div class="stubs">' + keys.map(function (k) { return '<div class="stub' + (k === top ? ' hot' : '') + '"><b>' + fmt(b[k]) + '%</b><span>' + k.replace('-', '–') + '</span></div>'; }).join('') + '</div>';
  var hr = arr(c.hourly), chart = null, pk = c.peak || {}, hi = null;
  if (hr.length === 24 && maxOf(hr) > 0) {
    hi = hr.indexOf(maxOf(hr)); /* the tallest bar is the one we label */
    chart = bars(hr, ['0', '', '', '', '', '', '6', '', '', '', '', '', '12', '', '', '', '', '', '18', '', '', '', '', ''], {hi: hi, val: ('0' + hi).slice(-2) + ':00', gap: 1.5, title: 'Prompts by hour'});
  } else if (num(pk.hour)) hi = pk.hour;
  var fb = [pk.dow ? 'Busiest day: ' + esc(pk.dow) + '.' : '', hi != null ? 'Busiest hour: ' + ('0' + hi).slice(-2) + ':00.' : ''].filter(Boolean).join(' ') || 'Your busiest hours, in your own time zone.';
  return '<p class="k">Your prompt clock (local time)</p><p class="h">' + SHIFT[top] + '</p>' + stubs + art(chart) + '<p class="sub">' + line(L, 'clock', fb) + '</p>' + X.foot;
};

F.heat = function (S, L, X) {
  var h = S.heat || {}; if (!h.days || !Object.keys(h.days).length) return null;
  var hh = num(h.streak) && h.streak > 1 ? fmt(h.streak) + '-day streak.' : 'Your year, one square a day.';
  var e = ymd(h.streak_end), to = ymd(get(S, 'range.to'));
  if (num(h.streak) && e && !(to && e[0] === to[0] && e[1] === to[1] && e[2] === to[2])) {
    var nd = new Date(Date.UTC(e[0], e[1] - 1, e[2] + 1)); hh += ' Then ' + MLONG[nd.getUTCMonth()] + ' happened.';
  }
  var bits = [];
  if (num(h.longest_break)) bits.push('Longest break: ' + fmt(h.longest_break) + ' day' + (h.longest_break === 1 ? '' : 's') + '.');
  var ls = h.longest_session;
  if (ls && num(ls.minutes)) bits.push('Longest session: ' + Math.floor(ls.minutes / 60) + 'h ' + (ls.minutes % 60) + 'm' + (ls.date ? ' on ' + esc(dShort(ls.date)) : '') + '.');
  return '<p class="k">Every day you prompted</p><p class="h s">' + hh + '</p>' + heat(h.days, X.year) + (bits.length ? '<p class="sub">' + bits.join(' ') + '</p>' : '') + X.foot;
};

F['3am'] = function (S, L, X) {
  var items = arr(L.three_am).length ? arr(L.three_am).filter(function (i) { return i && i.text; }) : safeList(get(S, 'night.items'), X, 'text');
  items = items.slice(0, 4); if (!items.length) return null;
  var c3 = items.filter(function (i) { return /^0?3:/.test(i.time || ''); })[0] || items[0];
  var n = get(S, 'night.count');
  var fb = num(n) && n > 0 ? 'Nobody makes good decisions at 3am. You made ' + fmt(n) + '.' : 'Nobody makes good decisions at 3am.';
  return '<p class="k">Between 1 and 5am you asked about</p><div class="cnt">' + items.map(function (i) { return '<p>' + esc(i.text) + ' <b>' + esc(hm(i.time)) + '</b></p>'; }).join('') + '</div>' +
    art(GIF(X.M, '3am', c3.time ? 'me at ' + hm(c3.time) + 'am' : ''), 1) + '<p class="sub">' + line(L, '3am', fb) + '</p>' + X.foot;
};

F.genres = function (S, L, X) {
  var g = arr(L.genres).filter(function (x) { return x && x.name; }).slice(0, 5); if (!g.length) return null;
  var sub = L.genre_surprise ? 'The genre you didn’t know you had: <b>' + esc(L.genre_surprise) + '</b>.' : line(L, 'genres', 'Mostly ' + esc(g[0].name).toLowerCase() + '.');
  return '<p class="k">Your top task genres</p>' + rk(g.map(function (x) { return {name: esc(x.name), em: num(x.share) ? fmt(x.share) + '%' : ''}; })) + SP + '<p class="sub">' + sub + '</p>' + X.foot;
};

F.projects = function (S, L, X) {
  /* never the real names: the agent's aliases (L.projects), else "project 1", "project 2"… */
  var p = arr(S.projects).filter(function (x) { return x && x.name; }).slice(0, 5); if (!p.length) return null;
  return '<p class="k">Your top projects</p>' + rk(p.map(function (x) { return {name: esc(X.alias(x.name)), em: (num(x.prompts) ? fmt(x.prompts) : '') + (num(x.prs) ? ' · ' + fmt(x.prs) + (x.prs === 1 ? ' PR' : ' PRs') : '')}; })) + SP +
    '<p class="sub">' + line(L, 'projects', 'Most of it went into ' + esc(X.alias(p[0].name)) + '.') + '</p>' + X.foot;
};

F.skills = function (S, L, X) {
  var sk = S.skills || {}, top = named(sk.top, X), t = top[0]; if (!t) return null;
  var c = L.skill_card || {}, rows = [];
  if (num(t.share)) rows.push(['Share of skill calls', fmt(t.share) + '%']);
  if (num(t.calls)) rows.push(['Called', fmt(t.calls) + '×']);
  if (c.move) rows.push(['Special move', esc(c.move)]);
  if (t.first) rows.push(['First used', esc(dShort(t.first))]);
  var r2 = top[1]; if (r2 && r2.name) rows.push(['Runner-up', '/' + esc(r2.name) + (num(r2.calls) ? ' · ' + fmt(r2.calls) + '×' : '')]);
  var of = num(sk.used) && sk.used > 0 ? ' · 1 of ' + fmt(sk.used) : '';
  return '<p class="k">Your No.1 skill</p><div class="tc"><div class="tc-in"><div class="tc-top"><span>Skill' + of + '</span><span>★★★★★</span></div><div class="tc-art' + (t.name.length > 22 ? ' xl' : t.name.length > 11 ? ' l' : '') + '">/' + esc(t.name) + '</div><div class="tc-name">' + (c.title ? esc(c.title) : 'Your go-to') + '</div><div class="tc-st">' +
    rows.map(function (r) { return '<p><span>' + r[0] + '</span><b>' + r[1] + '</b></p>'; }).join('') + '</div></div></div>' + X.foot;
};

F.mcp = function (S, L, X) {
  var m = named(S.mcp, X).slice(0, 5); if (!m.length) return null;
  return '<p class="k">Your top MCP servers</p><p class="h s">The band behind your year</p>' + rk(m.map(function (x) { return {name: esc(x.name), em: num(x.calls) ? fmt(x.calls) : ''}; })) + SP + X.foot;
};

var CLAUDE_FAM = /^(opus|sonnet|haiku|claude)/i;
F.models = function (S, L, X) {
  var mo = S.models || {}, top = arr(mo.top).filter(function (x) { return x && x.name && num(x.share); }); var t = topModel(S);
  if (!t || !num(t.share)) return null;
  var colors = [A, 'var(--c-fg)', 'var(--c-acc2)', 'var(--c-panel)'], parts = top.slice(0, 4).map(function (x, i) { return [x.share, colors[i], esc(x.name) + ' ' + fmt(x.share) + '%']; });
  var others = top.filter(function (x) { return x !== t && x.name !== 'others'; });
  var side = others.filter(function (x) { return CLAUDE_FAM.test(t.name) !== CLAUDE_FAM.test(x.name); })[0] || others[0];
  var meme = side ? MEME(X.M, 'boyfriend', [[String(side.name).toUpperCase() + (num(mo.switches_after_midnight) && mo.switches_after_midnight > 0 ? '\nAT 2AM' : ''), 24, 78, 6], ['ME', 57, 30, 6.5], [String(t.name).toUpperCase(), 82, 62, 6.5]]) : null;
  var sw = mo.switches, fb = num(sw) && sw > 0 ? 'You switched ' + fmt(sw) + ' time' + (sw === 1 ? '' : 's') + (num(mo.switches_after_midnight) && mo.switches_after_midnight === sw ? '. Always after midnight.' : '.') : 'Loyal all year.';
  return '<p class="k">Model loyalty</p><p class="big m">' + fmt(t.share) + '%</p><p class="h s">' + esc(t.name) + ', your ride-or-die</p>' + stack(parts) + legend(parts) + art(meme) + '<p class="sub">' + line(L, 'models', fb) + '</p>' + X.foot;
};

F.army = function (S, L, X) {
  var a = S.army || {}; if (!has(a.subagents)) return null;
  var n = Math.max(1, Math.min(9, num(a.max_parallel_sessions) ? a.max_parallel_sessions : 1)), svg = '';
  var gw = 176 / Math.max(1, n - 1);
  for (var i = 0; i < n; i++) {
    var x = n === 1 ? 100 : 12 + i * gw;
    svg += '<path d="M100 24 L' + x.toFixed(1) + ' 50" stroke="currentColor" stroke-opacity=".3"/><rect x="' + (x - 8).toFixed(1) + '" y="50" width="16" height="12" rx="3" fill="currentColor" fill-opacity=".85"/>';
    for (var j = 0; j < 4; j++) if (seed(i * 7 + j) > .25) svg += '<circle cx="' + (x - 6 + j * 4).toFixed(1) + '" cy="' + (74 + ((i + j) % 3) * 7) + '" r="1.6" fill="var(--c-acc)"/>';
  }
  var cap = (num(a.max_parallel_sessions) ? fmt(a.max_parallel_sessions) + ' session' + (a.max_parallel_sessions === 1 ? '' : 's') + ' at once · ' : '') + times(a.subagents, 'subagent') + ' under them';
  var ARMY = '<svg class="army" viewBox="0 0 200 120" aria-hidden="true"><circle cx="100" cy="14" r="10" fill="var(--c-acc)"/><text x="100" y="17.5" text-anchor="middle" font-size="8" font-weight="700" fill="var(--c-on)">you</text>' + svg +
    '<text x="100" y="112" text-anchor="middle" font-size="7" fill="currentColor" opacity=".7">' + cap + '</text></svg>';
  var bt = arr(a.by_type).filter(function (x) { return x && x.name && num(x.count); }).slice(0, 3), mx = maxOf(bt.map(function (x) { return x.count; }));
  var bs = bt.length ? '<div class="bars">' + bt.map(function (x) { return '<div><span>' + esc(x.name) + '</span><span>' + fmt(x.count) + '</span><i style="--w:' + Math.round(pct(x.count, mx) * .72) + '%"></i></div>'; }).join('') + '</div>' : SP;
  return '<p class="k">You hired</p><p class="big m">' + fmt(a.subagents) + '</p><p class="h s">subagent' + (a.subagents === 1 ? '' : 's') + '</p>' + ARMY + bs + X.foot;
};

F.rig = function (S, L, X) {
  var r = S.rig || {}, rows = [['Harnesses', r.harnesses], ['Hooks', r.hooks], ['MCP servers', r.mcp_servers], ['Skills installed', r.skills_installed], ['Skills you used', r.skills_used], ['CLAUDE.md lines', r.claude_md_lines]].filter(function (x) { return num(x[1]); });
  if (rows.length < 2) return null;
  var ins = r.skills_installed, used = r.skills_used, w = null;
  if (num(ins) && num(used) && ins > 0) { var cap = Math.min(ins, 315), u = Math.min(used, cap); w = waffle([[u, A], [cap - u, FG, .2]], 21); }
  var fb = num(ins) && num(used) ? times(ins, 'skill') + ' installed. You use ' + fmt(used) + '.' : 'Your setup, by the numbers.';
  return '<p class="k">Your rig</p><div class="cnt">' + rows.map(function (x) { return '<p>' + x[0] + ' <b>' + fmt(x[1]) + '</b></p>'; }).join('') + '</div>' + art(w, 1) + '<p class="sub">' + line(L, 'rig', fb) + '</p>' + X.foot;
};

F.level = function (S, L, X) {
  var lv = S.level || {}; if (!num(lv.lv)) return null;
  var feats = lv.features || {}, names = Object.keys(feats);
  var chk = names.length ? '<div class="chk">' + names.map(function (n) { return '<span' + (feats[n] ? '' : ' class="no"') + '>' + esc(n) + '</span>'; }).join('') + '</div>' : '';
  var pts = names.map(function (n) { return ym(feats[n]); }).filter(function (m) { return m != null; }).sort(function (a, b) { return a - b; }).map(function (m) { return [m]; });
  var next = names.filter(function (n) { return !feats[n]; })[0];
  var fb = next ? 'Next level: ' + esc(next.charAt(0).toLowerCase() + next.slice(1)) + '.' : 'Every power feature, unlocked.';
  return '<p class="k">Agent pilot level</p><p class="big">Lv ' + fmt(lv.lv) + '</p>' + (lv.title ? '<p class="h s">' + esc(lv.title) + '</p>' : '') + chk + art(pts.length ? timeline(pts) : null) + '<p class="sub">' + line(L, 'level', fb) + '</p>' + X.foot;
};

F.limits = function (S, L, X) {
  var l = S.limits || {}; if (!has(l.count)) return null;
  var d = arr(l.by_dow), mx = maxOf(d), DOW = ['M', 'T', 'W', 'T', 'F', 'S', 'S'];
  var c = d.length === 7 && mx > 0 ? cols(d.map(function (v, i) { return [DOW[i], fmt(v || 0), pct(v || 0, mx)]; })) : SP;
  var fb = l.top_dow && num(l.top_dow_count) ? fmt(l.top_dow_count) + ' of them on a ' + esc(l.top_dow) + '.' : 'The wall always wins.';
  return '<p class="k">You hit the usage wall</p><p class="big">' + fmt(l.count) + '</p><p class="h s">time' + (l.count === 1 ? '' : 's') + '</p>' + c + '<p class="sub">' + line(L, 'limits', fb) + '</p>' + X.foot;
};

F.receipt = function (S, L, X) {
  var r = S.receipt || {}, c = r.cost || {}; if (!num(c.total) || c.total <= 0) return null;
  var rows = [];
  if (num(c.input)) rows.push(['Input' + (num(r.input_tokens) ? ' ' + bigTok(r.input_tokens) + ' tok' : ''), c.input]);
  if (num(c.output)) rows.push(['Output' + (num(r.output_tokens) ? ' ' + bigTok(r.output_tokens) + ' tok' : ''), c.output]);
  if (num(c.cache)) rows.push(['Cache reads', c.cache]);
  if (num(c.web)) rows.push(['Web searches', c.web]);
  var pt = r.priciest && num(r.priciest.cost) ? pickL(L.priciest) || safeText(r.priciest.text, X) : null;
  var p = r.priciest && num(r.priciest.cost) ? '<hr><p><span>Most expensive sentence:</span><span></span></p><p><span>' + (pt ? '“' + esc(pt) + '”' : '(one very long prompt)') + '</span><span>' + money(r.priciest.cost) + '</span></p>' : '';
  return '<p class="k">The bill you didn’t pay</p><div class="rcpt"><p class="c">AGENT &amp; CO. · EST. ' + esc(X.year) + '</p><hr>' + rows.map(function (x) { return '<p><span>' + x[0] + '</span><span>' + money(x[1]) + '</span></p>'; }).join('') +
    p + '<hr><p class="tot"><span>TOTAL</span><span>' + money(c.total) + '</span></p><p class="c">At list prices. Not what your plan cost.</p><div class="bc"></div></div>';
};

F.wasted = function (S, L, X) {
  var w = S.wasted || {}; if (!num(w.interrupted) || !num(w.kept)) return null;
  var parts = [[w.kept, A, 'kept ' + fmt(w.kept) + '%'], [w.interrupted, 'var(--c-fg)', 'interrupted / reverted ' + fmt(w.interrupted) + '%']];
  if (num(w.ghosted)) parts.push([w.ghosted, 'var(--c-panel)', 'ghosted ' + fmt(w.ghosted) + '%']);
  var fb = num(w.cost) && w.cost > 0 ? '$' + fmt(Math.round(w.cost)) + ' you’ll never see again.' : 'Gone, never to return.';
  return '<p class="k">Tokens you threw away</p><p class="big">' + fmt(w.interrupted) + '%</p>' + stack(parts) + legend(parts) + art(GIF(X.M, 'wasted', fmt(w.interrupted) + '% of my tokens: gone')) + '<p class="h s">' + line(L, 'wasted', fb) + '</p>' + X.foot;
};

F.trust = function (S, L, X) {
  var t = S.trust || {}; if (!num(t.auto)) return null;
  var meme = MEME(X.M, 'harold', [['ME APPROVING ' + fmt(t.auto) + '%\nOF COMMANDS', 50, 10, 8.4], ['WITHOUT READING THEM', 50, 93, 7.8]]);
  var fb = num(t.ask) ? 'It asked first ' + fmt(t.ask) + '% of the time.' : 'Trust, but don’t verify.';
  return '<p class="k">How much you trust your agent</p><p class="big">' + fmt(t.auto) + '%</p><p class="h s">of the time, no permission asked</p>' + art(meme) + '<p class="sub">' + line(L, 'trust', fb) + '</p>' + X.foot;
};

F.patience = function (S, L, X) {
  var p = S.patience || {}; if (!num(p.median_seconds)) return null;
  var b = p.buckets || {}, ks = ['<5s', '<10s', '<30s', '<1m', '>1m'].filter(function (k) { return num(b[k]); }), mx = maxOf(ks.map(function (k) { return b[k]; }));
  var c = ks.length && mx > 0 ? cols(ks.map(function (k) { return [esc(k), fmt(b[k]), pct(b[k], mx)]; }), '%') : SP;
  var fb = (num(p.agent_words) ? 'It wrote ' + times(p.agent_words, 'word') + '. You read ' + (p.agent_words === 1 ? 'it' : 'them') + ' in ' + times(p.median_seconds, 'second') + '. Sure.' : 'Did you even read it?') +
    (num(p.queued) && p.queued > 0 ? ' And ' + times(p.queued) + ' you didn’t wait at all.' : '');
  return '<p class="k">After your agent finished, you replied in</p><p class="big">' + fmt(p.median_seconds) + 's</p>' + c + '<p class="sub">' + line(L, 'patience', fb) + '</p>' + X.foot;
};

F.esc = function (S, L, X) {
  var e = S.esc || {}; if (!has(e.count)) return null;
  var meme = MEME(X.M, 'slap', [['LET ME FIRST\nEXPLORE THE\nWHOLE CODEB—', 26, 10, 4.6, 'bub'], ['ESC', 74, 10, 10, 'bub']]);
  var tiny = num(e.fastest_seconds) ? 'Fastest interrupt: ' + times(e.fastest_seconds, 'second') + '.' + (e.fastest_seconds < 1 ? ' It hadn’t even started.' : '') : '';
  tiny = line(L, 'esc', tiny);
  var after = pickL(L.esc_after) || safeText(e.after, X);
  return '<p class="k">You interrupted your agent</p><p class="big">' + fmt(e.count) + '</p><p class="h s">time' + (e.count === 1 ? '' : 's') + '</p>' +
    (after ? '<p class="sub">What you typed right after:</p><p class="q">' + esc(after) + '</p>' : '') + art(meme) + (tiny ? '<p class="tiny">' + tiny + '</p>' : '') + X.foot;
};

F.ghost = function (S, L, X) {
  var g = S.ghost || {}; if (!has(g.count)) return null;
  var t0 = pickL(L.ghost_text) || (safeList(g.top, X, 'text')[0] || {}).text, d = g.longest_wait_days;
  var meme = MEME(X.M, 'skeleton', [['YOU: “' + (t0 || 'hi') + '”', 50, 8, 11], [num(d) && d > 1 ? 'YOUR AGENT, ' + fmt(d) + '\nDAYS LATER' : 'YOUR AGENT,\nSTILL WAITING', 50, 89, 9.4]]);
  return '<p class="k">Sessions that got one message, then silence</p><p class="big">' + fmt(g.count) + '</p>' + art(meme) + '<p class="sub">' + line(L, 'ghost', 'Your agent is still waiting. It always will be.') + '</p>' + X.foot;
};

F.paste = function (S, L, X) {
  var p = S.paste || {}; if (!num(p.paste_only)) return null;
  var parts = [[p.paste_only, A, 'paste only ' + fmt(p.paste_only) + '%'], [p.paste_words || 0, 'var(--c-fg)', 'paste + words ' + fmt(p.paste_words || 0) + '%'], [p.words_only || 0, 'var(--c-panel)', 'words only ' + fmt(p.words_only || 0) + '%']];
  var w = waffle([[Math.round(p.paste_only), A], [Math.round(p.paste_words || 0), FG, .6], [Math.round(p.words_only || 0), FG, .18]], 10);
  return '<p class="k">Prompts that were just a pasted error</p><p class="big">' + fmt(p.paste_only) + '%</p>' + art(w) + legend(parts) + '<p class="h s">' + line(L, 'paste', 'No words. Not even “help”.') + '</p>' + X.foot;
};

F.groundhog = function (S, L, X) {
  var g = L.groundhog || {}; if (!g.bug || !num(g.times)) return null;
  return '<p class="k">The bug you fixed the most times</p><p class="big">' + fmt(g.times) + '×</p><p class="q">' + esc(g.bug) + '</p>' + art(GIF(X.M, 'groundhog', '6:00am. Same bug.')) +
    (g.months ? '<p class="sub">' + esc(g.months) + '</p>' : '') + '<p class="h s">' + line(L, 'groundhog', 'Same bug. Different month.') + '</p>' + X.foot;
};

F.rage = function (S, L, X) {
  var r = S.rage || {}, c = arr(r.curve).filter(num); if (c.length < 3) return null;
  var p0 = c[0], lo = Math.min.apply(null, c), n = c.length; if (p0 - lo <= 0) return null; var span = p0 - lo;
  var P = c.map(function (v, i) { return [10 + 180 * i / (n - 1), 196 - 178 * Math.max(0, p0 - v) / span]; });
  var d = 'M' + P[0][0].toFixed(1) + ' ' + P[0][1].toFixed(1);
  for (var i = 0; i < n - 1; i++) {
    var a = P[Math.max(0, i - 1)], b = P[i], e = P[i + 1], f = P[Math.min(n - 1, i + 2)];
    d += ' C' + (b[0] + (e[0] - a[0]) / 6).toFixed(1) + ' ' + (b[1] + (e[1] - a[1]) / 6).toFixed(1) + ' ' + (e[0] - (f[0] - b[0]) / 6).toFixed(1) + ' ' + (e[1] - (f[1] - b[1]) / 6).toFixed(1) + ' ' + e[0].toFixed(1) + ' ' + e[1].toFixed(1);
  }
  var fr = c.map(function (v) { return Math.max(0, p0 - v) / span; }), q = P;
  var pick = function (th, lo) { for (var j = lo; j < n - 1; j++) if (fr[j] >= th) return j; return Math.min(n - 2, lo); };
  var i1 = pick(.19, 1), i2 = Math.max(i1 + 1, pick(.6, i1 + 1)); if (i2 >= n - 1) i2 = n - 2; if (i1 >= i2) i1 = Math.max(1, i2 - 1);
  var dot = function (p) { return '<circle cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1) + '" r="4" fill="var(--c-acc)"/>'; };
  var tx = function (x, y, anchor, t, w) { return '<text x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" text-anchor="' + anchor + '"' + (w ? ' font-weight="800"' : '') + '>' + t + '</text>'; };
  var mins = num(r.session_minutes) ? r.session_minutes : null;
  /* "ends in caps" only if you really shouted: ALL CAPS + "that's wrong" in 1%+ of prompts */
  var cn = S.counters || {}, pr = get(S, 'totals.prompts'), lo2 = (num(cn.all_caps) ? cn.all_caps : 0) + (num(cn.thats_wrong) ? cn.thats_wrong : 0);
  var loud = num(pr) && pr > 0 ? lo2 / pr >= .01 : lo2 >= 20;
  var svg = '<svg class="chart rage" viewBox="0 0 200 230" aria-hidden="true"><path d="' + d + '" fill="none" stroke="var(--c-acc)" stroke-width="3.5" stroke-linecap="round"/>' +
    dot(q[0]) + tx(q[0][0] + 8, Math.min(210, q[0][1] + 14), 'start', '“could you please…”') + dot(q[i1]) + tx(Math.max(q[i1][0] + 12, 104), Math.min(212, q[i1][1] + 16), 'start', '“hmm, no”') +
    dot(q[i2]) + tx(q[i2][0] - 10, q[i2][1] - 6, 'end', '“that’s wrong”') + dot(q[n - 1]) + tx(Math.min(194, q[n - 1][0] + 4), Math.max(9, q[n - 1][1] - 10), 'end', '“WHY”', 1) +
    '<text x="10" y="222" opacity=".6" text-anchor="start">min 0</text>' + (mins ? '<text x="190" y="222" opacity=".6" text-anchor="end">min ' + fmt(mins) + '</text>' : '') + '</svg>';
  var fb = num(r.please_drop) && num(r.drop_after_minute) ? 'Your “please” rate drops ' + fmt(r.please_drop) + '% after minute ' + fmt(r.drop_after_minute) + '.' : 'Politeness has a half-life.';
  return '<p class="k">Your average ' + (mins ? fmt(mins) + '-minute ' : 'long ') + 'session</p><p class="h s">' + head(L, 'rage', loud ? 'Starts polite. Ends in caps.' : 'Starts polite. Ends in two words.') + '</p>' + svg + '<p class="sub">' + line(L, 'rage', fb) + '</p>' + X.foot;
};

F.voice = function (S, L, X) {
  var v = S.voice || {}; if (!has(v.count)) return null;
  var vs = pickL(L.voice_sample) || safeText(v.sample, X);
  return '<p class="k">You talked to your agent</p><p class="big">' + fmt(v.count) + '</p><p class="h s">time' + (v.count === 1 ? '' : 's') + ' out loud</p>' + (vs ? '<p class="q">' + esc(vs) + '</p>' : '') +
    art(PH(X.M, 'voice')) + '<p class="sub">' + line(L, 'voice', 'Your neighbours have heard things.') + '</p>' + X.foot;
};

/* your most-used words: the agent's list (L.words), else the safe ones from the stats */
function words(S, L, X) {
  var lw = arr(L.words).filter(function (x) { return x && x.w && num(x.n); });
  return lw.length ? lw : safeList(S.words, X, 'w').filter(function (x) { return num(x.n); });
}
F.cloud = function (S, L, X) {
  var w = words(S, L, X).slice(0, 14); if (w.length < 3) return null;
  var ns = w.map(function (x) { return x.n; }), mx = Math.max.apply(null, ns), mn = Math.min.apply(null, ns);
  var top = w.reduce(function (a, x) { return x.n > a.n ? x : a; }, w[0]);
  var fb = '“' + esc(cap1(top.w)) + '” ' + times(top.n) + '.' + (String(top.w).toLowerCase() === 'actually' ? ' Actually.' : '');
  return '<p class="k">Your most-used words</p><div class="cloud" style="flex:1;align-content:center;gap:2cqw 4cqw">' + w.map(function (x) { return '<span style="--s:' + Math.round(8 + 16 * (mx > mn ? (x.n - mn) / (mx - mn) : 1)) + '">' + esc(x.w) + '</span>'; }).join('') + '</div>' +
    '<p class="sub">' + line(L, 'cloud', fb) + '</p>' + X.foot;
};

F.hits = function (S, L, X) {
  var h = S.hits || {}, t = arr(L.hits).filter(function (x) { return x && x.text && num(x.n); });
  if (!t.length) t = safeList(h.top, X, 'text').filter(function (x) { return num(x.n); });
  if (!t.length) return null;
  var pr = get(S, 'totals.prompts'), sh = pickL(L.hits_shortest) || safeText(h.shortest, X);
  var tail = [sh ? 'Shortest: “' + esc(sh) + '”.' : '', num(h.longest_words) ? 'Longest: ' + times(h.longest_words, 'word') + '.' : ''].filter(Boolean).join(' ');
  return '<p class="sub">' + (num(pr) ? times(pr, 'prompt') + '. ' : '') + 'One rose above them all.</p><p class="q">' + esc(t[0].text) + '</p><p class="big m">×' + fmt(t[0].n) + '</p>' +
    (t.length > 1 ? rk(t.slice(1, 3).map(function (x, i) { return {n: i + 2, name: '“' + esc(x.text) + '”', em: fmt(x.n)}; })) : '') + art(GIF(X.M, 'hits'), 1) + (tail ? '<p class="sub">' + line(L, 'hits', tail) + '</p>' : '') + X.foot;
};

F.receipts = function (S, L, X) {
  var c = S.counters || {}, b23 = c.please_before_23;
  var T = [[c.please, 'times you said please', b23 === true ? 'Mostly before 11pm.' : b23 === false ? 'Mostly after 11pm.' : ''], [c.wtf, 'times you said wtf', b23 === true ? 'Mostly after.' : ''],
    [c.no, 'times you said “no”', 'It kept trying.'], [c.perfect, 'times you said “perfect”', 'It lives for those.'], [c.thats_wrong, 'times you said “that’s wrong”', 'Fair.'], [c.all_caps, 'prompts in ALL CAPS', 'We heard you.']].filter(function (x) { return num(x[0]); });
  if (T.length < 2) return null;
  T.forEach(function (x) { if (x[0] === 1) x[1] = x[1].replace(/^times /, 'time ').replace(/^prompts /, 'prompt '); });
  return '<p class="k">We counted the little things</p><div class="tiles">' + T.map(function (x) { return '<div><b>' + fmt(x[0]) + '</b><span>' + x[1] + '</span>' + (x[2] ? '<small>' + x[2] + '</small>' : '') + '</div>'; }).join('') + '</div>' + X.foot;
};

F.lazy = function (S, L, X) {
  var w = arr(get(S, 'lazy.words_by_month')); var idx = []; w.forEach(function (v, i) { if (num(v)) idx.push(i); });
  if (idx.length < 3) return null; var mx = maxOf(w);
  /* only months with enough prompts (50+) get named in the headline */
  var pm = arr(get(S, 'lazy.prompts_by_month')), ok = pm.length === 12 ? idx.filter(function (i) { return num(pm[i]) && pm[i] >= 50; }) : idx;
  var a = ok[0], b = ok[ok.length - 1], hd;
  if (ok.length < 2) hd = 'Words per prompt, month by month.';
  else hd = w[b] <= w[a] / 2 ? MLONG[a] + ': essays. ' + MLONG[b] + ': “ok”.' : MLONG[a] + ': ' + times(w[a], 'word') + '. ' + MLONG[b] + ': ' + fmt(w[b]) + '.';
  if (ok.length < 2) { a = idx[0]; b = idx[idx.length - 1]; }
  return '<p class="k">Average words per prompt</p><p class="h s">' + head(L, 'lazy', hd) + '</p>' + cols(w.map(function (v, i) { return [MON[i], num(v) ? fmt(v) : '', num(v) ? pct(v, mx) : 0]; })) +
    '<p class="sub">' + line(L, 'lazy', w[b] < w[a] ? 'You trust it more. Or you stopped trying.' : 'Still writing essays.') + '</p>' + X.foot;
};

F.lang = function (S, L, X) {
  var g = S.lang || {}, wk = g.works || {}, br = g.breaks || {}; if (!wk.lang || !br.lang || !num(wk.share) || !num(br.share) || wk.lang === br.lang) return null;
  var ls = pickL(L.lang_sample) || safeText(g.sample_secondary, X);
  var nm = function (c) { return LANG[String(c).toUpperCase()] || esc(c); };
  var st = arr(g.by_state).filter(function (r) { return r && r.state && num(r.en); }).slice(0, 4), base = esc(String(g.primary || wk.lang).toUpperCase());
  var chart = st.length ? V(st.map(function (r, i) {
    var y = 14 + i * 26, w = 150 * r.en / 100;
    return '<text x="0" y="' + (y - 3) + '" font-size="9" opacity=".75">' + esc(r.state) + '</text><rect class="gb2" style="--j:' + i + '" x="0" y="' + y + '" width="' + w.toFixed(1) + '" height="10" rx="2.5" fill="' + A + '"/><rect x="' + (w + 2).toFixed(1) + '" y="' + y + '" width="' + Math.max(0, 148 - w).toFixed(1) + '" height="10" rx="2.5" fill="currentColor" opacity=".3"/><text x="154" y="' + (y + 9) + '" font-size="9">' + base + ' ' + fmt(r.en) + '%</text>';
  }).join(''), '0 0 200 112') : null;
  return '<p class="k">Your languages</p><p class="h s">' + nm(wk.lang) + ' when it works. ' + nm(br.lang) + ' when it breaks.</p><div class="bars"><div><span>When it works · ' + esc(wk.lang) + '</span><span>' + fmt(wk.share) + '%</span><i style="--w:' + wk.share + '%"></i></div><div><span>When it breaks · ' + esc(br.lang) + '</span><span>' + fmt(br.share) + '%</span><i style="--w:' + br.share + '%"></i></div></div>' +
    art(chart) + (ls ? '<p class="q">' + esc(ls) + '</p>' : '') + X.foot;
};

F.phrases = function (S, L, X) {
  var p = arr(L.phrases).filter(function (x) { return x && x.text && num(x.n); });
  if (!p.length) p = safeList(S.phrases, X, 'text').filter(function (x) { return num(x.n); });
  p = p.slice(0, 4); if (!p.length) return null;
  var ar = p.filter(function (x) { return /absolutely right/i.test(x.text); })[0];
  var fb = ar ? 'You were “absolutely right” ' + times(ar.n) + '. You were not.' : 'It said “' + esc(p[0].text) + '” ' + times(p[0].n) + '.';
  return '<p class="k">What your agent said most</p>' + rk(p.map(function (x) { return {name: '“' + esc(x.text) + '”', em: fmt(x.n)}; })) + SP + '<p class="sub">' + line(L, 'phrases', fb) + '</p>' + X.foot;
};

F.caught = function (S, L, X) {
  var c = S.caught || {}; if (!has(c.count)) return null;
  var t = arr(L.caught).filter(function (x) { return x && x.text && num(x.n); });
  if (!t.length) t = safeList(c.top, X, 'text').filter(function (x) { return num(x.n); });
  t = t.slice(0, 3);
  var meme = MEME(X.M, 'pigeon', [['THE AGENT', 27, 82, 6.4], ['A FILE IT\nMADE UP', 79, 13, 5.6], ['IS THIS A REAL PATH?', 50, 95, 6]]);
  return '<p class="k">You caught it making things up</p><p class="big">' + fmt(c.count) + '</p>' + (t.length ? '<div class="cnt">' + t.map(function (x) { return '<p>“' + esc(x.text) + '” <b>' + fmt(x.n) + '</b></p>'; }).join('') + '</div>' : '') +
    art(meme) + '<p class="sub">' + line(L, 'caught', 'Those are the ones you caught.') + '</p>' + X.foot;
};

F.diary = function (S, L, X) {
  var d = arr(L.diary).filter(Boolean).slice(0, 5); if (!d.length) return null;
  return '<p class="k">From your agent’s diary</p><div class="diary">' + d.map(function (x) { return '<p>' + esc(x) + '</p>'; }).join('') + '</div>' + X.foot;
};

F.eras = function (S, L, X) {
  var e = arr(L.eras).filter(function (x) { return x && x.name; }).slice(0, 6); if (e.length < 2) return null;
  return '<p class="k">Your ' + esc(X.year) + ', in eras</p><div class="cal" style="flex:1;grid-auto-rows:1fr">' + e.map(function (x) { return '<div><small>' + esc(x.months || '') + '</small><b>' + esc(x.name) + '</b></div>'; }).join('') + '</div>' + X.foot;
};

F.titles = function (S, L, X) {
  /* titles are written in title case, so a product or client name at the start can't be told apart: only the agent's rewrites (L.titles) show */
  var t = arr(L.titles).filter(Boolean).slice(0, 10); if (t.length < 3) return null;
  return '<p class="k">Your year, in session titles</p><div class="cnt titles" style="flex:1">' + t.map(function (x) { return '<p>' + esc(x) + '</p>'; }).join('') + '</div>' + X.foot;
};

var AX = [['swarm', 'solo', 'swarm'], ['night', 'day', 'night'], ['trusts', 'checks', 'trusts'], ['brief', 'essay', 'brief']];
F.type = function (S, L, X) {
  var t = S.type || {}, ax = t.axes || {}, code = String(t.code || ''); if (code.length !== 4) return null;
  var codeH = '<div class="code">' + AX.map(function (a, i) { var v = ax[a[0]]; return '<div><b>' + esc(code[i]) + '</b><small>' + (num(v) && v < 50 ? a[1] : a[2]) + '</small></div>'; }).join('') + '</div>';
  var axes = '<div class="axes">' + AX.filter(function (a) { return num(ax[a[0]]); }).map(function (a) { return '<p><span>' + a[1] + '</span><i style="--x:' + ax[a[0]] + '%"></i><span>' + a[2] + '</span></p>'; }).join('') + '</div>';
  var sc = null;
  if (num(ax.swarm) && num(ax.night)) {
    var x = 4 + ax.swarm / 100 * 192, y = 116 - ax.night / 100 * 112;
    sc = V(CLOUD.map(function (p) { return '<circle cx="' + p[0] + '" cy="' + p[1] + '" r="2.6" fill="currentColor" opacity=".22"/>'; }).join('') +
      '<path d="M100 4V116M4 60H196" stroke="currentColor" stroke-opacity=".3"/><text x="4" y="56" font-size="9" opacity=".7">solo</text><text x="196" y="56" font-size="9" text-anchor="end" opacity=".7">swarm</text><text x="104" y="12" font-size="9" opacity=".7">night</text><text x="104" y="114" font-size="9" opacity=".7">day</text>' +
      '<circle class="gd" cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="7" fill="' + A + '" stroke="var(--c-bg)" stroke-width="2.5"/><text class="gd" x="' + (x > 40 ? x - 14 : x + 14).toFixed(1) + '" y="' + (y + 4).toFixed(1) + '" font-size="11" text-anchor="' + (x > 40 ? 'end' : 'start') + '">you</text>');
  }
  var sub = line(L, 'type', '');
  return '<p class="k">Your agent type</p><p class="h">' + typeName(S, L) + '</p>' + codeH + axes + art(sc, 1) + (sub ? '<p class="sub">' + sub + '</p>' : '') + X.foot;
};

/* place.kind from the collector (scripts/collect/metrics.py PLACE_KINDS) -> [headline, clock bucket, when]; the photo is media "place-<kind>" */
var PLACES = {
  'kitchen-night': ['A late-night kitchen with one light on', '0-6', 'between midnight and 6am'],
  'office-morning': ['An office in the morning light', '6-12', 'between 6am and noon'],
  'desk-day': ['A desk in broad daylight', '12-18', 'between noon and 6pm'],
  'couch-evening': ['The couch, after dinner', '18-24', 'between 6pm and midnight']
};
F.place = function (S, L, X) {
  var kind = get(S, 'place.kind'), P = PLACES[kind], title = get(L, 'lines.place') || (P && P[0]); if (!title || !P) return null;
  var share = get(S, 'clock.buckets.' + P[1]);
  var why = L.place_why || (num(share) && share > 0 ? 'Because ' + fmt(share) + '% of your prompts landed ' + P[2] + '.' : '');
  var ph = PH(X.M, 'place-' + kind);
  return '<p class="k">Your prompting place</p>' + (ph || SP) + '<p class="h s">' + esc(title) + '</p>' + (why ? '<p class="sub">' + esc(why) + '</p>' : '') + X.foot;
};

F.book = function (S, L, X) {
  var b = L.book || {}; if (!b.title) return null;
  return '<p class="k">If your year were a book</p><div class="book"><div class="bt">' + esc(b.title) + '</div>' + (b.blurb ? '<div class="bs">' + esc(b.blurb) + '</div>' : '') + '<div class="ba">by you &amp; your agent</div></div>' + X.foot;
};

F.roast = function (S, L, X) {
  if (!L.roast) return null;
  return '<p class="k">We asked your agent to be honest</p><div class="split"><div><b>Roast</b><p>' + esc(L.roast) + '</p></div>' + (L.toast ? '<div><b>Toast</b><p>' + esc(L.toast) + '</p></div>' : '') + '</div>' + X.foot;
};

F.summary = function (S, L, X) {
  var T = [], t = S.totals || {}, tm = topModel(S), sk = named(get(S, 'skills.top'), X)[0], mc = named(S.mcp, X)[0], g = arr(L.genres)[0], ws = words(S, L, X), w = ws[0], lv = S.level || {};
  if (num(t.hours)) T.push(['Hours', fmt(Math.round(t.hours))]);
  if (num(t.prompts)) T.push(['Prompts', fmt(t.prompts)]);
  if (sk && sk.name) T.push(['Top skill', '/' + esc(sk.name)]);
  if (mc && mc.name) T.push(['Top MCP', esc(mc.name)]);
  if (g && g.name) T.push(['Top genre', esc(g.name)]);
  if (w && w.w) { var tw = ws.reduce(function (a, x) { return num(x.n) && x.n > a.n ? x : a; }, w); T.push(['Your word', esc(tw.w)]); }
  if (tm) T.push(['Top model', esc(tm.name) + (num(tm.share) ? ' · ' + fmt(tm.share) + '%' : '')]);
  if (num(get(S, 'army.subagents')) && S.army.subagents > 0) T.push(['Subagents', fmt(S.army.subagents)]);
  if (T.length % 2) T = T.slice(0, T.length - 1);
  var book = get(L, 'book.title');
  /* long values get smaller type so the grid never pushes the footer off the card */
  var sz = function (v, wide) { var n = String(v).replace(/&[a-z]+;|<[^>]+>/g, 'x').length; return n > (wide ? 34 : 22) ? ' class="xl"' : n > (wide ? 22 : 13) ? ' class="l"' : ''; };
  var tiles = T.map(function (x, i) { return '<div' + (i === 0 ? ' class="hot"' : '') + '><small>' + x[0] + '</small><b' + sz(x[1]) + '>' + x[1] + '</b></div>'; }).join('') + (book ? '<div class="w"><small>Your year as a book</small><b' + sz(esc(book), 1) + '>' + esc(book) + '</b></div>' : '');
  var r = S.range || {}, cc = get(S, 'sources.claude_code.transcript_days'), note = '';
  if (r.from && r.to) note = 'Covers ' + esc(dShort(r.from)) + ' – ' + esc(dShort(r.to)) + '.' + (num(cc) && num(r.days) && cc < r.days ? ' Claude Code deletes old logs: set cleanupPeriodDays to 400.' : '');
  var tn = typeName(S, L), lvl = num(lv.lv) ? 'Level ' + fmt(lv.lv) + (lv.title ? ' · ' + esc(lv.title) : '') : '';
  return '<p class="k">Your ' + esc(X.year) + ', compacted</p>' + (tn ? '<p class="h s' + (tn.length > 24 ? ' long' : '') + '">' + tn + '</p>' : '') + (lvl ? '<p class="sub">' + lvl + '</p>' : '') + '<div class="sum">' + tiles + '</div>' + (note ? '<p class="note">' + note + '</p>' : '') + X.foot;
};

/* ---------- build ---------- */
/* project aliases (L.projects: {"real name": "public alias"}, else "project 1", "project 2"…), a finder for real project names,
   and a copy of L with any real project name swapped for its alias */
function squash(s) { return String(s).toLowerCase().replace(/[\s_\-]+/g, ''); }
function privacy(S, L) {
  var names = arr(S.projects).map(function (p) { return p && p.name; }).filter(Boolean);
  if (get(S, 'first.project')) names.push(S.first.project);
  var X = {pre: namesRe(names)}, map = L.projects && typeof L.projects === 'object' && !Array.isArray(L.projects) ? L.projects : {}, gen = {}, k = 0;
  arr(S.projects).forEach(function (p) { if (p && p.name && p.name !== '~' && !gen[p.name]) gen[p.name] = 'project ' + (++k); });
  X.alias = function (name) {
    var a = pickL(map[name]);
    if (a && X.pre) { X.pre.lastIndex = 0; if (X.pre.test(a)) a = null; }
    return a || (name === '~' ? 'home folder' : gen[name] || 'a project');
  };
  var scrub = function (v, top) {
    if (typeof v === 'string') return X.pre ? v.replace(X.pre, function (m, pre, nm) { var hit = names.filter(function (n) { return squash(n) === squash(nm); })[0] || names.filter(function (n) { return nameTokens(n).some(function (t) { return t.toLowerCase() === nm.toLowerCase(); }); })[0]; return pre + X.alias(hit || nm); }) : v;
    if (Array.isArray(v)) return v.map(function (x) { return scrub(x); });
    if (v && typeof v === 'object') { var o = {}; Object.keys(v).forEach(function (kk) { o[kk] = top && kk === 'projects' ? v[kk] : scrub(v[kk]); }); return o; }
    return v;
  };
  X.L = scrub(L, true);
  return X;
}
function build(S, L, opt) {
  S = S || {}; L = L || {}; opt = opt || {};
  var year = S.year || (S.range && ymd(S.range.to) ? ymd(S.range.to)[0] : new Date().getFullYear());
  var X = privacy(S, L);
  L = X.L; X.year = year; X.M = opt.media || {}; X.foot = '<div class="foot"><span class="bn">Agents Wrapped ’' + String(year).slice(-2) + '</span><span>@you</span></div>';
  var out = [];
  CARDS.forEach(function (c) {
    var html = null;
    try { html = F[c[0]](S, L, X); } catch (e) { html = null; if (opt.debug) throw e; }
    if (html) out.push({k: c[0], act: c[1], pal: c[2], t: c[3], dur: dur(c[0]), html: '<div class="wc" data-pal="' + c[2] + '">' + html + '</div>'});
  });
  return out;
}
/* the reel: the core + wild cards that have data, topped up from the pool to the same count, in story order */
function reel(cards) {
  var have = {}; cards.forEach(function (c) { have[c.k] = c; });
  var want = CORE.concat(WILD), keys = want.filter(function (k) { return have[k]; }), need = want.length - keys.length;
  POOL.forEach(function (k) { if (need > 0 && have[k] && keys.indexOf(k) < 0) { keys.push(k); need--; } });
  cards.forEach(function (c) { if (need > 0 && keys.indexOf(c.k) < 0) { keys.push(c.k); need--; } });
  return cards.filter(function (c) { return keys.indexOf(c.k) > -1; });
}

var API = {build: build, reel: reel, CARDS: CARDS, ACTS: ACTS, CORE: CORE, WILD: WILD, POOL: POOL, PLACES: PLACES, esc: esc, fmt: fmt, safeText: safeText};
if (typeof module !== 'undefined' && module.exports) module.exports = API; else root.AgentsWrapped = API;
})(typeof window !== 'undefined' ? window : this);
