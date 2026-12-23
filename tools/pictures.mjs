// The pictures of the README, drawn by the page itself at exact moments of a recorded session.
//
//   node tools/pictures.mjs                 everything, into docs/media/ and web/
//   node tools/pictures.mjs hero film       only some of it (hero, film, strip, card)
//   node tools/pictures.mjs film en         in one language
//
// Needs an installed Chrome, Chromium or Edge, and ffmpeg with libwebp for the film ($FFMPEG).

import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { launch, serve } from './chrome.mjs';

const here = (name) => fileURLToPath(new URL(name, import.meta.url));
const RUNS = { zh: 'delivery', en: 'pub' }; // the session in the pictures is the one that README quotes
const WHO = 'p1'; // and the person whose slip the film ends with
const LANGS = { zh: 'zh-CN', en: 'en-US' };

const WORDS = JSON.parse(fs.readFileSync(here('../web/words.json'), 'utf8'));
const NIGHT = { when: 'tuiyanju.times.doors + 1.86', ink: '#f3e8d6' }; // the doors open, the daylight has reached the rooms
const DAY = { when: `tuiyanju.times.slips.find((slip) => slip.by === '${WHO}').end - 0.1`, ink: '#221d18' }; // slips lie under the doors
const say = (file) => console.log(file.replace('../', ''), `${Math.round(fs.statSync(here(file)).size / 1024)} KB`);

const langs = process.argv.slice(2).filter((word) => word in LANGS);
const wanted = process.argv.slice(2).filter((word) => !langs.includes(word));
const wants = (what) => !wanted.length || wanted.includes(what);

/** Load the session in the page and wait until it stands. */
async function stand(page, url, lang) {
  await page.goto(`${url}#${RUNS[lang]}`);
  await page.until(() => window.tuiyanju?.session && document.documentElement.dataset.mode === 'session');
  await page.run(async () => { tuiyanju.seek(0); await document.fonts.ready; });
}

// ── the house next to the line ───────────────────────────────────────────────

const POSTER = `
  body { overflow: hidden; }
  .house, .dock, .spread, .back { display: contents; }
  .column, .dock > *, .spread > *, .back { display: none !important; }
  .plan :is(.name, .words) { display: none; }
  .drawing { position: absolute; display: block; height: auto; padding: 0; mask-image: none; overflow: visible; }
  .plan { width: 100%; }
  .poster { position: fixed; left: 6%; top: 50%; translate: 0 -54%; font-family: var(--serif); }
  .poster h1 { font-size: var(--big); font-weight: var(--large); line-height: 1.25; letter-spacing: 0.04em; }
  .poster p { margin-top: 0.75em; font-size: var(--line); line-height: 1.55; }
  :lang(en) .poster h1 { letter-spacing: 0; }`;

/** The name and the line on the left, the house on the right, at one moment. */
async function poster(browser, url, { lang, file, when, width, height, house, big, line, ink, format }) {
  const page = await browser.open({ width, height, scale: format === 'webp' ? 2 : 1, lang: LANGS[lang] });
  await stand(page, url, lang);
  await page.run(async (css, { brand, words }) => {
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(css);
    document.adoptedStyleSheets = [sheet];
    const [box, name, text] = ['div', 'h1', 'p'].map((tag) => document.createElement(tag));
    box.className = 'poster';
    name.textContent = brand;
    text.append(...words.split('\n').flatMap((part, i) => (i ? [document.createElement('br'), part] : [part])));
    box.append(name, text);
    document.body.append(box);
    await document.fonts.ready;
  }, `${POSTER} .drawing { left: ${width - house - (height - house) / 2}px; top: ${(height - house) / 2}px; width: ${house}px; } .poster { --big: ${big}px; --line: ${line}px; color: ${ink}; }`,
  { brand: WORDS[lang].brand, words: WORDS[lang].line });
  await page.run((moment) => {
    dispatchEvent(new Event('resize')); // the house has moved, and the daylight with it
    tuiyanju.seek(eval(moment));
    return new Promise((drawn) => { requestAnimationFrame(() => requestAnimationFrame(drawn)); });
  }, when);
  await page.picture(here(file), format);
  await page.close();
  say(file);
}

// ── the session in ten seconds ───────────────────────────────────────────────

const FPS = 12.5;

