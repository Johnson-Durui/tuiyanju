// The reading column: one person's words at night, the script by day, the slips, the report. A page
// is built once for each act or person, and after that only told how far the words have come.

import { said, span } from './score.js';
import { called, locate, moved, person as find } from './session.js';
import { blocks, h, inline } from './text.js';
import { say } from './words.js';

const MARK = { push: 'M1 6H20M27 6L17 1.500 19.500 6 17 10.500z', add: 'M1 6h5M10 6h5M19 6h7M21 2l5 4-5 4', yield: 'M1 4.300H18M1 7.700H18M27 6a4 4 0 1 0-8 0 4 4 0 1 0 8 0' };

/** The sign of a move, drawn like its line on the table, with its name. */
export function move(kind) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  svg.setAttribute('viewBox', '0 0 28 12');
  svg.setAttribute('aria-hidden', 'true');
  path.setAttribute('d', MARK[kind]);
  svg.append(path);
  return h('span', { class: `move ${kind}` }, svg, say(`move.${kind}`));
}

/** Words that come out one after another. The whole text is in place from the start, so nothing jumps. */
function speech(text, className = '') {
  const node = h('div', { class: `speech ${className}` });
  let parts = [];
  const fill = (next) => {
    let from = 0;
    text = next;
    parts = text.split(/(\n+)/).flatMap((piece) => {
      const start = from;
      from += piece.length;
      return /^\n*$/.test(piece) ? [] : [{ from: start, text: piece, n: -1, said: new Text(), edge: h('span', { class: 'edge' }), yet: h('span', { class: 'yet' }) }];
    });
    node.replaceChildren(...parts.map((part) => h('p', {}, part.said, part.edge, part.yet)));
  };
  fill(text);
  return {
    node,
    show(count, now = text) {
      if (now !== text) fill(now);
      for (const part of parts) {
        const n = Math.max(0, Math.min(count - part.from, part.text.length));
        if (n === part.n) continue;
        part.n = n;
        const edge = n < part.text.length ? Math.max(0, n - 4) : n;
        part.said.data = part.text.slice(0, edge);
        part.edge.textContent = part.text.slice(edge, n);
        part.yet.textContent = part.text.slice(n);
      }
    },
  };
}

