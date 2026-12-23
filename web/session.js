// The session document, the same one the engine writes. A file that is opened here may come from
// anywhere, so it is read field by field: what is not known, not text or not true is left out.

import { findQuote, fold } from './text.js';

const MOVES = ['push', 'add', 'yield'];
const text = (value, most = 20000) => (typeof value === 'string' ? value.slice(0, most) : '');
const list = (value) => (Array.isArray(value) ? value : []);

/** A clean copy of a session, or an error if this is not one. */
/**
 * What people are called where there is no room for a whole name: Linda, not Linda Marsh. Chinese
 * names in a translation begin with the family name. Whoever shares a first name keeps the whole.
 */
export function called({ people, translated_from: from }) {
  const short = people.map(({ name }) => name.split(' ').at(from === 'zh' ? -1 : 0));
  const clear = (name) => name.length > 2 && !/^(mrs|miss|prof)/i.test(name) && short.indexOf(name) === short.lastIndexOf(name);
  return people.map(({ name }, i) => (clear(short[i]) ? short[i] : name));
}

export function read(raw) {
  if (raw?.version !== 3 || !text(raw.topic)) throw new Error('not a session');
  const axes = list(raw.axes).slice(0, 3).map((axis, i) => ({ id: `a${i + 1}`, left: text(axis?.left, 60), right: text(axis?.right, 60) }));
  const marks = (given) => Object.fromEntries(axes.map(({ id }) => [id, [-2, -1, 0, 1, 2].includes(given?.[id]) ? given[id] : null]));
  const people = list(raw.people).slice(0, 6).map((person, i) => ({
    id: `p${i + 1}`, was: text(person?.id, 40), name: text(person?.name, 40) || `p${i + 1}`,
    age: Number.isInteger(person?.age) && person.age > 0 && person.age < 120 ? person.age : null,
    ...Object.fromEntries(['who', 'stake', 'fear', 'knows', 'blind', 'voice', 'why'].map((key) => [key, text(person?.[key], 2000)])),
    absent: person?.absent === true || (raw.finished === true && !person?.room),
    room: person?.room ? { text: text(person.room.text), stance: marks(person.room.stance), line: text(person.room.line, 400) } : null,
    exit: person?.exit ? { stance: marks(person.exit.stance), unsaid: text(person.exit.unsaid, 4000), next: text(person.exit.next, 1000), moved_by: text(person.exit.moved_by, 40), moved_quote: text(person.exit.moved_quote, 1000) } : null,
  }));
  const who = (id) => people.find((person) => person.was === id)?.id ?? null;

  const turns = [];
  for (const turn of list(raw.turns).slice(0, 60)) {
    const [by, to] = [who(turn?.by), who(turn?.to)];
    if (!by || (raw.finished === true && !text(turn.text))) continue;
    const heard = turns.filter((earlier) => earlier.by === to).map((earlier) => earlier.text);
    const answers = to && to !== by && heard.length;
    turns.push({
      n: turns.length + 1, by, text: text(turn.text), to: answers ? to : null,
      move: answers && MOVES.includes(turn.move) ? turn.move : null,
      quote: answers ? quoted(turn.quote, heard.reverse()) : null,
      why: text(turn.why, 20) || null,
    });
  }
  for (const { exit } of people.filter((person) => person.exit)) {
    const by = who(exit.moved_by);
    exit.moved_quote = by && quoted(exit.moved_quote, turns.filter((turn) => turn.by === by).map((turn) => turn.text));
    exit.moved_by = by;
  }
  for (const person of people) delete person.was;

  const recorded = raw.recorded && {
    model: text(raw.recorded.model, 200), date: text(raw.recorded.date, 40), how: text(raw.recorded.how, 600),
    calls: Number.isInteger(raw.recorded.calls) ? raw.recorded.calls : 0,
  };
  return {
    version: 3, id: /^[\w-]{1,64}$/.test(raw.id ?? '') ? raw.id : 'session', lang: text(raw.lang, 10) || 'zh',
    translated_from: text(raw.translated_from, 10) || null, topic: text(raw.topic, 600), context: text(raw.context, 4000),
    size: ['short', 'normal', 'long'].includes(raw.size) ? raw.size : 'normal', recorded: recorded || null, finished: raw.finished === true,
    surface: text(raw.surface, 600), real: text(raw.real, 600), axes, people, turns, report: text(raw.report, 60000),
  };
}

const quoted = (quote, texts) => texts.map((said) => findQuote(quote, said)).find(Boolean) ?? null;

/**
 * What the visitor is looking at: live, broken off, recorded, translated, played on this computer or
 * read from a file. Worked out from the document and from where it came from, never from a form.
 */
