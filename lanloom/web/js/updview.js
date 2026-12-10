/* Lanloom — what the update dialog shows: the release notes as calm text and the progress of the update as a list of stages.
   Runs in the page and under Node (tests). No dependencies; nothing here reads or writes the network or the page.

   Release notes (parseNotes, renderNotes): the notes come from the release feed, so they are foreign text. They are cut into
   headings, paragraphs and bullet lists and drawn only with element calls and text nodes (never as markup): a "<script>" in a note is
   shown as the letters it is. Markdown marks are removed (bold, code, links become their text). The length is limited.

   Stages (updateSteps): the sidecar reports its stage in status.json ("state": pulling, selftest, probe, backup, swap, health, then
   done / rolled_back / failed; "step": "verify" while the signature is checked; "stage": the last stage entered, which stays when a run
   ends). The list follows the real order of the run and invents nothing: the signature check is listed only when it is part of this
   run, the renewal of the updater only when the updater can renew itself and its record (renew.json) names this version.

   Stable API: parseNotes(text, limits), renderNotes(h, t, blocks), updateSteps(u, status, version, opts), renderSteps(h, t, steps) */
(function (root, factory) {
  const F = factory();
  if (typeof module === 'object' && module.exports) module.exports = F;
  else { root.Lanloom = root.Lanloom || {}; root.Lanloom.UpdView = F; }
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  const LIMITS = { chars: 8000, items: 40, blocks: 24, line: 320 };
  const HEADINGS = { added: 1, fixed: 1, changed: 1, security: 1, removed: 1, deprecated: 1 };
  const TERMINAL = ['idle', 'done', 'rolled_back', 'failed'];
  const ORDER = ['verify', 'pull', 'selftest', 'probe', 'backup', 'swap', 'health', 'renew'];

  // one line of text without Markdown marks; "<b>" and "&amp;" stay as they are (they are drawn as text)
  function plain(line) {
    return String(line == null ? '' : line)
      .replace(/!\[([^\]]*)\]\([^)]*\)/g, '$1')            // image: its alternative text
      .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')            // link: its words, the address is dropped
      .replace(/\[([^\]]+)\]\[[^\]]*\]/g, '$1')
      .replace(/(\*\*|__)(.+?)\1/g, '$2')
      .replace(/`+([^`]+)`+/g, '$1')
      .replace(/(^|[\s(])\*([^*\s][^*]*?)\*(?=$|[\s).,;:!?])/g, '$1$2')
      .replace(/~~(.+?)~~/g, '$1')
      .replace(/\s+/g, ' ').trim();
  }

  function clip(text, n) {
    const chars = Array.from(text);
    return chars.length > n ? chars.slice(0, n - 1).join('').replace(/\s+$/, '') + '…' : text;
  }

  /* the notes as blocks: {type: 'h', text, key}, {type: 'p', text}, {type: 'ul', items: [text, ...]}.
     "key" names a heading the page has a translation for (Added, Fixed, ...). */
  function parseNotes(text, limits) {
    const lim = Object.assign({}, LIMITS, limits || {});
    const src = String(text == null ? '' : text).replace(/\r\n?/g, '\n');
    const all = Array.from(src);
    const lines = all.slice(0, lim.chars).join('').split('\n');
    const blocks = [];
    let para = [];
    let list = null;
    let items = 0;
    let cut = all.length > lim.chars;
    const flushPara = () => { if (para.length) { blocks.push({ type: 'p', text: clip(plain(para.join(' ')), lim.line * 3) }); para = []; } };
    const flushList = () => { list = null; };
    for (const raw of lines) {
      if (blocks.length >= lim.blocks) { cut = true; break; }
      const line = raw.replace(/\s+$/, '');
      let m;
      if (!line.trim() || /^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(line) || /^\s*(```|~~~)/.test(line)) { flushPara(); flushList(); continue; }
      if ((m = /^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$/.exec(line))) {
        flushPara(); flushList();
        const label = plain(m[1]);
        if (label) blocks.push({ type: 'h', text: clip(label, lim.line), key: HEADINGS[label.toLowerCase()] ? label.toLowerCase() : null });
        continue;
      }
      if ((m = /^\s*(?:[-*+]|\d{1,3}[.)])\s+(.*)$/.exec(line))) {
        flushPara();
        if (items >= lim.items) { cut = true; break; }
        if (!list) { list = { type: 'ul', items: [] }; blocks.push(list); }
        const item = plain(m[1]);
        if (item) { list.items.push(clip(item, lim.line)); items++; }
        continue;
      }
      if (list && list.items.length && /^\s{2,}\S/.test(line)) { list.items[list.items.length - 1] = clip(list.items[list.items.length - 1] + ' ' + plain(line), lim.line); continue; }   // a wrapped bullet
      flushList();
      para.push(line.trim());
    }
    flushPara();
    if (cut) blocks.push({ type: 'more' });
    return blocks.filter(b => b.type !== 'ul' || b.items.length);
  }

  // h(tag, attrs, ...children) is the page's element builder (a stand-in under Node); text goes in as strings, which it turns into text nodes
  function renderNotes(h, t, blocks) {
    return blocks.map(b => {
      if (b.type === 'h') return h('h4', { class: 'release-notes__h' }, b.key ? t('update.notes.h.' + b.key) : b.text);
      if (b.type === 'ul') return h('ul', { class: 'release-notes__list' }, b.items.map(x => h('li', {}, x)));
      if (b.type === 'more') return h('p', { class: 'release-notes__more', 'aria-hidden': 'true' }, '…');
      return h('p', {}, b.text);
    });
  }

  function older(a, b) {
    const va = /^v?(\d+)\.(\d+)\.(\d+)$/.exec(String(a || '').trim()), vb = /^v?(\d+)\.(\d+)\.(\d+)$/.exec(String(b || '').trim());
    if (!va || !vb) return false;
    for (let i = 1; i <= 3; i++) if (+va[i] !== +vb[i]) return +va[i] < +vb[i];
    return false;
  }

  // which stage of the list a state of the sidecar belongs to ("pulling" is the signature check first, then the download)
  function stageOf(name, st, signatureExpected) {
    if (name === 'pulling') return st.step === 'verify' || (signatureExpected && !st.signature) ? 'verify' : 'pull';
    return ORDER.indexOf(name) >= 0 ? name : null;
  }

  /* [{id, state}] with state todo | run | done | fail, in the order of the real run.
     u: the page's update info (/api/update), status: u.status of the same answer, version: the one being installed,
     opts.renewGone: the renewal record did not turn up in time, so the renewal is not listed; opts.pending: the request is written
     and the sidecar has not taken it yet (every stage waits). null: nothing to show. */
  function updateSteps(u, status, version, opts) {
    const st = status || {};
    const side = u || {};
    const sig = side.signature || {};
    const ownSig = st.signature || null;
    const signatureExpected = ownSig ? !!ownSig.verified : !!(sig.supported && sig.enforced);
    const running = TERMINAL.indexOf(st.state) < 0;
    const installed = !!(side.current && version && side.current === version) || st.state === 'done';
    const rec = side.renew && side.renew.to === version ? side.renew : null;
    // the updater renews itself only when it is older than the version that is installed; a record that says "skipped" lists nothing
    const renews = !!(side.sidecar_renews && (rec ? rec.state !== 'skipped' : !(opts && opts.renewGone) && older(side.sidecar_version, version)));
    const ids = ORDER.filter(id => (id === 'verify' ? signatureExpected : id === 'renew' ? renews : true));
    const out = ids.map(id => ({ id, state: 'todo' }));
    const set = (upTo, state) => { out.forEach((s, i) => { if (i < upTo) s.state = 'done'; else if (i === upTo) s.state = state; }); };
    if (installed) {
      out.forEach(s => { s.state = s.id === 'renew' ? 'todo' : 'done'; });
      if (renews) {
        const r = out[out.length - 1];
        r.state = !rec || rec.state === 'renewing' ? 'run' : rec.state === 'done' ? 'done' : 'fail';
      }
      return out;
    }
    const name = running ? st.state : st.stage;
    const id = name ? stageOf(name, st, signatureExpected) : null;
    const at = id ? ids.indexOf(id) : -1;
    if (at < 0) return (running && st.state !== 'idle') || (opts && opts.pending) ? out : null;            // no stage known: a failed run of an older updater shows its message only
    if (running) set(at, 'run');
    else set(at, 'fail');
    return out;
  }

  // the list as elements: the mark is drawn by the stylesheet (data-state), the state is also said in words for a screen reader
  function renderSteps(h, t, steps) {
    return steps.map(s => h('li', { class: 'upd-step', 'data-state': s.state },
      h('span', { class: 'upd-step__mark', 'aria-hidden': 'true' }),
      h('span', { class: 'upd-step__text' }, t('update.step.' + s.id)),
      h('span', { class: 'sr-only' }, ' – ' + t('update.step.state.' + s.state))));
  }

  return { parseNotes, renderNotes, updateSteps, renderSteps, plain, LIMITS, TERMINAL, ORDER };
});