export function createColumn(host, actions) {
  let key = '';
  let page = null;
  const note = h('div', { class: 'note', role: 'status' });

  function draw(now) {
    const { session, scene, times, t } = now;
    const { act } = scene;
    const early = act === 'rooms' && (!session.people.length || t < times.rooms[0].start - 0.3);
    const who = early ? 'question' : act === 'rooms' ? talking(now) : act === 'leave' ? slip(now) : '';
    const next = [session.id, session.lang, now.lang, act, who, early && !session.people.length].join('/');
    if (next !== key) {
      const turned = !key.includes(`/${act}/`);
      key = next;
      page = early ? question(now) : { rooms, table, leave, report }[act](now, who);
      host.replaceChildren(page.node, note);
      host.dataset.act = act;
      actions.turned(turned);
    }
    page.update?.(now);
    trouble(now);
    // The words go dark when the doors open, and the script comes in with the light.
    const { doors, opening, home, report: end } = times;
    const out = [doors, home, end].reduce((least, moment) => Math.min(least, t < moment ? 1 - span(t, moment - 0.35, 0.35) : 1), 1);
    const back = act === 'table' ? span(t, doors + opening - 1.1, 0.8) : act === 'leave' ? span(t, home + 0.2, 0.7) : act === 'report' ? span(t, end, 0.7) : 1;
    host.style.opacity = Math.min(out, back).toFixed(3);
  }

  /** What went wrong, and what can be done about it. What was said stays above. */
  let noted = null;
  function trouble({ trouble: bad, live, times, t, session, scene: { act } }) {
    const lost = live?.lost && live.state === 'running';
    const due = bad && t >= Math.min(times.report, times.end - 0.05); // where the session ends, not before
    const text = lost ? say('live.lost') : due ? bad.text : '';
    if (text === noted) return;
    noted = text;
    note.replaceChildren(...(text ? [h('p', { class: 'trouble' }, text),
      !lost && bad.again && [h('button', { type: 'button', class: 'plain', onclick: bad.again }, say('resume')), h('p', { class: 'fine' }, say('resume.fine'))],
      !lost && act !== 'report' && session.people.length > 0 && take()].flat().filter(Boolean) : []));
  }

  // ── who is being read ──────────────────────────────────────────────────────

  const talking = ({ session, times, t, view }) => {
    if (view.person) return view.person;
    const began = times.rooms.filter((room) => !room.absent);
    return (began.filter((room) => t >= room.start - 0.3).sort((a, b) => a.start - b.start)[0] ?? began[0])?.by ?? session.people[0].id;
  };
  const slip = ({ times, t, view }) => view.person ?? times.slips.findLast((one) => t >= one.start)?.by ?? '';

  /** The names as a row of tabs. The line under a name shows how much of that person has been heard. */
  function roster({ session }, current) {
    const short = called(session); // for a phone
    const tabs = session.people.map((one, i) => h('button', {
      class: `tab${one.id === current ? ' on' : ''}`, type: 'button', 'aria-pressed': String(one.id === current),
      onclick: () => actions.choose(i),
    }, h('span', { class: 'whole' }, one.name), h('span', { class: 'short', 'aria-hidden': 'true' }, short[i]), h('i', {})));
    return {
      node: h('div', { class: 'roster', role: 'group', 'aria-label': say('roster') }, tabs),
      update: ({ scene, session: s }) => tabs.forEach((tab, i) => {
        const { light, read } = scene.people[i];
        const part = scene.act === 'rooms' ? Math.max(0, (light - 0.4) / 0.6) : read ? 1 : 0;
        tab.lastChild.style.transform = `scaleX(${part.toFixed(3)})`;
        tab.disabled = s.people[i].absent;
        tab.title = s.people[i].absent ? say('room.absent') : '';
      }),
    };
  }

  /** The question on top of the page, then what is happening, the way a play says it. */
  const head = (session, act) => [h('p', { class: 'running' }, session.topic), act && h('p', { class: 'cue' }, say(`cue.${act}`))];
  const quiet = (words, onclick) => h('button', { type: 'button', class: 'quiet', onclick }, words);

  /** Ways to take the session away. Also there when it broke off: what was said belongs to the visitor. */
  const take = (...more) => h('div', { class: 'take' }, [['print', 'print'], ['copy', 'copy'], ['download', 'download'], ...more].map(([act, name]) =>
    h('button', { type: 'button', class: 'plain', onclick: actions[act] }, say(`take.${name}`))));

  // ── the pages ──────────────────────────────────────────────────────────────

  const question = ({ session }) => ({ node: h('section', { class: 'question' },
    h('h1', {}, session.topic),
    session.context && h('p', { class: 'context' }, session.context),
    session.people.length ? h('p', { class: 'cue' }, say('cue.question', { n: say(`count.${session.people.length}`) })) : h('p', { class: 'casting', role: 'status' }, say('live.casting'))) });

  function rooms(now, id) {
    const { session } = now;
    const me = find(session, id);
    const index = session.people.indexOf(me);
    const names = roster(now, id);
    const words = speech(me.room?.text ?? '');
    const line = h('div', { class: 'line' }, h('h3', {}, say('room.line')), h('p', {}, me.room?.line ?? ''));
    const skip = quiet(say('room.skip'), actions.skip);
    const saw = quiet(say('receipt.open'), () => actions.receipt({ act: 'room', by: id }));
    return {
      node: h('section', { class: 'room' }, head(session, 'rooms'), names.node,
        h('header', {}, h('h2', {}, me.name, me.age && h('small', {}, say('age', { age: me.age }))), h('p', { class: 'who' }, me.who)),
        words.node, line, h('footer', {}, skip, saw)),
      update({ session: s, times, t, scene, receipts }) {
        names.update({ scene, session: s });
        const { room } = s.people[index];
        const time = times.rooms[index];
        const count = said(time.marks, t - time.start);
        words.show(count, room?.text ?? '');
        const done = t >= time.end;
        line.lastChild.textContent = room?.line ?? '';
        line.classList.toggle('off', !(done && room?.line));
        skip.hidden = scene.waiting || now.still;
        saw.hidden = !(done && receipts);
        actions.follow(words.node, count);
      },
    };
  }

  function table({ session }) {
    const list = h('ol', { class: 'script' });
    const drawn = [];
    const gaps = new Map();
    const add = (turn) => {
      const words = speech(turn.text);
      const to = h('span', { class: 'to' });
      const quote = h('blockquote', {});
      const saw = quiet(say('receipt.turn.open'), () => actions.receipt({ act: 'turn', by: turn.by, n: turn.n }));
      const node = h('li', { hidden: true, onmouseenter: () => actions.point(turn.n), onmouseleave: () => actions.point(null) },
        h('h3', {}, find(session, turn.by).name, to, saw), quote, words.node);
      saw.hidden = true;
      list.append(node);
      return { node, words, to, quote, saw, known: null };
    };
    return {
      node: h('section', { class: 'table' }, head(session, 'table'), list),
      update({ session: s, times, t, receipts, scene, live }) {
        for (const [by, n] of live?.gaps ?? []) {
          if (!gaps.has(by)) gaps.set(by, h('li', { class: 'fine' }, say('turn.lost', { name: find(s, by).name })));
          const gap = gaps.get(by);
          if (!gap.isConnected) list.insertBefore(gap, drawn[n - 1]?.node ?? null);
          gap.hidden = n > 1 && t < (times.turns[n - 2]?.end ?? 0);
        }
        s.turns.forEach((turn, i) => {
          const item = (drawn[i] ??= add(turn));
          const time = times.turns[i];
          item.node.hidden = t < time.start;
          if (item.node.hidden) return;
          const known = Boolean(turn.to) && t >= time.answered;
          if (item.known !== known) {
            item.known = known;
            item.to.replaceChildren(...(known ? [move(turn.move ?? 'add'), find(s, turn.to).name] : []));
            item.quote.className = turn.move ?? 'add';
            item.quote.textContent = known && turn.quote ? turn.quote : '';
            item.quote.hidden = !(known && turn.quote);
          }
          const count = said(time.marks, t - time.words);
          item.words.show(count, turn.text);
          item.node.classList.toggle('now', scene.now === turn.n);
          item.saw.hidden = !(receipts && t >= time.end);
          if (scene.now === turn.n) actions.follow(item.words.node, count, item.node);
        });
        while (drawn.length > s.turns.length) drawn.pop().node.remove();
      },
    };
  }

  function leave(now, id) {
    const { session } = now;
    const names = roster(now, id);
    const invite = (words) => h('p', { class: 'invite' }, words);
    if (!id) return { node: h('section', { class: 'leave' }, head(session, 'leave'), names.node, invite(say('leave.invite'))), update: names.update };
    const me = find(session, id);
    const words = speech(me.exit?.unsaid ?? '');
    const next = h('p', { class: 'next' }, h('span', {}, say('slip.next')), me.exit?.next ?? '');
    const paper = me.exit
      ? h('article', { class: 'slip-paper', 'aria-label': say('slip.of', { name: me.name }) }, words.node, me.exit.next && next, h('footer', {}, me.name))
      : invite(`${me.name}${say('comma')}${say('slip.none')}`);
    const lanes = me.exit ? marks(session, me) : null;
    const saw = quiet(say('receipt.open'), () => actions.receipt({ act: 'exit', by: id }));
    const on = h('button', { type: 'button', class: 'plain', onclick: () => actions.jump('report') }, say('leave.on'));
    return {
      node: h('section', { class: 'leave' }, head(session, 'leave'), names.node, me.exit && h('h2', { class: 'label-line' }, say('leave.unsaid')), paper, lanes?.node, h('footer', {}, on, saw)),
      update({ times, t, view, scene, session: s, receipts }) {
        names.update({ scene, session: s });
        const time = times.slips.find((one) => one.by === id);
        const count = view.person || !time ? Infinity : said(time.marks, t - time.words);
        words.show(count);
        const done = count >= (me.exit?.unsaid.length ?? 0);
        next.classList.toggle('off', !done);
        lanes?.node.classList.toggle('after', done);
        saw.hidden = !(done && receipts);
        on.hidden = !view.person || !Number.isFinite(times.report);
        if (!done) actions.follow(words.node, count);
      },
    };
  }

  /** Where everybody stood before and after, axis by axis. A mark nobody gave stays a question mark. */
  function marks(session, me) {
    const place = (mark) => `${((mark + 2) / 4) * 100}%`;
    const dot = (className, mark) => {
      if (mark === null) return h('b', { class: `${className} unknown` }, '?');
      const node = h('b', { class: className });
      node.style.left = place(mark);
      return node;
    };
    const lane = (one, id) => {
      const [before, after] = [one.room.stance[id], one.exit?.stance[id] ?? null];
      const both = before !== null && after !== null;
      const path = both && before !== after && h('u', {});
      if (path) { path.style.left = place(Math.min(before, after)); path.style.width = `${(Math.abs(after - before) / 4) * 100}%`; }
      const node = h('li', { class: one === me ? 'me' : '' }, h('span', { class: 'of' }, one.name),
        h('span', { class: 'track', 'aria-hidden': 'true' }, path, dot('before', before), dot(`later${both && before === after ? ' same' : ''}`, after)),
        h('span', { class: 'sr' }, say('marks.read', { name: one.name, before: before ?? say('marks.unknown'), after: after ?? say('marks.unknown') })));
      node.style.setProperty('--shift', both ? `${((before - after) / 4) * 100}cqw` : '0');
      return node;
    };
    const people = [me, ...session.people.filter((one) => one.room && one !== me)];
    const changed = moved(session, me);
    const { moved_by: by, moved_quote: words } = me.exit;
    const source = words && session.turns.find((turn) => turn.by === by && turn.text.includes(words));
    const why = !changed.length ? say('marks.same', { name: me.name })
      : by && words ? [say('marks.moved', { name: me.name, by: find(session, by).name }), source ? h('a', { class: 'cite', href: actions.link('table', source.n) }, `“${words}”`) : `“${words}”`]
        : say('marks.moved.alone', { name: me.name });
    return { node: h('section', { class: 'marks' }, h('h2', { class: 'label-line' }, say('marks.title')), h('p', { class: 'why' }, why),
      session.axes.map(({ id, left, right }) => h('div', { class: 'axis' }, h('p', { class: 'ends' }, h('span', {}, left), h('span', {}, right)), h('ul', {}, people.map((one) => lane(one, id)))))) };
  }

  function report(now) {
    const { session } = now;
    const names = session.people.map((one) => one.name).filter((name) => name.length > 1).sort((a, b) => b.length - a.length);
    const pattern = names.length ? new RegExp(`(${names.map((name) => name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`) : /(?!)/;
    const withNames = (run) => run.split(pattern).map((piece) => {
      const one = session.people.find((someone) => someone.name === piece);
      return one ? h('span', { class: 'person', 'data-by': one.id }, piece) : piece;
    });
    // Quotes are looked up in the three records. Found ones lead there, the others say so.
    const plain = (run) => run.split(/([“「『][^”」』]+[”」』]|"[^"]+")/).flatMap((piece, i) => {
      if (i % 2 === 0 || piece.length < 8) return withNames(piece);
      const where = locate(latest, piece.slice(1, -1));
      return where
        ? [h('a', { class: 'cite', href: actions.link(where.act, where.item), 'data-by': where.by, title: say(`cite.${where.act}`, { name: find(session, where.by).name }) }, piece)]
        : [h('span', { class: 'lost', title: say('cite.lost') }, piece)];
    });
    let latest = session;
    const body = h('div', { class: 'body' });
    let shown = null;
    const fill = (words) => {
      shown = words;
      let first = true;
      body.replaceChildren(...blocks(words).map(({ kind, text, mark }) => {
        if (kind === 'heading') return h('h2', {}, text);
        if (kind === 'item') return h('p', { class: 'item' }, h('b', {}, mark || '·'), h('span', {}, inline(text, plain)));
        const node = h('p', { class: first ? 'answer-line' : null }, inline(text, plain));
        first = false;
        return node;
      }));
    };
    const light = (event) => actions.light(event.target.closest?.('[data-by]')?.dataset.by ?? null);
    return {
      node: h('section', { class: 'report', onmouseover: light, onfocusin: light, onmouseleave: () => actions.light(null) },
        head(session), body,
        take(['home', 'open']), h('p', { class: 'fine' }, say('made.up'))),
      update({ session: s }) {
        latest = s;
        if (s.report !== shown) fill(s.report);
      },
    };
  }

  return { draw, forget: () => { key = ''; noted = null; } };
}
