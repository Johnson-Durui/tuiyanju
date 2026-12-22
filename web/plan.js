// The floor plan, worked out from the number of rooms. Pure geometry, no page needed.
//
// The drawing is 1000 units wide and the middle of the table is 0,0. Angles are in degrees and grow
// clockwise, -90 is up. Every room lies on its own axis: desk, person, door and seat are all on the
// straight line from the middle of the table through the middle of the room.

export const OUT = 480;    // outer face of the building, measured from the middle
export const WALL = 14;    // every wall is this thick
export const HALL = 236;   // radius of the round hall
export const TABLE = 146;
export const SEAT = 180;   // where people sit at the table
export const DOOR = 62;    // width of a door
export const DESK = 368;   // the desk, with the lamp on it
export const ALONE = 336;  // where people sit in their own room
export const RING = HALL + WALL; // outer face of the hall wall

const IN = OUT - WALL;
const START = { 3: -90, 4: -45, 5: -90, 6: -90 };

const rad = (deg) => (deg * Math.PI) / 180;
const f = (n) => Math.round(n * 100) / 100;
const pt = ([x, y]) => `${f(x)} ${f(y)}`;

/** The point `r` from the middle at angle `deg`, moved `side` to the right-hand side of that line. */
export function at(deg, r, side = 0) {
  const [c, s] = [Math.cos(rad(deg)), Math.sin(rad(deg))];
  return [c * r - s * side, s * r + c * side];
}

/** Where the line at angle `deg`, moved `side`, meets a circle around the middle. */
const onCircle = (deg, side, r) => at(deg, Math.sqrt(r * r - side * side), side);

/** Where that line meets a square around the middle. */
function onSquare(deg, side, half) {
  const [ux, uy] = at(deg, 1);
  const [nx, ny] = at(deg, 0, side);
  const reach = [[ux, nx], [uy, ny]]
    .filter(([u]) => Math.abs(u) > 1e-9)
    .map(([u, n]) => (Math.sign(u) * half - n) / u);
  return at(deg, Math.min(...reach), side);
}

/** The corners a square turns between two angles, clockwise. */
function corners(from, to, half) {
  const found = [];
  for (let deg = -135 - 360; deg <= 495; deg += 90) {
    if (deg > from + 0.01 && deg < to - 0.01) found.push(at(deg, half * Math.SQRT2));
  }
  return found;
}

const line = (points) => points.map((p, i) => (i ? 'L' : 'M') + pt(p)).join('');
const arc = (r, clockwise, to) => `A${r} ${r} 0 0 ${clockwise ? 1 : 0} ${pt(to)}`;

/** Everything there is to draw for `count` rooms. */
export function plan(count) {
  const step = 360 / count;
  const rooms = Array.from({ length: count }, (_, i) => room(START[count] + i * step, step));
  return { rooms, walls: walls(rooms, step) };
}

function room(axis, step) {
  const [a, b] = [axis - step / 2, axis + step / 2];
  const outer = [onSquare(a, WALL / 2, IN), ...corners(a, b, IN), onSquare(b, -WALL / 2, IN)];
  const [from, to] = [onCircle(a, WALL / 2, RING), onCircle(b, -WALL / 2, RING)];
  const floor = `${line([from, ...outer, to])}${arc(RING, false, from)}Z`;

  const windows = [];
  for (let i = 1; i < outer.length; i++) {
    const [p, q] = [outer[i - 1], outer[i]];
    const length = Math.hypot(q[0] - p[0], q[1] - p[1]);
    if (length > 190) windows.push(pane(p, q, Math.min(112, length * 0.36)));
  }

  const outline = [from, ...outer, to];
  return { axis, floor, windows, outline, block: block(outline, axis), hinge: at(axis, RING, DOOR / 2) };
}

/** A window: a gap in the outer wall with two thin lines of glass. */
function pane(p, q, width) {
  const mid = [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2];
  const flat = Math.abs(p[1] - q[1]) < 1;
  const out = flat ? Math.sign(mid[1]) : Math.sign(mid[0]);
  const spot = (along, deep) =>
    flat ? [mid[0] + along, out * (IN + deep)] : [out * (IN + deep), mid[1] + along];
  const gap = [spot(-width / 2, 0), spot(width / 2, 0), spot(width / 2, WALL), spot(-width / 2, WALL)];
  const glass = [WALL * 0.32, WALL * 0.68].map((d) => line([spot(-width / 2, d), spot(width / 2, d)]));
  return { gap: `${line(gap)}Z`, glass: glass.join('') };
}

/** All walls as one shape, so that they are one thickness and meet without seams. */
function walls(rooms, step) {
  const square = (half) => line([-135, -45, 45, 135].map((deg) => at(deg, half * Math.SQRT2))) + 'Z';
  const outside = square(OUT) + square(IN);
  const between = rooms.map(({ axis }) => {
    const deg = axis + step / 2;
    return `${line([
      onCircle(deg, -WALL / 2, RING - 1), onSquare(deg, -WALL / 2, IN + 1),
      onSquare(deg, WALL / 2, IN + 1), onCircle(deg, WALL / 2, RING - 1),
    ])}Z`;
  });
  const ring = rooms.map(({ axis }) => {
    const [a, b] = [axis, axis + step];
    const [p, q] = [onCircle(a, DOOR / 2, RING), onCircle(b, -DOOR / 2, RING)];
    const [r, s] = [onCircle(b, -DOOR / 2, HALL), onCircle(a, DOOR / 2, HALL)];
    return `M${pt(p)}${arc(RING, true, q)}L${pt(r)}${arc(HALL, false, s)}Z`;
  });
  return { outside, inside: [...between, ...ring].join('') };
}

