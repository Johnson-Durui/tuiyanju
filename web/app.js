// Puts the page together: the address, the clock, where sessions come from, and what keys do.
// What a moment looks like is decided in score.js; drawing happens in stage.js and column.js.

import { createColumn } from './column.js';
import { server } from './config.js';
import { createDock } from './dock.js';
import { ask, hear, watch } from './live.js';
import { createReceipt } from './receipt.js';
import { actAt, sceneAt, score, stops } from './score.js';
import { moved, origin, person as find, read } from './session.js';
import { createSpread } from './spread.js';
import { createStage } from './stage.js';
import { SIZES, createStart } from './start.js';
import { copy, download, markdown, sheet } from './take.js';
import { address, h } from './text.js';
import { lang, languages, say, speak } from './words.js';

const $ = (selector) => document.querySelector(selector);
const root = document.documentElement;
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const [svg, column, sun, aloud] = ['.plan', '.column', '.sun', '.aloud'].map($);

const shelf = await (await fetch('runs/index.json')).json(); // the recorded sessions, by language
const kept = new Map(); // sessions that were opened before, by address

let mode = 'start';
let now = null; // what is being played: { id, source, session, times, t, playing, speed, view, live, calls, … }
let last = performance.now();
let stale = true; // something changed although no time has passed
let following = true;
let trouble = ''; // what the first screen has to explain, as a key of words.json
let home = { runs: [], here: [], status: null };

const actions = {
  jump, link, toggle, faster, redraw: () => { stale = true; },
  home: () => go(''),
  skip: () => { release(); now.t = Math.max(now.t, Math.min(now.times.hold.start, now.times.doors)); stale = true; },
  choose, light: (id) => { now.view.lit = id; stale = true; },
  point: (n) => { now.view.turn = n; stale = true; },
  receipt: (which) => receipt.open(...evidence(), which),
  about: () => receipt.about(...evidence(), origin(now.session, now.source, now.live)),
  speak: async () => { speak(languages[(languages.indexOf(lang) + 1) % languages.length]); await refresh(); },
  stop: () => ask(`sessions/${encodeURIComponent(now.id)}/stop`, {}),
  print: () => print(),
  copy: (event) => copy(markdown(now.session), event.currentTarget),
  download: () => download(`${now.session.id}.json`, `${JSON.stringify(now.raw, null, 1)}\n`, 'application/json'),
  open: (id) => go(typeof id === 'string' ? id : ''),
  pick: () => $('.file').click(),
  preview: async (id) => {
    if (home.preview === id) return;
    home.preview = id;
    const entry = await prepare(id);
    if (entry && mode === 'start' && home.preview === id) show(entry); // by now something else may be open
  },
  follow, turned: (anew) => { following ||= anew; if (anew || innerWidth < 900) scrollTo(0, 0); },
};

const stage = createStage(svg, { choose: (i) => choose(i), enter: () => openDoors(), jump: (n) => jump('table', String(n)) });
const page = createColumn(column, actions);
const dock = createDock($('.dock'), actions);
const start = createStart(column, actions);
const spread = createSpread($('.spread'), actions);
const receipt = createReceipt($('.receipt'));

// ── where sessions come from ─────────────────────────────────────────────────

const runs = () => shelf[lang] ?? shelf.zh;
const recorded = (id) => runs().find((run) => run.id === id);

/** Load a session once. Recorded ones come from runs/, the others from the local server. */
async function prepare(id) {
  const run = recorded(id);
  const key = run ? `${run.lang}/${id}` : id;
  if (kept.has(key)) return kept.get(key);
  try {
    let entry;
    if (run) {
      const raw = await (await fetch(`runs/${run.translated ? `${run.lang}/` : ''}${id}.json`)).json();
      entry = { id, source: 'run', raw, live: null };
    } else {
      const { ok, data } = await ask(`sessions/${encodeURIComponent(id)}`);
      if (!ok) return null;
      const state = (await ask('sessions')).data.find?.((one) => one.id === id)?.state;
      entry = { id, source: 'here', raw: data, live: null, t: 0 };
      if (state === 'running') listen(entry);
    }
    kept.set(key, begin(entry));
    return entry;
  } catch {
    return null;
  }
}

