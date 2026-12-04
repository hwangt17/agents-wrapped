/* Agents Wrapped, web edition: "Save video". Makes a 1080x1920 story video of the cards in the browser, with no upload:
   the story cut (pick: the same cards, in the same order, that Story mode plays), each drawn once with the PNG export
   (templates/live.js, through the viewer's file cache), held for its time in the hold table (HOLD, shared with the story),
   cross-faded into the next, and set to the story's songs (the same chapters, start points and AI-picked songs as web/sound.js).
   Fast path: WebCodecs (H.264 + AAC) into an MP4 with mp4-muxer (web/vendor, MIT), faster than real time.
   Fallback: MediaRecorder on canvas.captureStream() in real time, MP4 where the browser records it, else WebM.
   Music needs the iTunes previews to decode (fetch + decodeAudioData, CORS); if they don't, the video is silent
   and says so. Audio never stops the video.
     AWVideo.ok()       can this browser make a video at all
     AWVideo.make(o)    o = {keys: [card keys], file(i) -> Promise<File> (the card PNG), progress(done, total, phase),
                        signal: {aborted}, all: false} -> Promise<{blob, ext, type, audio: bool, note}>; the story cut
                        (up to 14 cards, see pick) unless o.all, under a minute (fit)
     AWVideo.pick(keys), AWVideo.hold(key), AWVideo.fit(holds), AWVideo.plan(keys, chapterOf, opts), AWVideo.frameAt(plan, f)
                        card choice and timing, pure (tests/test_web.py runs them in node); web/app.js hands pick and hold
                        to the viewer, so Story and Save video play the same cut with the same relative holds */
