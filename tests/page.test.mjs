// The page without a browser: node --test "tests/*.test.mjs"
// What it shows is checked against what the engine sends (tests/shared/session.json).

import assert from 'node:assert/strict';
import fs from 'node:fs';
import { test } from 'node:test';

import { hear, known } from '../web/live.js';
import { TABLE, answer, at, door, plan } from '../web/plan.js';
import { actAt, sceneAt, score, stops } from '../web/score.js';
import { atTheTable, called, leaks, locate, moved, origin, read, sentences } from '../web/session.js';
import { excerpt, fit, wrap } from '../web/stage.js';
import { blocks, findQuote, isSend, quoted } from '../web/text.js';

// The strings are loaded with fetch, which does not read files here.
globalThis.fetch = async (url) => ({ json: async () => JSON.parse(fs.readFileSync(new URL(url), 'utf8')) });
globalThis.location = { search: '?lang=en' };
const { madeBy } = await import('../web/dock.js');
const { markdown } = await import('../web/take.js');

const root = new URL('../', import.meta.url);
const json = (path) => JSON.parse(fs.readFileSync(new URL(path, root), 'utf8'));
const shared = json('tests/shared/session.json');
const recorded = json('web/runs/index.json');
const pages = fs.readdirSync(new URL('web/', root)).filter((name) => name.endsWith('.js'));
const source = Object.fromEntries(pages.map((name) => [name, fs.readFileSync(new URL(`web/${name}`, root), 'utf8')]));
const finished = () => structuredClone(shared.events.at(-1).session);

// ── strings ──────────────────────────────────────────────────────────────────

test('every string exists in both languages, with the same places to fill in', () => {
  const words = json('web/words.json');
  const places = (text) => [...text.matchAll(/\{(\w+)\}/g)].map((match) => match[1]).sort();
  assert.deepEqual(Object.keys(words.zh).sort(), Object.keys(words.en).sort());
  for (const [key, text] of Object.entries(words.zh)) {
    assert.ok(text && words.en[key], key);
    if (!key.startsWith('turn.name.') && key !== 'age') assert.deepEqual(places(text), places(words.en[key]), key);
    if (key !== 'lang.other') assert.doesNotMatch(words.en[key], /[\u4e00-\u9fff]/, key);
  }
});

