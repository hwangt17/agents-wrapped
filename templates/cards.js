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

/* The name signed at the bottom of every card: llm.handle (the person's own first name or handle, set by
   their agent), letters, digits, . _ - only, at most 16 characters; "you" when there is none. */
function handleOf(L) {
  var h = String((L && L.handle) || '').replace(/^@+/, '').replace(/[^\p{L}\p{N}._-]+/gu, '').slice(0, 16);
  return h || 'you';
}

function esc(s) {
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
function num(v) { return typeof v === 'number' && isFinite(v); }
function has(v) { return num(v) && v > 0; } /* a count worth a card */
function arr(v) { return Array.isArray(v) ? v : []; }
/* own keys only: the data comes from a link anyone can make, so never read through to Object.prototype */
function own(o, k) { return o != null && typeof o === 'object' && Object.prototype.hasOwnProperty.call(o, k) ? o[k] : null; }
function get(o, path) { var p = path.split('.'); for (var i = 0; i < p.length; i++) { o = own(o, p[i]); if (o == null) return null; } return o; }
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
/* The Claude Code transcript window, when it is shorter than the range: {since: "7 Oct", days: 58}, else null.
   Cards built on transcripts only (sources.transcript_only_keys) say so. */
function win(S) {
  var since = get(S, 'sources.coverage.transcript_since') || get(S, 'sources.claude_code.oldest_transcript');
  var td = get(S, 'sources.claude_code.transcript_days'), rd = get(S, 'range.days');
  if (!ymd(since) || !num(td) || !num(rd) || td <= 0 || td >= rd) return null;
  return {since: dShort(since), days: td};
}
/* the clock's label: "local time", or "UTC" when the chat edition had no (valid) time zone */
function tzWord(S) { var z = get(S, 'range.tz'); return typeof z === 'string' && /^[A-Za-z0-9+:\-]{1,9}$/.test(z) ? esc(z) : null; }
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
/* everyday English words of 6+ letters (the most common ~1,000 plus dev words), never scrubbed on their own */
var COMMON6 = ('ability absence absolute abstract academic academy accept access accident account accounts accuracy accurate '
  + 'achieve acquire across action actions active activity actress actual actually addition address adopted '
  + 'advance advanced adverse advice affect afford afraid against agency agenda agents aircraft airline alliance '
  + 'almost already although always amazing amount analysis analytics ancient android animal announce annual '
  + 'another answer anthropic anxiety anybody anyone anything anyway anywhere apparent appear applied approach '
  + 'approval archive archives arduino argument around arrange arrival arrive article articles artist aspect '
  + 'assembly assets assignment assignments assistant assume attack attempt attend attention attitude audience '
  + 'author automatic automation autumn avenue average awesome backend background backup backups balance banking '
  + 'barely barrier bathroom battery battle beautiful beauty became because become becoming bedroom before '
  + 'beginning behind believe belong benefit better between beyond bicycle bigger billing billion biology birthday '
  + 'bitbucket bitter blanket blogpost boilerplate booking bookings bootstrap border bottle bottom bought '
  + 'brainstorm branch bridge bright broken brother browser budget bugfix builder building bundler burden business '
  + 'button cabinet calculate calendar camera campaign cancel cannot canvas capable capacity capital captain '
  + 'caption career careful carrier castle catalog category caught center central centre century ceremony certain '
  + 'certainly chairman chamber champion chance change channel chapter character charge charity chatbot chatgpt '
  + 'checker checklist checkout cheese chemical chicken children chocolate choice choose christmas chrome chronic '
  + 'church circle circuit circular citizen classic claude client clients climate clinical closed closer closing '
  + 'clothes cluster coffee collect collection college colonial colors column combat combine comfort coming '
  + 'command commands comment common community company compare compete compiler complete completely complex '
  + 'component components computer concept concern concrete condition conduct conference confident config configs '
  + 'confirm conflict congress connect connection conscious consent consider consist console constant consulting '
  + 'consumer contact contain content contest context continue contract contrast control conversation convert '
  + 'convince copywriting corner correct cotton council counter countries country couple courage course courses '
  + 'cousin coverage covered crawler create creation creative creature credit criminal crisis critical cronjob '
  + 'crucial cultural culture curious current currently custom customer customers damage dancing danger dashboard '
  + 'database dataset daughter dealer dealing debate debugging decade december decide decision decline decrease '
  + 'default defeat defend defense deficit define definite definition degree deliver delivery demand democracy '
  + 'democrat density department depend deploy deployment deposit depression deputy describe desert design '
  + 'designer designs desire desktop despite destroy detail detailed determine develop developer development '
  + 'device devices diabetes dialogue diamond differ different difficult digital dinner direct direction director '
  + 'disabled discount discover discuss discussion disease disorder display distance distant distinct distribution '
  + 'district diverse divided dividend django docker doctor document dollar domain domains domestic dominant '
  + 'dotfiles double download downloads dramatic drawing driver duration during dynamic easily eating economic '
  + 'economy edition editor educated education effect effective efficient effort eighth either election electric '
  + 'electronic elegant element elephant elevator eleven emails embedded embrace emerge emergency emerging emotion '
  + 'emphasis empire employ employee employer employment enable encourage ending energy engine engineer '
  + 'engineering enhance enormous enough ensure entertainment entire entity entrance envelope environment episode '
  + 'equally equals equation equipment escape especially establish estate estimate ethnic evaluate evening events '
  + 'everybody everyone everything evidence evident evolution examine example examples excellent except excess '
  + 'exchange excited exciting exclude execute executive exercise exhibit existence existing expand expect '
  + 'expected expense expensive experience experiment experiments expert explain explanation explicit explore '
  + 'export exports exposure express expression extend extension extensions extent external extreme fabric '
  + 'facility facing factor factory faculty failure fairly fallen familiar family famous farmer fashion father '
  + 'favour feature features february federal feedback feeling fellow female festival fiction fifteen figure '
  + 'filter finally finance financial finding finger finish firebase firefox firmware fiscal fishing fitness '
  + 'fixtures flight flower follow following football forecast foreign forest forever forget formal format '
  + 'formatter former formerly formula fortune forward foster founder fourth fragment framework freedom freeze '
  + 'frequent frequently friend friendly frontend frontier frozen fullstack function functional further future '
  + 'galaxy gallery garden gateway gather gemini gender general generate generous genetic gentle genuine gesture '
  + 'getting github gitlab global golden government gradually graduate graphic graphql greatly ground growing '
  + 'growth guarantee guidance guideline guilty habitat handle handling happen happiness hardly hardware harmony '
  + 'headline health healthy hearing heaven heavily height helpdesk helper helpers helpful heritage heroku herself '
  + 'hidden highly highway himself historical history holder holiday homework honest horror hospital hosting '
  + 'hotfix household housing however hundred hunger hunter hunting husband identity ignore illegal images imagine '
  + 'impact import important imports impossible improve improvement incident include including income increase '
  + 'increasingly indeed independent indicate individual industrial industry infinite influence informal '
  + 'information initial initiative injury innocent inside insight insist install installer instance instant '
  + 'instead instruction insurance integration intelligence intend intense interest interesting interface interim '
  + 'internal internet interval interview introduction inventory invest investment investor invoice invoices '
  + 'involved iphone island itself jacket javascript journal journey judgment junior justice keyboard killer '
  + 'kitchen knowledge kubernetes laboratory labour lambda landing landscape language laravel largely latest '
  + 'latter launch launcher lawyer layout layouts leader leadership leading league learned leather lecture legacy '
  + 'legend legislation length lesson lessons letter libraries library license likely limited linter liquid listen '
  + 'listing literature little living location logger logging logout losing lovely luxury machine magazine mailer '
  + 'mainly maintain majority making manage management manager manner manufacturer marble margin marine market '
  + 'marketing marriage married massive master material matter maximum meaning meanwhile measure medical medicine '
  + 'medium meeting member membership memory mental mentally mention merchant merely message method metrics '
  + 'microservice microservices middle midnight migration migrations military million mineral minimum minister '
  + 'minority minute mirror mission mistake mistral mixture mobile mockup mockups models moderate modern module '
  + 'modules molecule moment momentum mongodb monitor monitoring monkey monorepo morning mortgage mostly mother '
  + 'motion mountain movement moving multiple murder museum musical myself mystery narrow nation national native '
  + 'natural nature nearby nearly needle negative neither nervous netlify network neutral newsletter newspaper '
  + 'nextjs nineteen nobody nonetheless normal normally northern notebook notebooks nothing notice notifier '
  + 'november nuclear number numerous object objective observe obstacle obtain obvious obviously occasion occupied '
  + 'offense offering office officer official ongoing online openai opening operate operation operator opinion '
  + 'opponent opportunity opposite option optional orange orders ordinary organic organization organize origin '
  + 'original others otherwise ourselves outcome output outside overall overcome oxygen package packages painful '
  + 'painted painting palace parallel parent parking parser particle particular particularly partly partner '
  + 'passage passion passport patience patient pattern payment payments penalty pension people pepper percent '
  + 'percentage perfect perform performance perhaps period permanent permit person personal personality '
  + 'perspective philosophy photograph photos phrase physician picture pipeline pipelines planet planner plastic '
  + 'player playground please pleased pleasure plenty plugin plugins pocket poetry police policy political '
  + 'politics pollution popular population portfolio portion position positive possibility possible postgres '
  + 'potato potential poverty powder powerful practical practice praise precise predict prefer preference '
  + 'preferences pregnant premium preparation prepare presence present presentation president pressure pretty '
  + 'prevent preview previous primary prince princess principle printer priorities priority prison prisoner '
  + 'privacy private probably problem procedure process produce producer product production products professional '
  + 'professor profile profiles profit profound program programming progress project promise proper properly '
  + 'property proposal prospect protect protection protein protest protocol prototype prototypes provide provider '
  + 'province psychology public publication publish punishment purchase purple purpose pursue puzzle python '
  + 'qualified quality quarter question queues quickly racing radical random rapidly rarely raspberry rather '
  + 'rating rational reaction reader reading reality really reason receive received recent recently recommend '
  + 'record recorder recover recovery reduce refactor reference reflect reform regarding region regional register '
  + 'regular regulation relate related relation relationship relative release releases relevant reliable relief '
  + 'religion religious remain remaining remains remember reminder reminders remote removal remove repair repeat '
  + 'replace report reporter reports representative republic reputation request require requirement rescue '
  + 'research reserve resident resist resistance resolution resolve resort resource respect respond response '
  + 'responsible restaurant restore result results resume retail retain retirement return reveal revenue reverse '
  + 'review revolution reward riding rising robots robust rocket router rubber ruling runner running safari safety '
  + 'salary sample samples sandbox satellite satisfy saving scanner schedule scheduler schema schemas scheme '
  + 'scholar school science scientist scraper scratch scratchpad screen script scripts search season second secret '
  + 'secretary secrets section sector secure segment select selection seller senior sensor sensors sentence '
  + 'sentiment separate sequence series serious server serverless servers service services session setting '
  + 'settings settle settlement several severe shadow shared shareholder shelter shooting shopping shortly should '
  + 'shoulder sidewalk signal significant signin signup silence silent silver similar similarly simple simply '
  + 'single sister sitting situation sketch sketches slight slightly smooth social society socket sockets software '
  + 'soldier solely solution somebody someone something sometimes somewhat somewhere sounds source southern '
  + 'speaker special specialist specific speech spending spirit sponsor spread spreadsheet spring sprites sqlite '
  + 'square stable staging standard starter starting startup statement static station statistics status steady '
  + 'stolen storage strain strange strategic strategy stream streams street strength stress stretch strict strike '
  + 'striking string stripe stroke strong strongly structure struggle student studies studio styles stylesheet '
  + 'subject submit substance subtitle succeed success successful sudden suffer sufficient suggest suggestion '
  + 'suitable summaries summary summer summit supabase superior supplier supply support supporter suppose supreme '
  + 'surely surface surgery surprise surprised survey survival survive suspect sustain svelte sweeping switch '
  + 'symbol symptom system tables tackle talent target taught teacher teaching technical technique technology '
  + 'teenager telephone telescope temperature template templates temple tender tennis terminal territory tester '
  + 'testing thanks theater themes therapy therefore thesis thinking thirty though thought thousand thread threat '
  + 'throat through throughout ticket tickets timber tissue together tokens tomorrow tonight totally tourist '
  + 'toward tracing tracker tracking tradition traffic training transcribe transcript transcripts transfer '
  + 'transition translate translation translator transport travel treatment treaty tribal trouble tunnel tutorial '
  + 'tutorials twelve twenty twilio typescript typical typically ubuntu unable understand understanding '
  + 'unfortunately uniform unique united unittest universe university unknown unless unlike unlikely unusual '
  + 'update updater upgrade upload uploads useful utilities utility vacation valley valuable variable variation '
  + 'varied variety various vegetable vehicle vendor vendors venture vercel version versus vertical veteran victim '
  + 'victory videos viewer village violence violent virtual visible vision visitor visual visualization volatile '
  + 'volume waiting walker walking warning wealth weather webapp webhook webhooks website websites wedding weekend '
  + 'weekly weight welcome welfare western whatever whenever whereas wherever whether widget widgets willing '
  + 'window windows winner winter wireframe withdraw within without witness wonder wonderful wooden worker workers '
  + 'workflow workflows working worldwide writer writing written yellow yourself ').trim().split(' ').reduce(function (o, w) { o[w] = 1; return o; }, {});
/* name -> its distinctive words (6+ letters, not everyday words), so "acmecorp-website" is also caught as "acmecorp".
   The full name is always scrubbed (namesRe); a single word only when it can't be an ordinary word. */
function nameTokens(n) {
  return String(n).split(/[\s_\-.]+/).filter(function (t) { t = t.toLowerCase(); return t.length >= 6 && !own(GENERIC, t) && !own(COMMONW, t) && !own(COMMON6, t) && !/^\d+$/.test(t); });
}
/* a regex that finds any real project name (any spacing of - _ and blanks) or a distinctive word from one */
function namesRe(names) {
  /* capped (40 names, 60 characters, 6 words each) and built from escaped literals only, so matching stays linear */
  var ok = names.filter(function (n) { n = String(n || '').trim(); return n.length >= 3 && n.length <= 60 && n.split(/[\s_\-]+/).length <= 6 && n !== '~' && !own(GENERIC, n.toLowerCase()); }).slice(0, 40);
  var parts = ok.map(function (n) { return String(n).trim().split(/[\s_\-]+/).filter(Boolean).map(reEsc).join('[\\s_\\-]*'); });
  ok.forEach(function (n) { nameTokens(n).forEach(function (t) { var e = reEsc(t); if (parts.indexOf(e) < 0) parts.push(e); }); });
  parts.sort(function (x, y) { return y.length - x.length; });
  return parts.length ? new RegExp('(^|[^\\p{L}\\p{N}_])(' + parts.join('|') + ')(?=$|[^\\p{L}\\p{N}_])', 'giu') : null;
}
/* exact money amounts ("$16,326", "₩3.4M", "50만원", "1,200 USD"): never shown (chat/CHAT.md "What may be shown").
   Money in general ("budget spreadsheet") is fine. */
var MONEY = /\$\s?(?:\d{2}|\d[.,]\d|\d\s?(?:k|m|bn)\b)|[€£¥₩]\s?\d|\d[\d,.]*\s?(?:원|만|억|천만|천\s?원)|\b\d[\d,.]*\s?(?:k|m|bn|thousand|million|billion)?\s?(?:usd|eur|gbp|krw|jpy|dollars?|bucks|euros?)\b/i;
/* tool, app, model, skill and MCP names may be shown (chat/CHAT.md "What may be shown"): these capitalised words
   pass the name check below, as do the person's own skill, MCP server, model and tool names (privacy() adds them) */
var TOOLW = ('claude chatgpt codex gemini grok cursor copilot windsurf opus sonnet haiku fable mythos gpt openai anthropic mcp api cli sdk '
  + 'figma github gitlab vercel supabase firebase netlify heroku cloudflare aws gcp azure slack notion linear jira discord telegram whatsapp '
  + 'docker kubernetes python javascript typescript react next.js nextjs vue svelte swift swiftui xcode kotlin rust golang node node.js deno bun '
  + 'postgres postgresql mysql sqlite redis mongodb stripe tailwind css html sql json yaml markdown ios android macos linux windows ubuntu '
  + 'chrome safari firefox excel sheets docs gmail drive dropbox zoom obsidian raycast homebrew npm pnpm git vim neovim vscode terminal '
  + 'tmux bash zsh playwright puppeteer selenium jest pytest django flask fastapi rails laravel wordpress shopify webflow framer canva '
  + 'midjourney whisper ollama llama mistral deepseek qwen hugging huggingface langchain').split(' ').reduce(function (o, w) { o[w] = 1; return o; }, {});
function toolWord(t, X) { t = String(t || '').replace(/^[\/]+/, '').replace(/[^\p{L}\p{N}._-]+$/u, '').replace(/[.]+$/, '').toLowerCase(); return !!t && (own(TOOLW, t) || !!(X && X.tools && own(X.tools, t))); }
/* a strict check for a raw snippet: no paths, @, links, long numbers, money amounts, project names, or capitalised
   words mid-sentence (unless they are tool names). "/skill" is fine when it is one of the person's own skills. */
function safeText(s, X) {
  if (s == null) return null; s = String(s).trim(); if (!s) return null;
  var bare = s.replace(/(^|\s)\/([A-Za-z0-9][\w-]*)(?=$|[\s.,!?:;)])/g, function (m, pre, n) { return X && X.tools && own(X.tools, n.toLowerCase()) ? pre + n : m; });
  if (/[\/\\~@]/.test(bare) || URLISH.test(s) || /\d{6,}/.test(s) || MONEY.test(s)) return null;
  if (X && X.pre) { X.pre.lastIndex = 0; if (X.pre.test(s)) return null; }
  if (CJK.test(s) && /\s/.test(s)) return null; /* names can't be told apart in these scripts: single words only */
  var w = s.split(/\s+/);
  for (var i = 0; i < w.length; i++) {
    var t = w[i].replace(/^[“"'‘(\[«¿¡*_]+/, '');
    if (!/^\p{Lu}/u.test(t)) continue;
    if (i === 0 || /[.!?…]["”’)\]]*$/.test(w[i - 1])) continue;
    if (/^I(?:$|['’](?:m|ll|ve|d)\b)/.test(t)) continue;
    if (toolWord(t, X)) continue;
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
    if (i === hi && o.val) {
      /* a long value label near an edge is anchored to that edge instead of running off the chart */
      var cx = Math.min(186, Math.max(14, x + bw / 2)), half = String(o.val).replace(/&[a-z]+;/g, 'x').length * 3.1, an = 'middle';
      if (cx - half < 2) { cx = 2; an = 'start'; } else if (cx + half > 198) { cx = 198; an = 'end'; }
      s += '<text x="' + cx.toFixed(1) + '" y="' + (y - 5).toFixed(1) + '" font-size="11" text-anchor="' + an + '">' + o.val + '</text>';
    }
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
function heatRef(days) {
  var vals = Object.keys(days || {}).map(function (k) { return own(days, k); }).filter(num).sort(function (a, b) { return a - b; });
  return vals.length ? vals[Math.floor((vals.length - 1) * .9)] || vals[vals.length - 1] : 1;
}
function heatV(n, ref) { return Math.round((num(n) && n > 0 ? Math.max(.18, Math.min(1, n / (ref || 1))) : 0) * 100); }
/* months: [first, last] month index to draw (the chat list crops to the months it covers); default all twelve */
function heat(days, year, months) {
  var ref = heatRef(days), h = '', m0 = months ? months[0] : 0, m1 = months ? months[1] : 11;
  MON.forEach(function (m, r) {
    if (r < m0 || r > m1) return;
    h += '<u>' + m + '</u>';
    for (var d = 0; d < 31; d++) {
      var key = year + '-' + ('0' + (r + 1)).slice(-2) + '-' + ('0' + (d + 1)).slice(-2), n = own(days, key);
      h += '<i style="--v:' + heatV(n, ref) + '%"></i>';
    }
  });
  return '<div class="heat"' + (m1 - m0 < 11 ? ' style="grid-auto-rows:minmax(0,6cqw);align-content:center"' : '') + '>' + h + '</div>';
}
/* a short window (up to 16 weeks), as whole weeks Monday to Sunday: a row a week, a month label where a month starts,
   and the days outside the window [a, z] (as [y, m, d]) drawn blank */
function heatWeeks(days, a, z) {
  var ref = heatRef(days), t0 = Date.UTC(a[0], a[1] - 1, a[2]), t1 = Date.UTC(z[0], z[1] - 1, z[2]);
  var start = t0 - ((new Date(t0).getUTCDay() + 6) % 7) * 864e5, end = t1 + (6 - (new Date(t1).getUTCDay() + 6) % 7) * 864e5;
  var h = '<u></u>' + ['M', 'T', 'W', 'T', 'F', 'S', 'S'].map(function (d) { return '<u class="d">' + d + '</u>'; }).join('');
  for (var w = start; w <= end; w += 7 * 864e5) {
    var lab = '';
    for (var i = 0; i < 7; i++) { var dd = new Date(w + i * 864e5); if (w + i * 864e5 >= t0 && (dd.getUTCDate() === 1 || w + i * 864e5 === t0)) { lab = MSHORT[dd.getUTCMonth()]; break; } }
    h += '<u>' + lab + '</u>';
    for (var j = 0; j < 7; j++) {
      var t = w + j * 864e5;
      h += t < t0 || t > t1 ? '<i class="o"></i>' : '<i style="--v:' + heatV(own(days, new Date(t).toISOString().slice(0, 10)), ref) + '%"></i>';
    }
  }
  return '<div class="heat wk">' + h + '</div>';
}

/* a meme: an imgflip template with our own captions (labels: [text, x%, y%, size%, 'bub'?, widthCap?]) */
function MEME(M, k, labels) {
  var m = get(M, 'meme.' + k); if (!m) return null;
  var W = m.w, H = m.h, s = m.src ? '<image href="' + esc(m.src) + '" width="' + W + '" height="' + H + '" preserveAspectRatio="xMidYMid slice"/>' : '<rect width="' + W + '" height="' + H + '" fill="#222"/>';
  labels.forEach(function (l, i) {
    var lines = String(l[0]).split('\n'), bub = l[4] === 'bub', mx = Math.max.apply(null, lines.map(function (t) { return t.length; }).concat([1])),
      fs = Math.min(l[3] * W / 100, (l[5] || (bub ? 44 : 90)) * W / 100 / (mx * (bub ? .62 : .5))), y0 = l[2] * H / 100 - (lines.length - 1) * fs * .55;
    /* the colours and fonts are also presentation attributes, so in-browser PNG export (html-to-image) keeps them */
    s += '<text class="' + (bub ? 'mt mb' : 'mt') + '" style="--j:' + i + '"' + (bub ? ' fill="#111" stroke="none" font-family="Arial,Helvetica,sans-serif" font-weight="800"' : ' fill="#fff" stroke="#000" font-family="Impact,\'Arial Black\',sans-serif"') + ' x="' + (l[1] * W / 100).toFixed(1) + '" y="' + y0.toFixed(1) + '" font-size="' + fs.toFixed(1) + '" text-anchor="middle" dominant-baseline="middle"' + (bub ? '' : ' stroke-width="' + (fs / 9).toFixed(1) + '" paint-order="stroke" stroke-linejoin="round"') + '>' +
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
  ['eras', 'you', 6, 'Your eras'], ['titles', 'you', 1, 'Your session titles'], ['xposts', 'you', 3, 'Your year on X'], ['type', 'you', 2, 'Your 4-letter agent type'], ['place', 'you', 3, 'Where you prompt'], ['book', 'you', 4, 'Your year as a book'], ['roast', 'you', 5, 'Roast and toast'],
  ['summary', 'end', 6, 'Your summary'], ['more', 'end', 3, 'Get the full stats']
];
/* quick edition (chat, no export yet): only the cards the agent can write from what it already knows, no stats.
   L.via 'answers': the interview edition (the assistant knew nothing about them, so it asked); L.app 'grok': made in Grok or
   Grok Bot, whose export isn't read; L.x_posts: themes of
   their public X posts (Grok Bot, opt-in) */
var QUICK = ['cover', 'genres', '3am', 'type', 'diary', 'eras', 'titles', 'xposts', 'book', 'roast', 'summary', 'more'];
/* chat-list edition (no export; link q:2): real chat counts from the chat list. Link src: 'claude' (recent_chats, by
   last-active time; the default, older links have no src) or 'chatgpt' (the ~40 recent chats ChatGPT shows the model).
   LIST_S / LIST_L mirror scripts/collect/chat.py LIST_PUBLIC / LIST_LLM: anything else in the link is ignored. */
var LIST = ['cover', 'hours', 'clock', 'heat', '3am', 'genres', 'diary', 'eras', 'titles', 'type', 'place', 'book', 'roast', 'summary', 'more'];
var LIST_S = {year: null, range: ['from', 'to', 'days', 'tz', 'since'], totals: ['chats', 'chats_by_month'], clock: ['buckets', 'hourly', 'peak'],
  heat: ['days', 'streak', 'streak_end', 'longest_break'], night: ['count', 'by_hour'], place: ['kind']};
var LIST_L = ['handle', 'genres', 'genre_surprise', 'three_am', 'type_name', 'type_code', 'type_why', 'diary', 'eras', 'titles', 'book', 'roast', 'toast', 'place_why', 'songs'];
var LIST_COUNTED = ['hours', 'clock', 'heat', '3am', 'genres', 'place', 'summary'];
var LIST_FOOT = 'From your Claude.ai chat list (chats in Projects not included)';
/* per source: footnote, cover line, "more" card note, and the time words (ChatGPT's list may not be by last activity) */
var LIST_SRC = {
  claude: {foot: LIST_FOOT, cover: 'Chat-list edition · from your Claude.ai chat list', gone: 'Incognito, deleted and Project chats aren’t on your chat list.',
    by: 'Counted by when each chat was last active.', act: ' (by last activity)', month: 'Chats per month (by last activity)', hour: 'Chats by hour (last active)', place: '% of your chats were last active '},
  chatgpt: {foot: 'From your recent ChatGPT history (the last chats ChatGPT shows)', cover: 'Chat-list edition · from your recent ChatGPT history',
    gone: 'ChatGPT shows only your most recent chats. Temporary and deleted chats aren’t in it.',
    by: 'Counted from the times ChatGPT shows for your recent chats.', act: '', month: 'Chats per month', hour: 'Chats by hour', place: '% of your recent chats fell '}
};
function listSrc(src) { return typeof src === 'string' && own(LIST_SRC, src) ? src : 'claude'; }
var LIST_T = {hours: 'Chats this year', clock: 'Chat clock', heat: 'Days in a chat', '3am': 'Your late-night chats', genres: 'Top chat genres', titles: 'Your chat titles', place: 'Where you chat', more: 'Get the full stats'};
var ACTS = ['open', 'when', 'stack', 'rig', 'habits', 'words', 'agent', 'you', 'end'];
var CORE = ['cover', 'hours', 'clock', 'genres', 'skills', 'models', 'level', 'wasted', 'esc', 'rage', 'receipts', 'phrases', 'type', 'roast', 'summary'];
var WILD = ['first', '3am', 'ghost', 'groundhog', 'caught'];
/* cards that fill a reel slot when a core or wild card has no data, best first */
var POOL = ['hits', 'lang', 'patience', 'paste', 'lazy', 'trust', 'limits', 'receipt', 'voice', 'heat', 'projects', 'mcp', 'army', 'rig', 'cloud', 'diary', 'eras', 'titles', 'place', 'book'];
/* card key -> its stats key, where they differ (for sources.transcript_only_keys) */
var STATS_KEY = {titles: 'session_titles'};
/* cards with a mascot slot (shown only in looks with a real mascot, today b-claude; scripts/mascots.py) */
var MASC = ['cover', 'summary', 'more'];
function dur(k) { return k === 'cover' ? 2.5 : k === 'summary' ? 4.5 : 3; }

/* the quick edition's text rule: no numbers (drops shares, times, counts and any text with a digit) */
function nod(v) {
  if (typeof v === 'string') return /\d/.test(v) ? undefined : v;
  if (Array.isArray(v)) return v.map(nod).filter(function (x) { return x !== undefined; });
  if (v && typeof v === 'object') { var o = {}; Object.keys(v).forEach(function (k) { if (k === 'share' || k === 'time' || k === 'n') return; var x = nod(v[k]); if (x !== undefined) o[k] = x; }); return o; }
  return typeof v === 'number' ? undefined : v;
}
/* q:2 stats: only LIST_S (counts, dates, fixed labels) */
function listStats(S) {
  var o = {};
  Object.keys(LIST_S).forEach(function (k) {
    var v = own(S, k), subs = LIST_S[k]; if (v == null) return;
    if (!subs) { o[k] = v; return; }
    if (typeof v !== 'object' || Array.isArray(v)) return;
    var w = {}; subs.forEach(function (f) { var x = own(v, f); if (x != null) w[f] = x; }); o[k] = w;
  });
  return o;
}
/* type_why: one short line per letter of type_code, in order; a line with a digit becomes '' so the others keep their letter */
function whyList(v) { return arr(v).slice(0, 4).map(function (x) { return typeof x === 'string' && !/\d/.test(x) ? x.slice(0, 140) : ''; }); }
/* q:2 llm: the quick rule for every text; the only numbers are genres[].share (0-100) and three_am[].time (HH:MM) */
function listLlm(L) {
  var o = {};
  LIST_L.forEach(function (k) { var v = own(L, k); if (v == null || k === 'genres' || k === 'three_am') return; v = k === 'type_why' ? whyList(v) : nod(v); if (v !== undefined) o[k] = v; });
  o.genres = arr(own(L, 'genres')).filter(function (x) { return x && typeof x.name === 'string' && x.name.trim() && !/\d/.test(x.name); }).map(function (x) {
    var y = {name: x.name}; if (num(x.share) && x.share >= 0 && x.share <= 100) y.share = x.share; return y; });
  o.three_am = arr(own(L, 'three_am')).map(function (x) { return typeof x === 'string' ? {text: x} : x; }).filter(function (x) {
    return x && typeof x.text === 'string' && x.text.trim() && !/\d/.test(x.text); }).map(function (x) {
    var y = {text: x.text}; if (typeof x.time === 'string' && /^(?:[01]?\d|2[0-3]):[0-5]\d$/.test(x.time)) y.time = x.time; return y; });
  return o;
}
/* what the counted cards cover when the call budget ran out: "Your last 200 chats, since 3 Jun"; null when complete */
function coverage(S) {
  var since = get(S, 'range.since'), n = get(S, 'totals.chats');
  return ymd(since) && num(n) && n > 0 ? 'Your last ' + times(n, 'chat') + ', since ' + dShort(since) : null;
}
function typeName(S, L) { return L.type_name ? esc(L.type_name) : get(S, 'type.code') ? 'Type ' + esc(S.type.code) : null; }
/* skills and MCP servers with a name. Tool and skill names are shown as they are (chat/CHAT.md "What may be shown"). */
function named(list, X) { return arr(list).filter(function (x) { return x && typeof x.name === 'string' && x.name; }); }
function topModel(S) { var t = arr(get(S, 'models.top')).filter(function (m) { return m && m.name && m.name !== 'others'; }); return t[0] || null; }

var F = {};

F.cover = function (S, L, X) {
  var r = S.range || {}, y = X.year;
  var k = r.from && r.to ? esc(dShort(r.from)) + ' – ' + esc(dShort(r.to)) + (num(r.days) ? ' · ' + times(r.days, 'day') : '') : esc(y);
  var tools = X.quick ? 'Quick edition · ' + (X.answers ? 'from your answers' : 'from what your AI already knows about you') : X.list ? X.ls.cover : arr(S.tools).map(esc).join(' · ');
  if (X.quick) k = 'Quick edition';
  if (X.list && X.cov) k = esc(X.cov);
  return '<p class="k">' + k + '</p>' + SP + '<p class="big" style="font-size:17cqw;line-height:.95">Your<br>' + esc(y) + ',<br>wrapped.</p>' + SP + (tools ? '<p class="sub">' + tools + '</p>' : '') + X.foot;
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
  return '<p class="k">Your ' + esc(X.year) + ' started at</p><p class="big">' + esc(f.time) + '</p><p class="sub">' + (f.date ? esc(dLong(f.date)) + (tzWord(S) ? ' (' + tzWord(S) + '). ' : ', local time. ') : '') + line(L, 'first', fb) + '</p>' +
    art(GIF(X.M, 'first')) + quote + (where ? '<p class="tiny">' + where + '</p>' : '') + X.foot;
};

F.hours = function (S, L, X) {
  if (X.list) {
    /* chats, not hours: counted by last activity; a partial list charts only the months it reaches. A short window
       (ChatGPT's ~40 recent chats, or a busy Claude.ai list) charts days (up to 31) or weeks (up to 16) from heat.days;
       weeks end on the last day, so only the oldest one can be partial (where the window starts anyway) */
    var c = S.totals || {}; if (!has(c.chats)) return null;
    var cm = arr(c.chats_by_month), ch = null, since = ymd(get(S, 'range.since')), m0 = since ? since[1] - 1 : 0, to = ymd(get(S, 'range.to')), hd = get(S, 'heat.days');
    var span = since && to ? Math.round((Date.UTC(to[0], to[1] - 1, to[2]) - Date.UTC(since[0], since[1] - 1, since[2])) / 864e5) + 1 : 0;
    if (span > 0 && span <= 112 && hd && typeof hd === 'object') {
      var per = span <= 31 ? 1 : 7, nb = Math.ceil(span / per), off = span - nb * per, wv = [], wl = [], wd = [];
      for (var b = 0; b < nb; b++) {
        var n0 = 0, i0 = Math.max(0, off + b * per), d0 = new Date(Date.UTC(since[0], since[1] - 1, since[2] + i0));
        for (var j = i0; j < off + (b + 1) * per; j++) { var x = own(hd, new Date(Date.UTC(since[0], since[1] - 1, since[2] + j)).toISOString().slice(0, 10)); if (num(x)) n0 += x; }
        wv.push(n0); wd.push(d0.getUTCDate() + ' ' + MSHORT[d0.getUTCMonth()]); wl.push(wd[b]);
      }
      if (maxOf(wv) > 0) {
        var hw = wv.lastIndexOf(maxOf(wv));
        ch = bars(wv, wl, {hi: hw, step: Math.ceil(nb / 4), gap: per === 1 ? 1.5 : 3, val: fmt(wv[hw]) + (per === 1 ? ' on ' + wd[hw] : ' in the week of ' + wd[hw]), title: (per === 1 ? 'Chats per day' : 'Chats per week') + X.ls.act});
      }
    }
    if (!ch && cm.length === 12 && maxOf(cm) > 0) {
      var v = cm.slice(m0), hi2 = v.indexOf(maxOf(v));
      ch = bars(v, MON.slice(m0), {hi: hi2, val: fmt(v[hi2]) + ' in ' + MLONG[hi2 + m0], title: X.ls.month});
    }
    return '<p class="k">' + (since ? 'Since ' + esc(dShort(S.range.since)) + ' you were in' : 'This year you were in') + '</p><p class="big">' + fmt(c.chats) + '</p><p class="h">' + (c.chats === 1 ? 'chat' : 'chats') + '</p>' +
      art(ch) + '<p class="sub">' + X.ls.by + '</p>' + X.foot;
  }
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
    chart = bars(hr, ['0', '', '', '', '', '', '6', '', '', '', '', '', '12', '', '', '', '', '', '18', '', '', '', '', ''], {hi: hi, val: ('0' + hi).slice(-2) + ':00', gap: 1.5, title: X.list ? X.ls.hour : 'Prompts by hour'});
  } else if (num(pk.hour)) hi = pk.hour;
  var fb = [pk.dow ? 'Busiest day: ' + esc(pk.dow) + '.' : '', hi != null ? 'Busiest hour: ' + ('0' + hi).slice(-2) + ':00.' : ''].filter(Boolean).join(' ') || 'Your busiest hours, in your own time zone.';
  return '<p class="k">Your ' + (X.list ? 'chat' : 'prompt') + ' clock (' + (tzWord(S) || 'local time') + ')</p><p class="h">' + SHIFT[top] + '</p>' + stubs + art(chart) + '<p class="sub">' + line(L, 'clock', fb) + '</p>' + X.foot;
};

F.heat = function (S, L, X) {
  var h = S.heat || {}; if (!h.days || !Object.keys(h.days).length) return null;
  /* chat list: a chat shows only on its last-active day, so the streak is a lower bound and the break an upper bound */
  var hh = num(h.streak) && h.streak > 1 ? (X.list ? 'At least ' + fmt(h.streak) + ' days in a row.' : fmt(h.streak) + '-day streak.') : X.list ? 'Your chats, one square a day.' : 'Your year, one square a day.';
  var e = ymd(h.streak_end), to = ymd(get(S, 'range.to'));
  if (num(h.streak) && h.streak > 1 && e && !(to && e[0] === to[0] && e[1] === to[1] && e[2] === to[2])) {
    /* "Then <month> happened" only when the streak ran to the end of a month and the next month is in the range;
       else the chat list says when it ended */
    var nd = new Date(Date.UTC(e[0], e[1] - 1, e[2] + 1)), nt = Date.UTC(nd.getUTCFullYear(), nd.getUTCMonth(), 1);
    if (nd.getUTCMonth() !== e[1] - 1 && (!to || nt <= Date.UTC(to[0], to[1] - 1, to[2]))) hh += ' Then ' + MLONG[nd.getUTCMonth()] + ' happened.';
    else if (X.list) hh = hh.replace(/\.$/, ', up to ' + esc(dShort(h.streak_end)) + '.');
  }
  /* the chat list draws only the window it covers: whole weeks when it's short (up to 16 weeks), else whole months */
  var grid = null, a = ymd(get(S, 'range.since') || get(S, 'range.from')) || ymd(Object.keys(h.days).sort()[0]), z = to || ymd(Object.keys(h.days).sort().pop());
  if (X.list && a && z && a[0] === z[0]) {
    var span = Math.round((Date.UTC(z[0], z[1] - 1, z[2]) - Date.UTC(a[0], a[1] - 1, a[2])) / 864e5) + 1;
    if (span > 0) grid = span <= 112 ? heatWeeks(h.days, a, z) : heat(h.days, X.year, [a[1] - 1, z[1] - 1]);
  }
  var bits = [];
  if (num(h.longest_break)) bits.push('Longest break: ' + (X.list ? 'up to ' : '') + fmt(h.longest_break) + ' day' + (h.longest_break === 1 ? '' : 's') + '.');
  var ls = h.longest_session;
  if (ls && num(ls.minutes)) bits.push('Longest session: ' + Math.floor(ls.minutes / 60) + 'h ' + (ls.minutes % 60) + 'm' + (ls.date ? ' on ' + esc(dShort(ls.date)) : '') + '.');
  return '<p class="k">' + (X.list ? 'Days you were in a chat' : 'Every day you prompted') + '</p><p class="h s">' + hh + '</p>' + (grid || heat(h.days, X.year)) + (bits.length ? '<p class="sub">' + bits.join(' ') + '</p>' : '') + X.foot;
};

F['3am'] = function (S, L, X) {
  if (X.quick) {
    /* no times in the quick edition: just the 3am energy */
    var v = arr(L.three_am).map(function (i) { return typeof i === 'string' ? i : i && i.text; }).filter(function (t) { return typeof t === 'string' && t; }).slice(0, 4);
    if (!v.length) return null;
    return '<p class="k">Your 3am energy</p><div class="cnt">' + v.map(function (t) { return '<p>' + esc(t) + '</p>'; }).join('') + '</div>' +
      art(GIF(X.M, '3am', ''), 1) + '<p class="sub">' + line(L, '3am', 'Nobody makes good decisions at 3am.') + '</p>' + X.foot;
  }
  var items = arr(L.three_am).length || X.list ? arr(L.three_am).filter(function (i) { return i && i.text; }) : safeList(get(S, 'night.items'), X, 'text');
  items = items.slice(0, 4); if (!items.length) return null;
  var c3 = items.filter(function (i) { return /^0?3:/.test(i.time || ''); })[0] || items[0];
  var n = get(S, 'night.count');
  if (X.list && num(n) && n < 3) return null; /* one or two late chats aren't a card (the summary still counts them) */
  var fb = num(n) && n > 0 ? 'Nobody makes good decisions at 3am. You made ' + fmt(n) + '.' : 'Nobody makes good decisions at 3am.';
  if (X.list) fb = num(n) && n > 0 ? 'Nobody makes good decisions at 3am. You were in ' + times(n, 'chat') + ' that late.' : 'Nobody makes good decisions at 3am.';
  return '<p class="k">' + (X.list ? 'Your chats between 1 and 5am' + (tzWord(S) ? ' (' + tzWord(S) + ')' : '') : 'Between 1 and 5am' + (tzWord(S) ? ' (' + tzWord(S) + ')' : '') + ' you asked about') + '</p><div class="cnt">' + items.map(function (i) { return '<p>' + esc(i.text) + ' <b>' + esc(hm(i.time)) + '</b></p>'; }).join('') + '</div>' +
    art(GIF(X.M, '3am', c3.time ? 'me at ' + hm(c3.time) + 'am' : ''), 1) + '<p class="sub">' + line(L, '3am', fb) + '</p>' + X.foot;
};

F.genres = function (S, L, X) {
  var g = arr(L.genres).filter(function (x) { return x && x.name; }).slice(0, 5); if (!g.length) return null;
  var sub = L.genre_surprise ? 'The genre you didn’t know you had: <b>' + esc(L.genre_surprise) + '</b>.' : line(L, 'genres', 'Mostly ' + esc(g[0].name).toLowerCase() + '.');
    var shares = !X.quick && g.some(function (x) { return num(x.share); });
  return '<p class="k">Your top ' + (X.list ? 'chat' : 'task') + ' genres' + (X.quick ? X.guess : '') + '</p>' + rk(g.map(function (x) { return {name: esc(x.name), em: !X.quick && num(x.share) ? fmt(x.share) + '%' : ''}; })) + SP + '<p class="sub">' + sub + '</p>' +
    (shares ? '<p class="tiny">' + (X.list ? 'Shares of the chats seen, sorted by your agent.' : 'Shares are your agent’s rough guess.') + '</p>' : '') + X.foot;
};

F.projects = function (S, L, X) {
  /* never the real names: the agent's aliases (L.projects), else "project 1", "project 2"… */
  var p = arr(S.projects).filter(function (x) { return x && x.name; }).slice(0, 5); if (!p.length) return null;
  /* PR counts only where there are some (they come from the transcripts, so they carry the window note) */
  var prs = p.some(function (x) { return has(x.prs); }), w = win(S), tot = get(S, 'totals.prompts');
  var most = num(p[0].prompts) && num(tot) && tot > 0 && p[0].prompts * 2 >= tot;
  return '<p class="k">Your top projects</p>' + rk(p.map(function (x) { return {name: esc(X.alias(x.name)), em: (num(x.prompts) ? fmt(x.prompts) : '') + (has(x.prs) ? ' · ' + fmt(x.prs) + (x.prs === 1 ? ' PR' : ' PRs') : '')}; })) + SP +
    '<p class="sub">' + line(L, 'projects', (most ? 'Most of it went into ' : 'Top of the list: ') + esc(X.alias(p[0].name)) + '.') + '</p>' + (prs && w ? '<p class="note">PRs since ' + esc(w.since) + '</p>' : '') + X.foot;
};

F.skills = function (S, L, X) {
  var sk = S.skills || {}, top = named(sk.top, X), t = top[0]; if (!t) return null;
  var c = L.skill_card || {}, rows = [];
  /* all_time: Claude Code's lifetime counter, so the counts say "all-time"; a "first used" date in the transcripts'
     first month is just where the logs start, so it isn't shown */
  var all = sk.all_time === true, w = win(S), early = arr(get(S, 'sources.coverage.skills_first_earliest_seen'));
  if (num(t.share)) rows.push([all ? 'Share of calls, all-time' : 'Share of skill calls', fmt(t.share) + '%']);
  if (num(t.calls)) rows.push([all ? 'Called, all-time' : 'Called', fmt(t.calls) + '×']);
  if (c.move) rows.push(['Special move', esc(c.move)]);
  if (t.first && !(w && early.indexOf(t.name) > -1)) rows.push(['First used', esc(dShort(t.first))]);
  var r2 = top[1]; if (r2 && r2.name) rows.push(['Runner-up', '/' + esc(r2.name) + (num(r2.calls) ? ' · ' + fmt(r2.calls) + '×' : '')]);
  var of = num(sk.used) && sk.used > 0 ? ' · 1 of ' + fmt(sk.used) : '';
  return '<p class="k">Your No.1 skill</p><div class="tc"><div class="tc-in"><div class="tc-top"><span>Skill' + of + '</span><span>★★★★★</span></div><div class="tc-art' + (t.name.length > 22 ? ' xl' : t.name.length > 11 ? ' l' : '') + '">/' + esc(t.name) + '</div><div class="tc-name">' + (c.title ? esc(c.title) : 'Your go-to') + '</div><div class="tc-st">' +
    rows.map(function (r) { return '<p><span>' + r[0] + '</span><b>' + r[1] + '</b></p>'; }).join('') + '</div></div></div>' + X.foot;
};

F.mcp = function (S, L, X) {
  var m = named(S.mcp, X).slice(0, 5); if (!m.length) return null;
  var w = win(S);
  return '<p class="k">Your top MCP servers</p><p class="h s">' + (w ? 'The band behind your last ' + times(w.days, 'day') : 'The band behind your year') + '</p>' + rk(m.map(function (x) { return {name: esc(x.name), em: num(x.calls) ? fmt(x.calls) : ''}; })) + SP + X.foot;
};

/* Model family of a models.top name: every Claude model (Opus, Sonnet, Haiku, Fable, Mythos) is one family. */
function family(n) { n = String(n || '').toLowerCase(); return /^(opus|sonnet|haiku|fable|mythos|claude)/.test(n) ? 'claude' : /^(gpt|o\d|codex|chatgpt)/.test(n) ? 'gpt' : /^gemini/.test(n) ? 'gemini' : /^grok/.test(n) ? 'grok' : n; }
F.models = function (S, L, X) {
  var mo = S.models || {}, top = arr(mo.top).filter(function (x) { return x && x.name && num(x.share); }); var t = topModel(S);
  if (!t || !num(t.share)) return null;
  var colors = [A, 'var(--c-fg)', 'var(--c-acc2)', 'var(--c-panel)'], parts = top.slice(0, 4).map(function (x, i) { return [x.share, colors[i], esc(x.name) + ' ' + fmt(x.share) + '%']; });
  var others = top.filter(function (x) { return x !== t && x.name !== 'others'; });
  /* the "distracted boyfriend" only for a real rival (another model family); "at 2am" only when the
     after-midnight switches went to that family (models.after_midnight_to) */
  var rivals = others.filter(function (x) { return family(x.name) !== family(t.name); });
  var night = mo.after_midnight_to && family(mo.after_midnight_to) !== family(t.name) && num(mo.switches_after_midnight) && mo.switches_after_midnight > 0 ? mo.after_midnight_to : null;
  var side = night ? (rivals.filter(function (x) { return family(x.name) === family(night); })[0] || {name: night}) : rivals[0];
  var meme = side ? MEME(X.M, 'boyfriend', [[String(side.name).toUpperCase() + (night ? '\nAT 2AM' : ''), 24, 78, 6], ['ME', 57, 30, 6.5], [String(t.name).toUpperCase(), 82, 62, 6.5]]) : null;
  var sw = mo.switches, fb = num(sw) && sw > 0 ? 'You switched models ' + fmt(sw) + ' time' + (sw === 1 ? '' : 's') + (night && mo.switches_after_midnight === sw ? ', always after midnight.' : '.') : (side ? 'Mostly ' + esc(t.name) + ', with a side of ' + esc(side.name) + '.' : 'Loyal all year.');
  /* a "cheated" line from llm.json only stands when there's a real rival to cheat with */
  var own = typeof L.lines === 'object' && L.lines && L.lines.models;
  var sub = own && /cheat|2 ?am|after midnight/i.test(own) && !night ? fb : line(L, 'models', fb);
  return '<p class="k">Model loyalty</p><p class="big m">' + fmt(t.share) + '%</p><p class="h s">' + esc(t.name) + ', your ride-or-die</p>' + stack(parts) + legend(parts) + art(meme) + '<p class="sub">' + sub + '</p>' + X.foot;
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
  /* a feature first seen in the transcripts' first month may be older than the logs: no dot for it */
  var early = win(S) ? arr(get(S, 'sources.coverage.level_earliest_seen')) : [];
  var pts = names.filter(function (n) { return early.indexOf(n) < 0; }).map(function (n) { return ym(feats[n]); }).filter(function (m) { return m != null; }).sort(function (a, b) { return a - b; }).map(function (m) { return [m]; });
  var next = names.filter(function (n) { return !feats[n]; })[0];
  var fb = next ? 'Next level: ' + esc(next.charAt(0).toLowerCase() + next.slice(1)) + '.' : 'Every power feature, unlocked.';
  return '<p class="k">Agent pilot level</p><p class="big">Lv ' + fmt(lv.lv) + '</p>' + (lv.title ? '<p class="h s">' + esc(lv.title) + '</p>' : '') + chk + art(pts.length ? timeline(pts) : null) + '<p class="sub">' + line(L, 'level', fb) + '</p>' + X.foot;
};

F.limits = function (S, L, X) {
  var l = S.limits || {}; if (!has(l.count)) return null;
  var d = arr(l.by_dow), mx = maxOf(d), DOW = ['M', 'T', 'W', 'T', 'F', 'S', 'S'];
  var c = d.length === 7 && mx > 0 ? cols(d.map(function (v, i) { return [DOW[i], fmt(v || 0), pct(v || 0, mx)]; })) : SP;
  var n = l.top_dow_count, fb = 'The wall always wins.';
  if (l.top_dow && num(n) && n > 0) fb = l.count === 1 ? 'It was a ' + esc(l.top_dow) + '.' : n === l.count ? 'All of them on a ' + esc(l.top_dow) + '.' : n === 1 ? 'Never twice on the same day.' : fmt(n) + ' of them on a ' + esc(l.top_dow) + '.';
  return '<p class="k">You hit the usage wall</p><p class="big">' + fmt(l.count) + '</p><p class="h s">time' + (l.count === 1 ? '' : 's') + '</p>' + c + '<p class="sub">' + line(L, 'limits', fb) + '</p>' + X.foot;
};

F.receipt = function (S, L, X) {
  var r = S.receipt || {}, c = r.cost || {}; if (!num(c.total) || c.total <= 0) return null;
  var rows = [];
  /* rows that round to $0.00 say nothing */
  if (num(c.input) && c.input >= .005) rows.push(['Input' + (num(r.input_tokens) ? ' ' + bigTok(r.input_tokens) + ' tok' : ''), c.input]);
  if (num(c.output) && c.output >= .005) rows.push(['Output' + (num(r.output_tokens) ? ' ' + bigTok(r.output_tokens) + ' tok' : ''), c.output]);
  if (num(c.cache) && c.cache >= .005) rows.push(['Cache reads', c.cache]);
  if (num(c.web) && c.web >= .005) rows.push(['Web searches', c.web]);
  var w = win(S);
  var pt = r.priciest && num(r.priciest.cost) ? pickL(L.priciest) || safeText(r.priciest.text, X) : null;
  var p = r.priciest && num(r.priciest.cost) ? '<hr><p><span>Most expensive sentence:</span><span></span></p><p><span>' + (pt ? '“' + esc(pt) + '”' : '(one very long prompt)') + '</span><span>' + money(r.priciest.cost) + '</span></p>' : '';
  return '<p class="k">The bill you didn’t pay</p><div class="rcpt"><p class="c">AGENT &amp; CO. · ' + (w ? 'SINCE ' + esc(w.since.toUpperCase()) : 'EST. ' + esc(X.year)) + '</p><hr>' + rows.map(function (x) { return '<p><span>' + x[0] + '</span><span>' + money(x[1]) + '</span></p>'; }).join('') +
    p + '<hr><p class="tot"><span>TOTAL</span><span>' + money(c.total) + '</span></p><p class="c">At list prices. Not what your plan cost.</p><div class="bc"></div></div>' + X.foot;
};

F.wasted = function (S, L, X) {
  var w = S.wasted || {}; if (!num(w.interrupted) || !num(w.kept)) return null;
  /* shares of replies (not tokens); the $ is what the cut-off replies cost at list prices */
  var parts = [[w.kept, A, 'kept ' + fmt(w.kept) + '%'], [w.interrupted, 'var(--c-fg)', 'cut off ' + fmt(w.interrupted) + '%']];
  if (has(w.ghosted)) parts.push([w.ghosted, 'var(--c-panel)', 'never answered ' + fmt(w.ghosted) + '%']);
  var fb = num(w.cost) && w.cost > 0 ? '$' + fmt(Math.round(w.cost)) + ' of replies you cut off.' : 'Gone, never to return.';
  return '<p class="k">Replies you cut off</p><p class="big">' + fmt(w.interrupted) + '%</p>' + stack(parts) + legend(parts) + art(GIF(X.M, 'wasted', fmt(w.interrupted) + '% of my replies: cut off')) + '<p class="h s">' + line(L, 'wasted', fb) + '</p>' + X.foot;
};

F.trust = function (S, L, X) {
  var t = S.trust || {}; if (!num(t.auto)) return null;
  var meme = MEME(X.M, 'harold', [['ME LETTING IT RUN\n' + fmt(t.auto) + '% OF THE TIME', 50, 10, 8.4], ['NO QUESTIONS ASKED', 50, 93, 7.8]]);
  var fb = num(t.ask) ? 'It asked first ' + fmt(t.ask) + '% of the time.' : 'Trust, but don’t verify.';
  return '<p class="k">How much you trust your agent</p><p class="big">' + fmt(t.auto) + '%</p><p class="h s">of the time, no permission asked</p>' + art(meme) + '<p class="sub">' + line(L, 'trust', fb) + '</p>' + X.foot;
};

F.patience = function (S, L, X) {
  var p = S.patience || {}; if (!num(p.median_seconds)) return null;
  var b = p.buckets || {}, ks = ['<5s', '<10s', '<30s', '<1m', '>1m'].filter(function (k) { return num(b[k]); }), mx = maxOf(ks.map(function (k) { return b[k]; }));
  var c = ks.length && mx > 0 ? cols(ks.map(function (k) { return [esc(k), fmt(b[k]), pct(b[k], mx)]; }), '%') : SP;
  /* agent_words and median_seconds are both medians: a typical reply, a typical answer. "Sure." only when
     that would be faster than anyone reads (over 400 words a minute) */
  var fast = num(p.agent_words) && p.agent_words * 60 > 400 * Math.max(1, p.median_seconds);
  var fb = num(p.agent_words) ? 'A typical reply: ' + times(p.agent_words, 'word') + '. A typical answer: ' + times(p.median_seconds, 'second') + ' later.' + (fast ? ' Sure.' : '') : 'Did you even read it?';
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
  return '<p class="k">Prompts that were just a pasted error</p><p class="big">' + fmt(p.paste_only) + '%</p>' + art(w) + legend(parts) + '<p class="h s">' + line(L, 'paste', p.paste_only >= 30 ? 'No words. Not even “help”.' : p.paste_only >= 10 ? 'Sometimes the error says it all.' : 'Mostly your own words. Respect.') + '</p>' + X.foot;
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
  /* labels go in story order along x (polite -> hmm, no -> that's wrong -> WHY), with WHY at the curve's real peak
     (its lowest "please" rate) and the two middle labels at a third and two thirds of the way there, on a rising ladder
     so they read in order even on a jagged curve; a peak too early for them drops them */
  var q = P, pk = c.indexOf(lo);
  var i1 = pk >= 2 ? Math.max(1, Math.round(pk / 3)) : -1, i2 = pk >= 3 ? Math.min(pk - 1, Math.max(i1 + 1, Math.round(2 * pk / 3))) : -1;
  var top = q[pk][1], y0 = Math.min(210, q[0][1] + 14), yW = Math.max(12, top - 10);
  var yl = function (f) { return y0 + (yW - y0) * f; };
  var dot = function (p) { return '<circle cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1) + '" r="4" fill="var(--c-acc)"/>'; };
  var tx = function (x, y, anchor, t, w) { return '<text x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" text-anchor="' + anchor + '"' + (w ? ' font-weight="800"' : '') + '>' + t + '</text>'; };
  var tick = function (p, y) { var gap = y - p[1]; return Math.abs(gap) < 16 ? '' : '<line x1="' + p[0].toFixed(1) + '" y1="' + (p[1] + (gap > 0 ? 5 : -5)).toFixed(1) + '" x2="' + p[0].toFixed(1) + '" y2="' + (y + (gap > 0 ? -11 : 4)).toFixed(1) + '" stroke="var(--c-acc)" stroke-width="1" opacity=".45"/>'; };
  var clampX = function (x) { return Math.max(40, Math.min(160, x)); };
  var wx = q[pk][0], wa = wx > 150 ? 'end' : wx < 50 ? 'start' : 'middle', wX = wa === 'end' ? Math.min(194, wx + 4) : wa === 'start' ? Math.max(6, wx - 4) : wx;
  var mins = num(r.session_minutes) ? r.session_minutes : null;
  /* "ends in caps" only if you really shouted: ALL CAPS + "that's wrong" in 1%+ of prompts */
  var cn = S.counters || {}, pr = get(S, 'totals.prompts'), lo2 = (num(cn.all_caps) ? cn.all_caps : 0) + (num(cn.thats_wrong) ? cn.thats_wrong : 0);
  var loud = num(pr) && pr > 0 ? lo2 / pr >= .01 : lo2 >= 20;
  var svg = '<svg class="chart rage" viewBox="0 0 200 230" aria-hidden="true"><path d="' + d + '" fill="none" stroke="var(--c-acc)" stroke-width="3.5" stroke-linecap="round"/>' +
    dot(q[0]) + tx(q[0][0] + 2, y0, 'start', '“could you please…”') +
    (i1 > 0 ? dot(q[i1]) + tick(q[i1], yl(1 / 3)) + tx(clampX(q[i1][0]), yl(1 / 3), 'middle', '“hmm, no”') : '') +
    (i2 > 0 ? dot(q[i2]) + tick(q[i2], yl(2 / 3)) + tx(clampX(q[i2][0]), yl(2 / 3), 'middle', '“that’s wrong”') : '') +
    dot(q[pk]) + tx(wX, yW, wa, '“WHY”', 1) +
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

/* your most-used words: the agent's vetted list (L.words). Without it, only habit words from a fixed list,
   never arbitrary tokens from the prompts (those can be names, companies, places). */
var HABIT = ('actually wait fix please pls just again why hmm ok okay quick real really still maybe sure yes yeah yep no nope '
  + 'now try check look thanks thank sorry hey help work works working same broken error bug simple instead basically literally '
  + 'honestly perfect great nice cool continue go do fine good better wrong right more less also only first next done again '
  + 'make add remove change update test run build ship deploy undo revert retry explain rewrite shorter longer cleaner faster '
  + 'lol wtf ugh oops damn').split(' ').concat(['real quick', 'one more', 'one more thing', 'go ahead', 'do it', 'try again'])
  .reduce(function (o, w) { o[w] = 1; return o; }, {});
function words(S, L, X) {
  var lw = arr(L.words).filter(function (x) { return x && typeof x.w === 'string' && x.w && num(x.n); });
  return lw.length ? lw : arr(S.words).filter(function (x) { return x && typeof x.w === 'string' && own(HABIT, x.w.toLowerCase()) && num(x.n); });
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
  var T = [[c.please, 'times you said please', b23 === true ? 'Mostly before 11pm.' : b23 === false ? 'Mostly after 11pm.' : ''], [c.wtf, 'times you said wtf', c.wtf_after_23 === true ? 'Mostly after 11pm.' : ''],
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
  /* three entries or fewer: a page sized to them, in larger type, instead of a half-blank one */
  var short = d.length <= 3, page = '<div class="diary' + (short ? ' s' : '') + '">' + d.map(function (x) { return '<p>' + esc(x) + '</p>'; }).join('') + '</div>';
  return '<p class="k">From your agent’s diary</p>' + (short ? SP + page + SP : page) + X.foot;
};

/* an era's months ("Mar–Apr", "Jan", "Jun - Sep", "November to January") -> month indexes 0-11, or null */
function eraMonths(s) {
  var p = String(s || '').toLowerCase().split(/\s*(?:–|—|-|\bto\b)\s*/).filter(Boolean), ix = function (w) { var i = MSHORT.map(function (m) { return m.toLowerCase(); }).indexOf(w.slice(0, 3)); return /^[a-z]+$/.test(w) ? i : -1; };
  if (!p.length || p.length > 2) return null;
  var a = ix(p[0]), z = ix(p[p.length - 1]), out = [];
  if (a < 0 || z < 0) return null;
  for (var i = a; out.length < 12; i = (i + 1) % 12) { out.push(i); if (i === z) break; }
  return out;
}
/* chat list: an era's months only when they all lie in the window [m0, m1]; "Late Sep" only for the month the window
   starts in, "Dec so far" only for the month it ends in */
function eraIn(s, m0, m1) {
  var t = String(s || '').trim().toLowerCase(), late = /^late\s+/.test(t), sofar = /\s+so far$/.test(t);
  var ms = eraMonths(t.replace(/^late\s+/, '').replace(/\s+so far$/, ''));
  if (!ms || (late && ms[0] !== m0) || (sofar && ms[ms.length - 1] !== m1)) return null;
  return ms.every(function (m) { return m >= m0 && m <= m1; }) ? ms : null;
}
F.eras = function (S, L, X) {
  var e = arr(L.eras).filter(function (x) { return x && x.name; }).slice(0, 6); if (e.length < 2) return null;
  /* chat-list edition: each era's chat count from its months (only when the list covers all of them) */
  var cm = X.list ? arr(get(S, 'totals.chats_by_month')) : [], since = ymd(get(S, 'range.since')), m0 = since ? since[1] - 1 : 0, cnt = 0;
  var to = ym(get(S, 'range.to')), m1 = to == null ? 11 : to;
  var tiles = e.map(function (x) {
    var ms = cm.length === 12 ? eraIn(x.months, m0, m1) : null, n = null;
    if (ms && ms.every(function (m) { return num(cm[m]); })) { n = ms.reduce(function (t, m) { return t + cm[m]; }, 0); cnt++; }
    var nm = String(x.name), sz = nm.length > 30 ? ' class="l"' : '';
    return '<div' + (X.list && n == null ? ' class="o"' : '') + '><small>' + esc(x.months || '') + '</small><b' + sz + '>' + esc(nm) + '</b>' + (n != null ? '<em><span>' + fmt(n) + '</span> ' + (n === 1 ? 'chat' : 'chats') + '</em>' : '') + '</div>';
  });
  return '<p class="k">' + (X.cov ? 'Your chats, in eras' : 'Your ' + esc(X.year) + ', in eras') + '</p><div class="cal era' + (cnt ? ' n' : '') + '" style="flex:1;grid-auto-rows:1fr">' + tiles.join('') + '</div>' + X.foot;
};

/* quick edition, opt-in (Grok Bot): 2-3 paraphrased themes of their public X posts about AI, never quotes or likes */
F.xposts = function (S, L, X) {
  if (!X.quick) return null;
  var t = arr(L.x_posts).filter(function (x) { return typeof x === 'string' && x.trim(); }).slice(0, 3); if (t.length < 2) return null;
  return '<p class="k">Your year on X</p><p class="h s">What you posted about AI</p><div class="cnt titles" style="flex:1">' + t.map(function (x) { return '<p>' + esc(x.slice(0, 120)) + '</p>'; }).join('') + '</div>' +
    '<p class="sub">Themes from your public posts, in our words.</p>' + X.foot;
};

F.titles = function (S, L, X) {
  /* titles are written in title case, so a product or client name at the start can't be told apart: only the agent's rewrites (L.titles) show */
  var t = arr(L.titles).filter(Boolean).slice(0, 10); if (t.length < 3) return null;
  var k = X.list ? (X.cov ? 'Your recent chat titles' : 'Your year, in chat titles') : X.quick ? 'Your year, in session titles' + X.guess : win(S) ? 'Your recent session titles' : 'Your year, in session titles';
  return '<p class="k">' + k + '</p><div class="cnt titles" style="flex:1">' + t.map(function (x) { return '<p>' + esc(x) + '</p>'; }).join('') + '</div>' + X.foot;
};

var AX = [['swarm', 'solo', 'swarm'], ['night', 'day', 'night'], ['trusts', 'checks', 'trusts'], ['brief', 'essay', 'brief']];
var TYPE_MEAN = {solo: ['Solo', 'one chat at a time'], swarm: ['Swarm', 'many chats at once'], day: ['Day', 'you chat in daylight'], night: ['Night', 'you chat after dark'],
  checks: ['Checks', 'you check every answer'], trusts: ['Trusts', 'you take the answer and go'], essay: ['Essay', 'long, detailed messages'], brief: ['Brief', 'short, quick messages']};
var CLOCK_WHEN = {'6-12': 'between 6am and noon', '12-18': 'between noon and 6pm', '18-24': 'between 6pm and midnight', '0-6': 'between midnight and 6am'};
F.type = function (S, L, X) {
  var t = S.type || {}, ax = t.axes || {}, code = String(t.code || '');
  /* quick edition: the agent's guess at the 4 letters (L.type_code), no axes */
  if (X.quick || X.list) { t = {}; ax = {}; code = /^[WS][ND][TC][BE]$/.test(String(L.type_code || '').toUpperCase()) ? String(L.type_code).toUpperCase() : ''; }
  if (code.length !== 4) return null;
  /* each tile's word: from the axis when it's measured, else from the letter itself (S solo, D day, C checks, E essay) */
  var word = function (a, i) { var v = ax[a[0]]; return num(v) ? (v < 50 ? a[1] : a[2]) : code[i] === a[1].charAt(0).toUpperCase() ? a[1] : a[2]; };
  var codeH = '<div class="code">' + AX.map(function (a, i) { return '<div><b>' + esc(code[i]) + '</b><small>' + word(a, i) + '</small></div>'; }).join('') + '</div>';
  if (X.quick || X.list) {
    /* no axes to chart: one row per letter, its meaning and a line (the clock for D/N in the chat-list edition, else L.type_why) */
    var why = whyList(L.type_why), b = get(S, 'clock.buckets') || {}, any = false;
    var rows = AX.map(function (a, i) {
      var w = word(a, i), mean = own(TYPE_MEAN, w), ln = why[i] || '';
      if (X.list && i === 1) {
        var ks = w === 'day' ? ['6-12', '12-18'] : ['18-24', '0-6'], k = num(b[ks[1]]) && b[ks[1]] > (num(b[ks[0]]) ? b[ks[0]] : -1) ? ks[1] : ks[0];
        /* only when the counts back the guessed letter (its half of the clock is at least half the chats); else no line */
        var half = (num(b[ks[0]]) ? b[ks[0]] : 0) + (num(b[ks[1]]) ? b[ks[1]] : 0);
        if (num(b[k]) && b[k] > 0) ln = half >= 50 ? fmt(b[k]) + '% of your chats were ' + own(CLOCK_WHEN, k) + '.' : '';
      }
      if (ln) any = true;
      return '<p><b>' + esc(code[i]) + '</b><span><strong>' + mean[0] + '</strong> ' + mean[1] + (ln ? '<em>' + esc(ln) + '</em>' : '') + '</span></p>';
    });
    return '<p class="k">Your agent type' + (X.guess || ' (our guess)') + '</p><p class="h">' + (typeName(S, L) || 'Type ' + esc(code)) + '</p>' + codeH +
      '<div class="tl' + (any ? '' : ' m') + '">' + rows.join('') + '</div>' + X.foot;
  }
  var axes = '<div class="axes">' + AX.filter(function (a) { return num(ax[a[0]]); }).map(function (a) { return '<p><span>' + a[1] + '</span><i style="--x:' + ax[a[0]] + '%"></i><span>' + a[2] + '</span></p>'; }).join('') + '</div>';
  var sc = null;
  if (num(ax.swarm) && num(ax.night)) {
    var x = 4 + ax.swarm / 100 * 192, y = 116 - ax.night / 100 * 112;
    sc = V(CLOUD.map(function (p) { return '<circle cx="' + p[0] + '" cy="' + p[1] + '" r="2.6" fill="currentColor" opacity=".22"/>'; }).join('') +
      '<path d="M100 4V116M4 60H196" stroke="currentColor" stroke-opacity=".3"/><text x="4" y="56" font-size="9" opacity=".7">solo</text><text x="196" y="56" font-size="9" text-anchor="end" opacity=".7">swarm</text><text x="104" y="12" font-size="9" opacity=".7">night</text><text x="104" y="114" font-size="9" opacity=".7">day</text>' +
      '<circle class="gd" cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="7" fill="' + A + '" stroke="var(--c-bg)" stroke-width="2.5"/><text class="gd" x="' + (x > 40 ? x - 14 : x + 14).toFixed(1) + '" y="' + (y + 4).toFixed(1) + '" font-size="11" text-anchor="' + (x > 40 ? 'end' : 'start') + '">you</text>');
  }
  var sub = line(L, 'type', '');
  return '<p class="k">Your agent type</p><p class="h">' + (typeName(S, L) || 'Type ' + esc(code)) + '</p>' + codeH + axes + art(sc, 1) + (sub ? '<p class="sub">' + sub + '</p>' : '') + X.foot;
};

/* place.kind from the collector (scripts/collect/metrics.py PLACE_KINDS) -> [headline, clock bucket, when]; the photo is media "place-<kind>" */
var PLACES = {
  'kitchen-night': ['A late-night kitchen with one light on', '0-6', 'between midnight and 6am'],
  'office-morning': ['An office in the morning light', '6-12', 'between 6am and noon'],
  'desk-day': ['A desk in broad daylight', '12-18', 'between noon and 6pm'],
  'couch-evening': ['The couch, after dinner', '18-24', 'between 6pm and midnight']
};
F.place = function (S, L, X) {
  var kind = get(S, 'place.kind'), P = own(PLACES, kind), title = get(L, 'lines.place') || (P && P[0]); if (!title || !P) return null;
  var share = get(S, 'clock.buckets.' + P[1]);
  var why = L.place_why || (num(share) && share > 0 ? 'Because ' + fmt(share) + (X.list ? X.ls.place : '% of your prompts landed ') + P[2] + '.' : '');
  var ph = PH(X.M, 'place-' + kind);
  return '<p class="k">Your ' + (X.list ? 'chatting' : 'prompting') + ' place</p>' + (ph || SP) + '<p class="h s">' + esc(title) + '</p>' + (why ? '<p class="sub">' + esc(why) + '</p>' : '') + X.foot;
};

F.book = function (S, L, X) {
  var b = L.book || {}; if (!b.title) return null;
  var n = String(b.title).length, sz = n > 60 ? ' s3' : n > 38 ? ' s2' : n > 22 ? ' s1' : '';
  return '<p class="k">If your ' + (X.cov ? 'chats were' : 'year were') + ' a book</p><div class="book"><div class="bh">A novel</div><div class="bt' + sz + '">' + esc(b.title) + '</div><i class="bo"></i>' +
    (b.blurb ? '<div class="bs">' + esc(b.blurb) + '</div>' : '') + '<div class="ba">by you &amp; your agent</div></div>' + X.foot;
};

F.roast = function (S, L, X) {
  if (!L.roast) return null;
  return '<p class="k">We asked your agent to be honest</p><div class="split"><div><b>Roast</b><p>' + esc(L.roast) + '</p></div>' + (L.toast ? '<div><b>Toast</b><p>' + esc(L.toast) + '</p></div>' : '') + '</div>' + X.foot;
};

F.more = function (S, L, X) {
  if (X.list) {
    return '<p class="k">That was the chat-list edition</p>' + SP + '<p class="big" style="font-size:12cqw;line-height:1">Attach your export for the full stats.</p>' + SP +
      '<p class="sub">Your hours, your prompts, your first prompt and your greatest hits. Send the same prompt with your export zip.</p><p class="tiny">' + X.ls.gone + '</p>' + X.foot;
  }
  if (!X.quick) return null;
  /* made in Grok or Grok Bot (L.app 'grok'): its export isn't read, so point at ChatGPT or Claude.ai instead */
  if (X.grok) {
    return '<p class="k">That was the quick edition' + (X.answers ? ', from your answers' : '') + '</p>' + SP + '<p class="big" style="font-size:12cqw;line-height:1">Want the real numbers?</p>' + SP +
      '<p class="sub">' + (X.answers ? 'With memory on, Grok can write it from what it knows about you. ' : '') + 'The full stats come from a ChatGPT or Claude.ai export: your hours, your real 3am questions, your streaks. Send the same prompt there with your export zip.</p>' + X.foot;
  }
  return '<p class="k">That was the quick edition' + (X.answers ? ', from your answers' : '') + '</p>' + SP + '<p class="big" style="font-size:12cqw;line-height:1">Attach your export for the full stats.</p>' + SP +
    '<p class="sub">' + (X.answers ? 'With memory on, your assistant can write it from what it knows about you. ' : '') + 'Your hours, your real 3am questions, your streaks, your model loyalty. Send the same prompt with your export zip.</p>' + X.foot;
};

/* ---------- the share card: the story's last card, the one "Share card" sends ----------
   One image for the whole year, a bento in the card's own look: "My 2026", the handle and the agent type on top; a hero
   tile (the biggest number and its bars; the book title in the quick edition); up to 6 tiles in at most 3 rows (a row
   of three short numbers, rows of two, a wide row for a quote or the song); the roast's zinger, whole; a strip along
   the bottom (every day of the year, the chat clock, or the eras) and the site's address. Each tile: [label, value,
   kind 'n' short number | 'w' word | 'l' wide, small line under it]. */
/* "One. Two." -> ["One.", "Two."]; Japanese and Chinese sentences end on 。！？ with no space after. Not a sentence end:
   a title or short abbreviation ("Mr.", "vs.", "e.g.", "J."), or a stop the next word carries on from in lower case
   ("3 a.m. you", "Honestly… you", "“why?” she said"), so a zinger never starts or ends mid-sentence */
var ABBR = /^["“‘(]*(?:Mr|Mrs|Ms|Dr|Prof|St|Jr|Sr|vs|e\.g|i\.e|cf|[A-Z])\.$/i;
function sents(t) {
  var out = [], cur = '', ws = String(t).trim().split(/(\s+)/);
  ws.forEach(function (w, i) {
    cur += w;
    if (/[.!?…。！？][”’"')\]」』]*$/.test(w) && !ABBR.test(w) && !/^["“‘(]*[a-z]/.test(ws[i + 2] || 'X')) { out.push(cur.trim()); cur = ''; }
  });
  if (cur.trim()) out.push(cur.trim());
  return [].concat.apply([], out.map(function (x) { return x.match(/[^。！？]+(?:[。！？]+[”’"')\]」』]*|$)/g) || [x]; })).filter(function (x) { return x.trim(); });
}
/* the zinger: the whole roast when it's short, else its last two sentences (set-up and punchline) when they fit in about
   90 letter widths, else the last one, else the shortest that still says something; never cut */
var ZMAX = 90;
function zinger(L) {
  var src = [L.roast, L.toast, get(L, 'lines.type')].concat(arr(L.diary)).filter(function (x) { return typeof x === 'string' && x.trim(); })[0];
  if (!src) return null;
  src = src.trim(); if (wl(src) <= ZMAX) return src;
  var s = sents(src), n = s.length, two = n > 1 ? s[n - 2] + (WIDE.test(s[n - 2].slice(-1)) ? '' : ' ') + s[n - 1] : '';
  if (two && wl(two) <= ZMAX) return two;
  if (wl(s[n - 1]) >= 25 && wl(s[n - 1]) <= ZMAX) return s[n - 1];
  var ok = s.filter(function (x) { return wl(x) >= 25 && wl(x) <= ZMAX; }).sort(function (a, b) { return wl(a) - wl(b); });
  return ok[0] || s.slice().sort(function (a, b) { return wl(a) - wl(b); })[0];
}
/* the song: the agent's pick for the ending, else its first */
function song(L) {
  var sg = arr(L.songs).filter(function (x) { return x && typeof x.title === 'string' && x.title.trim() && typeof x.artist === 'string' && x.artist.trim(); });
  return sg.filter(function (x) { return x.part === 'end'; })[0] || sg[0] || null;
}
/* the chat-list hero's bars: days (up to 31) or weeks (up to 16) of a short window, else the months it covers */
function chatSeries(S) {
  var cm = arr(get(S, 'totals.chats_by_month')), since = ymd(get(S, 'range.since')), to = ymd(get(S, 'range.to')), hd = get(S, 'heat.days'), m0 = since ? since[1] - 1 : 0;
  var span = since && to ? Math.round((Date.UTC(to[0], to[1] - 1, to[2]) - Date.UTC(since[0], since[1] - 1, since[2])) / 864e5) + 1 : 0;
  if (span > 0 && span <= 112 && hd && typeof hd === 'object') {
    var per = span <= 31 ? 1 : 7, nb = Math.ceil(span / per), off = span - nb * per, v = [];
    for (var b = 0; b < nb; b++) {
      var n0 = 0;
      for (var j = Math.max(0, off + b * per); j < off + (b + 1) * per; j++) { var x = own(hd, new Date(Date.UTC(since[0], since[1] - 1, since[2] + j)).toISOString().slice(0, 10)); if (num(x)) n0 += x; }
      v.push(n0);
    }
    if (maxOf(v) > 0) return {v: v, labs: null, by: per === 1 ? 'day' : 'week'};
  }
  return cm.length === 12 && maxOf(cm) > 0 ? {v: cm.slice(m0), labs: MON.slice(m0), by: 'month'} : null;
}
function busiest(v) { v = arr(v); return v.length === 12 && maxOf(v) > 0 ? MLONG[v.indexOf(maxOf(v))] : null; }
function hh(h) { return ('0' + h).slice(-2) + ':00'; }
/* bars: the hero's (series, labels or none) and the clock strip's */
function sbars(v, labs, cls) {
  var mx = maxOf(v), hi = v.indexOf(mx);
  return '<div class="' + cls + '">' + v.map(function (n, i) { return '<i' + (i === hi ? ' class="hi"' : '') + ' style="--h:' + Math.max(8, pct(num(n) ? n : 0, mx)) + '%"></i>'; }).join('') + '</div>' +
    (labs ? '<div class="' + cls + ' lab">' + labs.map(function (l) { return '<span>' + l + '</span>'; }).join('') + '</div>' : '');
}
/* every day of the year, a column a week (Monday first), like a contribution graph */
function yearStrip(days, year) {
  var ref = heatRef(days), t0 = Date.UTC(year, 0, 1), t1 = Date.UTC(year, 11, 31), start = t0 - ((new Date(t0).getUTCDay() + 6) % 7) * 864e5, h = '';
  for (var t = start; t <= t1 || (t - start) / 864e5 % 7; t += 864e5) h += t < t0 || t > t1 ? '<i class="o"></i>' : '<i style="--v:' + heatV(own(days, new Date(t).toISOString().slice(0, 10)), ref) + '%"></i>';
  return '<div class="syr">' + h + '</div>';
}
/* a tile's value: its longest line in characters (the look scales it by its font's width), so it is as big as its box
   allows across (cards.css: .tv is a size container) and down (--ln lines) */
/* a line's width in units of a Latin letter: capitals a little wider, CJK and Hangul glyphs (and other full-width
   ones) a bit over twice as wide (a fallback font draws them); entities count as one letter, tags as nothing */
var WIDE = /[\u1100-\u115F\u2E80-\u303E\u3041-\u33FF\u3400-\u4DBF\u4E00-\u9FFF\uA960-\uA97F\uAC00-\uD7AF\uF900-\uFAFF\uFE30-\uFE4F\uFF00-\uFF60\uFFE0-\uFFE6]/;
function wl(s) {
  var n = 0;
  Array.from(String(s).replace(/&[a-z#0-9]+;/g, 'x').replace(/<[^>]+>/g, '')).forEach(function (c) { n += WIDE.test(c) ? 2.2 : /[A-Z]/.test(c) ? 1.15 : 1; });
  return Math.round(n * 10) / 10;
}
/* where a line may break: at a space, or between two wide glyphs (Japanese and Chinese have no spaces) -> [{w, sep}] */
function toks(s) {
  var out = [], cur = '', sep = '';
  Array.from(String(s)).forEach(function (c) {
    if (c === ' ') { if (cur) out.push({w: cur, sep: sep}); cur = ''; sep = ' '; }
    else if (WIDE.test(c)) { if (cur) { out.push({w: cur, sep: sep}); sep = ''; } out.push({w: c, sep: out.length || cur ? sep : ''}); cur = ''; sep = ''; }
    else cur += c;
  });
  if (cur) out.push({w: cur, sep: sep});
  if (out.length) out[0].sep = '';
  return out;
}
function join(ts) { return ts.map(function (x, i) { return (i ? x.sep : '') + x.w; }).join(''); }
/* text laid out in at most two lines, broken here rather than by the browser (the PNG export copies each box's size, so
   a line that wraps differently there would spill): -> {h: html with a <br> at the best break, n: its widest line in
   letter widths, ln: lines}. one: keep it on one line. */
function lines2(v, one) {
  var ts = toks(v), n = wl(v), at = 0;
  if (!one) for (var i = 1; i < ts.length; i++) { var m = Math.max(wl(join(ts.slice(0, i))), wl(join(ts.slice(i)))); if (m < n) { n = m; at = i; } }
  return at ? {h: join(ts.slice(0, at)) + '<br>' + join(ts.slice(at)), n: n, ln: 2} : {h: String(v), n: n, ln: 1};
}
/* the zinger in lines of about 40 letter widths, broken evenly (same reason as lines2) -> {h, n: widest line} */
function linesN(s) {
  var ts = toks(s), W = wl(s), N = Math.max(1, Math.ceil(W / 40)), per = W / N, out = [], cur = [];
  if (N === 2) {
    /* two lines: the most even break, but a sentence or clause end wins if it's nearly as even */
    var best = null;
    for (var i = 1; i < ts.length; i++) {
      var a = join(ts.slice(0, i)), b = join(ts.slice(i)), c = Math.max(wl(a), wl(b)) - (/[.!?…,;:。、！？]["”’)」]*$/.test(a) ? 8 : 0);
      if (!best || c < best[0]) best = [c, a, b];
    }
    out = best ? [best[1], best[2]] : [s];
  } else {
    ts.forEach(function (x) { if (cur.length && out.length < N - 1 && wl(join(cur.concat([x]))) > per + 4) { out.push(join(cur)); cur = [x]; } else cur.push(x); });
    out.push(join(cur));
  }
  return {h: out.map(esc).join('<br>'), n: Math.max.apply(null, out.map(wl))};
}
function tile(x, i, k) {
  /* a wide tile's small line (the count, the artist) goes up next to its label, so the value gets the whole width */
  var top = k === 'l' && x[3] ? '<p class="tk"><small>' + x[0] + '</small><em' + (x[3].length > 7 ? ' class="s"' : '') + '>' + x[3] + '</em></p>' : '<small>' + x[0] + '</small>';
  /* a short phrase stays on one line (it's bigger that way) */
  var v = lines2(x[1], k === 'n' || wl(x[1]) <= (k === 'l' ? 28 : 16));
  return '<div class="c' + (i % 5 + 2) + ' ' + k + '">' + top + '<span class="tv"><b style="--len:' + Math.max(v.n, k === 'n' ? 2 : 4) + ';--ln:' + v.ln + '">' + v.h + '</b></span>' + (x[3] && k !== 'l' ? '<em>' + x[3] + '</em>' : '') + '</div>';
}
/* the rows: three short numbers side by side when there are three, then pairs, with one wide tile second; at most 3 rows */
function packTiles(c, most) {
  var nums = c.filter(function (x) { return x[2] === 'n'; }), rows = [];
  if (nums.length >= 3) rows.push({k: 'r3', t: nums.slice(0, 3)});
  var used = rows.length ? rows[0].t : [], rest = c.filter(function (x) { return used.indexOf(x) < 0 && x[2] !== 'l'; }), wide = c.filter(function (x) { return x[2] === 'l'; });
  while (rows.length < most) {
    if (wide.length && (rows.length === 1 || rest.length < 2 || (most === 2 && rows.length && rows[0].k === 'r3'))) rows.push({k: 'r1', t: [wide.shift()]});
    else if (rest.length >= 2) rows.push({k: 'r2', t: rest.splice(0, 2)});
    else if (rest.length) rows.push({k: 'r1', t: rest.splice(0, 1)});
    else break;
  }
  var i = 0;
  return rows.map(function (r) { return '<div class="sr ' + r.k + '">' + r.t.map(function (x) { return tile(x, i++, r.k === 'r1' ? 'l' : x[2]); }).join('') + '</div>'; }).join('');
}
F.summary = function (S, L, X) {
  var tn = typeName(S, L), code = String(get(S, 'type.code') || L.type_code || '').toUpperCase(), sg = song(L), hero = null, T = [], strip = '', when = '';
  code = /^[WS][ND][TC][BE]$/.test(code) ? code : '';
  var ident = tn ? tn + (code && tn.indexOf(code) < 0 ? ' · ' + code : '') : '';
  var gs = arr(L.genres).filter(function (x) { return x && x.name; }), hr = arr(get(S, 'clock.hourly')), heatD = get(S, 'heat.days'), st = get(S, 'heat.streak');
  var sgl = sg ? '♪ ' + esc(sg.title) + ' · ' + esc(sg.artist) : '';
  if (X.quick) {
    /* no numbers at all: the book is the hero, the tiles are words, the eras are the strip */
    var bk = get(L, 'book.title'), eras = arr(L.eras).filter(function (x) { return x && x.name; }).slice(0, 6);
    if (bk) hero = {lab: X.cov ? 'My chats as a book' : 'My year as a book', v: esc(bk), w: 1, em: 'by me &amp; my agent'};
    else if (tn) { hero = {lab: 'My agent type', v: tn, w: 1, em: code}; ident = ''; }
    if (gs[0]) T.push(['Top genre', esc(gs[0].name), 'w']);
    if (pickL(L.genre_surprise)) T.push(['Secret genre', esc(L.genre_surprise), 'w']);
    else if (gs[1]) T.push(['Runner-up', esc(gs[1].name), 'w']);
    var am = arr(L.three_am).map(function (x) { return typeof x === 'string' ? x : x && x.text; }).filter(function (x) { return typeof x === 'string' && x.trim(); })[0];
    if (am) T.push(['3am energy', '“' + esc(am) + '”', 'l']);
    if (sg) T.push(['Soundtrack', esc(sg.title), 'l', esc(sg.artist)]);
    if (eras.length >= 2) strip = '<div class="ss"><p class="ssl"><span>My eras</span></p><div class="ser">' + eras.map(function (e, i) { return '<div class="c' + (i % 5 + 2) + '"><small>' + esc(e.months || '') + '</small><b style="--len:' + Math.max(8, lines2(esc(e.name)).n) + '">' + lines2(esc(e.name)).h + '</b></div>'; }).join('') + '</div></div>';
    sgl = '';
  } else if (X.list) {
    var c = S.totals || {}; if (!has(c.chats)) return null;
    var se = chatSeries(S), since = get(S, 'range.since');
    hero = {lab: since ? 'Chats since ' + esc(dShort(since)) : 'Chats this year', v: fmt(c.chats), ser: se, em: se ? 'Chats per ' + se.by + X.ls.act : ''};
    if (has(st) && st > 1) T.push(['Days in a row', fmt(st) + '+', 'n']);
    if (has(get(S, 'night.count'))) T.push(['Chats 1–5am', fmt(S.night.count), 'n']);
    var ad = heatD ? Object.keys(heatD).length : 0; if (ad) T.push(['Days in a chat', fmt(ad), 'n']);
    if (hr.length === 24 && maxOf(hr) > 0) T.push(['Busiest hour', hh(hr.indexOf(maxOf(hr))), 'w']);
    if (se && se.by === 'month' && se.v.length > 2) T.push(['Busiest month', busiest(c.chats_by_month), 'w']);
    if (gs[0]) T.push(['Top genre', esc(gs[0].name), 'w']);
    if (get(L, 'book.title')) T.push([X.cov ? 'My chats as a book' : 'My year as a book', esc(L.book.title), 'l']);
    else if (sg) { T.push(['Soundtrack', esc(sg.title), 'l', esc(sg.artist)]); sgl = ''; }
    if (hr.length === 24 && maxOf(hr) > 0) strip = '<div class="ss"><p class="ssl"><span>My chat clock' + (tzWord(S) ? ' (' + tzWord(S) + ')' : '') + '</span>' + (sgl ? '<span>' + sgl + '</span>' : '') + '</p>' +
      sbars(hr, ['0', '', '', '', '', '', '6', '', '', '', '', '', '12', '', '', '', '', '', '18', '', '', '', '', ''], 'sck') + '</div>';
  } else {
    var t = S.totals || {}, tm = topModel(S), pk = get(S, 'clock.peak') || {};
    var hm2 = arr(t.hours_by_month), pm = arr(get(S, 'lazy.prompts_by_month'));
    if (has(t.hours)) hero = {lab: 'Hours together', v: fmt(Math.round(t.hours)), ser: hm2.length === 12 && maxOf(hm2) > 0 ? {v: hm2, labs: MON} : null,
      em: [has(t.prompts) ? times(t.prompts, 'prompt') : '', has(t.sessions) ? times(t.sessions, 'session') : ''].filter(Boolean).join(' · ')};
    else if (has(t.prompts)) hero = {lab: 'Prompts', v: fmt(t.prompts), ser: pm.length === 12 && maxOf(pm) > 0 ? {v: pm, labs: MON} : null};
    if (has(st) && st > 1) T.push(['Day streak', fmt(st), 'n']);
    if (has(get(S, 'night.count'))) T.push(['Prompts 1–5am', fmt(S.night.count), 'n']);
    if (has(get(S, 'esc.count'))) T.push(['Esc presses', fmt(S.esc.count), 'n']);
    var bm = busiest(hm2) || busiest(pm); if (bm) T.push(['Busiest month', bm, 'w']);
    if (tm) T.push(['Top model', esc(tm.name), 'w', num(tm.share) ? fmt(tm.share) + '% of the time' : '']);
    var ph = arr(L.phrases).filter(function (x) { return x && x.text && num(x.n); });
    if (!ph.length) ph = safeList(S.phrases, X, 'text').filter(function (x) { return num(x.n); });
    var yar = ph.filter(function (x) { return /absolutely right/i.test(x.text); })[0] || ph[0];
    if (yar && has(yar.n)) T.push(['Your agent said', '“' + esc(cap1(yar.text)) + '”', 'l', '×' + fmt(yar.n)]);
    if (gs[0]) T.push(['Top genre', esc(gs[0].name), 'w']);
    if (pk.dow && num(pk.hour)) T.push(['Peak hour', esc(String(pk.dow).slice(0, 3)) + ' ' + hh(pk.hour), 'w']);
    if (heatD && Object.keys(heatD).length) strip = '<div class="ss"><p class="ssl"><span>Every day of ' + esc(X.year) + '</span>' + (sgl ? '<span>' + sgl + '</span>' : '') + '</p>' + yearStrip(heatD, X.year) + '</div>';
    else if (hr.length === 24 && maxOf(hr) > 0) strip = '<div class="ss"><p class="ssl"><span>Prompts by hour</span>' + (sgl ? '<span>' + sgl + '</span>' : '') + '</p>' + sbars(hr, null, 'sck') + '</div>';
    var r = S.range || {}; if (r.from && r.to) when = esc(dShort(r.from)) + ' – ' + esc(dShort(r.to));
  }
  var z = zinger(L), zl = z ? z.length : 0;
  /* the quick edition's eras strip and a very long zinger take a row's room */
  T = T.filter(function (x) { return x[1]; }).slice(0, 6);
  if (!hero && T.length < 3) return null;
  var hx = '';
  if (hero) {
    /* a number hero: its label and small line share the top row, the number sits next to its bars */
    hx = hero.w ? '<div class="sh c1 w"><small>' + hero.lab + '</small><b class="shw" style="--len:' + Math.max(4, lines2(hero.v).n) + '">' + lines2(hero.v).h + '</b>' + (hero.em ? '<em>' + hero.em + '</em>' : '') + '</div>' :
      '<div class="sh c1"><p class="shk"><small>' + hero.lab + '</small>' + (hero.em ? '<em>' + hero.em + '</em>' : '') + '</p><div class="shb"><b class="shn" style="--len:' + hero.v.length + '">' + hero.v + '</b>' +
      (hero.ser ? sbars(hero.ser.v, null, 'sbr') : '') + '</div></div>';
  }
  var top = '<div class="st"><p class="sty">' + (X.cov ? 'My <span>chats</span>' : 'My <span>' + esc(X.year) + '</span>') + '</p>' + (ident ? '<p class="sti" style="--len:' + Math.max(22, lines2(ident, 1).n) + '">' + ident + '</p>' : '') +
    '<p class="sth">@' + esc(handleOf(L)) + (when ? ' · ' + when : '') + '</p></div>';
  return top + hx + (T.length ? '<div class="sg">' + packTiles(T, X.quick || zl > 110 ? 2 : 3) + '</div>' : '') +
    (z ? '<p class="sz' + (/^["“「『]/.test(z) ? ' nq' : '') + '" style="--len:' + Math.max(20, linesN(z).n) + '"><span>' + linesN(z).h + '</span></p>' : '') + strip + X.sfoot;
};

/* ---------- build ---------- */
/* project aliases (L.projects: {"real name": "public alias"}, else "project 1", "project 2"…), a finder for real project names,
   and a copy of L with any real project name swapped for its alias */
function squash(s) { return String(s).toLowerCase().replace(/[\s_\-]+/g, ''); }
function privacy(S, L) {
  var names = arr(S.projects).map(function (p) { return p && p.name; }).filter(Boolean);
  if (get(S, 'first.project')) names.push(S.first.project);
  var X = {pre: namesRe(names), tools: {}}, map = L.projects && typeof L.projects === 'object' && !Array.isArray(L.projects) ? L.projects : {}, gen = {}, k = 0;
  arr(S.projects).forEach(function (p) { if (p && p.name && p.name !== '~' && !own(gen, p.name)) gen[p.name] = 'project ' + (++k); });
  X.alias = function (name) {
    var a = pickL(own(map, name));
    if (a && X.pre) { X.pre.lastIndex = 0; if (X.pre.test(a)) a = null; }
    return a || (name === '~' ? 'home folder' : own(gen, name) || 'a project');
  };
  var scrub = function (v, top) {
    if (typeof v === 'string') v = v.slice(0, 400); /* no llm text needs more; caps the work below */
    if (typeof v === 'string') return X.pre ? v.replace(X.pre, function (m, pre, nm) { var hit = names.filter(function (n) { return squash(n) === squash(nm); })[0] || names.filter(function (n) { return nameTokens(n).some(function (t) { return t.toLowerCase() === nm.toLowerCase(); }); })[0]; return pre + X.alias(hit || nm); }) : v;
    if (Array.isArray(v)) return v.map(function (x) { return scrub(x); });
    if (v && typeof v === 'object') { var o = {}; Object.keys(v).forEach(function (kk) { o[kk] = top && kk === 'projects' ? v[kk] : scrub(v[kk]); }); return o; }
    return v;
  };
  arr(get(S, 'skills.top')).concat(arr(S.mcp), arr(get(S, 'models.top'))).forEach(function (x) { if (x && typeof x.name === 'string' && x.name.length <= 40) X.tools[x.name.toLowerCase()] = 1; });
  arr(S.tools).forEach(function (t) { if (typeof t === 'string') String(t).toLowerCase().split(/\s+/).forEach(function (w) { X.tools[w] = 1; }); });
  X.L = scrub(L, true);
  return X;
}
function build(S, L, opt) {
  S = S || {}; L = L || {}; opt = opt || {};
  var year = /^\d{4}$/.test(String(S.year)) ? +S.year : (S.range && ymd(S.range.to) ? ymd(S.range.to)[0] : new Date().getFullYear());
  if (opt.quick) {
    /* no stats at all, and no number in any text: the quick edition is all words */
    S = {year: S.year};
    var tw = whyList(own(L, 'type_why'));
    L = nod(L) || {}; L.type_why = tw;
  } else if (opt.list) {
    /* chat-list edition: only the counted chat-list stats, and the quick rule for every text */
    S = listStats(S); L = listLlm(L);
  }
  var X = privacy(S, L);
  L = X.L; X.year = year; X.M = opt.media || {}; X.quick = !!opt.quick; X.answers = X.quick && L.via === 'answers'; X.grok = X.quick && L.app === 'grok'; X.guess = X.quick ? (X.answers ? ' (from your answers)' : ' (our guess)') : ''; X.list = !opt.quick && !!opt.list; X.src = listSrc(opt.src); X.ls = LIST_SRC[X.src]; X.cov = X.list ? coverage(S) : null; X.foot = '<div class="foot"><span class="bn">Agents Wrapped ’' + esc(String(year).slice(-2)) + '</span><span>@' + esc(handleOf(L)) + '</span></div>';
  /* the share card's footer: the site's address (a shared image brings people back) and what this is */
  X.sfoot = '<div class="foot sf"><span class="url"><i class="mk"></i>agents-wrapped.vercel.app</span><span>Unofficial fan project</span></div>';
  var out = [], w = X.quick ? null : win(S), tk = arr(get(S, 'sources.transcript_only_keys'));
  var wnote = w ? '<p class="note">' + (arr(S.tools).length > 1 ? 'Claude Code data since ' : 'Since ') + esc(w.since) + '</p>' : '';
  /* chat list: every counted card says where its numbers come from (and what they cover, when the list is partial) */
  var lnote = X.list ? '<p class="note ln">' + (X.cov ? esc(X.cov) + '. ' : '') + X.ls.foot + '</p>' : '';
  CARDS.forEach(function (c) {
    if (X.quick && QUICK.indexOf(c[0]) < 0) return;
    if (X.list && LIST.indexOf(c[0]) < 0) return;
    var html = null;
    try { html = F[c[0]](S, L, X); } catch (e) { html = null; if (opt.debug) throw e; }
    /* cards built on the transcripts alone say where those start, just above the footer */
    var ft = c[0] === 'summary' ? X.sfoot : X.foot;
    if (html && wnote && tk.indexOf(own(STATS_KEY, c[0]) || c[0]) > -1) {
      var at = html.lastIndexOf(ft); if (at > -1) html = html.slice(0, at) + wnote + html.slice(at);
    }
    if (html && lnote && LIST_COUNTED.indexOf(c[0]) > -1) { var at2 = html.lastIndexOf(ft); if (at2 > -1) html = html.slice(0, at2) + lnote + html.slice(at2); }
    /* the mascot slot (cards.css draws it only in looks with a real mascot; scripts/mascots.py) */
    if (html && MASC.indexOf(c[0]) > -1) {
      /* cover and last card: in the flow, just above the headline (never over text); share card: its top right corner */
      var mi = '<i class="masc m-' + c[0] + '" aria-hidden="true"></i>', bi = c[0] === 'summary' ? -1 : html.indexOf('<p class="big"');
      html = bi > -1 ? html.slice(0, bi) + mi + html.slice(bi) : html + mi;
    }
    if (html) out.push({k: c[0], act: c[1], pal: c[2], t: X.list && own(LIST_T, c[0]) ? LIST_T[c[0]] : c[3], dur: dur(c[0]), html: '<div class="wc' + (c[0] === 'summary' ? ' sc' : '') + '" data-pal="' + c[2] + '">' + html + '</div>'});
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

var API = {build: build, reel: reel, CARDS: CARDS, QUICK: QUICK, LIST: LIST, LIST_S: LIST_S, LIST_L: LIST_L, LIST_FOOT: LIST_FOOT, LIST_SRC: LIST_SRC, listSrc: listSrc, coverage: coverage, ACTS: ACTS, CORE: CORE, WILD: WILD, POOL: POOL, PLACES: PLACES, esc: esc, fmt: fmt, safeText: safeText, zinger: zinger};
if (typeof module !== 'undefined' && module.exports) module.exports = API; else root.AgentsWrapped = API;
})(typeof window !== 'undefined' ? window : this);