/** Each scene of the film: how long it takes, and the moment of the session after a part `u` of it. */
const SCENES = [
  { seconds: 2.0, moment: (times, u) => times.rooms[0].start + (times.hold.start - times.rooms[0].start) * u ** 2.4, view: { person: WHO } },
  { seconds: 2.2, moment: (times, u) => times.doors + times.opening * u },
  { seconds: 2.2, moment: (times, u) => times.turns[0].start + (times.turns.findLast((turn) => turn.by === WHO).end - times.turns[0].start) * (1 - (1 - u) ** 2.2) },
  { seconds: 1.4, moment: (times, u) => times.home + times.going * u },
  { seconds: 4, moment: (times, u) => { const slip = times.slips.find((one) => one.by === WHO); return slip.start + (slip.end - 0.1 - slip.start) * Math.min(1, u * 2.5); } },
];

async function film(browser, url, { lang, file, width, height }) {
  const page = await browser.open({ width, height, lang: LANGS[lang] });
  await stand(page, url, lang);
  const times = await page.run(() => JSON.parse(JSON.stringify(tuiyanju.times, (key, value) => (value instanceof Float32Array ? null : value))));
  const frames = fs.mkdtempSync(path.join(os.tmpdir(), 'tuiyanju-film-'));
  let count = 0;
  for (const { seconds, moment, view = {} } of SCENES) {
    const steps = Math.round(seconds * FPS);
    for (let i = 0; i < steps; i++) {
      // Follow the words as the page does when it plays by itself.
      await page.run((t, chosen, first) => {
        tuiyanju.seek(t, chosen);
        const tip = document.querySelector('.column .speech .edge:not(:empty)') ?? document.querySelector('.script li.now .speech');
        const goal = tip ? Math.max(0, scrollY + tip.getBoundingClientRect().bottom - innerHeight * 0.6) : 0;
        scrollTo(0, first ? 0 : scrollY + (goal - scrollY) * 0.6);
        return new Promise((drawn) => { requestAnimationFrame(() => requestAnimationFrame(drawn)); });
      }, moment(times, i / (steps - 1)), view, i === 0);
      await page.picture(path.join(frames, `${String(count++).padStart(4, '0')}.png`));
    }
  }
  await page.close();
  const made = spawnSync(process.env.FFMPEG ?? 'ffmpeg', ['-v', 'error', '-y', '-framerate', String(FPS), '-i', path.join(frames, '%04d.png'),
    '-c:v', 'libwebp_anim', '-q:v', '62', '-compression_level', '6', '-loop', '0', here(file)], { stdio: 'inherit' });
  if (made.status !== 0) throw made.error ?? new Error('ffmpeg could not write the film');
  if (!process.env.KEEP) fs.rmSync(frames, { recursive: true }); else console.log(frames);
  say(file);
}

// ── how a session goes, from night to day ────────────────────────────────────

const STEPS = {
  zh: [['选人', '谁会得利，\n谁会吃亏', '1 次调用'], ['关门', '各说各的，\n谁也听不见', '5 次'], ['上桌', '轮到谁，\n谁说一句', '9 次'], ['散场', '回到屋里，\n再问一遍', '5 次'], ['报告', '三份记录，\n放在一起', '1 次']],
  en: [['Cast', 'who gains,\nwho loses', '1 call'], ['Alone', 'five rooms,\ndoors shut', '5 calls'], ['Together', 'one line,\none call', '9 calls'], ['After', 'home again,\nasked again', '5 calls'], ['Report', 'three records,\nside by side', '1 call']],
};
const MOMENTS = ['0', 'tuiyanju.times.hold.start - 1', 'tuiyanju.times.tableEnd - 1', DAY.when];

