// Small text rules shared by the page: finding a quote, and turning a model's Markdown into nodes.
// Model text never becomes markup: everything turns into text nodes, links are left as text.

const SAME = { '“': '"', '”': '"', '„': '"', '「': '"', '」': '"', '『': '"', '』': '"', '‘': "'", '’': "'", '。': '.', '–': '-', '—': '-' };
const EDGE = /^[\s"',.!?:;\-()…]+|[\s"',.!?:;\-()…]+$/g;

/** #delivery/table/5. The name of a session is the name of a file, which may hold anything. */
export const address = (...parts) => `#${parts.filter(Boolean).map(encodeURIComponent).join('/')}`;

/** The text without spaces, width or quote style, and where each kept character came from. */
export function fold(text) {
  let kept = '';
  const origin = [];
  for (let i = 0; i < text.length; i++) {
    for (const wide of text[i].normalize('NFKC')) {
      const c = (SAME[wide] ?? wide).toLowerCase();
      if (/\s/.test(c)) continue;
      kept += c;
      for (let k = 0; k < c.length; k++) origin.push(i);
    }
  }
  return [kept, origin];
}

/** The exact words in `said` that `quote` repeats, or null if nobody said them. */
export function findQuote(quote, said) {
  if (typeof quote !== 'string') return null;
  const [folded, origin] = fold(said);
  const claimed = fold(quote)[0];
  for (const wanted of [claimed.replace(/^["']+|["']+$/g, ''), claimed.replace(EDGE, '')]) {
    const at = folded.indexOf(wanted);
    if (at >= 0 && wanted.replace(EDGE, '').length >= 4) {
      return said.slice(origin[at], origin[at + wanted.length - 1] + 1);
    }
  }
  return null;
}

/** Make an element. Strings become text nodes, never markup. */
export function h(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (value === null || value === undefined || value === false) continue;
    if (name.startsWith('on')) node.addEventListener(name.slice(2), value);
    else node.setAttribute(name, value === true ? '' : value);
  }
  node.append(...children.flat(Infinity).filter((child) => child !== null && child !== undefined && child !== false));
  return node;
}

/** The blocks of a report: [{ kind: 'heading' | 'text' | 'item', text, mark }]. */
export function blocks(markdown) {
  const found = [];
  let open = null;
  for (const line of markdown.split(/\r?\n/)) {
    const heading = /^\s{0,3}#{1,6}\s*(.+?)\s*#*$/.exec(line);
    const item = /^\s*(?:[-*+]|(\d+)[.、)])\s+(.+)$/.exec(line);
    if (heading) found.push((open = { kind: 'heading', text: heading[1] }));
    else if (item) found.push((open = { kind: 'item', text: item[2], mark: item[1] ?? '' }));
    else if (!line.trim()) open = null;
    else if (open && open.kind !== 'heading') open.text += `\n${line.trim()}`;
    else found.push((open = { kind: 'text', text: line.trim() }));
  }
  return found;
}

/** Bold is the only inline mark that is kept; `plain` turns each run of text into nodes. */
export function inline(text, plain = (run) => [run]) {
  return text.replace(/\[([^\]]*)\]\([^)]*\)/g, '$1').split(/\*\*(.+?)\*\*/s).flatMap((run, i) =>
    run ? (i % 2 ? [h('strong', {}, plain(run))] : plain(run.replace(/[`]/g, ''))) : []);
}

/** Enter that only accepts a word in an input method is not an Enter that starts something. */
export const isSend = (event) => event.key === 'Enter' && !event.shiftKey && !event.isComposing && event.keyCode !== 229;

/** A question as an argument that every shell takes as it is. */
export const quoted = (topic) => `"${topic.replace(/\s+/g, ' ').replace(/"([^"]*)"?/g, '“$1”').replace(/[$`\\!]/g, '')}"`;
