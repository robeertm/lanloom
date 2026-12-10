/* Lanloom — "My phone" (XM1): one press asks the browser for the place of the device and sends it ONCE to POST /api/cellmap/phone, which
   works out the masts around and the probable sector as an ESTIMATE and forgets the place at once. Nothing is stored, nothing is written to
   a log, the place is never put on the page. Only for administrators, only after the switch on the map, only on a secure page.
   This page is the one document whose permissions policy allows geolocation (set per path in lanloom/main.py). */
(function () {
  'use strict';
  const root = document.getElementById('cp');
  const LANGS = ['en', 'de', 'fr', 'es', 'nl', 'it'];
  let strings = {};
  const get = k => { try { return localStorage.getItem(k); } catch (e) { return null; } };
  const t = (key, vars) => String(strings[key] || key).replace(/\{(\w+)\}/g, (m, n) => (vars && vars[n] != null ? vars[n] : m));
  const el = (tag, attrs, ...kids) => {
    const n = document.createElement(tag);
    Object.entries(attrs || {}).forEach(([k, v]) => { if (k === 'class') n.className = v; else if (k.startsWith('on')) n.addEventListener(k.slice(2), v); else if (v !== false && v != null) n.setAttribute(k, v === true ? '' : v); });
    kids.forEach(k => { if (k != null) n.append(k); });
    return n;
  };
  const dist = m => (m >= 1000 ? (Math.round(m / 100) / 10) + ' km' : m + ' m');
  const id = new URLSearchParams(location.search).get('id') || '';

  async function loadStrings() {
    let lang = get('ll-lang');
    if (!LANGS.includes(lang)) lang = (navigator.language || 'en').toLowerCase().split('-')[0];
    if (!LANGS.includes(lang)) lang = 'en';
    document.documentElement.lang = lang;
    const th = get('ll-theme');
    if (th === 'dark' || th === 'light') document.documentElement.dataset.theme = th;
    try { const r = await fetch('api/i18n/' + lang, { credentials: 'same-origin' }); if (r.ok) strings = await r.json(); } catch (e) { /* the keys show instead */ }
  }

  async function ask(body) {
    const r = await fetch('api/cellmap/phone', { method: 'POST', credentials: 'same-origin', cache: 'no-store',
      headers: { 'Content-Type': 'application/json', 'X-Lanloom': '1' }, body: JSON.stringify(body) });
    let d = {};
    try { d = await r.json(); } catch (e) { /* no body */ }
    if (!r.ok) { const err = new Error(d.error || ('HTTP ' + r.status)); err.status = r.status; err.key = d.error; throw err; }
    return d;
  }

  function show(d, out) {
    const rows = [];
    if (d.likely) {
      rows.push(el('div', { class: 'cp-box' }, el('strong', {}, t('cmap.phone.estimate')), el('p', {},
        d.likely.basis === 'wedge' ? t('cmap.phone.likely', { mast: d.masts.find(m => m.key === d.likely.key).enb, sector: d.likely.sector, dist: dist(d.likely.distance_m) })
          : t('cmap.phone.nearest', { mast: d.masts.find(m => m.key === d.likely.key).enb, dist: dist(d.likely.distance_m) }))));
    } else rows.push(el('p', { class: 'cp-box cp-box--warn' }, t('cmap.phone.none', { r: Math.round((d.radius_m || 6000) / 1000) })));
    if (d.from_input) rows.push(el('p', { class: 'cp-box' }, d.from_input.known ? t('cmap.phone.field', { mast: d.from_input.enb, sector: d.from_input.sector != null ? d.from_input.sector : '–' }) : t('cmap.phone.field_unknown', { mast: d.from_input.enb })));
    rows.push(el('ul', { class: 'cp-list' }, d.masts.map(m => {
      const best = m.sectors.slice().sort((a, b) => a.deviation - b.deviation)[0];
      return el('li', {}, el('strong', {}, t('cmap.phone.row', { mast: m.enb != null ? m.enb : t('cmap.car.site'), dist: dist(m.distance_m), dir: Math.round(m.bearing) })),
        best ? el('span', { class: 'cp-tag' + (best.state === 'inside' ? ' cp-tag--in' : '') }, t('cmap.phone.sector.' + best.state, { n: best.id })) : null);
    })));
    rows.push(el('p', { class: 'cp-muted' }, t('cmap.phone.nothing_kept')));
    out.replaceChildren(...rows);
  }

  function page() {
    const out = el('div', { role: 'status', 'aria-live': 'polite' });
    const eci = el('input', { type: 'number', inputmode: 'numeric', min: '0', step: '1', 'aria-label': t('cmap.phone.eci') });
    const go = el('button', { type: 'button', class: 'cp-btn cp-btn--primary' }, t('cmap.phone.use'));
    const secure = window.isSecureContext && 'geolocation' in navigator;
    if (!secure) go.disabled = true;
    go.addEventListener('click', () => {
      go.disabled = true;
      out.replaceChildren(el('p', { class: 'cp-muted' }, t('cmap.phone.working')));
      navigator.geolocation.getCurrentPosition(async pos => {
        const body = { id, lat: pos.coords.latitude, lon: pos.coords.longitude };
        const v = String(eci.value || '').trim();
        if (v !== '') body.eci = Number(v);
        try { show(await ask(body), out); }
        catch (e) { out.replaceChildren(el('p', { class: 'cp-box cp-box--warn' }, e.status === 401 || e.status === 403 ? t('cmap.phone.signin') : t(e.key && /^cmap\.|^cell\./.test(e.key) ? e.key : 'cmap.err.failed'))); }
        body.lat = body.lon = null;                 // the place is gone from this page as soon as it was used
        go.disabled = false;
      }, () => { out.replaceChildren(el('p', { class: 'cp-box cp-box--warn' }, t('cmap.phone.denied'))); go.disabled = false; },
      { enableHighAccuracy: false, timeout: 15000, maximumAge: 0 });
    });
    root.replaceChildren(...[el('h1', {}, t('cmap.phone.title')), el('p', { class: 'cp-muted' }, t('cmap.phone.page_hint')),
      secure ? null : el('p', { class: 'cp-box cp-box--warn' }, t('cmap.phone.insecure')),
      el('label', { class: 'cp-field' }, el('span', { class: 'cp-muted' }, t('cmap.phone.eci')), eci), go, out,
      el('a', { class: 'cp-btn', href: './#controlroom' }, t('cmap.phone.back'))].filter(Boolean));
  }
  loadStrings().then(page);
})();
