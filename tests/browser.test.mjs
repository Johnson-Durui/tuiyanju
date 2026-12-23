// The page as a visitor meets it, in a real browser. Uses a Chrome, Chromium or Edge that is already
// on the machine ($CHROME names another one); without one these tests are skipped, except in CI.

import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { after, before, test } from 'node:test';
import { fileURLToPath } from 'node:url';

import { found, launch, serve } from '../tools/chrome.mjs';

const here = (name) => fileURLToPath(new URL(name, import.meta.url));
const read = (name) => JSON.parse(fs.readFileSync(here(`../web/runs/${name}.json`), 'utf8'));
const shelves = read('index');
const shelf = shelves.zh;
const first = read(shelf[0].id);
const options = { skip: !found && !process.env.CI ? 'no browser found' : false, timeout: 120_000 };

let browser;
let site;
before(async () => { if (!options.skip) [site, browser] = [await serve(here('../web')), await launch()]; });
after(async () => { await browser?.close(); site?.close(); });

/** Open the page, look at it, and make sure that nothing went wrong in the console or on the network. */
async function visit(address, settings, look) {
  const page = await browser.open(settings);
  try {
    await page.goto(site.url + address);
    await look(page);
    assert.deepEqual(page.trouble, []);
  } finally {
    await page.close();
  }
}

const ready = (page) => page.until(() => window.tuiyanju?.session && document.documentElement.dataset.mode === 'session');
const words = (page) => page.run(() => document.querySelector('.column').innerText);
const squeeze = (text) => text.replace(/\s+/g, '');
const fits = (page) => page.run(() => document.documentElement.scrollWidth <= innerWidth);

test('a visitor is watching a session after one click', options, () => visit('', {}, async (page) => {
  await page.until((count) => document.querySelectorAll('.shelf a').length === count, shelf.length);
  assert.match(squeeze(await words(page)), /有些话，上了桌就没人说了/);
  await page.click('.shelf a');
  await ready(page);
  assert.ok((await words(page)).includes(first.topic));
  await page.until(() => document.querySelector('.room .speech')?.innerText.trim());
  assert.equal(await page.run(() => location.hash.split('/')[0]), `#${first.id}`);
}));

