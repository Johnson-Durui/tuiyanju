// Taking a session away: as Markdown, as the document itself, or on paper.

import { madeBy } from './dock.js';
import { moved, person as find } from './session.js';
import { blocks, h, inline } from './text.js';
import { say } from './words.js';

/** Copy, and say on the button whether it worked. */
export async function copy(words, button) {
  const done = await navigator.clipboard?.writeText(words).then(() => true, () => false);
  button.textContent = say(done ? 'copied' : 'copy.failed');
}

/** The whole session as one Markdown text, report first. */
export function markdown(session) {
  const name = (id) => find(session, id)?.name ?? '';
  const quote = (words) => words.split('\n').filter((line) => line.trim()).map((line) => `> ${line}`).join('\n>\n');
  const parts = [`# ${session.topic}`, session.context, `*${madeBy(session).join(' · ')}*\n\n*${say('made.up')}*`];
  if (session.report) parts.push(session.report.replace(/^(#{1,5}) /gm, '#$1 '));
  if (!session.finished) parts.push(`**${say('error.unfinished')}**`);
  if (session.people.length) parts.push(`## ${say('act.rooms')}`);
  for (const one of session.people) {
    parts.push(`### ${one.name}${one.age ? say('age', { age: one.age }) : ''}`, one.who, one.room ? quote(one.room.text) : say('room.absent'));
    if (one.room?.line) parts.push(`**${say('room.line')}**${say('colon')}${one.room.line}`);
  }
  if (session.turns.length) parts.push(`## ${say('act.table')}`);
  for (const turn of session.turns) {
    const who = say(turn.to ? 'take.turn' : 'take.first', { n: turn.n, name: name(turn.by), move: say(`move.${turn.move ?? 'add'}`), to: name(turn.to) });
    parts.push(turn.quote ? `${who}${say('colon')}“${turn.quote}”` : who, turn.text);
  }
  const slips = session.people.filter((one) => one.exit);
  if (slips.length) parts.push(`## ${say('act.leave')}`);
  for (const one of slips) {
    const why = moved(session, one).length && one.exit.moved_by
      ? `${say('marks.moved', { name: one.name, by: name(one.exit.moved_by) })}${one.exit.moved_quote ? ` “${one.exit.moved_quote}”` : ''}` : '';
    parts.push(`### ${one.name}`, quote(one.exit.unsaid), one.exit.next && `${say('slip.next')}${one.exit.next}`, why);
  }
  return `${parts.filter(Boolean).join('\n\n')}\n`;
}

export function download(name, words, type) {
  const link = h('a', { href: URL.createObjectURL(new Blob([words], { type })), download: name });
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
}

/** The session as a small booklet. It is only seen by the printer. */
export function sheet(session, drawing) {
  const speech = (words) => words.split(/\n+/).filter((line) => line.trim()).map((line) => h('p', {}, line));
  const plan = drawing.cloneNode(true);
  plan.querySelector('.night')?.remove();
  plan.querySelector('.hits')?.remove();
  const report = blocks(session.report).map(({ kind, text, mark }, i) =>
    kind === 'heading' ? h('h2', {}, text) : h('p', { class: i === 1 ? 'answer-line' : kind }, kind === 'item' ? `${mark || '·'} ` : null, inline(text)));
  return h('article', { class: 'sheet', lang: session.lang },
    h('header', {}, h('p', { class: 'brand' }, say('brand')), h('h1', {}, session.topic), session.context && h('p', {}, session.context),
      h('p', { class: 'made' }, madeBy(session).join(' · ')), h('p', { class: 'made' }, say(session.finished ? 'made.up' : 'error.unfinished'))),
    h('figure', {}, plan), h('section', {}, report),
    h('section', { class: 'record' }, h('h2', {}, say('act.rooms')), session.people.map((one) =>
      h('div', {}, h('h3', {}, one.name, h('small', {}, [one.age && say('age', { age: one.age }), one.who].filter(Boolean).join(say('comma')))),
        one.room ? speech(one.room.text) : h('p', {}, say('room.absent')), one.room?.line && h('p', { class: 'next' }, h('small', {}, say('room.line'), say('colon')), one.room.line)))),
    h('section', { class: 'record' }, h('h2', {}, say('act.table')), session.turns.map((turn) =>
      h('div', {}, h('h3', {}, `${turn.n}  ${find(session, turn.by).name}`, turn.to && h('small', {}, `${say(`move.${turn.move ?? 'add'}`)} ${find(session, turn.to).name}${turn.quote ? `  “${turn.quote}”` : ''}`)), speech(turn.text)))),
    h('section', { class: 'record slips' }, h('h2', {}, say('act.leave')), session.people.filter((one) => one.exit).map((one) =>
      h('div', {}, h('h3', {}, one.name), speech(one.exit.unsaid), one.exit.next && h('p', { class: 'next' }, h('small', {}, say('slip.next')), one.exit.next)))));
}
