// A session that is being played right now. The engine's events are written into the same document
// a recording is, so the rest of the page does not know the difference.

import { server } from './config.js';

/**
 * Write one event into the document. `heard` remembers when each part came in, in the player's
 * time. After a break the engine tells everything again from the beginning; what is complete here
 * already is left alone.
 */
export function hear(live, event, t) {
  const { heard } = live;
  const { doc } = live;
  const one = doc.people.find((person) => person.id === event.by);
  const come = (key) => { heard[key] ??= t; };
  const [part, step] = event.type.split('.');

  if (event.type === 'cast') {
    if (!doc.people.length) live.doc = { ...event.session, finished: false };
    else live.doc.recorded = event.session.recorded;
  } else if (part === 'room' && one && !heard[`room.${event.by}.done`]) {
    if (step === 'start') { one.room = { text: '', stance: {}, line: '' }; come(`room.${event.by}`); one.absent = false; }
    if (step === 'delta') one.room.text += event.text;
    if (step === 'done') { one.room = event.room; come(`room.${event.by}.done`); }
  } else if (event.type === 'absent' && one) {
    one.absent = true;
    one.room = null;
    come(`room.${event.by}`);
    come(`room.${event.by}.done`);
  } else if (event.type === 'doors' || event.type === 'home') {
    come(event.type);
  } else if (part === 'turn') {
    const n = event.n ?? event.turn.n;
    if (heard[`turn.${n}.done`]) return;
    if (step === 'start') { doc.turns[n - 1] = { n, by: event.by, why: event.why, text: '', to: null, move: null, quote: null }; come(`turn.${n}`); }
    if (step === 'delta') doc.turns[n - 1].text += event.text;
    if (step === 'done') { doc.turns[n - 1] = event.turn; come(`turn.${n}.done`); }
    if (step === 'lost') { doc.turns.length = n - 1; delete heard[`turn.${n}`]; (live.gaps ??= new Map()).set(event.by, n); }
  } else if (part === 'exit' && one) {
    one.exit = event.exit ?? null;
    come(`exit.${event.by}`);
  } else if (part === 'report') {
    if (heard['report.done']) return;
    if (step === 'start') { doc.report = ''; come('report'); }
    if (step === 'delta') doc.report += event.text;
    if (step === 'done') { doc.report = event.report; come('report.done'); }
  } else if (event.type === 'finished') {
    live.doc = event.session;
  } else if (event.type === 'error' || event.type === 'warning') {
    live.trouble = { code: event.code, detail: event.detail ?? '' };
  }
  live.state = event.type === 'finished' ? 'done' : event.type === 'error' ? 'broken' : live.state;
}

/** What a document holds already, as `heard` would have it: it has always been there. */
export function known(doc) {
  const done = (key) => [[key, -Infinity], [`${key}.done`, -Infinity]];
  return Object.fromEntries([
    ...doc.people.filter((one) => one.room).flatMap((one) => done(`room.${one.id}`)),
    ...doc.turns.flatMap((turn) => done(`turn.${turn.n}`)),
    ...doc.people.filter((one) => one.exit).map((one) => [`exit.${one.id}`, -Infinity]),
    ...(doc.turns.length ? [['doors', -Infinity]] : []),
    ...(doc.people.some((one) => one.exit) ? [['home', -Infinity]] : []),
    ...(doc.report ? done('report') : []),
  ]);
}

/** Listen to a session on the local server. `news` is called after every event. */
export function watch(id, doc, news) {
  const live = { doc, heard: known(doc), state: 'running', trouble: null, lost: false };
  let source;
  const listen = () => {
    source = new EventSource(`api/sessions/${encodeURIComponent(id)}/events`);
    source.onmessage = ({ data }) => { live.lost = false; news(JSON.parse(data)); };
    source.onerror = () => {
      // The browser tries again by itself and says which event it saw last.
      if (live.state !== 'running') source.close();
      else { live.lost = true; news(null); }
    };
  };
  live.listen = () => { source?.close(); live.state = 'running'; live.trouble = null; listen(); };
  live.close = () => source?.close();
  return live;
}

/** Ask the local server. Answers { ok, status, data }. */
export async function ask(path, body) {
  if (!server) return { ok: false, status: 0, data: { code: 'gone' } };
  try {
    const response = await fetch(`api/${path}`, body === undefined ? undefined : {
      method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body),
    });
    return { ok: response.ok, status: response.status, data: await response.json() };
  } catch {
    return { ok: false, status: 0, data: { code: 'away' } };
  }
}