for (const [name, size] of Object.entries({ desktop: { width: 1440, height: 900 }, phone: { width: 360, height: 740, phone: true } })) {
  test(`all four acts of every session show what was said, on a ${name}`, options, async () => {
    for (const [lang, run] of Object.entries(shelves).flatMap(([lang, runs]) => runs.map((run) => [lang, run]))) {
      const session = read(run.translated ? `${run.lang}/${run.id}` : run.id);
      await visit(`#${session.id}`, { ...size, lang: { zh: 'zh-CN', en: 'en-US' }[lang] }, async (page) => {
        await ready(page);
        const shows = async (when, ...texts) => {
          await page.run((expression) => tuiyanju.seek(eval(expression)), when); // the test is not bound by the page's policy
          const column = squeeze(await words(page));
          for (const text of texts) assert.ok(column.includes(squeeze(text)), `${session.id} at ${when} shows ${text.slice(0, 30)}`);
          assert.ok(await fits(page), `${session.id} at ${when} is not wider than the window`);
        };
        const person = session.people.find((one) => one.exit);
        await shows('tuiyanju.times.rooms[0].end + 0.1', session.people[0].name, session.people[0].room.text);
        await shows('tuiyanju.times.doors + 1.9');
        await shows('tuiyanju.times.turns.at(-1).end', ...session.turns.map((turn) => turn.text));
        const loose = await page.run(() => [...document.querySelectorAll('.script h3')].filter((line) => line.offsetHeight > 1.5 * parseFloat(getComputedStyle(line).lineHeight)).map((line) => line.innerText));
        if (!size.phone) assert.deepEqual(loose, [], `${session.id}: who answers whom stands on one line, with no empty line under it`);
        await shows('tuiyanju.times.slips[0].end - 0.05', person.exit.unsaid);
        const [rows, broken] = await page.run(() => {
          const names = [...document.querySelectorAll('.marks .of')];
          return [names.length, names.filter((name) => name.offsetHeight > name.parentElement.offsetHeight).map((name) => name.innerText)];
        });
        assert.ok(rows >= 3 * 4, 'everybody stands on every axis');
        assert.deepEqual(broken, [], `${session.id} at a slip has every name on one line`);
        await shows('tuiyanju.times.end', session.report.match(/^#+ (.+)$/m)[1]);
        assert.equal(await page.run(() => document.documentElement.dataset.sky), 'day');
      });
    }
  });
}

test('a link leads to one line at the table, and the arrow keys go on from there', options, () => visit(`#${first.id}/table/5`, {}, async (page) => {
  await ready(page);
  const line = () => page.run(() => document.querySelector('.script li.now, .script li:not([hidden]):last-of-type')?.innerText ?? '');
  await page.until((text) => document.querySelector('.column').innerText.replace(/\s+/g, '').includes(text), squeeze(first.turns[4].text));
  assert.ok(!squeeze(await words(page)).includes(squeeze(first.turns[5].text)), 'the next line has not been said');
  await page.key('ArrowRight');
  await page.until(() => location.hash.endsWith('/6'));
  await page.key('ArrowLeft');
  await page.until(() => location.hash.endsWith('/5'));
  assert.ok(squeeze(await line()).includes(squeeze(first.turns[4].text).slice(0, 20)));
}));

test('who saw what can be looked up, and a translation shows the requests of its original', options, async () => {
  const { id } = shelves.en.find((run) => run.translated);
  const [twin, calls] = [read(`en/${id}`), read(`${id}.calls`)];
  await visit(`#${id}`, { lang: 'en-US' }, async (page) => {
    await ready(page);
    const press = (pattern) => page.until((text) => {
      const button = [...document.querySelectorAll('.column button, .dock button')].findLast((one) => one.offsetParent && one.innerText.includes(text));
      button?.click();
      return Boolean(button);
    }, pattern);
    const dialog = () => page.run(() => [document.querySelector('dialog[open]')?.innerText, document.querySelectorAll('dialog[open] .verdict:not(.bad)').length]);

    await page.run(() => tuiyanju.seek(tuiyanju.times.turns[3].end + 0.1));
    await press('What they saw');
    const [request, good] = await dialog();
    assert.ok(request.includes(twin.people.find((one) => one.id === twin.turns[3].by).name), 'the heading is translated');
    const sent = calls.find((call) => call.act === 'turn' && call.n === 4);
    for (const message of sent.messages) assert.ok(squeeze(request).includes(squeeze(message.content)), 'the request is there word for word');
    assert.equal(good, 1);

    await page.key('Escape');
    await press('Recorded');
    const [about, clean] = await dialog();
    assert.ok(about.includes(twin.topic) && about.includes('19 requests'));
    assert.doesNotMatch(about, /[\u4e00-\u9fff]/);
    assert.equal(clean, 1);
  });
});

test('without motion the page stands still and goes on when it is asked to', options, () => visit(`#${first.id}`, { still: true }, async (page) => {
  await ready(page);
  const clock = () => page.run(() => tuiyanju.now);
  const stood = await clock();
  await new Promise((next) => { setTimeout(next, 1000); });
  assert.equal(await clock(), stood);
  const doors = await page.run(() => tuiyanju.times.doors);
  for (let t = stood; t < doors;) {
    await page.click('.play');
    await page.until((last) => tuiyanju.now > last, t);
    t = await clock();
  }
  await page.until(() => location.hash.includes('/table'));
}));

test('the page speaks the language of the browser, and can be switched', options, () => visit('', { lang: 'en-US' }, async (page) => {
  await page.until(() => document.documentElement.lang === 'en' && document.querySelectorAll('.shelf a').length);
  assert.match(await words(page), /Some things go unsaid/);
  await page.click('.shelf a');
  await ready(page);
  await page.click('.lang');
  await page.until(() => document.documentElement.lang === 'zh-CN');
}));

test('a file from somewhere can show text and nothing else', options, () => visit('', {}, async (page) => {
  const bad = structuredClone(first);
  bad.people[0].name = '<img src=x onerror="window.hurt=1">';
  bad.report = '# 一句话\n<script>window.hurt=1</script> [点这里](javascript:window.hurt=1)\n';
  bad.finished = false;
  const file = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'tuiyanju-file-')), 'odd.json');
  fs.writeFileSync(file, JSON.stringify(bad));
  await page.until(() => document.querySelectorAll('.shelf a').length);
  await page.file('.file', file);
  await ready(page);
  await page.run(() => tuiyanju.seek(tuiyanju.times.end));
  assert.ok((await words(page)).includes('没有走完'));
  assert.ok((await page.run(() => document.querySelector('.dock .label').innerText)).includes('没有走完'));
  assert.deepEqual(await page.run(() => [window.hurt ?? null, document.querySelectorAll('.column :is(img, script), .column a[href^="javascript"]').length]), [null, 0]);
  fs.rmSync(path.dirname(file), { recursive: true });
}));