/** Fit a document into the player, at its beginning. */
function begin(entry) {
  Object.assign(entry, { t: 0, playing: true, speed: 1, view: fresh(), calls: null });
  rescore(entry);
  return entry;
}

function rescore(entry) {
  const { live } = entry;
  if (live) entry.raw = live.doc;
  entry.session = read(entry.raw);
  entry.times = score(entry.session, live?.heard ?? null, live?.state === 'running');
  entry.planned = SIZES[entry.session.size].turns;
}

const fresh = () => ({ person: null, turn: null, lit: null, opened: new Set() });

/** Follow a session that the local server is playing. */
function listen(entry) {
  const live = watch(entry.id, structuredClone(entry.raw), async (event) => {
    if (event) hear(live, event, entry.t);
    entry.waiting = true; // read again with the next frame, once for all news until then
    stale = true;
    if (live.state === 'running') return;
    loadCalls(entry);
    const { ok, data } = await ask(`sessions/${encodeURIComponent(entry.id)}`);
    if (ok) live.doc.recorded = data.recorded;
    entry.waiting = true;
  });
  entry.live = live;
  live.listen();
}

/** The log of all requests, if there is one. Only read when somebody could want it. */
async function loadCalls(entry) {
  if (entry.source === 'here') entry.calls = (await ask(`sessions/${encodeURIComponent(entry.id)}/calls`)).data;
  if (entry.source === 'run' && recorded(entry.id)?.calls) {
    entry.calls = await (await fetch(`runs/${entry.id}.calls.json`)).json();
    if (entry.session.translated_from) entry.original = read(await (await fetch(`runs/${entry.id}.json`)).json());
  }
  if (!Array.isArray(entry.calls) || !entry.calls.length) entry.calls = null;
  stale = true;
}

const evidence = () => [now.session, now.calls ?? [], now.original];

async function resume() {
  const { ok, data } = await ask(`sessions/${encodeURIComponent(now.id)}/resume`, {});
  if (!ok) { now.trouble = { code: data.code, seconds: data.seconds }; stale = true; return; }
  if (now.live) now.live.listen(); else listen(now);
  rescore(now);
  now.playing = true;
  now.trouble = null;
  stale = true;
}

function readFile(file) {
  file.text().then((words) => {
    const raw = JSON.parse(words);
    kept.set('file', begin({ id: 'file', source: 'file', raw, live: null }));
    if (location.hash === '#file') route(); else go('file');
  }).catch(() => { trouble = 'error.file'; if (mode === 'start') drawStart(); else go(''); });
}

// ── the address: #delivery, #delivery/table/5, #delivery/leave/p3 ─────────────

function link(act, item) { return address(now.id, act, item); }

/** What the address asks for. A link that was damaged on its way asks for nothing we know. */
function wanted() {
  try { return location.hash.slice(1).split('/').map(decodeURIComponent); } catch { return [null]; }
}

function go(id) {
  history.pushState(null, '', id ? address(id) : location.pathname + location.search);
  return route();
}

let asked = 0; // a session takes a moment to load: the last click counts

async function route() {
  const turn = ++asked;
  const [id, act, item] = wanted();
  if (id === '') return showStart();
  const entry = id && await prepare(id);
  if (turn !== asked) return;
  if (!entry) { trouble = 'error.gone'; return go(''); }
  trouble = '';
  const same = mode === 'session' && now === entry;
  if (!same) {
    show(entry);
    mode = 'session';
    root.dataset.mode = mode;
    entry.t = act ? entry.t : 0;
    entry.view = fresh();
    entry.playing = true;
    if (!entry.calls) loadCalls(entry);
    page.forget(); dock.forget(); spread.forget();
  }
  column.lang = entry.session.lang;
  document.title = `${entry.session.topic} · ${say('brand')}`;
  if (act) place(act, item, !same || !now.playing);
  following = true;
  if (!same) scrollTo(0, 0);
  stale = true;
}

