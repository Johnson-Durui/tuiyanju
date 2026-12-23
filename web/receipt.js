// Who saw what. Opens the very request behind a piece of text, and checks it here in the browser:
// does it carry anything that somebody else said, thought or was, behind their own door? The requests
// of a translated session are those of its original, so they are checked and shown in that language.

import { madeBy } from './dock.js';
import { leaks, person as find } from './session.js';
import { h } from './text.js';
import { say } from './words.js';

export function createReceipt(dialog) {
  const show = (...inside) => {
    dialog.replaceChildren(h('button', { type: 'button', class: 'close', 'aria-label': say('close'), onclick: () => dialog.close() }, '×'), ...inside.flat().filter(Boolean));
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
  };
  dialog.addEventListener('click', (event) => { if (event.target === dialog) dialog.close(); });

  const title = (session, call) => say(`receipt.${call.act}`, { name: find(session, call.by)?.name ?? '', n: call.n ?? '' });

  /** One request, word for word, with the verdict on top. */
  function open(session, calls, original, { act, by, n }, back = null) {
    const tries = calls.filter((call) => call.act === act && (call.by ?? '') === (by ?? '') && (call.n ?? 0) === (n ?? 0));
    if (!tries.length) return show(h('h2', {}, say('receipt.none')));
    const last = tries.at(-1);
    const found = tries.flatMap((call) => leaks(original ?? session, call));
    const verdict = !find(session, by) ? say(`receipt.open.${act}`)
      : found.length ? say('receipt.leak', { name: find(session, found[0].of).name, words: found[0].words })
        : say(act === 'room' ? 'receipt.alone' : 'receipt.heard');
    return show(
      back && h('button', { type: 'button', class: 'quiet up', onclick: back }, say('receipt.back')),
      h('h2', {}, title(session, last)),
      h('p', { class: `verdict${found.length ? ' bad' : ''}` }, verdict),
      original && h('p', { class: 'fine' }, say('receipt.original')),
      last.messages.map((message) => h('section', {}, h('h3', {}, say(message.role === 'system' ? 'receipt.system' : message.role === 'assistant' ? 'receipt.answer' : 'receipt.user')), h('pre', {}, message.content))),
      h('section', {}, h('h3', {}, say('receipt.answer')), h('pre', { class: 'answer' }, last.answer || say('receipt.nothing'))),
      tries.length > 1 && h('p', { class: 'fine' }, say('receipt.tries', { n: tries.length })),
    );
  }

  /** Where the session comes from, and the check of all its requests at once. */
  function about(session, calls, original, kind) {
    const again = () => about(session, calls, original, kind);
    const people = calls.filter((call) => find(session, call.by));
    const found = people.flatMap((call) => leaks(original ?? session, call));
    show(
      h('h2', {}, session.topic),
      h('p', {}, say(`about.${kind}`)),
      h('dl', {}, madeBy(session).map((part, i) => [h('dt', {}, say(`about.fact${i}`)), h('dd', {}, part)])),
      session.recorded?.how && h('p', {}, session.recorded.how),
      h('p', {}, say('made.up')),
      h('h3', {}, say('about.check')),
      calls.length
        ? [h('p', { class: `verdict${found.length ? ' bad' : ''}` }, found.length ? say('about.leaks', { n: found.length }) : say('about.clean', { n: people.length })),
          h('ol', { class: 'calls' }, calls.map((call) => h('li', {}, h('button', { type: 'button', class: 'quiet', onclick: () => open(session, calls, original, call, again) },
            title(session, call), h('small', {}, say('receipt.size', { n: call.messages.reduce((sum, message) => sum + message.content.length, 0) }))))))]
        : h('p', {}, say('about.nolog')),
    );
  }

  return { open, about };
}
