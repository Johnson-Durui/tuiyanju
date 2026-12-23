// Draws one moment of a session on the floor plan. No clock and no session in here: give it a scene
// and the picture is always the same, which is what makes pausing, jumping and recording exact.
//
// The whole plan is drawn twice, once for the night and once for the day. The day lies on top and is
// seen through a growing circle of light. See docs/design.md.

import {
  ALONE, DESK, HALL, OUT, RING, SEAT, TABLE, answer, at, beam, door, plan,
} from './plan.js';

const SVG = 'http://www.w3.org/2000/svg';
const clamp = (n, a = 0, b = 1) => Math.max(a, Math.min(b, n));
const mix = (a, b, t) => a + (b - a) * t;
const f = (n) => Math.round(n * 100) / 100;

export function el(tag, attributes = {}, ...children) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  node.append(...children.filter(Boolean));
  return node;
}

/** Set attributes, but only those that changed since the last frame. */
function set(node, attributes) {
  const last = (node.last ??= {});
  for (const [name, value] of Object.entries(attributes)) {
    if (last[name] === value) continue;
    last[name] = value;
    if (name === 'text') node.textContent = value;
    else if (value === null) node.removeAttribute(name);
    else node.setAttribute(name, value);
  }
}

/** The width of a text in ems, near enough to break lines and to see whether a name fits. */
const ems = (text) => [...text].reduce((sum, c) => sum
  + (c >= '\u2000' && !'‘’'.includes(c) ? 1 : /[iljtfrI1.,:;!'‘’| ]/.test(c) ? 0.34 : /[mwMW@]/.test(c) ? 0.86 : /[A-Z]/.test(c) ? 0.7 : 0.54), 0);

/** Break text into lines of `wide` ems. Chinese may break anywhere, except before a closing mark. Those may hang over
    a little, but …… is too long for that and takes the character before it along. */
export function wrap(text, wide) {
  const lines = [''];
  let used = 0;
  for (const piece of text.replace(/\s*\n\s*/g, ' ').match(/[\u0021-\u024f]+|[^]……|[^]/gu) ?? []) {
    const size = ems(piece);
    if (used + size > wide && !/^[，。？！：；、）”’》…—,.?!:;)\s]/.test(piece)) {
      lines.push('');
      used = 0;
    }
    if (!used && piece === ' ') continue;
    lines[lines.length - 1] += piece;
    used += size;
  }
  return lines;
}

/** The beginning of a text in at most `rows` lines, cut at a pause if there is one, and never inside a word. */
export function excerpt(text, wide, rows = 3) {
  const lines = wrap(text, wide);
  if (lines.length <= rows) return lines;
  const kept = lines.slice(0, rows).join('').trimEnd();
  const pause = Math.max(...['，', '。', '；', '？', '！', ', ', '. '].map((mark) => kept.slice(0, -2).lastIndexOf(mark)));
  const latin = kept.at(-1) < '\u2000';
  const cut = pause > kept.length * 0.6 ? pause : latin ? kept.lastIndexOf(' ') : -2;
  return wrap(kept.slice(0, cut) + (latin ? '…' : '……'), wide).slice(0, rows);
}

/** A name in the space there is: on one line, else on two if it has two parts and may break, else smaller. */
export function fit(name, size, space, breaks = true, least = 0.72) {
  const wide = (part) => ems(part) * size * (name < '\u2000' ? 1.25 : 1.04); // names are bold
  const middle = name.lastIndexOf(' ');
  const lines = breaks && wide(name) > space && middle > 0 ? [name.slice(0, middle), name.slice(middle + 1)] : [name];
  return { lines, size: size * Math.max(least, Math.min(1, space / Math.max(...lines.map(wide), 1))) };
}

export function createStage(svg, { choose = () => {}, enter = () => {}, jump = () => {} } = {}) {
  const defs = el('defs');
  const night = el('g', { class: 'night' });
  const day = el('g', { class: 'day' });
  const rise = el('circle', { class: 'rise', fill: 'url(#rise)', r: 0 }); // the warm rim of the daylight
  const hits = el('g', { class: 'hits' });
  svg.append(defs, night, rise, day, hits);
  let count = 0;
  let layers = [];
  let width = 800; // of the picture on screen, in pixels
  let shape;

  new ResizeObserver(([entry]) => {
    width = entry.contentRect.width || width;
    if (stage.last) stage.draw(stage.last);
  }).observe(svg);

  function build(n) {
    count = n;
    shape = plan(n);
    const ids = shape.rooms.map((room, i) => {
      const [x, y] = at(room.axis, DESK).map(f);
      const glow = (id, r, stops) =>
        el('radialGradient', { id, gradientUnits: 'userSpaceOnUse', cx: x, cy: y, r },
          ...stops.map(([offset, color, opacity]) => el('stop', { offset, 'stop-color': color, 'stop-opacity': opacity })));
      return [
        glow(`lamp${i}`, 330, [[0, '#ffe2b0', 0.95], [0.07, '#fbc877', 0.72], [0.3, '#c98a3f', 0.42], [0.65, '#8a5a28', 0.24], [1, '#5a3a1c', 0.1]]),
        glow(`beam${i}`, 640, [[0.2, '#ffd08a', 0.85], [0.42, '#e2a14f', 0.5], [0.7, '#b97a35', 0.24], [1, '#8a5a28', 0]]),
      ];
    });
    defs.replaceChildren(
      ...ids.flat(),
      el('clipPath', { id: 'hall' }, el('circle', { r: RING })),
      el('radialGradient', { id: 'edge' },
        el('stop', { offset: 0, 'stop-color': '#fff' }), el('stop', { offset: 0.8, 'stop-color': '#fff' }),
        el('stop', { offset: 1, 'stop-color': '#fff', 'stop-opacity': 0 })),
      el('radialGradient', { id: 'rise' },
        el('stop', { offset: 0.55, 'stop-color': '#fff3dc' }), el('stop', { offset: 0.72, 'stop-color': '#ffd08a', 'stop-opacity': 0.75 }),
        el('stop', { offset: 0.88, 'stop-color': '#c9803a', 'stop-opacity': 0.25 }), el('stop', { offset: 1, 'stop-color': '#8a5a28', 'stop-opacity': 0 })),
      el('mask', { id: 'sun', maskUnits: 'userSpaceOnUse', x: -900, y: -900, width: 1800, height: 1800 },
        el('circle', { r: 0, fill: 'url(#edge)' })),
    );
    layers = [layer(night, 'night'), layer(day, 'day')];
    day.setAttribute('mask', 'url(#sun)');
    hits.replaceChildren(...shape.rooms.map((room, i) => {
      const hit = el('path', { class: 'hit', d: room.floor, role: 'button', tabindex: 0 });
      hit.addEventListener('click', () => choose(i));
      hit.addEventListener('keydown', (event) => {
        if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); choose(i); }
      });
      return hit;
    }));
    layers.hits = [...hits.children];
    layers.enter = el('g', { class: 'enter', role: 'button', tabindex: -1 },
      el('circle', { r: TABLE, class: 'hit' }), el('text', { 'text-anchor': 'middle' }));
    layers.enter.addEventListener('click', () => enter());
    layers.enter.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); enter(); }
    });
    hits.append(layers.enter);
  }

  /** One of the two drawings. Returns the parts that move. */
  function layer(group, theme) {
    const lit = theme === 'night';
    const rooms = shape.rooms.map((room, i) => ({
      room,
      floor: el('path', { class: 'floor', d: room.floor }),
      light: lit && el('path', { class: 'light', d: room.floor, fill: `url(#lamp${i})`, opacity: 0 }),
      beam: lit && el('path', { class: 'beam', fill: `url(#beam${i})`, opacity: 0 }),
      sliver: lit && el('ellipse', { class: 'sliver', rx: 38, ry: 15, opacity: 0, transform: `translate(${at(room.axis, HALL).map(f)}) rotate(${room.axis + 90})` }),
      swing: el('path', { class: 'swing' }),
      leaf: el('path', { class: 'leaf' }),
      desk: el('g', { class: 'desk', transform: `translate(${at(room.axis, DESK).map(f)}) rotate(${room.axis + 90})` },
        el('rect', { x: -41, y: -17, width: 82, height: 34, rx: 1.5 })),
      lamp: el('g', { class: 'lamp', transform: `translate(${at(room.axis, DESK).map(f)}) rotate(${room.axis + 90})` },
        el('circle', { r: 9.5 }), el('path', { d: 'M-6.7-6.7L6.7 6.7M6.7-6.7L-6.7 6.7' })),
      stool: chair(room.axis, ALONE, 0),
      chair: chair(room.axis, 0, 180),
      person: el('g', { class: 'person' },
        el('ellipse', { rx: 16, ry: 8.5, class: 'shoulders' }), el('circle', { r: 8, cy: -1.5, class: 'head' })),
      slip: el('g', { class: 'slip', opacity: 0 },
        el('rect', { x: -19, y: -26, width: 38, height: 52 }),
        el('path', { d: 'M-12-15q4-4 8 0t8 0 8-1M-12-5q4-4 8 0t8 0 7 0M-12 5q4-4 8 0t8 0 5-1M-12 15q4-4 7 0t7 0' })),
      name: [1, 2].map(() => el('text', { class: 'name' })),
      words: [1, 2, 3].map(() => el('text', { class: 'words' })),
    }));
    const pick = (key) => rooms.map((r) => r[key]);
    const ring = el('circle', { class: 'ring', r: TABLE, pathLength: 1, transform: 'rotate(-90)' });
    const title = el('text', { class: 'title', 'text-anchor': 'middle' });
    const answers = el('g', { class: 'answers' });
    group.replaceChildren(...[
      ...pick('floor'),
      ...shape.rooms.map((room) => el('path', { class: 'axis', d: `M${at(room.axis, SEAT + 30).map(f)}L${at(room.axis, OUT).map(f)}` })),
      el('circle', { class: 'hall', r: RING }),
      ...pick('light'),
      el('g', { 'clip-path': 'url(#hall)' }, ...pick('beam'), ...pick('sliver')),
      ...pick('chair'),
      el('circle', { class: 'table', r: TABLE }), el('circle', { class: 'rim', r: TABLE - 5 }),
      title, answers, ring,
      ...pick('slip'),
      el('path', { class: 'wall', d: shape.walls.outside, 'fill-rule': 'evenodd' }),
      el('path', { class: 'wall', d: shape.walls.inside }),
      ...shape.rooms.flatMap((room) => room.windows.flatMap(({ gap, glass }) => [
        el('path', { class: 'gap', d: gap }), el('path', { class: 'glass', d: glass })])),
      ...pick('swing'), ...pick('leaf'),
      ...pick('stool'), ...pick('desk'), ...pick('lamp'), ...pick('person'),
      ...rooms.flatMap((r) => [...r.name, ...r.words]),
    ].filter(Boolean));
    return { rooms, ring, title, answers, drawn: [] };
  }

  const chair = (axis, r, turn) =>
    el('g', { class: 'chair', transform: `translate(${at(axis, r).map(f)}) rotate(${axis + 90 + turn})` },
      el('rect', { x: -15, y: -12, width: 30, height: 25, rx: 6 }), el('path', { d: 'M-15 9q15 9 30 0' }));

  // ── one moment ─────────────────────────────────────────────────────────────

  const stage = {
    draw(scene) {
      stage.last = scene;
      if (scene.people.length !== count) build(scene.people.length);
      const view = mix(1000, 566, scene.zoom ?? 0);
      set(svg, { viewBox: `${f(-view / 2)} ${f(-view / 2)} ${f(view)} ${f(view)}` });
      const px = view / width; // one screen pixel, in units of the drawing
      const small = width < 520;

      const sun = scene.day ?? 0; // radius of the daylight, in units; Infinity when it is day
      const [byNight, byDay] = [sun < 5000, sun > 0];
      set(night, { display: byNight ? null : 'none' });
      set(rise, { display: byNight && byDay ? null : 'none', r: byNight ? f(sun * 1.32) : 0 });
      set(day, { display: byDay ? null : 'none', mask: byNight ? 'url(#sun)' : null });
      if (byNight && byDay) set(defs.querySelector('#sun circle'), { r: f(sun) });

      for (const [theme, part] of layers.entries()) {
        if (theme ? !byDay : !byNight) continue;
        scene.people.forEach((person, i) => drawPerson(part.rooms[i], person, scene, { px, small, view }));
        set(part.ring, { opacity: scene.hold ? 1 : 0, 'stroke-dasharray': `${f(scene.hold ?? 0)} 1.01` });
        const letters = Math.min(Math.max(30 * px, 34), (1.62 * TABLE) / (ems(scene.title ?? '') * 1.14 || 1));
        set(part.title, { text: scene.title ?? '', 'font-size': f(letters), y: f(letters * 0.35) });
        drawAnswers(part, scene, px);
      }
      drawHits(scene, px);
    },
    build,
  };

  function drawPerson(part, person, scene, { px, small, view }) {
    const { room } = part;
    const light = person.light ?? 0;
    if (part.light) {
      set(part.light, { opacity: f(light * (person.dim ? 0.55 : 1)) });
      set(part.beam, { d: beam(room.axis, person.door ?? 0) || 'M0 0', opacity: f(light * clamp((person.door ?? 0) * 2.5) * 0.8) });
      set(part.sliver, { opacity: f(light * (1 - (person.door ?? 0)) * 0.75) });
    }
    set(part.floor, { class: `floor${person.chosen ? ' chosen' : ''}` });
    const { leaf, swing } = door(room.axis, person.door ?? 0);
    set(part.leaf, { d: leaf });
    set(part.swing, { d: swing, opacity: f(clamp((person.door ?? 0) * 3)) });
    set(part.lamp, { class: `lamp${light > 0.02 ? ' on' : ''}` });

    // Alone they face the wall. On the way to the table they turn round.
    const walk = person.walk ?? 0;
    const [x, y] = at(room.axis, mix(ALONE, SEAT, walk));
    const facing = room.axis + 90 + 180 * clamp(walk * 4);
    const state = person.absent ? 'absent' : person.speaking ? 'speaking' : person.addressed ? 'addressed' : person.quiet ? 'hushed' : '';
    set(part.person, { transform: `translate(${f(x)} ${f(y)}) rotate(${f(facing)})`, class: `person ${state}` });

    // A chair is pulled out when its person arrives, and tucked in when they have gone.
    set(part.chair, { transform: `translate(${at(room.axis, mix(TABLE + 14, SEAT, clamp(walk * 3 - 2))).map(f)}) rotate(${f(room.axis - 90)})` });

    const out = person.slip ?? 0;
    if (out > 0 || part.slip.last) {
      const [sx, sy] = at(room.axis, mix(HALL + 40, HALL - 27, out), person.chosen ? 0 : 3);
      set(part.slip, { opacity: out > 0 ? 1 : 0, class: `slip${person.chosen ? ' chosen' : ''}${person.read ? ' read' : ''}`,
        transform: `translate(${f(sx)} ${f(sy)}) rotate(${f(room.axis + 90 + (person.chosen ? 0 : 5))})` });
    }

    // The name stands in the room and goes along to the seat.
    const size = (small ? 13 : 17) * px;
    const { block } = room;
    const space = view / 2;
    const note = person.note && !small && walk === 0; // what a slip said stays in the room
    const wide = (block.w * 0.98) / (15 * px);
    const rows = clamp(Math.floor((block.h + 4 * px - size) / (25 * px)), 1, 3); // what fits above the wall
    const words = small || walk > 0 ? [] : note ? excerpt(person.note, wide, rows) : wrap(person.words ?? '', wide).slice(-Math.min(rows, 2));
    const home = small
      ? { x: block.x + block.w / 2, y: block.y + block.h / 2 + size * 0.35, anchor: 'middle', space: block.w + 24, lift: 0.5 }
      : { x: block.x, y: block.y + size, anchor: 'start', space: block.w + 12, breaks: false, lift: 0 };
    // At the table the first place where the name can stand in full size, or else where it is largest.
    // On a phone that is the first name, and never smaller than 12 px.
    const seated = walk >= 0.5;
    const [called, least] = small && seated ? [person.short, 0.92] : [person.name, 0.72];
    const places = (seated ? seat(room.axis, size, space, small) : [home]).map((place) => ({ ...place, ...fit(called ?? '', size, place.space, place.breaks, 0) }));
    const name = places.reduce((best, place) => (place.size > best.size ? place : best));
    name.size = Math.max(name.size, size * least);
    part.name.forEach((node, i) => set(node, {
      text: name.lines[i] ?? '', x: f(name.x), y: f(name.y + (i - (name.lines.length - 1) * name.lift) * name.size * 1.2), 'text-anchor': name.anchor, 'font-size': f(name.size),
      opacity: f(clamp(walk < 0.5 ? 1 - walk * 3.5 : (walk - 0.85) / 0.15)), class: `name ${light > 0.02 || walk ? 'lit' : ''} ${state}`,
    }));
    part.words.forEach((node, i) => {
      set(node, { text: words[i] ?? '', x: f(block.x), y: f(block.y + size + 25 * px * (i + 1)), 'font-size': f(15 * px),
        class: `words${note ? ' note' : i < words.length - 1 ? ' older' : ''}` });
    });
  }

  /** Where a name can stand at the table, clear of the person, the walls and the lines, and how much room is there. */
  function seat(axis, size, half, small) {
    const away = Math.cos((axis * Math.PI) / 180);
    const steep = Math.abs(away) > 0.35 && Math.abs(away) < 0.8; // between a corner and the middle
    const spots = steep ? [at(axis, SEAT + 8, 34), at(axis, SEAT + 8, -34)] : [at(axis, SEAT + 36)];
    const [x, y] = spots.sort((a, b) => Math.abs(a[0]) - Math.abs(b[0]))[0];
    const side = steep ? -Math.sign(away) : Math.abs(away) < 0.35 ? 0 : Math.sign(away);
    const space = steep ? Math.abs(x) - 5 : side ? half - Math.abs(x) - 6 : Infinity; // to the middle, or to the edge
    const beside = { x, y: y + size * 0.35, anchor: ['end', 'middle', 'start'][side + 1], space, lift: 0.5 };
    const [px, py] = at(axis, SEAT);
    const down = py > 0 ? -1 : 1;
    const off = (way) => py + way * (22 + size * 0.5) + size * 0.35;
    const line = { y: off(-down), breaks: false, lift: 0 }; // on a phone a single line has more room at the far side of the chair
    if (steep) return small ? [{ ...beside, ...line, x: px - side * 18, space: Math.abs(px) + 13 }, beside] : [beside];
    if (!side) return [beside];
    // Better below or above the person, between the table and the wall.
    const ring = { x: px + side * 18, y: off(down), anchor: 'middle', space: HALL - TABLE - 10, lift: down > 0 ? 0 : 1 };
    const edge = Math.sqrt(TABLE ** 2 - Math.min(TABLE, Math.abs(line.y) - size * 0.8) ** 2) + 6;
    return small ? [ring, { ...line, x: side * edge, anchor: side > 0 ? 'start' : 'end', space: half - edge - 6 }, beside] : [ring, beside];
  }

  function drawAnswers(part, scene, px) {
    const answers = scene.answers ?? [];
    while (part.drawn.length > answers.length) part.drawn.pop().group.remove();
    answers.forEach((item, i) => {
      const drawn = (part.drawn[i] ??= addAnswer(part.answers, i));
      if (!item.to && !item.from) { set(drawn.group, { display: 'none' }); return; }
      const lane = answers.slice(0, i).filter((o) => o.to != null && [o.from, o.to].sort().join() === [item.from, item.to].sort().join()).length;
      const curve = answer(item.from, item.to, lane, shape.rooms);
      const grow = clamp(item.grow ?? 1);
      set(drawn.group, { display: grow > 0 ? null : 'none', class: `answer ${item.move ?? 'add'}${item.now ? ' now' : ''}`, opacity: f(item.fade ?? 1) });
      if (grow <= 0) return;
      const tip = grow * (item.move === 'yield' ? 0.965 : 0.955);
      const steps = 28;
      const points = Array.from({ length: steps + 1 }, (_, k) => curve.point((tip * k) / steps));
      const path = points.map(([x, y], k) => `${k ? 'L' : 'M'}${f(x)} ${f(y)}`).join('');
      set(drawn.line, { d: path });
      set(drawn.core, { d: path });
      const [end, before] = [curve.point(grow), curve.point(Math.max(0, grow - 0.03))];
      const turn = (Math.atan2(end[1] - before[1], end[0] - before[0]) * 180) / Math.PI;
      set(drawn.head, { transform: `translate(${f(end[0])} ${f(end[1])}) rotate(${f(turn)})`,
        d: item.move === 'push' ? 'M1 0L-13 6.2L-10 0L-13-6.2Z' : item.move === 'yield' ? 'M0 0a4.6 4.6 0 1 0-9.2 0a4.6 4.6 0 1 0 9.2 0' : 'M-10 6L0 0L-10-6' });
    });
  }

  function addAnswer(parent, i) {
    const [line, core, head] = [el('path', { class: 'line' }), el('path', { class: 'core' }), el('path', { class: 'head' })];
    const group = el('g', {}, line, core, head);
    group.addEventListener('click', () => jump(i + 1));
    parent.append(group);
    return { group, line, core, head };
  }

  function drawHits(scene, px) {
    layers.hits.forEach((hit, i) => {
      const person = scene.people[i];
      set(hit, { 'aria-label': person.label ?? person.name ?? '', 'aria-pressed': person.chosen ? 'true' : 'false',
        tabindex: scene.choosable ? 0 : -1, class: `hit${scene.choosable ? '' : ' off'}` });
    });
    const waiting = Boolean(scene.enter);
    set(layers.enter, { display: waiting ? null : 'none', tabindex: waiting ? 0 : -1, 'aria-label': scene.enter ?? '' });
    if (waiting) set(layers.enter.lastChild, { text: scene.enter, 'font-size': f(34 * px), y: f(12 * px) });
  }

  return stage;
}

/** The same house as a sign: one lamp is on, in the room somebody is quoted from. */
export function miniature(count, lit) {
  const { rooms } = plan(count);
  return el('svg', { viewBox: '-500 -500 1000 1000', class: 'small', 'aria-hidden': 'true' },
    ...rooms.map((room, i) => el('path', { class: `shape${i === lit ? ' lit' : ''}`, d: room.floor })),
    el('g', { class: 'walls' }, el('rect', { x: -473, y: -473, width: 946, height: 946 }), el('circle', { r: HALL }),
      ...rooms.map((room) => el('path', { d: `M${at(room.axis + 180 / count, HALL).map(f)}L${at(room.axis + 180 / count, edge(room.axis + 180 / count)).map(f)}` }))),
    el('circle', { class: 'top', r: TABLE - 20 }));
}

const edge = (deg) => 473 / Math.max(Math.abs(Math.cos((deg * Math.PI) / 180)), Math.abs(Math.sin((deg * Math.PI) / 180)));