function show(entry) {
  now = entry;
  // Words are set in the language they were said in. The page's own typeface holds only the letters
  // of the recorded sessions, so any other text is set in what the system has.
  for (const part of [svg, $('.spread')]) part.setAttribute('lang', entry.session.lang);
  root.toggleAttribute('data-any', entry.source !== 'run');
  stale = true;
  cover();
}

/** Keep the address up to date while playing, without filling the history. */
let shown = '';
function remember(scene) {
  const item = scene.act === 'table' ? scene.now || '' : scene.act === 'leave' ? now.view.person ?? scene.slip ?? '' : now.view.person ?? '';
  const here = scene.act === 'rooms' && !item ? address(now.id) : link(scene.act, item);
  if (here === shown) return;
  shown = here;
  if (location.hash !== here) history.replaceState(null, '', here);
}

// ── the clock ────────────────────────────────────────────────────────────────

/** A finished live session is a recording like any other as soon as somebody jumps in it. */
function settle() {
  if (!now.live || now.live.state === 'running') return;
  now.trouble ??= now.live.trouble; // why it stopped is known only to whoever was listening
  now.live = null;
  now.source = 'here';
  rescore(now);
}

/** Put the clock on a moment. A single line is shown complete and waits, an act plays from its beginning. */
function place(act, item, still = true) {
  settle();
  const { times, session } = now;
  now.view = fresh();
  if (act === 'rooms') {
    const someone = find(session, item);
    now.view.person = someone?.room ? someone.id : null;
    now.t = now.view.person ? times.hold.start : 0;
  } else if (act === 'table') {
    const turn = times.turns[Number(item) - 1];
    now.t = turn ? (still ? turn.end : turn.start) : times.doors;
  } else if (act === 'leave') {
    now.t = item ? slipsOut(times) : times.home;
    if (find(session, item)?.exit) { now.view.person = item; now.view.opened.add(item); }
  } else if (act === 'report') {
    now.t = times.report;
  }
  if (!Number.isFinite(now.t)) now.t = times.acts.findLast(({ start }) => Number.isFinite(start)).start;
  now.playing = !(still && act === 'table' && item);
  if (reduced.matches) snap();
  stale = true;
}

function jump(act, item) {
  history.pushState(null, '', link(act, item));
  shown = location.hash;
  place(act, item, !now.playing);
  following = true;
  if (act === 'report' || innerWidth < 900) scrollTo(0, 0);
}

/** Without animation the clock only ever stands on finished moments. */
function snap() {
  const all = stops(now.times);
  now.t = (all.find((stop) => stop.t >= now.t - 0.01) ?? all.at(-1) ?? { t: now.t }).t;
}

function step(way) {
  settle();
  const all = stops(now.times);
  const next = way > 0 ? all.find((stop) => stop.t > now.t + 0.05) : all.findLast((stop) => stop.t < now.t - 0.05);
  if (!next) return;
  release();
  now.t = next.t;
  if (!reduced.matches) now.playing = false;
  following = true;
  stale = true;
}

/**
 * Who picks a person looks for themselves, and the clock waits: before the doors open, because all
 * talk at once, for the last of them; afterwards for the slips that are still coming out.
 */
function limit() {
  const { times, view, t } = now;
  if (!view.person) return times.end;
  if (t < times.doors) return Math.min(times.hold.start, times.doors);
  return t >= times.home && t < times.report ? Math.max(t, slipsOut(times)) : times.end;
}

const slipsOut = ({ home: gone, slips }) => Math.max(gone, ...slips.map((slip) => slip.out).filter(Number.isFinite)) + 0.7;

function release() { now.view.person = null; now.view.turn = null; }

