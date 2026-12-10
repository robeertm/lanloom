/* The update dialog's release notes and stage list under Node (js/updview.js). A stand-in for the page's element builder records what would be
   drawn: element calls with their attributes, and text as separate text entries (the real builder turns strings into text nodes, never markup).
   Prints one JSON object; tests/test_updview.py checks it. */
'use strict';
const path = require('path');
const UV = require(path.join(__dirname, '..', '..', 'lanloom', 'web', 'js', 'updview.js'));

// h(tag, attrs, ...children) -> {tag, attrs, kids}; a string child becomes {text}
function h(tag, attrs, ...kids) {
  return { tag, attrs: attrs || {}, kids: kids.flat(Infinity).filter(k => k != null && k !== false).map(k => (typeof k === 'object' ? k : { text: String(k) })) };
}
const t = (k, v) => '[' + k + ']';
const flat = n => (n.text != null ? n.text : n.kids.map(flat).join(''));
const tags = n => (n.text != null ? [] : [n.tag].concat(...n.kids.map(tags)));

const notes = [
  '1.77.0 and 1.78.0 below were not released on their own; they are part of this release.',
  '',
  '### Fixed',
  '- Image scan: the **two** new advisories, `CVE-2026-1` and [the notes](https://example.invalid/x), are recorded.',
  '- Second point',
  '  continues here',
  '',
  '### Security',
  '* <script>alert(1)</script> and <img src=x onerror=alert(2)>',
  '',
  '### Something else',
  'A paragraph over',
  'two lines.',
].join('\n');
const blocks = UV.parseNotes(notes);
const drawn = UV.renderNotes(h, t, blocks);

const long = Array.from({ length: 80 }, (_, i) => '- item ' + i + ' ' + 'x'.repeat(500)).join('\n');
const limited = UV.parseNotes(long);
const huge = UV.parseNotes('word '.repeat(20000));

// stage list: the sidecar's real states in the real order
const sidecar = { sidecar: true, sidecar_renews: true, sidecar_version: '1.76.0', signature: { supported: true, enforced: true }, current: '1.76.0' };
const ids = l => (l ? l.map(s => s.id + ':' + s.state).join(' ') : null);
const V = '1.78.1';
const out = {
  blocks, drawn, texts: drawn.map(flat), tags: [].concat(...drawn.map(tags)),
  limited: { blocks: limited.length, items: limited.filter(b => b.type === 'ul').reduce((a, b) => a + b.items.length, 0), longest: Math.max(...[].concat(...limited.filter(b => b.type === 'ul').map(b => b.items.map(x => Array.from(x).length)))), more: limited.some(b => b.type === 'more') },
  huge: { blocks: huge.length, chars: huge.filter(b => b.type === 'p').reduce((a, b) => a + Array.from(b.text).length, 0), more: huge.some(b => b.type === 'more') },
  empty: [UV.parseNotes(''), UV.parseNotes(null), UV.parseNotes('   \n\n')],
  steps: {
    pending: ids(UV.updateSteps(sidecar, { state: 'idle' }, V, { pending: true })),
    verify: ids(UV.updateSteps(sidecar, { state: 'pulling', step: 'verify', signature: null }, V)),
    verify_start: ids(UV.updateSteps(sidecar, { state: 'pulling', step: null, signature: null }, V)),
    pull: ids(UV.updateSteps(sidecar, { state: 'pulling', step: null, signature: { verified: true } }, V)),
    selftest: ids(UV.updateSteps(sidecar, { state: 'selftest', signature: { verified: true } }, V)),
    probe: ids(UV.updateSteps(sidecar, { state: 'probe', signature: { verified: true } }, V)),
    backup: ids(UV.updateSteps(sidecar, { state: 'backup', signature: { verified: true } }, V)),
    swap: ids(UV.updateSteps(sidecar, { state: 'swap', signature: { verified: true } }, V)),
    health: ids(UV.updateSteps(sidecar, { state: 'health', signature: { verified: true } }, V)),
    unsigned: ids(UV.updateSteps(sidecar, { state: 'selftest', signature: { verified: false, skipped: 'local' } }, V)),
    no_renew: ids(UV.updateSteps(Object.assign({}, sidecar, { sidecar_renews: false }), { state: 'selftest', signature: { verified: true } }, V)),
    failed_probe: ids(UV.updateSteps(sidecar, { state: 'failed', stage: 'probe', signature: { verified: true } }, V)),
    failed_verify: ids(UV.updateSteps(sidecar, { state: 'failed', stage: 'pulling', step: null, signature: null }, V)),
    rolled_back: ids(UV.updateSteps(sidecar, { state: 'rolled_back', stage: 'health', signature: { verified: true } }, V)),
    failed_old_updater: ids(UV.updateSteps(sidecar, { state: 'failed' }, V)),
    installed_waiting: ids(UV.updateSteps(Object.assign({}, sidecar, { current: V }), { state: 'done', signature: { verified: true } }, V)),
    installed_renewing: ids(UV.updateSteps(Object.assign({}, sidecar, { current: V, renew: { state: 'renewing', to: V } }), { state: 'done' }, V)),
    installed_renewed: ids(UV.updateSteps(Object.assign({}, sidecar, { current: V, sidecar_version: V, renew: { state: 'done', to: V } }), { state: 'done' }, V)),
    installed_renew_failed: ids(UV.updateSteps(Object.assign({}, sidecar, { current: V, renew: { state: 'rolled_back', to: V } }), { state: 'done' }, V)),
    installed_renew_skipped: ids(UV.updateSteps(Object.assign({}, sidecar, { current: V, renew: { state: 'skipped', to: V } }), { state: 'done' }, V)),
    installed_renew_gone: ids(UV.updateSteps(Object.assign({}, sidecar, { current: V }), { state: 'done' }, V, { renewGone: true })),
    sidecar_already_new: ids(UV.updateSteps(Object.assign({}, sidecar, { sidecar_version: V }), { state: 'backup', signature: { verified: true } }, V)),
    idle_nothing: ids(UV.updateSteps(sidecar, { state: 'idle' }, V)),
  },
};
const li = UV.renderSteps(h, t, UV.updateSteps(sidecar, { state: 'probe', signature: { verified: true } }, V));
out.rendered = { li: li.map(x => ({ state: x.attrs['data-state'], text: flat(x) })), markHidden: li.every(x => x.kids[0].attrs['aria-hidden'] === 'true') };
process.stdout.write(JSON.stringify(out));