/** The best free place in a room for a name and a few lines of text, clear of desk and person. */
function block(outline, axis) {
  const [dx, dy] = at(axis, (DESK + ALONE) / 2);
  const inside = ([x, y]) => within(outline, x, y) && Math.hypot(x, y) > RING + 12;
  for (let size = 1; size > 0.4; size -= 0.04) {
    const [w, h] = [226 * size, 116];
    let best = null;
    for (let x = -IN + 14; x <= IN - 14 - w; x += 6) {
      for (let y = -IN + 14; y <= IN - 14 - h; y += 6) {
        const box = [[x, y], [x + w, y], [x, y + h], [x + w, y + h], [x + w / 2, y], [x + w / 2, y + h]];
        const clear = Math.hypot(
          Math.max(x - dx, 0, dx - x - w), Math.max(y - dy, 0, dy - y - h),
        );
        if (clear < 50 || !box.every(inside)) continue;
        const far = Math.hypot(x + w / 2 - dx, y + h / 2 - dy);
        if (!best || far < best.far) best = { x, y, w, h, far };
      }
    }
    if (best) return best;
  }
  return { x: dx - 60, y: dy - 90, w: 120, h: 40 };
}

function within(points, x, y) {
  let odd = false;
  for (let i = 0, j = points.length - 1; i < points.length; j = i++) {
    const [[xi, yi], [xj, yj]] = [points[i], points[j]];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) odd = !odd;
  }
  return odd;
}

/** A door leaf opened by `open` (0 to 1), and the quarter circle it has drawn on the floor. */
export function door(axis, open) {
  const turn = rad(88 * open);
  const tip = at(axis, RING + DOOR * Math.sin(turn), DOOR / 2 - DOOR * Math.cos(turn));
  const hinge = at(axis, RING, DOOR / 2);
  const shut = at(axis, RING, -DOOR / 2);
  return { leaf: line([hinge, tip]), swing: `M${pt(shut)}${arc(DOOR, true, tip)}`, tip };
}

/** The light a lamp throws through a door that is open by `open`, across the hall. */
export function beam(axis, open) {
  if (open <= 0) return '';
  const turn = rad(88 * open);
  const depth = DESK - RING;
  // How far the leaf still covers the opening, seen from the lamp.
  const edge = (DOOR / 2 - DOOR * Math.cos(turn)) * (depth / Math.max(depth - DOOR * Math.sin(turn), 1));
  const [near, far] = [-DOOR / 2, Math.max(-DOOR / 2, Math.min(edge, DOOR / 2))];
  const reach = (DESK + HALL * 1.1) / (DESK - HALL);
  const wall = DESK - HALL;
  const spread = (side) => at(axis, DESK - wall * reach, side * reach);
  return `${line([at(axis, RING, near), at(axis, RING, far), at(axis, HALL, far), spread(far), spread(near), at(axis, HALL, near)])}Z`;
}

/**
 * An answer across the table: a curve from one seat to another. Every pair of people has its own
 * place at the rim, so lines that meet at one person do not run into each other and no line ever
 * moves when a new one is added. `lane` counts the answers between the same two people.
 */
export function answer(from, to, lane, rooms) {
  const slip = (lane % 2 ? 1 : -1) * Math.ceil(lane / 2);
  const [low, high] = [Math.min(from, to), Math.max(from, to)]; // both directions share the lanes
  const ends = [port(low, high, slip, rooms), port(high, low, -slip, rooms)];
  const [p, q] = from < to ? ends : ends.reverse();
  const mid = [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2];
  const length = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1;
  const way = from < to ? 1 : -1;
  const side = [(-(q[1] - p[1]) / length) * way, ((q[0] - p[0]) / length) * way];
  // Neighbours bend towards the middle of the table, people opposite each other hardly at all.
  const pull = 0.05 + 0.5 * (length / (2 * TABLE)) ** 2;
  const bend = mid.map((m, i) => m * pull - side[i] * slip * 9);
  const point = (t) => [0, 1].map((i) => (1 - t) ** 2 * p[i] + 2 * (1 - t) * t * bend[i] + t * t * q[i]);
  return { path: `M${pt(p)}Q${pt(bend)} ${pt(q)}`, point };
}

/** Where at the rim, in front of `me`, the lines to and from `other` arrive. */
function port(me, other, slip, rooms) {
  const count = rooms.length;
  const rank = (other - me + count) % count; // 1 is the neighbour on the right
  const fan = 200 / count;
  const step = count > 2 ? fan / (count - 2) : 0;
  return at(rooms[me].axis + fan / 2 - (rank - 1) * step + slip * step * 0.34, TABLE - 10);
}