function openDoors() {
  release();
  now.t = now.times.doors;
  now.playing = true;
  if (!Number.isFinite(now.t)) now.t = now.times.hold.end;
  if (reduced.matches) snap();
  stale = true;
}

function toggle() {
  if (reduced.matches) return step(1);
  if (now.playing && now.t < limit()) now.playing = false;
  else if (now.t >= now.times.end) { now.t = 0; now.view = fresh(); now.playing = true; settle(); }
  else {
    if (now.t >= limit() - 0.02 && now.t < now.times.doors) now.t = now.times.doors;
    release();
    now.playing = true;
    following = true;
  }
  stale = true;
}

function faster() { now.speed = { 1: 1.5, 1.5: 2, 2: 1 }[now.speed]; stale = true; }

function choose(i) {
  if (mode === 'start') return go(now.id);
  const id = now.session.people[i]?.id;
  if (!id || now.session.people[i].absent) return;
  const { view } = now;
  const act = actAt(now.times, now.t).id;
  view.person = view.person === id ? null : id;
  if (act === 'rooms' && view.person) now.t = Math.max(now.t, now.times.rooms[i].start); // not before they talk
  if (act === 'leave' && view.person) view.opened.add(id);
  if (act === 'report') return jump('leave', id);
  following = true;
  stale = true;
}

// ── following the words ──────────────────────────────────────────────────────

let aim = null; // the element whose words are coming right now, and the block it belongs to

function follow(node, count, whole = null) { aim = { node, count, whole }; }

/**
 * Keep the words that are coming above a line two thirds down the page. A new speaker is moved up at
 * once, so that nothing has to scroll while they talk, but never so far that their name is gone.
 * Who talks alone on a phone starts under the names and the line that says what is going on: those
 * stay until the words have filled the page.
 */
function keepUp(seconds) {
  const button = $('.back');
  const tip = aim?.node.querySelector('.edge:not(:empty)')?.getBoundingClientRect();
  const whole = aim?.whole?.getBoundingClientRect();
  if (!now.playing || !(tip ?? whole)) { button.hidden = true; return; }
  const lower = innerHeight - $('.dock').offsetHeight;
  const phone = innerWidth < 900;
  const upper = phone ? $('.drawing').getBoundingClientRect().bottom : 0;
  const line = upper + (lower - upper) * (phone && !whole ? 0.95 : 0.68);
  const off = Math.max(tip ? tip.bottom - line : -Infinity, whole ? Math.min(whole.bottom - line, whole.top - upper - 28) : -Infinity);
  if (following && off > 1) scrollBy(0, Math.max(0.6, off * (1 - Math.exp(-seconds * 5))));
  if (following && tip && tip.bottom < upper + 20) scrollBy(0, tip.top - upper - 60);
  const box = tip ?? whole;
  button.hidden = following || (box.top > upper && box.bottom < lower);
}

// Whoever scrolls wants to read somewhere else. We only watch the hand, not the page, which also moves
// when we scroll it or when an act is replaced by a shorter one.
for (const hand of ['wheel', 'touchmove']) addEventListener(hand, () => { following = false; }, { passive: true });
addEventListener('pointerdown', (event) => { if (event.clientX >= root.clientWidth) following = false; }); // the scrollbar

/** Read out only what is finished. */
let spoken = '';
function announce(scene) {
  const turn = scene.act === 'table' && now.times.turns.findLast((time) => now.t >= time.end);
  const key = turn ? `${now.id}/${turn.n}` : `${now.id}/${scene.act}`;
  if (key === spoken || mode !== 'session') return;
  spoken = key;
  const words = turn && now.session.turns[turn.n - 1];
  aloud.textContent = words ? `${find(now.session, words.by).name}${say('colon')}${words.text}` : say(`act.${scene.act}`);
}

// ── drawing ──────────────────────────────────────────────────────────────────

