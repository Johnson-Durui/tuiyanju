// The first screen: the house at night, the recorded sessions, and a place for a question of one's own.

import { ask } from './live.js';
import { miniature } from './stage.js';
import { copy } from './take.js';
import { address, h, isSend, quoted } from './text.js';
import { say } from './words.js';

export const SIZES = { short: { people: 4, turns: 6, calls: 16 }, normal: { people: 5, turns: 9, calls: 21 }, long: { people: 6, turns: 14, calls: 28 } };
const REPOSITORY = 'https://github.com/Johnson-Durui/tuiyanju';

export function createStart(host, actions) {
  const draft = { topic: '', context: '', size: 'normal', model: '', key: crypto.randomUUID?.() ?? String(Math.random()) };

  function draw({ runs, here, status, server, trouble }) {
    host.dataset.act = 'start';
    host.style.opacity = 1;
    const shelf = runs.map((run) => h('li', {},
      h('a', { href: address(run.id), onpointerenter: () => actions.preview(run.id), onfocus: () => actions.preview(run.id) },
        miniature(run.people, run.room - 1),
        h('span', { class: 'topic', lang: run.lang }, run.topic),
        h('q', { lang: run.lang }, run.words),
        h('span', { class: 'by' }, say('start.by', { name: run.by })))));
    const earlier = here.length > 0 && h('section', { class: 'here' }, h('h2', {}, say('start.here')),
      h('ul', {}, here.map((run) => h('li', {}, h('a', { href: address(run.id) }, h('span', { 'data-any': true, lang: run.lang }, run.topic), h('small', {}, say(`state.${run.state}`)))))));

    host.replaceChildren(h('section', { class: 'start' },
      h('h1', {}, say('line').split('\n').map((part) => h('span', {}, part))),
      h('p', { class: 'second' }, say('second')),
      trouble && h('p', { class: 'trouble', role: 'alert' }, trouble),
      h('h2', {}, say('start.listen')),
      h('ul', { class: 'shelf' }, shelf),
      earlier,
      form(server, status),
      h('footer', {}, h('span', {}, say('start.how')),
        h('span', {}, say('start.study'), h('a', { href: `${REPOSITORY}/blob/main/study/README${document.documentElement.lang === 'en' ? '.en' : ''}.md` }, say('start.study.link'))),
        h('button', { type: 'button', class: 'quiet', onclick: actions.pick }, say('start.file')),
        h('a', { href: REPOSITORY }, 'GitHub'))));
  }

  // ── one's own question ─────────────────────────────────────────────────────

  function form(server, status) {
    const cost = h('span', { class: 'cost' });
    const answer = h('div', { class: 'answer', role: 'status' });
    const mine = { 'data-any': true, lang: document.documentElement.lang }; // may hold any letters
    const topic = h('textarea', { ...mine, id: 'topic', rows: 1, maxlength: 300, placeholder: say('ask.example'), autocomplete: 'off', enterkeyhint: 'go' });
    const context = h('textarea', { ...mine, id: 'context', rows: 2, maxlength: 4000, placeholder: say('ask.context.example') });
    topic.value = draft.topic;
    context.value = draft.context;
    const grow = (field) => { field.style.height = 'auto'; field.style.height = `${field.scrollHeight}px`; };
    const sizes = Object.entries(SIZES).map(([size, { people, turns }]) => h('label', {},
      h('input', { type: 'radio', name: 'size', value: size, checked: size === draft.size, onchange: () => { draft.size = size; count(); } }),
      h('span', {}, say('ask.size', { people, turns }))));
    const count = () => { cost.textContent = say('ask.cost', { calls: SIZES[draft.size].calls }); };
    count();
    const go = h('button', { type: 'submit' }, say('ask.go'));
    const models = server && status?.models?.length > 0 && h('label', { class: 'model' }, say('ask.model'),
      h('select', { onchange: (event) => { draft.model = event.target.value; } }, h('option', { value: '' }, '…'), status.models.map((model) => h('option', { value: model, selected: model === draft.model }, model))));

    async function send(event) {
      event.preventDefault();
      if (go.disabled) return;
      if (!draft.topic.trim()) { topic.focus(); answer.replaceChildren(h('p', { class: 'trouble' }, say('error.question'))); return; }
      if (!server) { answer.replaceChildren(...how()); return; }
      go.disabled = true;
      const { ok, data } = await ask('sessions', draft);
      go.disabled = false;
      if (ok) { draft.key = crypto.randomUUID?.() ?? String(Math.random()); actions.open(data.id); return; }
      answer.replaceChildren(h('p', { class: 'trouble' }, say(`error.${data.code}`, { seconds: data.seconds ?? '' })));
    }

    for (const field of [topic, context]) {
      field.addEventListener('input', () => { draft[field.id] = field.value; grow(field); });
      field.addEventListener('keydown', (event) => { if (field === topic && isSend(event)) send(event); });
    }
    return h('form', { class: 'ask', onsubmit: send },
      h('h2', {}, h('label', { for: 'topic' }, say('ask.title'))), topic,
      h('div', { class: 'more' }, h('label', { for: 'context', class: 'sr' }, say('ask.context')), context,
        h('fieldset', {}, h('legend', { class: 'sr' }, say('ask.sizes')), sizes),
        models,
        h('div', { class: 'go' }, go, cost, server && status?.ready && h('span', { class: 'cost' }, status.model)),
        server && status && !status.ready && !status.models?.length && h('p', { class: 'trouble' }, say(`error.${status.code}`))),
      answer);
  }

  /** On a plain web page nothing can be started, so it says how to do it at home. */
  function how() {
    const lines = [`pip install git+${REPOSITORY}`, `tuiyanju ${quoted(draft.topic)}${draft.context.trim() ? ` --context ${quoted(draft.context)}` : ''}${draft.size === 'normal' ? '' : ` --size ${draft.size}`}`];
    const take = h('button', { type: 'button', class: 'quiet', onclick: () => copy(lines.join('\n'), take) }, say('copy'));
    return [h('p', {}, say('how.why')), h('pre', {}, lines.join('\n')), take, h('p', { class: 'fine' }, say('how.key')), h('p', { class: 'fine' }, say('how.page'), h('code', {}, 'tuiyanju serve'))];
  }

  return { draw };
}
