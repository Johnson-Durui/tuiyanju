// The interface in two languages. Every string lives in words.json, which the terminal reads too.

const table = await (await fetch(new URL('words.json', import.meta.url))).json();
const KEY = 'tuiyanju.lang';

export const languages = Object.keys(table);
export let lang = first();

/** ?lang=en in the address wins, then an earlier choice, then the browser. */
function first() {
  const asked = new URLSearchParams(location.search).get('lang');
  let kept = null;
  try { kept = localStorage.getItem(KEY); } catch { /* storage may be blocked */ }
  const wish = [asked, kept, ...(navigator.languages ?? [])].filter(Boolean).map((tag) => tag.slice(0, 2).toLowerCase());
  return wish.find((tag) => tag in table) ?? 'en';
}

export function speak(next) {
  lang = next;
  try { localStorage.setItem(KEY, next); } catch { /* then it lasts until the page is closed */ }
}

/** An interface string with its {places} filled in. */
export function say(key, values = {}) {
  const text = table[lang][key] ?? table.en[key] ?? key;
  return text.replace(/\{(\w+)\}/g, (whole, name) => values[name] ?? whole);
}
