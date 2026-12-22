// The three records side by side, across the whole page. Sentences that came up at the table step
// back; what stays dark was never said there in those words.

import { atTheTable, person as find, sentences } from './session.js';
import { h } from './text.js';
import { say } from './words.js';


/** A door as an architect draws it: shut, open, or shut with a slip of paper in front of it. */
export function doorway(state) {
  const make = (tag, attributes) => {
    const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
    return node;
  };
  const svg = make('svg', { viewBox: '0 0 44 44', class: `doorway ${state}`, 'aria-hidden': 'true' });
  svg.append(make('path', { class: 'wall', d: 'M2 22H13M31 22H42' }));
  if (state === 'open') svg.append(make('path', { class: 'swing', d: 'M13 22A18 18 0 0 1 31 4' }));
  if (state === 'slip') svg.append(make('path', { class: 'sheet', d: 'M17 27h10v13h-10z' }));
  svg.append(make('path', { class: 'leaf', d: 'M31 22H13' }));
  return svg;
}

export function createSpread(host, actions) {
  let key = '';
  let chosen = null;

  function draw({ session, scene, lang }) {
    const ready = scene.act === 'report' && session.turns.length > 0;
    host.hidden = !ready;
    if (!ready) return;
    const people = session.people.filter((one) => one.room);
    if (!people.some((one) => one.id === chosen)) chosen = people[0]?.id;
    const next = [session.id, session.lang, lang, chosen, people.length, session.finished].join('/');
    if (next === key) return;
    key = next;

    const me = find(session, chosen);
    const loud = atTheTable(session);
    const mark = (words) => words.split(/\n+/).filter((line) => line.trim()).map((line) =>
      h('p', {}, sentences(line).map((sentence) => h('span', { class: loud(sentence) ? 'loud' : 'unsaid' }, sentence))));
    const mine = session.turns.filter((turn) => turn.by === me.id);
    const kept = sentences(me.room.text).filter((sentence) => sentence.trim().length > 3);

    const column = (state, title, ...inside) => h('article', { class: state }, h('header', {}, doorway(state), h('h3', {}, title)), inside);
    host.replaceChildren(
      h('header', {}, h('h2', {}, say('spread.title')), h('p', { class: 'fine' }, say('spread.how'))),
      h('div', { class: 'roster', role: 'group', 'aria-label': say('roster') }, people.map((one) =>
        h('button', { type: 'button', class: `tab${one === me ? ' on' : ''}`, 'aria-pressed': one === me, onclick: () => { chosen = one.id; actions.light(one.id); actions.redraw(); } }, one.name, h('i', {})))),
      h('div', { class: 'columns' },
        column('shut', say('spread.room'), mark(me.room.text),
          h('p', { class: 'count' }, say('spread.count', { all: kept.length, n: kept.filter((sentence) => !loud(sentence)).length }))),
        column('open', say('spread.table'), mine.length
          ? mine.map((turn) => h('p', {}, h('a', { class: 'number', href: actions.link('table', turn.n), 'aria-label': say('turn.name', { n: turn.n, name: me.name }) }, String(turn.n)), turn.text))
          : h('p', { class: 'fine' }, say('spread.silent', { name: me.name }))),
        column('slip', say('spread.slip'), me.exit ? mark(me.exit.unsaid) : h('p', { class: 'fine' }, say('slip.none')))),
    );
  }

  return { draw, forget: () => { key = ''; } };
}