test('every string the page asks for exists', () => {
  const words = json('web/words.json').zh;
  for (const [name, code] of Object.entries(source)) {
    for (const [, key] of code.matchAll(/\bsay\('([^']+)'/g)) assert.ok(words[key], `${name}: ${key}`);
    for (const [, start] of code.matchAll(/\bsay\(`([\w.]+)\$\{/g)) assert.ok(Object.keys(words).some((key) => key.startsWith(start)), `${name}: ${start}…`);
  }
});

// ── a document from anywhere ─────────────────────────────────────────────────

test('text is never handed to the browser as markup', () => {
  for (const [name, code] of Object.entries(source)) {
    assert.doesNotMatch(code, /innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(|new Function|srcdoc/, name);
  }
  const page = fs.readFileSync(new URL('web/index.html', root), 'utf8');
  assert.match(page, /default-src 'none'; script-src 'self'; style-src 'self'/);
  assert.doesNotMatch(page, /unsafe-|https?:[^"]*\.(js|css)/);
});

test('a hostile document loses everything that is not what it claims to be', () => {
  const evil = '<img src=x onerror=alert(1)>';
  const session = read({
    version: 3, id: '../../etc/passwd', topic: evil, lang: { toString: () => 'zh' }, finished: 'yes', recorded: { model: evil, calls: '7' },
    axes: [{ left: evil, right: ['a'] }, null, 'x', { left: 'fourth' }],
    people: [
      { id: 'constructor', name: evil, age: 'NaN', room: { text: evil, stance: { a1: 99, a2: '1', a3: -2 }, line: {} }, exit: { stance: null, unsaid: evil, moved_by: '__proto__', moved_quote: 'never said' } },
      { id: 'b', name: 'B', room: { text: 'I am B', stance: {}, line: '' } }, ...Array(9).fill({ name: 'many' }),
    ],
    turns: [
      { n: 'x', by: 'constructor', text: 'one two three', to: 'b', move: 'push', quote: 'I am B' },
      { by: 'nobody', text: 'a ghost' },
      { by: 'b', text: 'second line', to: 'constructor', move: 'kick', quote: 'one two four' },
      { by: 'constructor', text: 'third line', to: 'b', move: 'yield', quote: 'SECOND   line.' },
    ],
    report: 7,
  });
  assert.equal(session.id, 'session');
  assert.equal(session.topic, evil); // kept as text; it only ever becomes a text node
  assert.equal(session.finished, false);
  assert.equal(session.recorded.calls, 0);
  assert.equal(session.axes.length, 3);
  assert.equal(session.people.length, 6);
  assert.deepEqual(session.people.map((one) => one.id), ['p1', 'p2', 'p3', 'p4', 'p5', 'p6']);
  assert.deepEqual(session.people[0].room.stance, { a1: null, a2: null, a3: -2 });
  assert.equal(session.people[0].exit.moved_by, null);
  assert.deepEqual(session.turns.map(({ n, by, to, move, quote }) => [n, by, to, move, quote]), [
    [1, 'p1', null, null, null], // B had not said anything yet
    [2, 'p2', 'p1', null, null], // no such move, no such words
    [3, 'p1', 'p2', 'yield', 'second line'],
  ]);
  assert.equal(session.report, '');
  for (const wrong of [null, {}, { version: 2, topic: 'x' }, { version: 3 }, [], 'x']) assert.throws(() => read(wrong));
});

test('markdown becomes headings, paragraphs and items, and nothing else', () => {
  assert.deepEqual(blocks('# 一句话 #\n在争谁来扛。\n接着说。\n\n1. 第一\n- 第二\n<script>alert(1)</script>'), [
    { kind: 'heading', text: '一句话' }, { kind: 'text', text: '在争谁来扛。\n接着说。' },
    { kind: 'item', text: '第一', mark: '1' }, { kind: 'item', text: '第二\n<script>alert(1)</script>', mark: '' },
  ]);
});

// ── quotes and marks ─────────────────────────────────────────────────────────

test('the page agrees with the engine about what is a quote', () => {
  for (const { quote, said, found } of json('tests/shared/quotes.json')) assert.equal(findQuote(quote, said), found, String(quote));
});

test('whether somebody moved is worked out from the marks, and unknown is not zero', () => {
  const session = read(finished());
  const [one] = session.people;
  assert.deepEqual(moved(session, one), []);
  one.exit.stance = { a1: one.room.stance.a1 + 1, a2: null, a3: one.room.stance.a3 };
  assert.deepEqual(moved(session, one), ['a1']);
  one.room.stance.a1 = null;
  assert.deepEqual(moved(session, one), []);
});

// ── where a session comes from ───────────────────────────────────────────────

test('recorded, translated, live and unfinished can never be mistaken for one another', () => {
  const session = read(finished());
  const cut = read({ ...finished(), finished: false });
  assert.equal(origin(session, 'run'), 'recorded');
  assert.equal(origin(read({ ...finished(), translated_from: 'zh' }), 'run'), 'translated');
  assert.equal(origin(session, 'here'), 'here');
  assert.equal(origin(session, 'file'), 'file');
  assert.equal(origin(cut, 'here', { state: 'running' }), 'live');
  for (const source of ['run', 'here', 'file']) assert.equal(origin(cut, source), 'broken');
  assert.equal(origin(cut, 'here', { state: 'broken' }), 'broken');
});

test('what is taken away says which model, which day and whether it is complete', () => {
  const raw = finished();
  raw.recorded = { model: 'some-model', date: '2026-03-04', how: '', calls: 16 };
  const session = read(raw);
  assert.deepEqual(madeBy(session), ['some-model', '2026-03-04', '16 calls']);
  const whole = markdown(session);
  assert.ok(whole.includes('some-model · 2026-03-04 · 16 calls'));
  assert.ok(!whole.includes('never finished'));
  for (const one of session.people) assert.ok(whole.includes(one.room.text) && whole.includes(one.exit.unsaid));
  for (const turn of session.turns) assert.ok(whole.includes(turn.text));
  const half = markdown(read({ ...raw, finished: false, report: '', people: raw.people.map((one) => ({ ...one, exit: null })) }));
  assert.ok(half.includes('never finished') && half.includes(session.turns.at(-1).text));
  assert.deepEqual(madeBy(read({ ...raw, recorded: null })), ['Origin not stated']);
});

// ── who saw what ─────────────────────────────────────────────────────────────

test('the leak check finds nothing in what the engine sent, and finds what is slipped in', () => {
  const session = read(finished());
  const calls = shared.calls.filter((call) => call.by);
  assert.ok(calls.length >= 4 + 6 + 4);
  assert.deepEqual(calls.flatMap((call) => leaks(session, call)), shared.leaks);
  assert.deepEqual(shared.leaks, []);
  const slip = (call, words) => leaks(session, { ...call, messages: [...call.messages, { role: 'user', content: `前文${words}后文` }] });
  const [room, turn, exit] = ['room', 'turn', 'exit'].map((act) => calls.findLast((call) => call.act === act));
  for (const other of session.people.filter((one) => one.id !== room.by)) {
    assert.equal(slip(room, other.name)[0]?.of, other.id, 'a name alone, before the doors open');
    assert.equal(slip(room, other.room.text)[0]?.of, other.id);
  }
  for (const call of [turn, exit]) {
    for (const other of session.people.filter((one) => one.id !== call.by)) {
      assert.deepEqual(slip(call, other.name), [], 'names are known once everybody sits at one table');
      assert.equal(slip(call, other.room.text)[0]?.of, other.id);
      assert.equal(slip(call, other.exit.unsaid)[0]?.of, other.id);
    }
  }
  const later = session.turns.at(-1);
  const early = calls.find((call) => call.act === 'turn' && call.by !== later.by);
  assert.deepEqual(slip(early, session.turns[early.n]?.text ?? ''), [], 'what is said out loud is nobody’s secret');
});

for (const [card, secret] of [
  ['每天早上遛狗从南门的岗亭前面经过', '那份名单我锁在办公室的抽屉里，跟谁也没提。'],
  ['Walks his dog past the pub every morning', 'The list is in my bureau. I never told the council.'],
]) {
  test(`what is on the card is no secret: ${card}`, () => {
    const session = read(finished());
    const [me, other] = session.people;
    other.who = card;
    other.room.text = `${card}. ${secret}`;
    const told = (act, words) => [...new Set(leaks(session, { act, by: me.id, n: 9, messages: [{ role: 'user', content: `前文${words}后文` }] }).map((leak) => leak.of))];
    assert.deepEqual(told('turn', card), []);
    assert.deepEqual(told('exit', card), []);
    assert.deepEqual(told('room', card), [other.id], 'with the doors shut it is one');
    for (const act of ['room', 'turn', 'exit']) assert.deepEqual(told(act, secret), [other.id]);
  });
}

// ── the timetable ────────────────────────────────────────────────────────────

test('the timetable has every act after the one before it', () => {
  const session = read(finished());
  const times = score(session);
  for (let i = 1; i < times.acts.length; i++) assert.ok(times.acts[i].start >= times.acts[i - 1].start);
  times.turns.reduce((end, turn) => { assert.ok(turn.start >= end && turn.end > turn.words); return turn.end; }, times.doors);
  times.slips.reduce((end, slip) => { assert.ok(slip.start >= end); return slip.end; }, times.home);
  assert.ok(times.report >= times.slips.at(-1).end);
  const all = stops(times);
  assert.deepEqual(all.map((stop) => stop.t), all.map((stop) => stop.t).toSorted((a, b) => a - b));
  assert.equal(all.length, 1 + session.turns.length + session.people.length + 1);
});

test('one moment always looks the same, and at the end everything has been said', () => {
  const session = read(finished());
  const times = score(session);
  for (let t = 0; t <= times.end; t += times.end / 200) {
    const scene = sceneAt(session, times, t);
    assert.deepEqual(scene, sceneAt(session, times, t));
    assert.equal(scene.act, actAt(times, t).id);
    for (const one of scene.people) for (const part of ['light', 'door', 'walk', 'slip']) assert.ok(one[part] >= 0 && one[part] <= 1, `${part} at ${t}`);
  }
  const before = sceneAt(session, times, times.doors - 0.01);
  assert.equal(before.day, 0);
  assert.ok(before.people.every((one, i) => one.door === 0 && one.words === session.people[i].room.text));
  const seated = sceneAt(session, times, times.doors + times.opening);
  assert.equal(seated.day, Infinity);
  assert.ok(seated.people.every((one) => one.door === 1 && one.walk === 1));
  const over = sceneAt(session, times, times.end);
  assert.ok(over.people.every((one) => one.door === 0 && one.walk === 0 && one.slip === 1 && one.read));
  assert.ok(over.answers.filter((line) => line.move).every((line) => line.grow === 1));
});

test('somebody who did not come has no light, does not walk and leaves no slip', () => {
  const raw = finished();
  Object.assign(raw.people[1], { absent: true, room: null, exit: null });
  raw.turns = raw.turns.filter((turn) => turn.by !== 'p2');
  const session = read(raw);
  const times = score(session);
  for (const t of [times.hold.start, times.doors + 4, times.end]) {
    const { light, walk, slip } = sceneAt(session, times, t).people[1];
    assert.deepEqual([light, walk, slip], [0, 0, 0]);
  }
});

test('a session that broke off ends where it stopped', () => {
  const cut = (change) => { const raw = finished(); raw.finished = false; change(raw); const session = read(raw); return [session, score(session)]; };
  const last = ([, times]) => actAt(times, times.end - 0.02).id;
  assert.equal(last(cut((raw) => { raw.report = ''; })), 'leave');
  assert.equal(last(cut((raw) => { raw.report = ''; raw.people.forEach((one) => { one.exit = null; }); })), 'table');
  assert.equal(last(cut((raw) => { raw.report = ''; raw.turns = []; raw.people.forEach((one) => { one.exit = null; }); })), 'rooms');
  const [, times] = cut((raw) => { raw.report = ''; });
  assert.equal(times.report, Infinity);
  assert.ok(Number.isFinite(times.end));
});

// ── live ─────────────────────────────────────────────────────────────────────

const follow = (events, live = { doc: { version: 3, id: 'shared', topic: 'x', people: [], turns: [], axes: [], report: '' }, heard: {}, state: 'running' }, start = 0) => {
  structuredClone(events).forEach((event, i) => hear(live, event, start + i * 0.05));
  return live;
};

test('the events of the engine add up to its document', () => {
  const live = follow(shared.events.slice(0, -1));
  const whole = shared.events.at(-1).session;
  for (const key of ['people', 'turns', 'axes', 'report', 'topic']) assert.deepEqual(live.doc[key], whole[key], key);
  assert.equal(follow(shared.events).state, 'done');
});

test('nothing is shown before it has been heard', () => {
  for (let cut = 1; cut < shared.events.length; cut++) {
    const live = follow(shared.events.slice(0, cut));
    const session = read(live.doc);
    const times = score(session, live.heard, true);
    session.turns.forEach((turn, i) => assert.ok(times.turns[i].start >= live.heard[`turn.${turn.n}`]));
    session.turns.filter((turn) => !live.heard[`turn.${turn.n}.done`]).forEach((turn) => assert.equal(times.turns[turn.n - 1].end, Infinity));
    assert.equal(times.end, live.heard.report === undefined ? Infinity : times.report + 1);
  }
});

test('told again from the beginning, as after a break, nothing changes and nothing goes back', () => {
  const live = follow(shared.events.slice(0, 60));
  const [before, times] = [structuredClone(live.doc), { ...live.heard }];
  const done = before.turns.filter((turn) => live.heard[`turn.${turn.n}.done`]);
  structuredClone(shared.events.slice(0, 60)).forEach((event, i) => {
    hear(live, event, 999 + i);
    assert.deepEqual(live.doc.turns.slice(0, done.length), done);
    assert.deepEqual(live.doc.people, before.people);
  });
  for (const [key, t] of Object.entries(times)) assert.equal(live.heard[key], t, key);

  const picked = { doc: before, heard: known(before), state: 'running' };
  follow(shared.events, picked, 500);
  assert.deepEqual(picked.doc.turns, shared.events.at(-1).session.turns);
  assert.equal(picked.heard['room.p1.done'], -Infinity);
});

test('a line that is started over forgets the first try', () => {
  const live = follow(shared.events.slice(0, 1));
  hear(live, { type: 'room.start', by: 'p1' }, 1);
  hear(live, { type: 'room.delta', by: 'p1', text: 'first try' }, 2);
  hear(live, { type: 'room.start', by: 'p1' }, 3);
  hear(live, { type: 'room.delta', by: 'p1', text: 'second' }, 4);
  assert.equal(live.doc.people[0].room.text, 'second');
  hear(live, { type: 'turn.start', n: 1, by: 'p2', why: 'widest' }, 5);
  hear(live, { type: 'turn.lost', n: 1, by: 'p2', code: 'busy' }, 6);
  assert.deepEqual([live.doc.turns.length, live.heard['turn.1']], [0, undefined]);
});

// ── the plan ─────────────────────────────────────────────────────────────────

test('the plan leaves room for a name and a few words in every room', () => {
  for (const count of [3, 4, 5, 6]) {
    const { rooms } = plan(count);
    assert.equal(rooms.length, count);
    for (const { block, axis } of rooms) {
      assert.ok(block.w >= 120 && block.h >= 100, `${count} rooms: ${block.w} × ${block.h}`);
      const [dx, dy] = at(axis, 368);
      const apart = Math.hypot(Math.max(block.x - dx, 0, dx - block.x - block.w), Math.max(block.y - dy, 0, dy - block.y - block.h));
      assert.ok(apart >= 34, 'the words keep clear of the desk');
      for (const corner of [[block.x, block.y], [block.x + block.w, block.y + block.h]]) assert.ok(Math.max(...corner.map(Math.abs)) <= 466);
    }
  }
});

test('a name that does not fit is broken in two, and only then made smaller', () => {
  assert.deepEqual(fit('何丽娟', 20, 70), { lines: ['何丽娟'], size: 20 });
  assert.deepEqual(fit('Shen Guohua', 20, 300).lines, ['Shen Guohua']);
  assert.deepEqual(fit('Shen Guohua', 20, 90), { lines: ['Shen', 'Guohua'], size: 20 });
  assert.ok(fit('Shen Guohua', 20, 60).size < 20);
  assert.deepEqual(fit('Shen Guohua', 20, 130, false).lines, ['Shen Guohua'], 'in a room there is something below the name');
  assert.ok(fit('Shen Guohua', 20, 130, false).size < 20);
  assert.ok(fit('Konstantinopolitanis', 20, 10).size >= 14, 'but never too small to read');
});

test('where there is no room for whole names, people go by their first', () => {
  const names = (from, ...given) => called({ translated_from: from, people: given.map((name) => ({ name })) });
  assert.deepEqual(names(null, 'Linda Marsh', 'Geoff Pritchard', 'Mrs Nair', 'Li Wei', '周敏'), ['Linda', 'Geoff', 'Mrs Nair', 'Li Wei', '周敏']);
  assert.deepEqual(names(null, 'Linda Marsh', 'Linda Okafor', 'Priya Nair'), ['Linda Marsh', 'Linda Okafor', 'Priya'], 'two Lindas keep their whole names');
  assert.deepEqual(names('zh', 'Zhou Changshun', 'Zhou Qian', 'He Lei', 'Kong Li'), ['Changshun', 'Qian', 'Lei', 'Kong Li'], 'the family name comes first');
});

test('lines of Chinese do not begin with a closing mark', () => {
  const lines = wrap('膝盖、胳膊肘全破了，哭了二十多分钟。', 5);
  assert.equal(lines.join(''), '膝盖、胳膊肘全破了，哭了二十多分钟。');
  for (const line of lines) assert.doesNotMatch(line, /^[，。、]/);
  assert.deepEqual(wrap('one two three', 4), ['one two ', 'three']);
  assert.deepEqual(wrap('我字写不好……', 5), ['我字写不', '好……']);
});

test('what a slip said is cut to the lines that fit into the room', () => {
  const slip = '那天门口停着两辆私家车，小宝是从车中间钻出去的，有一辆就是我们同层邻居的。';
  for (const rows of [1, 2, 3]) {
    const lines = excerpt(slip, 9, rows);
    assert.equal(lines.length, rows);
    assert.ok(lines.at(-1).endsWith('……') && slip.startsWith(lines.join('').slice(0, -2)));
  }
  assert.deepEqual(excerpt('不说了。', 9, 1), ['不说了。']);
  const english = 'He said a number and I wrote it on a beer mat and nobody asked me what it was';
  for (let wide = 6; wide < 12; wide += 0.5) {
    const [, said, dots] = excerpt(english, wide, 3).join('').match(/^(.*?)(…)$/);
    assert.ok(english.startsWith(`${said} `) && dots, `cut between two words: ${said}`);
  }
});

test('lines on the table stay on the table and never move', () => {
  const { rooms } = plan(6);
  for (let from = 0; from < 6; from++) {
    for (let to = 0; to < 6; to++) {
      if (from === to) continue;
      for (let lane = 0; lane < 5; lane++) {
        const line = answer(from, to, lane, rooms);
        for (let t = 0; t <= 1; t += 0.1) assert.ok(Math.hypot(...line.point(t)) < TABLE, `${from}→${to} lane ${lane}`);
      }
    }
  }
  assert.notEqual(answer(0, 1, 0, rooms).path, answer(0, 1, 1, rooms).path);
});

test('a door that is shut closes the wall', () => {
  const { leaf } = door(0, 0);
  const [[x1, y1], [x2, y2]] = leaf.slice(1).split('L').map((point) => point.split(' ').map(Number));
  assert.ok(x1 === x2 && Math.abs(y1 - y2) === 62);
});

// ── asking ───────────────────────────────────────────────────────────────────

test('Enter that picks a word in an input method does not start a session', () => {
  const press = (more) => isSend({ key: 'Enter', keyCode: 13, shiftKey: false, isComposing: false, ...more });
  assert.equal(press({}), true);
  assert.equal(press({ isComposing: true }), false);
  assert.equal(press({ keyCode: 229 }), false);
  assert.equal(press({ shiftKey: true }), false);
  assert.equal(press({ key: 'a' }), false);
});

test('a question can be pasted into any shell', () => {
  assert.equal(quoted('要不要  "禁止"\n外卖？'), '"要不要 “禁止” 外卖？"');
  assert.equal(quoted('`rm -rf $HOME`! "'), '"rm -rf HOME “”"');
});

// ── the recorded sessions ────────────────────────────────────────────────────

for (const [lang, runs] of Object.entries(recorded)) {
  for (const run of runs) {
    test(`the shelf tells the truth about ${lang}/${run.id}`, () => {
      const file = `web/runs/${run.translated ? `${run.lang}/` : ''}${run.id}.json`;
      const raw = json(file);
      const session = read(raw);
      assert.equal(session.id, run.id);
      assert.equal(session.lang, run.lang);
      assert.equal(session.topic, run.topic);
      assert.equal(session.people.length, run.people);
      assert.equal(session.finished, true);
      assert.equal(Boolean(session.translated_from), Boolean(run.translated));
      assert.ok(session.recorded.model && session.recorded.date && session.recorded.calls);
      assert.equal(session.people[run.room - 1].name, run.by);
      assert.ok(session.people[run.room - 1].room.text.includes(run.words), 'the words on the shelf were really said');
      assert.equal(fs.existsSync(new URL(`web/runs/${run.id}.calls.json`, root)), run.calls);
      for (const [i, turn] of raw.turns.entries()) assert.equal(session.turns[i].quote, turn.quote ?? null, `quote in line ${i + 1}`);
      const loud = atTheTable(session);
      assert.equal(loud(run.words), false, 'and they never reached the table');
    });
  }
}

test('the typeface that comes with the page holds every character it is asked for', () => {
  const text = (path) => fs.readFileSync(new URL(path, root), 'utf8');
  const cut = new Set(text('web/fonts/characters.txt'));
  const said = fs.readdirSync(new URL('web/runs/', root)).filter((name) => /^[^.]+\.json$/.test(name)).map((name) => text(`web/runs/${name}`));
  const missing = [...new Set([...Object.values(json('web/words.json').zh), ...said].join(''))].filter((sign) => sign.trim() && !cut.has(sign));
  assert.deepEqual(missing, [], 'run tools/fonts.py again');
});

test('what the table heard and what it did not are told apart', () => {
  const [delivery, pub] = ['delivery', 'pub'].map((id) => read(json(`web/runs/${id}.json`)));
  assert.equal(atTheTable(delivery)('膝盖蹭掉一大块皮，拍片子花了三百二。'), true);
  assert.equal(atTheTable(delivery)('车是停着的，没断电，骑手低头打电话找门牌，手带到转把，车自己窜出去的。'), false);
  assert.equal(atTheTable(pub)('Six nights behind that bar, and I bring the crates up two bottles at a time.'), true);
  assert.equal(atTheTable(pub)('One asked me for a glass of tap water while he signed.'), false);
  for (const session of [delivery, pub]) for (const one of session.people) assert.equal(sentences(one.room.text).join(''), one.room.text);
  assert.equal(locate(delivery, '最后车不还是停到单元门口').act, 'table');
  assert.equal(locate(delivery, '这句话没有人说过的'), null);
});
