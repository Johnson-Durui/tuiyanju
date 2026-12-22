// The strip along the bottom, drawn like the title block of an architect's sheet: what this is, where
// we are in it, and when and by which model it was made.

import { said } from './score.js';
import { origin, person as find } from './session.js';
import { h } from './text.js';
import { say } from './words.js';

const ICON = { play: 'M5 3l12 7-12 7z', pause: 'M5 3h4v14H5zM12 3h4v14h-4z', next: 'M4 3l9 7-9 7zM14 3h3v14h-3z' };

function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  svg.setAttribute('viewBox', '0 0 20 20');
  svg.setAttribute('aria-hidden', 'true');
  path.setAttribute('d', ICON[name]);
  svg.append(path);
  return { svg, turn: (next) => path.setAttribute('d', ICON[next]) };
}

/** By which model, when, and in how many calls, as it stands in the document. */
export const madeBy = ({ recorded }) =>
  recorded?.model ? [recorded.model, recorded.date, say('label.calls', { n: recorded.calls })].filter(Boolean) : [say('label.unknown')];

export function createDock(host, actions) {
  let key = '';
  let parts = null;

  function build(now) {
    const { session, live, source, still } = now;
    const sign = icon('play');
    const play = h('button', { type: 'button', class: 'play', onclick: actions.toggle }, sign.svg);
    const act = (id, ...inside) => {
      const go = h('button', { type: 'button', onclick: () => actions.jump(id) }, say(`act.${id}`));
      return { id, node: h('li', { class: id }, go, h('div', { class: 'track' }, inside)), go };
    };
    const bar = h('i', {});
    const turns = Array.from({ length: Math.max(session.turns.length, live ? now.planned : 0) }, (_, i) =>
      h('button', { type: 'button', onclick: () => actions.jump('table', String(i + 1)) }));
    const slips = session.people.filter((one) => !one.absent).map((one) =>
      h('button', { type: 'button', title: one.name, 'aria-label': say('slip.of', { name: one.name }), onclick: () => actions.jump('leave', one.id) }));
    const acts = [act('rooms', bar), act('table', turns), act('leave', slips), act('report', h('i', {}))];
    const speed = h('button', { type: 'button', class: 'speed', hidden: still, title: say('dock.speed'), onclick: actions.faster }, '1×');
    const kind = origin(session, source, live);
    const going = kind === 'live';
    const facts = going ? [session.recorded?.model] : madeBy(session);
    const label = h('button', { type: 'button', class: 'label', onclick: actions.about, title: say('label.about') },
      h('span', { class: 'kind' }, say(`label.${kind}`)), facts.filter(Boolean).map((part) => h('span', {}, part)));
    host.replaceChildren(...[
      h('a', { class: 'brand', href: '#', title: say('dock.home') }, say('brand')), play,
      h('ol', { class: 'acts' }, acts.map(({ node }) => node)), speed, label,
      going && h('button', { type: 'button', class: 'stop', onclick: actions.stop }, say('dock.stop')),
      h('button', { type: 'button', class: 'lang', lang: say('lang.other.tag'), onclick: actions.speak }, say('lang.other')),
    ].filter(Boolean));
    return { sign, play, acts, bar, turns, slips, speed };
  }

  function draw(now) {
    const { session, times, t, scene, playing, speed, still } = now;
    const next = [session.id, session.lang, origin(session, now.source, now.live), session.people.length, session.turns.length, session.recorded?.calls, now.lang].join('/');
    if (next !== key) { key = next; parts = build(now); }
    parts.sign.turn(still ? 'next' : playing ? 'pause' : 'play');
    const name = say(still ? 'dock.next' : playing ? 'dock.pause' : 'dock.play');
    if (parts.play.title !== name) { parts.play.title = name; parts.play.setAttribute('aria-label', name); }
    parts.speed.textContent = `${speed}×`;
    for (const { id, node, go } of parts.acts) {
      node.classList.toggle('now', id === scene.act);
      go.disabled = !Number.isFinite(times.acts.find((act) => act.id === id).start);
      go.toggleAttribute('aria-current', id === scene.act);
    }
    const all = times.rooms.reduce((sum, room) => sum + room.marks.length, 0);
    const done = times.rooms.reduce((sum, room) => sum + (room.marks.length ? said(room.marks, t - room.start) : 0), 0);
    parts.bar.style.transform = `scaleX(${all ? (done / all).toFixed(3) : 0})`;
    parts.acts[3].node.querySelector('i').style.transform = `scaleX(${scene.act === 'report' ? 1 : 0})`;
    parts.turns.forEach((tick, i) => {
      const [turn, time] = [session.turns[i], times.turns[i]];
      const known = turn && t >= time.answered && turn.to;
      const state = `${!time || t < time.start ? 'yet' : scene.now === turn.n ? 'on' : 'past'} ${known ? turn.move ?? 'add' : ''}`;
      if (tick.className !== state) {
        tick.className = state;
        const label = turn ? say(known ? `turn.name.${turn.move ?? 'add'}` : 'turn.name', { n: turn.n, name: find(session, turn.by).name, to: known ? find(session, turn.to).name : '' }) : '';
        tick.title = label;
        tick.setAttribute('aria-label', label);
      }
      tick.disabled = !turn;
    });
    const present = session.people.filter((one) => !one.absent);
    parts.slips.forEach((tick, i) => {
      const at = session.people.indexOf(present[i]);
      const person = scene.people[at];
      tick.className = scene.act === 'leave' && person?.chosen ? 'on' : person?.read ? 'past' : 'yet';
      tick.disabled = !present[i].exit;
    });
  }

  return { draw, forget: () => { key = ''; } };
}