export function origin(session, source, live) {
  if (live?.state === 'running') return 'live';
  if (!session.finished) return 'broken';
  return source === 'run' ? (session.translated_from ? 'translated' : 'recorded') : source;
}

export const present = (session) => session.people.filter((person) => person.room && !person.absent);
export const person = (session, id) => session.people.find((one) => one.id === id) ?? null;

/** Axes on which this person really changed: compared here, never taken from their word. */
export function moved(session, { room, exit }) {
  if (!room || !exit) return [];
  return session.axes.map((axis) => axis.id).filter((id) => room.stance[id] !== null && exit.stance[id] !== null && room.stance[id] !== exit.stance[id]);
}

/** Where in the three records a quote comes from: { act, item, by, words } or null. */
export function locate(session, quote) {
  const places = [
    ...session.turns.map((turn) => ({ act: 'table', item: turn.n, by: turn.by, said: turn.text })),
    ...session.people.flatMap(({ id, room, exit }) => [
      room && { act: 'rooms', item: id, by: id, said: `${room.text}\n${room.line}` },
      exit && { act: 'leave', item: id, by: id, said: `${exit.unsaid}\n${exit.next}` },
    ]).filter(Boolean),
  ];
  for (const { said, ...place } of places) {
    const words = findQuote(quote, said);
    if (words) return { ...place, words };
  }
  return null;
}

// ── what the table never heard ───────────────────────────────────────────────

/** The sentences of a text, each with its closing marks. */
export const sentences = (words) => words.match(/[^。！？!?.\n]+(?:[。！？!?.]+[”’"'」』）)]*\s*|\n|$)|\n/g) ?? [];

/** Characters for Chinese, words for the rest, without punctuation. */
const units = (words) => fold(words.replace(/([a-zà-ž0-9]+)/gi, ' $1\u0001'))[0].match(/[a-zà-ž0-9]+(?=\u0001)|[^\u0001\p{P}\p{S}]/gu) ?? [];

/**
 * Tells whether a sentence came up at the table in roughly the same words: whether three tenths of
 * it are made of runs of three characters that somebody said out loud. This compares letters, not
 * meaning. Who says the same thing in other words is not recognised, and the page says so.
 */
export function atTheTable(session) {
  const runs = (list) => list.slice(2).map((_, i) => list.slice(i, i + 3).join(' '));
  const loud = new Set([session.topic, ...session.turns.map((turn) => turn.text)].flatMap((words) => runs(units(words))));
  return (sentence) => {
    const own = units(sentence);
    const covered = new Set(runs(own).flatMap((run, i) => (loud.has(run) ? [i, i + 1, i + 2] : [])));
    return own.length > 0 && covered.size / own.length >= 0.3;
  };
}

// ── who saw what ─────────────────────────────────────────────────────────────

const RUN = 10; // characters in a row; shorter runs meet by chance
const SHORT = 6;

/**
 * Private words of others inside a request that was made for `call.by`. The same rule as in
 * tuiyanju/check.py: before the doors open a name is already too much; later everybody knows who
 * sits there, and only what somebody kept to themselves counts.
 */
export function leaks(session, call) {
  const me = person(session, call.by);
  if (!me) return [];
  const own = ({ name, who, stake, fear, knows, blind, voice, why, room, exit }) =>
    [name, who, stake, fear, knows, blind, voice, why, room?.text, room?.line, exit?.unsaid, exit?.next].map((s) => s ?? '');
  const heard = session.turns.filter((turn) => call.act === 'exit' || (call.act === 'turn' && turn.n < call.n));
  const axes = session.axes.flatMap(({ left, right }) => [left, right]);
  const cards = call.act === 'room' ? [] : session.people.flatMap(({ name, who }) => [name, who]);
  const sent = fold(call.messages.map((message) => message.content).join('\n'))[0];
  const fair = fold([session.topic, session.context, ...axes, ...cards, ...heard.map((turn) => turn.text), ...own(me)].join('\n'))[0];
  const found = [];
  for (const other of session.people.filter((one) => one !== me)) {
    for (const hidden of call.act === 'room' ? own(other) : own(other).slice(2)) {
      const words = fold(hidden)[0];
      if (!words || (words.length < SHORT && hidden !== other.name)) continue;
      const size = Math.min(RUN, words.length);
      for (let i = 0; i + size <= words.length; i++) {
        const run = words.slice(i, i + size);
        if (sent.includes(run) && !fair.includes(run)) { found.push({ of: other.id, words: run }); break; }
      }
    }
  }
  return found;
}
