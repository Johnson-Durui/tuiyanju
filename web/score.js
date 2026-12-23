// A session as a timetable, and the state of everything at any second of it.
//
// score()    turns the document into times. A recording is all there from the start; a live session is
//            a recording that is still growing, and `heard` says when each part of it came in.
// sceneAt()  is a pure function of the document, the times and t. Playing, pausing, jumping, a live
//            session and the pictures in the README all go through it.

import { called } from './session.js';

const RATE = { zh: 13.5, ja: 13.5, ko: 15 }; // characters a second at 1x
const PAUSE = { '。': 0.34, '！': 0.34, '？': 0.4, '.': 0.3, '!': 0.3, '?': 0.35, '，': 0.1, '；': 0.2, '：': 0.12, ',': 0.1, '…': 0.12, '\n': 0.3 };

export const ACTS = ['rooms', 'table', 'leave', 'report'];
const TITLE = 2.6; // the question stands alone before the first lamp comes on
const LAMP = 0.9; // between one lamp and the next
const HOLD = 8; // seconds before the doors open by themselves
const OPENING = 3.9;
const GOING = 3.2;

const never = Infinity;
const ease = (x) => (x <= 0 ? 0 : x >= 1 ? 1 : x * x * (3 - 2 * x));
export const span = (t, from, length) => ease((t - from) / length);

/** When each character of a text is out, in seconds from its beginning. */
export function pace(text, lang) {
  const step = 1 / (RATE[lang] ?? 30);
  let t = 0;
  return Float32Array.from(text, (char) => (t += step + (PAUSE[char] ?? 0) * (lang === 'en' ? 0.8 : 1)));
}

/** How many characters are out after `t` seconds. */
export function said(marks, t) {
  let [low, high] = [0, marks.length];
  while (low < high) {
    const mid = (low + high) >> 1;
    if (marks[mid] <= t) low = mid + 1; else high = mid;
  }
  return low;
}

const paces = new WeakMap();
function marksOf(owner, text, lang) {
  const known = paces.get(owner);
  if (known?.text === text) return known.marks;
  const marks = pace(text, lang);
  paces.set(owner, { text, marks });
  return marks;
}

/**
 * `running` says whether more is still to come. If not, an act that nobody got to never begins, and
 * the clock ends where the session does.
 */
export function score(session, heard = null, running = false) {
  const came = (key) => (heard ? heard[key] ?? never : -never);
  const some = (there) => (there || running ? -never : never);
  const length = (marks) => marks.at(-1) ?? 0;
  const { lang } = session;

  const rooms = session.people.map((person, i) => {
    const start = Math.max(TITLE + i * LAMP, came(`room.${person.id}`));
    if (person.absent) return { by: person.id, start, end: start, marks: [], absent: true };
    const marks = person.room ? marksOf(person, person.room.text, lang) : [];
    return { by: person.id, start, marks, end: Math.max(start + length(marks), came(`room.${person.id}.done`)) };
  });
  const quiet = Math.max(TITLE, ...rooms.map((room) => room.end)) + 1.2;
  const hold = { start: quiet, end: quiet + HOLD };

  const slipped = session.people.some((person) => person.exit);
  const doors = Math.max(hold.end, came('doors'), some(session.turns.length));
  let t = doors + OPENING;
  const turns = session.turns.map((turn) => {
    const start = Math.max(t, came(`turn.${turn.n}`));
    const marks = marksOf(turn, turn.text, lang);
    const answered = Math.max(start, came(`turn.${turn.n}.done`)); // only then is it known who was meant
    const words = start + (turn.to && answered === start ? 0.8 : 0.25);
    const end = Math.max(words + length(marks), answered + (turn.to ? 0.7 : 0));
    t = end + 0.9;
    return { n: turn.n, by: turn.by, start, answered, words, marks, end };
  });
  const tableEnd = t;

  const home = Math.max(tableEnd + 1.6, came('home'), some(slipped));
  t = home + GOING;
  const asked = session.people.filter((person) => person.room && !person.absent);
  if (heard) asked.sort((a, b) => (came(`exit.${a.id}`) > came(`exit.${b.id}`) ? 1 : came(`exit.${a.id}`) < came(`exit.${b.id}`) ? -1 : 0));
  const slips = asked.map((person, i) => {
    const out = Math.max(home + GOING - 0.9 + i * 0.16, came(`exit.${person.id}`));
    if (!person.exit) return { by: person.id, out: never, start: never, end: -never, marks: [] };
    const marks = marksOf(person.exit, person.exit.unsaid, lang);
    const start = Math.max(t, out + 0.6);
    t = start + 0.5 + length(marks) + 3.4;
    return { by: person.id, out, start, words: start + 0.5, marks, end: t };
  });
  const report = Math.max(t, came('report'), some(session.report));
  const end = report < never ? report + 1 : running ? never : home < never ? t : doors < never ? tableEnd : quiet + 0.01;

  const acts = [
    { id: 'rooms', start: 0, end: doors }, { id: 'table', start: doors, end: home },
    { id: 'leave', start: home, end: report }, { id: 'report', start: report, end },
  ];
  return { acts, rooms, hold, doors, turns, tableEnd, home, slips, report, end, opening: OPENING, going: GOING };
}

