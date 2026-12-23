// A small remote control for a Chrome, Chromium or Edge that is already installed, over its
// debugging port. It lets the tests and the pictures use a real browser without any dependency.

import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';

const PLACES = {
  win32: ['ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA'].flatMap((name) => ['Google/Chrome/Application/chrome.exe', 'Microsoft/Edge/Application/msedge.exe'].map((file) => path.join(process.env[name] ?? '', file))),
  darwin: ['Google Chrome', 'Chromium', 'Microsoft Edge'].map((name) => `/Applications/${name}.app/Contents/MacOS/${name}`),
  linux: ['google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'microsoft-edge'],
};

/** Where the browser is: $CHROME, or one of the usual places. Undefined if there is none. */
export const found = [process.env.CHROME, ...(PLACES[process.platform] ?? [])].filter(Boolean)
  .find((file) => (path.isAbsolute(file) ? fs.existsSync(file) : spawnSync(file, ['--version']).status === 0));

const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.woff2': 'font/woff2', '.webp': 'image/webp', '.png': 'image/png' };

/** The folder as a plain web server on this machine, the way GitHub Pages serves it. `answers` can put something else at a path. */
export async function serve(folder, answers = {}) {
  const root = path.resolve(folder);
  const server = http.createServer((request, response) => {
    const name = decodeURIComponent(new URL(request.url, 'http://x').pathname);
    const file = path.join(root, name.endsWith('/') ? `${name}index.html` : name);
    const type = name.endsWith('/events') ? 'text/event-stream' : TYPES[path.extname(name)] ?? TYPES['.json'];
    if (answers[name]) { response.writeHead(200, { 'content-type': type }).end(answers[name]); return; }
    if (!file.startsWith(root + path.sep) || !fs.existsSync(file)) { response.writeHead(404).end(); return; }
    response.writeHead(200, { 'content-type': `${TYPES[path.extname(file)] ?? 'application/octet-stream'}; charset=utf-8` }).end(fs.readFileSync(file));
  });
  await new Promise((ready) => { server.listen(0, '127.0.0.1', ready); });
  return { url: `http://127.0.0.1:${server.address().port}/`, close: () => { server.closeAllConnections(); server.close(); } };
}

/** Start the browser without a window. `open` gives a fresh page, `close` ends it all. */
export async function launch() {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), 'tuiyanju-chrome-'));
  const flags = ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${home}`, '--no-first-run', '--no-default-browser-check', '--disable-extensions', '--disable-background-networking', '--disable-crash-reporter', '--disable-breakpad', '--hide-scrollbars', '--mute-audio', '--force-color-profile=srgb'];
  if (process.env.CI) flags.push('--no-sandbox'); // the machines of GitHub Actions do not allow it
  const child = spawn(found, [...flags, 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
  const gone = new Promise((done) => { child.once('exit', done); });
  const address = await new Promise((ready, fail) => {
    let heard = '';
    child.stderr.on('data', (piece) => {
      heard += piece;
      const hit = heard.match(/DevTools listening on (ws:\S+)/);
      if (hit) ready(hit[1]);
    });
    child.once('error', fail);
    child.once('exit', () => fail(new Error(`the browser did not start: ${heard.slice(-500)}`)));
    setTimeout(() => fail(new Error('the browser did not start in time')), 60_000).unref();
  });

  const socket = new WebSocket(address);
  await new Promise((ready, fail) => { socket.onopen = ready; socket.onerror = () => fail(new Error('no connection to the browser')); });
  const waiting = new Map();
  const pages = new Map();
  let count = 0;
  socket.onmessage = ({ data }) => {
    const { id, result, error, method, params, sessionId } = JSON.parse(data);
    if (id) {
      const { done, fail } = waiting.get(id);
      waiting.delete(id);
      if (error) fail(new Error(error.message)); else done(result);
    } else pages.get(sessionId)?.(method, params);
  };
  const send = (method, params = {}, sessionId = undefined) => new Promise((done, fail) => {
    waiting.set(++count, { done, fail });
    socket.send(JSON.stringify({ id: count, method, params, sessionId }));
  });

  return {
    open: (options) => openPage(send, pages, options),
    async close() {
      await Promise.race([send('Browser.close'), gone]);
      socket.close();
      const late = setTimeout(() => child.kill(), 10_000);
      await gone;
      clearTimeout(late);
      child.stderr.destroy();
      await fs.promises.rm(home, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }).catch(() => {});
    },
  };
}

async function openPage(send, pages, { width = 1280, height = 800, scale = 1, phone = false, lang = 'zh-CN', still = false, dark = false } = {}) {
  const { browserContextId } = await send('Target.createBrowserContext');
  const { targetId } = await send('Target.createTarget', { url: 'about:blank', browserContextId });
  const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true });
  const tell = (method, params) => send(method, params, sessionId);
  const trouble = []; // everything a visitor with an open console would see
  const once = new Map();
  pages.set(sessionId, (method, params) => {
    if (method === 'Runtime.exceptionThrown') trouble.push(params.exceptionDetails.exception?.description ?? params.exceptionDetails.text);
    if (method === 'Runtime.consoleAPICalled' && ['error', 'warning'].includes(params.type)) trouble.push(params.args.map((one) => one.value ?? one.description).join(' '));
    if (method === 'Log.entryAdded' && params.entry.level === 'error') trouble.push(`${params.entry.text} ${params.entry.url ?? ''}`);
    if (method === 'Network.loadingFailed' && !params.canceled) trouble.push(`failed: ${params.errorText}`);
    once.get(method)?.();
    once.delete(method);
  });
  for (const part of ['Page', 'Runtime', 'Network', 'Log', 'DOM']) await tell(`${part}.enable`);
  const { userAgent } = await send('Browser.getVersion');
  await tell('Emulation.setUserAgentOverride', { userAgent, acceptLanguage: lang });
  await tell('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: scale, mobile: phone });
  if (phone) await tell('Emulation.setTouchEmulationEnabled', { enabled: true });
  await tell('Emulation.setEmulatedMedia', { features: [
    { name: 'prefers-reduced-motion', value: still ? 'reduce' : 'no-preference' }, { name: 'prefers-color-scheme', value: dark ? 'dark' : 'light' }] });

  const page = {
    trouble,
    async goto(url) {
      const loaded = new Promise((done) => { once.set('Page.loadEventFired', done); });
      await tell('Page.navigate', { url });
      await loaded;
    },
    /** Run a function or an expression in the page and return what it gives. */
    async run(code, ...values) {
      const expression = typeof code === 'function' ? `(${code})(${values.map((value) => JSON.stringify(value)).join(',')})` : code;
      const { result, exceptionDetails } = await tell('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true, userGesture: true });
      if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? exceptionDetails.text);
      return result.value;
    },
    /** Wait until an expression is true in the page. */
    async until(code, ...values) {
      for (const end = Date.now() + 20_000; Date.now() < end;) {
        const value = await page.run(code, ...values).catch(() => null); // the page may be loading
        if (value) return value;
        await new Promise((next) => { setTimeout(next, 50); });
      }
      throw new Error(`waited in vain for ${code}`);
    },
    async key(key, { code = key, text = key.length === 1 ? key : undefined } = {}) {
      await tell('Input.dispatchKeyEvent', { type: 'keyDown', key, code, text });
      await tell('Input.dispatchKeyEvent', { type: 'keyUp', key, code });
    },
    /** Put the pointer on the middle of an element, as soon as it is there. */
    async point(selector) {
      const [x, y] = await page.until((which) => {
        const node = document.querySelector(which);
        node?.scrollIntoView({ block: 'nearest' });
        const box = node?.getBoundingClientRect();
        return box?.width ? [box.left + box.width / 2, box.top + box.height / 2] : null;
      }, selector);
      await tell('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y });
      return { x, y };
    },
    async click(selector) {
      const place = await page.point(selector);
      for (const type of ['mousePressed', 'mouseReleased']) await tell('Input.dispatchMouseEvent', { type, ...place, button: 'left', clickCount: 1 });
    },
    async file(selector, ...files) {
      const { root } = await tell('DOM.getDocument');
      const { nodeId } = await tell('DOM.querySelector', { nodeId: root.nodeId, selector });
      await tell('DOM.setFileInputFiles', { nodeId, files: files.map((file) => path.resolve(file)) });
    },
    async picture(file, format = 'png') {
      const { data } = await tell('Page.captureScreenshot', { format, ...(format !== 'png' && { quality: 90 }) });
      fs.writeFileSync(file, Buffer.from(data, 'base64'));
    },
    resize: (w, h) => tell('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: scale, mobile: phone }),
    close: () => send('Target.disposeBrowserContext', { browserContextId }),
  };
  return page;
}