/** How far the daylight has to reach from the table to cover the whole window, in drawing units. */
function cover() {
  const box = svg.getBoundingClientRect();
  const [x, y] = [box.left + box.width / 2, box.top + box.height / 2];
  const far = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
  if (now) now.cover = (far / (box.width / 1000)) * 1.3;
}

function draw(seconds) {
  if (now.waiting) { now.waiting = false; rescore(now); }
  if (reduced.matches && now.live && now.playing) snap();
  const { session, times, view, live } = now;
  if (mode === 'start') {
    const scene = sceneAt(session, times, Math.min(now.t, times.hold.start - 0.01), {});
    stage.draw({ ...scene, title: say('brand'), choosable: true, people: scene.people.map((one) => ({ ...one, label: `${one.name}${say('comma')}${session.topic}` })) });
    sky(scene);
    return;
  }
  const scene = sceneAt(session, times, now.t, { ...view, cover: now.cover });
  const people = session.people.length ? scene.people.map((one, i) => ({
    ...one, label: [one.name, session.people[i].who].join(say('comma')), chosen: one.chosen || view.lit === session.people[i].id,
  })) : Array.from({ length: SIZES[session.size].people }, () => ({}));
  const ready = scene.waiting && (Number.isFinite(times.doors) || !live);
  stage.draw({ ...scene, people, enter: ready ? say('open') : '', hold: view.person || reduced.matches ? 0 : scene.hold });
  sky(scene);
  aim = null;
  const bad = now.trouble ?? live?.trouble ?? (!session.finished && !live ? { code: 'unfinished' } : null);
  const state = {
    session, times, t: now.t, scene, view, live, lang, source: now.source, playing: now.playing && now.t < limit(), speed: now.speed,
    planned: now.planned, still: reduced.matches, receipts: Boolean(now.calls),
    trouble: bad && { ...bad, text: say(bad.code === 'report_cut' ? 'warning.report_cut' : `error.${bad.code}`, bad), again: server && now.source === 'here' && !session.finished ? resume : null },
  };
  page.draw(state);
  dock.draw(state);
  spread.draw(state);
  if (seconds !== null) keepUp(seconds);
  announce(scene);
  remember(scene);
}

/** The colours of the page, and the circle of daylight that runs across it. */
function sky(scene) {
  const day = scene.day === Infinity;
  root.dataset.sky = day ? 'day' : 'night';
  root.style.setProperty('--p', `${(scene.turned * 100).toFixed(1)}%`);
  const rising = scene.day > 0 && !day;
  sun.hidden = !rising;
  root.toggleAttribute('data-dawn', rising);
  if (!rising) { root.style.removeProperty('--edge'); return; }
  const box = svg.getBoundingClientRect();
  const [x, y] = [box.left + box.width / 2, box.top + box.height / 2];
  const r = (scene.day * box.width) / (1000 - 434 * scene.zoom);
  sun.style.transform = `translate(${x}px, ${y}px) scale(${r / 100})`;
  // The circle cannot reach the strip that is kept free for the scrollbar: it turns when the light gets there.
  const there = Math.max(0, Math.min(1, (r * 1.2 - innerWidth + x) / (r * 0.4)));
  root.style.setProperty('--edge', `color-mix(in oklab, #15110d, #faf7f0 ${(there * 100).toFixed(1)}%)`);
}

function frame(time) {
  const seconds = Math.min(0.1, (time - last) / 1000);
  last = time;
  if (now) {
    const moving = mode === 'start' ? !reduced.matches && now.t < now.times.hold.start : now.playing && !reduced.matches && now.t < limit();
    if (moving) now.t = Math.min(now.t + seconds * now.speed, mode === 'start' ? Infinity : limit());
    if (moving || stale || now.waiting) { stale = false; draw(seconds); }
  }
  requestAnimationFrame(frame);
}

// ── the first screen ─────────────────────────────────────────────────────────