(function (root) {
'use strict';
var W = 1080, H = 1920, FPS = 30, SR = 44100, VOL = 0.85;
var HOLD = 3.5, TRANS = 0.5, LAST = 4.5, XFADE = 0.8, END_FADE = 1.5;
var CAP = 59, FLOOR = 3.5; /* the video stays under a minute (a longer Story splits); no card gets less than FLOOR */

/* ---------- the story cut (pure) ---------- */
/* The cover, the roast and the summary, then the strongest cards there are, up to MAX, played in story order.
   Never the "get the full stats" card, so the story ends on the summary, the share card (every edition has one). */
var MAX = 14, MUST = ['cover', 'roast', 'summary'], SKIP = ['more'];
var BEST = ['hours', '3am', 'esc', 'models', 'phrases', 'type', 'first', 'genres', 'clock', 'heat', 'level', 'skills', 'rage',
  'receipts', 'wasted', 'caught', 'diary', 'eras', 'book', 'titles', 'hits', 'place', 'cloud', 'army', 'limits', 'trust', 'xposts'];
/* -> indexes into keys, ascending */
function pick(keys, max) {
  max = max || MAX;
  var ok = [], take = {};
  keys.forEach(function (k, i) { if (SKIP.indexOf(k) < 0) ok.push(i); });
  var want = MUST.concat(BEST);
  ok.forEach(function (i) { if (want.indexOf(keys[i]) < 0) want.push(keys[i]); }); /* anything else, in story order */
  for (var w = 0, n = 0; w < want.length && n < max; w++) {
    for (var j = 0; j < ok.length; j++) if (keys[ok[j]] === want[w] && !take[ok[j]]) { take[ok[j]] = 1; n++; break; }
  }
  return ok.filter(function (i) { return take[i]; });
}

/* ---------- the hold table (pure): seconds a card stays in the story; the video keeps the same proportions ---------- */
/* Readable holds: words and charts that take reading get longer. Anything not listed holds DEFAULT. */
var DEFAULT = 5;
var HOLDS = {cover: 4, roast: 8, summary: 7,
  /* charts and long lists */
  clock: 6, heat: 6, genres: 6, models: 6, rage: 6, lazy: 6, limits: 6, receipt: 6, wasted: 6, projects: 6, mcp: 6, army: 6, skills: 6,
  receipts: 6.5, hits: 6.5, titles: 6.5, eras: 6.5, diary: 6.5, caught: 6.5, phrases: 6, book: 6.5, type: 6.5, '3am': 6.5, cloud: 6, xposts: 6.5};
function hold(k) { return Object.prototype.hasOwnProperty.call(HOLDS, k) ? HOLDS[k] : DEFAULT; }
/* the story's holds, scaled by one factor so the whole video fits under CAP seconds (none below FLOOR) */
function fit(holds, cap, floor) {
  cap = cap || CAP; floor = floor || FLOOR;
  var tot = function (s) { return holds.reduce(function (a, h) { return a + Math.max(floor, h * s); }, 0); };
  if (tot(1) <= cap) return holds.slice();
  var lo = 0, hi = 1;
  for (var i = 0; i < 40; i++) { var mid = (lo + hi) / 2; if (tot(mid) <= cap) lo = mid; else hi = mid; }
  return holds.map(function (h) { return Math.max(floor, h * lo); });
}

/* ---------- timing (pure) ---------- */
/* Card i owns frames [f0, f1): its hold (o.holds[i] seconds, or o.hold for every card). The last trans frames of each
   slot cross-fade into the next card, so a card is fully on screen for its hold - trans. The last card holds at least
   LAST. Audio: one run per chapter (cards in a row with the same chapter), each starting at its song's offset,
   cross-faded around the visual transition. */
function plan(keys, chapterOf, o) {
  o = o || {};
  var fps = o.fps || FPS, transF = Math.round((o.trans == null ? TRANS : o.trans) * fps);
  var n = keys.length, xf = o.xfade || XFADE, endFade = o.endFade || END_FADE;
  var secs = keys.map(function (k, i) { var h = o.holds && o.holds[i] != null ? +o.holds[i] : (o.hold || HOLD); return i === n - 1 ? Math.max(h, o.last || LAST) : h; });
  var slots = [], f = 0;
  keys.forEach(function (k, i) { var len = Math.max(transF + 1, Math.round(secs[i] * fps)); slots.push({k: k, f0: f, f1: f + len}); f += len; });
  var frames = f, dur = frames / fps;
  var audio = [];
  keys.forEach(function (k, i) {
    var ch = chapterOf ? chapterOf(k) : '';
    var last = audio[audio.length - 1];
    if (last && last.ch === ch) return;
    var mid = i === 0 ? 0 : (slots[i].f0 - transF / 2) / fps; /* middle of the cross-fade into card i */
    if (last) { last.end = Math.min(dur, mid + xf / 2); last.fadeOut = xf; }
    audio.push({ch: ch, card: i, start: i === 0 ? 0 : Math.max(0, mid - xf / 2), end: dur, fadeIn: i === 0 ? 0.05 : xf, fadeOut: endFade});
  });
  return {fps: fps, transF: transF, n: n, frames: frames, dur: dur, slots: slots, audio: audio};
}
/* what frame f shows: card a, cross-fading into card b (-1 when it's a hold) by mix (0..1); key = a slot's first frame */
function frameAt(P, f) {
  var i = 0;
  while (i < P.n - 1 && f >= P.slots[i].f1) i++;
  var s = P.slots[i], local = f - s.f0, start = (s.f1 - s.f0) - P.transF;
  var r = {a: i, b: -1, mix: 0, key: local === 0};
  if (i < P.n - 1 && P.transF > 0 && local >= start) { r.b = i + 1; r.mix = (local - start + 1) / (P.transF + 1); }
  return r;
}

/* ---------- support ---------- */
var AVC = ['avc1.640028', 'avc1.4d0028', 'avc1.42e028']; /* High, Main, Baseline at level 4.0 (1080x1920 needs 4.0) */
function wcOk() { return !!(root.VideoEncoder && root.VideoFrame && root.Mp4Muxer); }
function recOk() {
  if (!root.MediaRecorder || !root.document) return false;
  var c = document.createElement('canvas'); return typeof c.captureStream === 'function';
}
function ok() { return wcOk() || recOk(); }
function pickAvc() {
  var i = 0;
  return (function next() {
    if (i >= AVC.length) return Promise.resolve(null);
    var codec = AVC[i++], cfg = {codec: codec, width: W, height: H, bitrate: 6e6, framerate: FPS, avc: {format: 'avc'}};
    return VideoEncoder.isConfigSupported(cfg).then(function (s) { return s.supported ? cfg : next(); }, next);
  })();
}
function aacCfg() {
  if (!root.AudioEncoder || !root.AudioData) return Promise.resolve(null);
  var cfg = {codec: 'mp4a.40.2', sampleRate: SR, numberOfChannels: 2, bitrate: 160000};
  return AudioEncoder.isConfigSupported(cfg).then(function (s) { return s.supported ? cfg : null; }, function () { return null; });
}
function recMime(audio) {
  var list = audio ? ['video/mp4;codecs=avc1,mp4a.40.2', 'video/mp4', 'video/webm;codecs=vp9,opus', 'video/webm;codecs=vp8,opus', 'video/webm']
    : ['video/mp4;codecs=avc1', 'video/mp4', 'video/webm;codecs=vp9', 'video/webm;codecs=vp8', 'video/webm'];
  for (var i = 0; i < list.length; i++) if (MediaRecorder.isTypeSupported(list[i])) return list[i];
  return '';
}
function aborted(sig) { if (sig && sig.aborted) { var e = new Error('cancelled'); e.name = 'AbortError'; throw e; } }
function wait(ms) { return new Promise(function (ok) { setTimeout(ok, ms); }); }
/* p, unless the video is cancelled or ms pass first: nothing waits on a card or a song that never comes */
var CARD_MS = 30000, SONG_MS = 25000;
function guard(p, sig, ms) {
  var t = null, t0 = Date.now();
  var stop = new Promise(function (ok, no) {
    t = setInterval(function () {
      if (sig && sig.aborted) { var e = new Error('cancelled'); e.name = 'AbortError'; no(e); }
      else if (ms && Date.now() - t0 > ms) no(new Error('timed out'));
    }, 200);
  });
  return Promise.race([p, stop]).finally(function () { clearInterval(t); });
}

/* ---------- audio: the chapters' previews, mixed to one track as long as the video ---------- */
/* the chapters' songs as the story plays them: web/sound.js's live map (the AI-picked songs once resolved), else media.js */
function songs() { return root.AWSound && root.AWSound.chapters ? root.AWSound.chapters() : ((root.AW_MEDIA || {}).songs || {}).chapters || {}; }
function fetchSong(url) {
  var get = function (init) { return fetch(url, init).then(function (r) { if (!r.ok) throw new Error('song ' + r.status); return r.arrayBuffer(); }); };
  /* the <audio> element may have cached this URL without CORS; ask again past the cache before giving up */
  return get({mode: 'cors'}).catch(function () { return get({mode: 'cors', cache: 'no-store'}); });
}
function mixAudio(P, sig) {
  var S = songs(), want = {};
  P.audio.forEach(function (r) { if (S[r.ch] && S[r.ch].url) want[r.ch] = S[r.ch]; });
  var chs = Object.keys(want);
  if (!chs.length) return Promise.resolve(null);
  var Ctx = root.OfflineAudioContext || root.webkitOfflineAudioContext;
  if (!Ctx) return Promise.reject(new Error('no OfflineAudioContext'));
  var ctx = new Ctx(2, Math.ceil(P.dur * SR), SR), bufs = {};
  return Promise.all(chs.map(function (ch) {
    return fetchSong(want[ch].url).then(function (ab) {
      return new Promise(function (ok, no) { var p = ctx.decodeAudioData(ab, ok, no); if (p && p.then) p.then(ok, no); });
    }).then(function (b) { bufs[ch] = b; });
  })).then(function () {
    aborted(sig);
    P.audio.forEach(function (r) {
      var b = bufs[r.ch]; if (!b) return; /* a chapter with no song stays quiet, as in the story */
      var off = Math.min(+want[r.ch].offset || 0, Math.max(0, b.duration - 1));
      var src = ctx.createBufferSource(), g = ctx.createGain();
      src.buffer = b; src.loop = true; src.loopStart = off; src.loopEnd = b.duration; /* longer than the clip: round again from the start point */
      var fi = Math.min(r.fadeIn, (r.end - r.start) / 2), fo = Math.min(r.fadeOut, (r.end - r.start) / 2);
      g.gain.setValueAtTime(0, r.start); g.gain.linearRampToValueAtTime(VOL, r.start + fi);
      g.gain.setValueAtTime(VOL, r.end - fo); g.gain.linearRampToValueAtTime(0, r.end);
      src.connect(g); g.connect(ctx.destination);
      src.start(r.start, off); src.stop(r.end);
    });
    return ctx.startRendering();
  });
}
function encodeAudio(buf, cfg, muxer, sig) {
  var err = null, enc = new AudioEncoder({output: function (c, m) { muxer.addAudioChunk(c, m); }, error: function (e) { err = e; }});
  var close = function () { try { if (enc.state !== 'closed') enc.close(); } catch (e) { /* already closed */ } };
  try {
    enc.configure(cfg);
    var L = buf.getChannelData(0), R = buf.numberOfChannels > 1 ? buf.getChannelData(1) : L, STEP = 8192;
    for (var o = 0; o < buf.length; o += STEP) {
      aborted(sig); if (err) throw err;
      var n = Math.min(STEP, buf.length - o), d = new Float32Array(n * 2);
      d.set(L.subarray(o, o + n), 0); d.set(R.subarray(o, o + n), n);
      var ad = new AudioData({format: 'f32-planar', sampleRate: SR, numberOfFrames: n, numberOfChannels: 2, timestamp: Math.round(o / SR * 1e6), data: d});
      enc.encode(ad); ad.close();
    }
  } catch (e) { close(); throw e; }
  return enc.flush().then(function () { close(); if (err) throw err; }, function (e) { close(); throw err || e; });
}

/* ---------- drawing ---------- */
function draw(ctx, A, B, mix) {
  ctx.globalAlpha = 1; ctx.drawImage(A, 0, 0, W, H);
  if (!B) return;
  var e = mix * mix * (3 - 2 * mix), s = 1.04 - 0.04 * e; /* the next card fades in from slightly closer */
  ctx.globalAlpha = e; ctx.drawImage(B, (W - W * s) / 2, (H - H * s) / 2, W * s, H * s); ctx.globalAlpha = 1;
}
/* card bitmaps, at most three alive (the one showing, the next, and one loading) */
function bitmaps(o) {
  var have = {};
  return {
    get: function (i) {
      if (!have[i]) have[i] = o.file(i).then(function (f) { return createImageBitmap(f); });
      return guard(have[i], o.signal, CARD_MS);
    },
    drop: function (below) {
      Object.keys(have).forEach(function (k) { if (+k < below) { have[k].then(function (b) { if (b.close) b.close(); }, function () {}); delete have[k]; } });
    },
    clear: function () { this.drop(Infinity); }
  };
}

/* ---------- fast path: WebCodecs + mp4-muxer ---------- */
function encodeWC(P, o, vcfg, abuf, acfg) {
  var sig = o.signal, M = root.Mp4Muxer, target = new M.ArrayBufferTarget();
  var muxer = new M.Muxer({target: target, video: {codec: 'avc', width: W, height: H, frameRate: P.fps},
    audio: abuf && acfg ? {codec: 'aac', numberOfChannels: 2, sampleRate: SR} : undefined, fastStart: 'in-memory', firstTimestampBehavior: 'offset'});
  var cv = document.createElement('canvas'); cv.width = W; cv.height = H;
  var ctx = cv.getContext('2d', {alpha: false}), bm = bitmaps(o), err = null, base = null, baseFor = -1;
  var enc = new VideoEncoder({output: function (c, m) { muxer.addVideoChunk(c, m); }, error: function (e) { err = e; }});
  enc.configure(Object.assign({}, vcfg, {framerate: P.fps, bitrateMode: 'variable', latencyMode: 'quality'}));
  var us = function (f) { return Math.round(f * 1e6 / P.fps); }, f = 0, A = null, B = null;
  var drain = function () { return enc.encodeQueueSize > 4 ? wait(4).then(drain) : null; };
  function step() {
    aborted(sig); if (err) throw err;
    if (f >= P.frames) return null;
    var fr = frameAt(P, f);
    var ready = fr.key || !A ? bm.get(fr.a).then(function (a) {
      A = a; bm.drop(fr.a); if (fr.a + 1 < P.n) bm.get(fr.a + 1).catch(function () {}); /* start drawing the next card while this one holds */
      if (o.progress) o.progress(fr.a + 1, P.n, 'cards');
    }) : null;
    return Promise.resolve(ready).then(function () {
      return fr.b > -1 && !B ? bm.get(fr.b).then(function (b) { B = b; }) : null;
    }).then(function () {
      var vf;
      if (fr.b < 0) {
        /* a hold: draw once, then send the same picture with each frame's time (no redraw, no copy) */
        if (baseFor !== fr.a) { if (base) base.close(); draw(ctx, A, null, 0); base = new VideoFrame(cv, {timestamp: 0}); baseFor = fr.a; }
        vf = new VideoFrame(base, {timestamp: us(f), duration: us(1)});
      } else { draw(ctx, A, B, fr.mix); vf = new VideoFrame(cv, {timestamp: us(f), duration: us(1)}); }
      enc.encode(vf, {keyFrame: fr.key}); vf.close();
      if (fr.b > -1 && frameAt(P, f + 1).key) B = null; /* the next slot starts on that card (fetched again from the cache) */
      f++;
      return drain();
    }).then(step);
  }
  /* inside the chain, so a throw here still reaches the clean-up below */
  var pre = Promise.resolve().then(function () { return abuf && acfg ? encodeAudio(abuf, acfg, muxer, sig) : null; });
  return pre.then(step).then(function () { return enc.flush(); }).then(function () {
    if (err) throw err;
    if (o.progress) o.progress(P.n, P.n, 'finish');
    muxer.finalize();
    return new Blob([target.buffer], {type: 'video/mp4'});
  }).finally(function () {
    if (base) base.close(); bm.clear();
    try { if (enc.state !== 'closed') enc.close(); } catch (e) { /* already closed */ }
  });
}

/* ---------- fallback: MediaRecorder, in real time ---------- */
function encodeRec(P, o, abuf, actx) {
  var sig = o.signal, bm = bitmaps(o), mime = recMime(!!abuf);
  /* draw every card first, so the recording never waits on one (the PNGs stay in the viewer's cache) */
  var i = 0;
  function pre() {
    aborted(sig);
    if (i >= P.n) return null;
    var k = i++;
    return guard(o.file(k), sig, CARD_MS).then(function () { if (o.progress) o.progress(k + 1, P.n, 'cards'); }).then(pre);
  }
  return Promise.resolve(pre()).then(function () {
    var cv = document.createElement('canvas'); cv.width = W; cv.height = H;
    var ctx = cv.getContext('2d', {alpha: false}), stream = cv.captureStream(P.fps), src = null;
    /* the music plays through an AudioContext made in the tap (browsers only start sound after one); if it still
       won't run, record without it rather than wait on a clock that never moves */
    var running = actx ? Promise.race([actx.resume().catch(function () {}), wait(1500)]).then(function () { return actx.state === 'running'; }) : Promise.resolve(false);
    return running.then(function (live) {
    if (abuf && live) {
      var dest = actx.createMediaStreamDestination();
      src = actx.createBufferSource(); src.buffer = abuf; src.connect(dest);
      dest.stream.getAudioTracks().forEach(function (t) { stream.addTrack(t); });
    } else { if (actx) actx.close(); actx = null; }
    var rec = new MediaRecorder(stream, mime ? {mimeType: mime, videoBitsPerSecond: 8e6} : {videoBitsPerSecond: 8e6}), parts = [];
    rec.ondataavailable = function (e) { if (e.data && e.data.size) parts.push(e.data); };
    return bm.get(0).then(function (first) {
      draw(ctx, first, null, 0);
      return new Promise(function (ok, no) {
        var t0 = 0, A = first, B = null, cur = -1, timer = null, done = false;
        var clock = function () { return actx ? actx.currentTime : performance.now() / 1000; };
        var finish = function (e) {
          if (done) return; done = true; clearInterval(timer);
          rec.onstop = function () {
            if (actx) actx.close(); stream.getTracks().forEach(function (t) { t.stop(); }); bm.clear();
            if (e) no(e); else ok({blob: new Blob(parts, {type: (rec.mimeType || mime || 'video/webm').split(';')[0]}), audio: !!src});
          };
          if (rec.state !== 'inactive') rec.stop(); else rec.onstop();
        };
        rec.start(1000);
        if (src) src.start(actx.currentTime + 0.05);
        t0 = clock() + (src ? 0.05 : 0);
        timer = setInterval(function () {
          if (sig && sig.aborted) { var e = new Error('cancelled'); e.name = 'AbortError'; finish(e); return; }
          var f = Math.floor((clock() - t0) * P.fps);
          if (f < 0) return;
          if (f >= P.frames) { finish(); return; }
          var fr = frameAt(P, f);
          if (fr.a !== cur) {
            /* keep the previous card until this one is ready, so nothing draws a closed bitmap */
            cur = fr.a; if (B) A = B; B = null; bm.drop(cur - 1);
            var me = cur; bm.get(cur).then(function (a) { if (cur === me) A = a; }, function () {});
            if (cur + 1 < P.n) bm.get(cur + 1).then(function (b) { if (cur === me) B = b; }, function () {});
            if (o.progress) o.progress(Math.max(0, Math.ceil(P.dur - f / P.fps)), 0, 'record');
          }
          try { if (A) draw(ctx, A, fr.b > -1 && B ? B : null, fr.mix); } catch (e) { /* a bitmap went away mid-swap: keep the last picture */ }
        }, 1000 / P.fps);
      });
    });
    });
  });
}

/* ---------- make ---------- */
function make(o) {
  var sig = o.signal || {}, chapterOf = o.chapterOf || (root.AWSound && root.AWSound.chapterOf);
  /* the highlight reel unless o.all: the planner and drawer see only the picked cards */
  var idx = o.all ? o.keys.map(function (k, i) { return i; }) : pick(o.keys, o.max), file = o.file;
  o = Object.assign({}, o, {keys: idx.map(function (i) { return o.keys[i]; }), file: function (j) { return file(idx[j]); }});
  var P = plan(o.keys, chapterOf, Object.assign({holds: fit(o.keys.map(hold))}, o.timing));
  if (!P.n) return Promise.reject(new Error('no cards'));
  var note = null, SILENT = 'Music couldn’t be added in this browser, so the video is silent.';
  /* made here, inside the tap, in case the video has to be recorded in real time with the music playing */
  var AC = root.AudioContext || root.webkitAudioContext, actx = null;
  if (AC && recOk()) { try { actx = new AC(); } catch (e) { actx = null; } } /* closed below if it isn't needed */
  /* the AI-picked songs may still be looking up (web/sound.js): wait a little for them, never long */
  var songsReady = root.AWSound && root.AWSound.ready ? Promise.race([root.AWSound.ready(), wait(4000)]).catch(function () {}) : Promise.resolve();
  var audio = guard(songsReady.then(function () { return mixAudio(P, sig); }), sig, SONG_MS).catch(function (e) {
    if (e && e.name === 'AbortError') throw e;
    if (root.console) console.warn('video music:', e);
    note = SILENT;
    return null;
  });
  return Promise.all([audio, wcOk() ? pickAvc() : null, wcOk() ? aacCfg() : null]).then(function (r) {
    aborted(sig);
    var abuf = r[0], vcfg = r[1], acfg = r[2];
    var hasSongs = P.audio.some(function (x) { return songs()[x.ch]; });
    /* WebCodecs can draw it but can't write AAC here: record in real time to keep the music, where that works */
    var useRec = !vcfg || (abuf && !acfg && actx && recOk() && /mp4/.test(recMime(true)));
    if (!vcfg && !recOk()) throw new Error('This browser can’t make videos. Try a current Chrome or Safari.');
    if (useRec) {
      return encodeRec(P, o, abuf, actx).then(function (r) {
        var blob = r.blob, webm = /webm/.test(blob.type);
        if (abuf && !r.audio) note = SILENT;
        if (webm) note = (note ? note + ' ' : '') + 'This browser only makes WebM videos; some apps won’t take them.';
        return {blob: blob, type: blob.type, ext: webm ? 'webm' : 'mp4', audio: r.audio, note: note, seconds: P.dur};
      });
    }
    if (actx) actx.close();
    if (abuf && !acfg) { note = SILENT; abuf = null; }
    if (!hasSongs) note = null;
    return encodeWC(P, o, vcfg, abuf, acfg).then(function (blob) {
      return {blob: blob, type: 'video/mp4', ext: 'mp4', audio: !!abuf, note: note, seconds: P.dur};
    });
  }).catch(function (e) { if (actx && actx.state !== 'closed') actx.close(); throw e; });
}

var API = {ok: ok, make: make, pick: pick, hold: hold, fit: fit, plan: plan, frameAt: frameAt, HOLDS: HOLDS, MAX: MAX, CAP: CAP, FLOOR: FLOOR, W: W, H: H};
root.AWVideo = API;
if (typeof module === 'object' && module.exports) module.exports = API;
})(typeof window !== 'undefined' ? window : this);