/** The act that is on at `t`. */
export const actAt = (times, t) => times.acts.findLast((act) => t >= act.start) ?? times.acts[0];

/** Moments at which something is complete: for the arrow keys, for links, and without animation. */
export function stops(times) {
  const known = (stop) => Number.isFinite(stop.t);
  return [
    { t: times.hold.start, act: 'rooms', item: null },
    ...times.turns.map((turn) => ({ t: turn.end, act: 'table', item: String(turn.n) })),
    ...times.slips.filter((slip) => slip.marks.length).map((slip) => ({ t: slip.end - 0.1, act: 'leave', item: slip.by })),
    { t: times.end, act: 'report', item: null },
  ].filter(known);
}

/**
 * Everything the plan shows at `t`. `view` is what the visitor adds to it: the person they chose,
 * the slips they have opened, and how far the daylight has to reach to cover the page.
 */
export function sceneAt(session, times, t, view = {}) {
  const { doors, home } = times;
  const act = actAt(times, t).id;
  const now = times.turns.findLast((turn) => t >= turn.start && t < home) ?? null;
  const talking = now && t < now.end + 0.6 ? session.turns[now.n - 1] : null;
  const settled = t >= doors + OPENING;
  const slipNow = act === 'leave' ? times.slips.findLast((slip) => t >= slip.start) : null;

  const short = called(session);
  const people = session.people.map((person, i) => {
    const room = times.rooms[i];
    const slip = times.slips.find((one) => one.by === person.id);
    const progress = room.marks.length ? said(room.marks, t - room.start) / room.marks.length : 0;
    const lamp = room.absent ? 0 : span(t, room.start, 0.7);
    const chosen = view.person === person.id;
    const read = Boolean(slip && (t >= slip.end - 0.2 || view.opened?.has(person.id)));
    const noted = slip?.marks.length && (read || t >= slip.words + 0.2);
    return {
      name: person.name, short: short[i], absent: Boolean(person.absent),
      light: lamp * (0.4 + 0.6 * progress),
      words: act === 'rooms' && person.room ? person.room.text.slice(0, said(room.marks, t - room.start)) : '',
      door: span(t, doors + i * 0.22, 0.9) - span(t, home + 1.7 + i * 0.1, 0.8),
      walk: person.absent ? 0 : span(t, doors + 1.1 + i * 0.12, 1.9) - span(t, home + 0.1 + i * 0.1, 1.7),
      slip: slip ? span(t, slip.out, 0.6) : 0,
      note: noted ? person.exit.unsaid : '',
      chosen: act === 'table' ? false : chosen || (act === 'leave' && !view.person && slipNow?.by === person.id),
      read,
      speaking: talking?.by === person.id, addressed: talking?.to === person.id && t >= now.answered,
      quiet: Boolean(talking) && talking.by !== person.id && talking.to !== person.id,
      dim: act === 'rooms' && Boolean(view.person) && !chosen,
    };
  });

  const answers = session.turns.map((turn, i) => {
    const time = times.turns[i];
    if (!turn.to) return {};
    return {
      from: Number(turn.by.slice(1)) - 1, to: Number(turn.to.slice(1)) - 1, move: turn.move ?? 'add',
      grow: span(t, time.answered + 0.1, 0.7), now: talking === turn,
      fade: (view.turn ? (view.turn === turn.n ? 1 : 0.22) : talking && talking !== turn ? 0.62 : 1) - 0.6 * span(t, home, 1.5) * (view.turn ? 0 : 1),
    };
  });

  const dawn = (t - doors - 0.9) / 2.5;
  return {
    act, people, answers, settled,
    day: dawn <= 0 ? 0 : dawn >= 1 ? Infinity : (view.cover ?? 1200) * dawn ** 1.9,
    turned: span(t, doors + 1.7, 1.3), // how far the rest of the page has changed colour
    zoom: span(t, doors + 1.6, 2.2) - span(t, home + 0.3, 2),
    hold: t >= times.hold.start && t < doors && Number.isFinite(times.hold.end) ? (t - times.hold.start) / HOLD : 0,
    waiting: t >= times.hold.start && t < doors,
    choosable: act !== 'table',
    now: now?.n ?? 0,
    slip: slipNow?.by ?? null,
  };
}