async function showStart() {
  mode = 'start';
  root.dataset.mode = mode;
  column.removeAttribute('lang');
  document.title = say('title');
  home.runs = runs().map((run) => ({ ...run }));
  drawStart();
  scrollTo(0, 0);
  home.preview = home.runs[0].id;
  const entry = await prepare(home.preview);
  if (mode === 'start' && entry?.id === home.preview) { show(entry); entry.t = reduced.matches ? entry.times.rooms[0].start + 20 : 2.2; entry.speed = 1; page.forget(); }
  if (!server) return;
  const [status, here] = await Promise.all([ask('status'), ask('sessions')]);
  home = { ...home, status: status.data, here: Array.isArray(here.data) ? here.data.slice(0, 12) : [] };
  if (mode === 'start') drawStart();
}

function drawStart() {
  start.draw({ ...home, server, trouble: trouble && say(trouble) });
}

/** The parts of the page that are always there. */
function label() {
  root.lang = lang === 'zh' ? 'zh-CN' : lang;
  svg.setAttribute('aria-label', say('plan'));
  $('.dock').setAttribute('aria-label', say('dock'));
  $('.back').textContent = say('back');
}

/** Say everything again in the other language. */
async function refresh() {
  label();
  for (const part of [page, dock, spread]) part.forget();
  if (mode === 'start') return showStart();
  if (now.source === 'run') {
    const [{ t, playing, speed }, turn, spoken] = [now, asked, lang];
    const entry = await prepare(now.id);
    if (entry && entry !== now && turn === asked && spoken === lang) { show(entry); Object.assign(entry, { t: 0, playing, speed, view: fresh() }); const act = actAt(score(entry.session), t); entry.t = Math.min(t, act.end); loadCalls(entry); }
  }
  stale = true;
}

// ── keys, files, paper ───────────────────────────────────────────────────────

addEventListener('keydown', (event) => {
  if (mode !== 'session' || event.ctrlKey || event.metaKey || event.altKey || event.isComposing || $('.receipt').open) return;
  if (event.target.closest('input, textarea, select')) return;
  const onButton = event.target.closest('button, a, [role=button]');
  const press = { ArrowRight: () => step(1), ArrowLeft: () => step(-1), Escape: () => { release(); stale = true; } }[event.key]
    ?? (event.key === ' ' && !onButton ? toggle : null)
    ?? (/^[1-6]$/.test(event.key) && actAt(now.times, now.t).id !== 'table' ? () => choose(Number(event.key) - 1) : null);
  if (!press) {
    if (['PageDown', 'PageUp', 'Home', 'End', 'ArrowUp', 'ArrowDown'].includes(event.key)) following = false;
    return;
  }
  event.preventDefault();
  press();
});

$('.back').addEventListener('click', () => { following = true; stale = true; });
$('.file').addEventListener('change', (event) => { if (event.target.files[0]) readFile(event.target.files[0]); event.target.value = ''; });
addEventListener('dragover', (event) => event.preventDefault());
addEventListener('drop', (event) => { event.preventDefault(); if (event.dataTransfer.files[0]) readFile(event.dataTransfer.files[0]); });
addEventListener('beforeprint', () => {
  if (mode !== 'session' || !now.session.people.length) return;
  stage.draw(sceneAt(now.session, now.times, now.times.end, { cover: now.cover })); // the finished drawing, wherever we are
  $('.paper-only').replaceChildren(sheet(now.session, svg));
  stale = true;
});
addEventListener('resize', () => { cover(); stale = true; });
addEventListener('hashchange', route);
reduced.addEventListener('change', () => { stale = true; });

/** For the pictures in the README, and for anyone curious: put the page on an exact moment. */
window.tuiyanju = {
  get times() { return now?.times; },
  get session() { return now?.session; },
  get now() { return now?.t; },
  seek(seconds, view = {}) { now.playing = false; now.t = seconds; now.view = { ...fresh(), ...view }; draw(null); },
  moved: () => now.session.people.map((one) => moved(now.session, one)),
};

label();
await route();
requestAnimationFrame(frame);