const STRIP = `
  html { scrollbar-gutter: auto; }
  body > :not(.strip) { visibility: hidden; position: absolute; } /* its colours are used by the pictures, so it has to stay */
  .strip { position: absolute; inset: 0; display: grid; grid-template-columns: repeat(5, 240px); height: 100vh; font-family: var(--serif); }
  .strip section { position: relative; padding: 20px; }
  .strip section + section { border-left: 1px solid; }
  .strip .dark { background: #15110d; color: #f3e8d6; border-color: #45392e !important; --quiet: #b9a88f; --mark: #f0b35f; }
  .strip .light { background: #faf7f0; color: #221d18; border-color: #d9d0c1 !important; --quiet: #6b6155; --mark: #a8281e; }
  .strip svg { display: block; width: 200px; height: 200px; overflow: hidden; }
  .strip svg :is(.name, .words) { display: none; }
  .strip h2 { margin-top: 18px; font-size: 34px; line-height: 1.3; font-weight: 600; }
  .strip p { margin-top: 6px; font-size: 28px; line-height: 1.4; white-space: pre; letter-spacing: -0.01em; }
  .strip p.calls { position: absolute; bottom: 18px; color: var(--mark); columns: auto; }
  .strip .records path { fill: none; stroke: #6b6155; stroke-width: 2; stroke-linecap: round; }
  .strip .records .unsaid { stroke: #a8281e; stroke-width: 2.6; }`;

async function strip(browser, url, { lang, file }) {
  const page = await browser.open({ width: 1200, height: 460, scale: 2, lang: LANGS[lang] });
  await stand(page, url, lang);
  await page.run(async (css, steps, moments) => {
    const times = moments.map((moment) => eval(moment)); // at once, the page itself does not allow it
    const [{ createStage }, { sceneAt }] = await Promise.all([import('/stage.js'), import('/score.js')]);
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(css);
    document.adoptedStyleSheets = [sheet];
    const make = (tag, className, text = '') => Object.assign(document.createElement(tag), { className, textContent: text });
    const svg = () => document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    const row = make('main', 'strip');
    document.body.append(row);
    steps.forEach(([name, what, calls], i) => {
      const part = make('section', i < 2 ? 'dark' : 'light');
      const picture = svg();
      part.append(picture, make('h2', '', name), make('p', '', what), make('p', 'calls', calls));
      row.append(part);
      if (i < 4) {
        picture.setAttribute('class', 'plan');
        createStage(picture).draw(sceneAt(tuiyanju.session, tuiyanju.times, times[i], {}));
        return;
      }
      // What was said behind the doors, at the table, and afterwards. In red what the table never heard.
      picture.setAttribute('viewBox', '0 0 200 200');
      picture.setAttribute('class', 'records');
      const unsaid = [2, 3, 7];
      for (let column = 0; column < 3; column++) {
        for (let n = 0; n < 10; n++) {
          const missing = unsaid.includes(n);
          if (column === 1 && missing || column === 2 && !missing) continue;
          const wide = [44, 50, 38, 48, 52, 40, 50, 46, 52, 30][(n + column * 3) % 10];
          const line = document.createElementNS('http://www.w3.org/2000/svg', 'path');
          line.setAttribute('d', `M${4 + column * 70} ${14 + n * 19}${'q3-4 6.500 0t6.500 0'.repeat(Math.round(wide / 13))}`);
          if (missing) line.setAttribute('class', 'unsaid');
          picture.append(line);
        }
      }
    });
    await document.fonts.ready;
    await new Promise((drawn) => { requestAnimationFrame(() => requestAnimationFrame(drawn)); });
  }, STRIP, STEPS[lang], MOMENTS);
  await page.picture(here(file), 'webp');
  await page.close();
  say(file);
}

fs.mkdirSync(here('../docs/media'), { recursive: true });
const site = await serve(here('../web'));
const browser = await launch();
try {
  for (const lang of langs.length ? langs : Object.keys(LANGS)) {
    const size = { width: 1200, height: 580, house: 540, big: lang === 'zh' ? 96 : 84, line: lang === 'zh' ? 42 : 34 };
    if (wants('hero')) {
      await poster(browser, site.url, { lang, file: `../docs/media/hero.${lang}.night.webp`, ...size, ...NIGHT, format: 'webp' });
      await poster(browser, site.url, { lang, file: `../docs/media/hero.${lang}.day.webp`, ...size, ...DAY, format: 'webp' });
    }
    if (wants('strip')) await strip(browser, site.url, { lang, file: `../docs/media/acts.${lang}.webp` });
    if (wants('film')) await film(browser, site.url, { lang, file: `../docs/media/session.${lang}.webp`, width: 1200, height: 675 });
  }
  // What a link to the page looks like when it is shared.
  if (wants('card')) await poster(browser, site.url, { lang: 'zh', file: '../web/card.jpg', width: 1200, height: 630, house: 590, big: 92, line: 38, ...NIGHT, format: 'jpeg' });
} finally {
  await browser.close();
  site.close();
}
