/* The sentence on top of a device card under Node: facts from lanloom/steckbrief.py -> text in every language. */
'use strict';
const fs = require('fs');
const path = require('path');
const root = path.join(__dirname, '..', '..', 'lanloom');
const S = require(path.join(root, 'web', 'js', 'steckbrief.js'));
const Text = require(path.join(root, 'web', 'js', 'textfmt.js'));

const cases = {
  printer: { kind: 'printer', vendor: null, guest: true, net: 'Guest', first_seen: 1, talk: { internet: false, n: 1, only: { kind: 'router', title: 'Router', self: false } } },
  camera: { kind: 'camera', vendor: 'Acme', guest: false, net: 'Cameras', first_seen: 1, talk: { internet: true, n: 0, only: null } },
  phone: { kind: 'phone', vendor: null, guest: false, net: null, first_seen: 1, talk: { internet: true, n: 3, only: null } },
  nas: { kind: 'nas', vendor: null, guest: false, net: 'Home', first_seen: 1, talk: { internet: false, n: 1, only: { kind: 'computer', title: 'Studio', self: false } } },
  unknown: { kind: 'unknown', vendor: null, guest: false, net: null, first_seen: 1, talk: null },
};
const out = {};
for (const lang of ['en', 'de', 'es', 'fr', 'it', 'nl']) {
  const d = JSON.parse(fs.readFileSync(path.join(root, 'i18n', lang + '.json'), 'utf8'));
  const t = (k, v) => { if (d[k] == null) throw new Error('missing ' + k); return Text.fill(d[k], v, lang); };
  out[lang] = {};
  for (const [name, s] of Object.entries(cases)) out[lang][name] = S.summaryText(s, { t, date: () => '3 Dec' });
}
// The browser branch: no `module`, the app object is window.Lanloom. A script that fails to load would lose the sentence silently.
const vm = require('vm');
const window = { Lanloom: { h: (tag, attrs, text) => ({ tag, attrs, text }), t: k => k, locale: () => 'en' } };
vm.runInNewContext(fs.readFileSync(path.join(root, 'web', 'js', 'steckbrief.js'), 'utf8'), { window });
if (typeof window.Lanloom.cardSummary !== 'function') throw new Error('cardSummary is not set in the browser');
const card = window.Lanloom.cardSummary(cases.printer);
if (card.attrs.class !== 'detail__summary' || !card.text.endsWith('.')) throw new Error('unexpected card line');
console.log(JSON.stringify(out));
