/* Lanloom — the opt-in map under the cellular card (M3).

   Nothing here runs until an administrator opens the part and supplies something of their own: a tile file (PMTiles, vector base map) and/or a
   local copy of a public cell database (CSV files in the data folder, or one download with the administrator's own token). Lanloom ships no map
   data and no cell data. The map library (vendor/maplibre), the PMTiles reader (vendor/pmtiles), fonts and symbols (vendor/map) are files of
   this app: nothing is fetched from a map service; the tile file is read in small pieces from Lanloom itself (HTTP range requests).

   LL.cellmapPart(card)   the part for one modem card; administrators only (the server refuses every route to anybody else).

   The router's own place is never stored: it is drawn from the mast's place in the cell list and the bearing and distance typed in for the sketch.
   The attribution of the map file is the text it carries itself, shown as plain text; the licence of the cell data is always shown beside the map. */
(function () {
  'use strict';
  const LL = window.Lanloom;
  const { h, t, api } = LL;
  const ui = { open: {}, setup: {}, token: '', mcc: {}, fix: {} };
  const maps = new Map();            // card id -> { map, el, kind }
  let libPromise = null;

  const abs = path => new URL(LL.url(path), location.href).href;
  const GLYPHS = () => abs('/vendor/map/fonts/') + '{fontstack}/{range}.pbf';          // the braces must stay as they are (a URL object would escape them)
  const cssVar = name => (getComputedStyle(document.documentElement).getPropertyValue(name) || '').trim() || 'gray';     // the colours come from the palette tokens only
  const webgl2 = () => { try { return !!document.createElement('canvas').getContext('webgl2'); } catch (e) { return false; } };

  // ------------------------------------------------------------------ library (loaded only when the map is opened)
  function addScript(src) {
    return new Promise((ok, fail) => {
      if (window.pmtiles) return ok();
      const s = document.createElement('script');
      s.src = src; s.onload = () => ok(); s.onerror = () => fail(new Error('script'));
      document.head.appendChild(s);
    });
  }
  function addStyle(href) {
    if (document.querySelector('link[data-cellmap-css]')) return;
    const l = document.createElement('link');
    l.rel = 'stylesheet'; l.href = href; l.dataset.cellmapCss = '1';
    document.head.appendChild(l);
  }
  function library() {
    if (!libPromise) {
      libPromise = Promise.all([import(abs('/vendor/maplibre/maplibre-gl.js')), addScript(abs('/vendor/pmtiles/pmtiles.js'))]).then(([mod]) => {
        const M = mod.default && mod.default.Map ? mod.default : mod;
        M.setWorkerUrl(abs('/vendor/maplibre/maplibre-gl-worker.js'));
        M.addProtocol('pmtiles', new window.pmtiles.Protocol().tile);
        addStyle(abs('/vendor/maplibre/maplibre-gl.css'));
        return M;
      }).catch(e => { libPromise = null; throw e; });
    }
    return libPromise;
  }
  const styleCache = {};
  async function baseStyle(tiles, dark) {
    const base = {
      version: 8, glyphs: GLYPHS(), sources: {},
      layers: [{ id: 'cm-bg', type: 'background', paint: { 'background-color': cssVar('--ll-surface-2') } }],
    };
    if (!tiles) return base;
    const name = dark ? 'dark' : 'light';
    if (!styleCache[name]) {
      const r = await fetch(LL.url('/vendor/map/style-' + name + '.json'), { credentials: 'same-origin' });
      if (!r.ok) throw new Error('style');
      styleCache[name] = await r.json();
    }
    const s = JSON.parse(JSON.stringify(styleCache[name]));
    s.glyphs = GLYPHS();
    s.sprite = abs('/vendor/map/sprites/' + name);
    Object.values(s.sources).forEach(q => { q.url = 'pmtiles://' + abs('/api/cellmap/tiles.pmtiles'); });
    return s;
  }

  // ------------------------------------------------------------------ overlay (masts, serving range, router)
  const EARTH = 6371008.8;
  function dest(lat, lon, bearing, d) {
    const r = Math.PI / 180, dd = d / EARTH, b = bearing * r, p1 = lat * r, l1 = lon * r;
    const p2 = Math.asin(Math.sin(p1) * Math.cos(dd) + Math.cos(p1) * Math.sin(dd) * Math.cos(b));
    const l2 = l1 + Math.atan2(Math.sin(b) * Math.sin(dd) * Math.cos(p1), Math.cos(dd) - Math.sin(p1) * Math.sin(p2));
    return [((l2 / r + 540) % 360) - 180, p2 / r];
  }
  const circle = (lat, lon, m) => ({ type: 'Feature', properties: {}, geometry: { type: 'Polygon', coordinates: [Array.from({ length: 49 }, (_, i) => dest(lat, lon, i * 7.5, m))] } });
  const MAX_WEDGE_MASTS = 8;         // wedges of the nearest masts only: more is a thicket, not a picture
  function wedgePolygon(site, w, reach) {
    const half = w.opening / 2, steps = Math.max(3, Math.ceil(w.opening / 6)), pts = [[site.lon, site.lat]];
    for (let i = 0; i <= steps; i++) pts.push(dest(site.lat, site.lon, w.azimuth - half + (w.opening * i) / steps, reach));
    pts.push([site.lon, site.lat]);
    return pts;
  }
  const isServingWedge = (view, site, w) => !!(site.serving && view.serving && view.serving.sector != null && w.id === view.serving.sector);
  function overlayData(view) {
    const sites = (view.sites || []).map(s => ({ type: 'Feature', properties: { serving: !!s.serving, label: s.serving ? t('cmap.legend.serving') : '' }, geometry: { type: 'Point', coordinates: [s.lon, s.lat] } }));
    const extra = [];
    if (view.router) extra.push({ type: 'Feature', properties: { label: t('cmap.legend.router') }, geometry: { type: 'Point', coordinates: [view.router.lon, view.router.lat] } });
    const link = view.router && view.serving ? [{ type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: [[view.router.lon, view.router.lat], [view.serving.lon, view.serving.lat]] } }] : [];
    const range = view.serving && view.serving.range_m ? [circle(view.serving.lat, view.serving.lon, Math.max(200, view.serving.range_m))] : [];
    const wedges = [];
    (view.sites || []).filter(s => s.wedges && s.wedges.length).slice(0, MAX_WEDGE_MASTS).forEach(s => s.wedges.forEach(w => {
      const on = isServingWedge(view, s, w);
      wedges.push({ type: 'Feature', properties: { active: on, quality: w.quality, serving: !!s.serving },
        geometry: { type: 'Polygon', coordinates: [wedgePolygon(s, w, on || s.serving ? w.reach_m : Math.min(w.reach_m, 1500))] } });
    }));
    const bySite = {};
    (view.sites || []).forEach(s => { bySite[s.key] = s; });
    const from = view.router || view.serving;
    const cars = [];
    (view.carriers || []).filter(c => c.kind === 'other' && bySite[c.site] && from).forEach(c => cars.push({ type: 'Feature', properties: { label: c.band || '' },
      geometry: { type: 'LineString', coordinates: [[from.lon, from.lat], [bySite[c.site].lon, bySite[c.site].lat]] } }));
    return { sites, router: extra, link, range, wedges, cars };
  }
  function addOverlay(map, view) {
    const d = overlayData(view), fc = features => ({ type: 'FeatureCollection', features });
    const accent = cssVar('--ll-accent'), mute = cssVar('--ll-text-2'), surface = cssVar('--ll-surface'), text = cssVar('--ll-text');
    const font = ['Noto Sans Medium'];
    [['cm-range', d.range], ['cm-wedges', d.wedges], ['cm-link', d.link], ['cm-cars', d.cars], ['cm-sites', d.sites], ['cm-router', d.router]].forEach(([id, f]) => {
      if (map.getSource(id)) map.getSource(id).setData(fc(f)); else map.addSource(id, { type: 'geojson', data: fc(f) });
    });
    const add = layer => { if (!map.getLayer(layer.id)) map.addLayer(layer); };
    add({ id: 'cm-range-fill', type: 'fill', source: 'cm-range', paint: { 'fill-color': accent, 'fill-opacity': 0.06 } });
    add({ id: 'cm-range-line', type: 'line', source: 'cm-range', paint: { 'line-color': accent, 'line-width': 1.2, 'line-dasharray': [3, 2] } });
    add({ id: 'cm-wedge-fill', type: 'fill', source: 'cm-wedges', paint: { 'fill-color': ['case', ['get', 'active'], accent, mute], 'fill-opacity': ['case', ['get', 'active'], 0.34, ['get', 'serving'], 0.14, 0.07] } });
    const wedgeLine = (id, filter, dash) => add({ id, type: 'line', source: 'cm-wedges', filter, paint: Object.assign({ 'line-color': ['case', ['get', 'active'], accent, mute],
      'line-width': ['case', ['get', 'active'], 2.2, 1.1] }, dash ? { 'line-dasharray': [2, 2] } : {}) });          // line-dasharray cannot depend on the data: two layers
    wedgeLine('cm-wedge-line', ['!=', ['get', 'quality'], 'estimated'], false);
    wedgeLine('cm-wedge-line-est', ['==', ['get', 'quality'], 'estimated'], true);
    add({ id: 'cm-link-line', type: 'line', source: 'cm-link', paint: { 'line-color': text, 'line-width': 1.6, 'line-dasharray': [2, 2] } });
    add({ id: 'cm-car-line', type: 'line', source: 'cm-cars', paint: { 'line-color': text, 'line-width': 1.3, 'line-dasharray': [1, 3] } });
    add({ id: 'cm-sites-dot', type: 'circle', source: 'cm-sites', paint: {
      'circle-radius': ['case', ['get', 'serving'], 8, 5.5], 'circle-color': ['case', ['get', 'serving'], accent, mute],
      'circle-stroke-color': surface, 'circle-stroke-width': 2 } });
    add({ id: 'cm-router-dot', type: 'circle', source: 'cm-router', paint: { 'circle-radius': 6.5, 'circle-color': text, 'circle-stroke-color': surface, 'circle-stroke-width': 2 } });
    [['cm-sites-label', 'cm-sites'], ['cm-router-label', 'cm-router']].forEach(([id, src]) => add({ id, type: 'symbol', source: src,
      layout: { 'text-field': ['get', 'label'], 'text-font': font, 'text-size': 12, 'text-offset': [0, 1.3], 'text-anchor': 'top', 'text-optional': true },
      paint: { 'text-color': text, 'text-halo-color': surface, 'text-halo-width': 1.6 } }));
    add({ id: 'cm-car-label', type: 'symbol', source: 'cm-cars', layout: { 'symbol-placement': 'line-center', 'text-field': ['get', 'label'], 'text-font': font, 'text-size': 11, 'text-optional': true },
      paint: { 'text-color': text, 'text-halo-color': surface, 'text-halo-width': 1.6 } });
  }
  function frame(map, view) {
    const pts = [];
    (view.sites || []).forEach(s => pts.push([s.lon, s.lat]));
    if (view.router) pts.push([view.router.lon, view.router.lat]);
    if (!pts.length) return;
    if (pts.length === 1) { map.jumpTo({ center: pts[0], zoom: 11 }); return; }
    let [w, s, e, n] = [180, 90, -180, -90];
    pts.forEach(([x, y]) => { w = Math.min(w, x); e = Math.max(e, x); s = Math.min(s, y); n = Math.max(n, y); });
    map.fitBounds([[w, s], [e, n]], { padding: 36, animate: false, maxZoom: 14 });
  }
  function destroy(id) {
    const m = maps.get(id);
    if (m) { try { m.ro && m.ro.disconnect(); m.map.remove(); } catch (e) { /* the page is gone */ } maps.delete(id); }
  }

  // ------------------------------------------------------------------ the same picture as a sketch (no map library, no WebGL 2)
  const SVGNS = 'http:' + '//www.w3.org/2000/svg';        // an XML namespace name, never fetched
  const svg = (tag, attrs, ...kids) => {
    const el = document.createElementNS(SVGNS, tag);
    Object.entries(attrs || {}).forEach(([k, v]) => { if (v != null) el.setAttribute(k, String(v)); });
    kids.forEach(k => { if (k != null) el.append(k); });
    return el;
  };
  function mapSketch(view) {
    const S = 320, c = S / 2, R = 140, MLAT = 111320;
    const centre = view.center || (view.sites && view.sites[0]);
    if (!centre) return null;
    const kx = Math.cos(centre.lat * Math.PI / 180) * MLAT;
    const raw = p => [(p.lon - centre.lon) * kx, -(p.lat - centre.lat) * MLAT];
    const pts = (view.sites || []).map(raw).concat(view.router ? [raw(view.router)] : []);
    const far = Math.max(1000, ...pts.map(([x, y]) => Math.hypot(x, y)));
    const scale = R / (far * 1.1);
    const at = p => { const [x, y] = raw(p); return [c + x * scale, c + y * scale]; };
    const fx = v => String(Math.round(v * 10) / 10);
    const kids = [svg('circle', { cx: c, cy: c, r: R, class: 'cm-sk-ring' }), svg('circle', { cx: c, cy: c, r: R / 2, class: 'cm-sk-ring' })];
    (view.sites || []).filter(s => s.wedges && s.wedges.length).slice(0, MAX_WEDGE_MASTS).forEach(s => s.wedges.forEach(w => {
      const on = isServingWedge(view, s, w), [px, py] = at(s), reach = (on || s.serving ? w.reach_m : Math.min(w.reach_m, 1500)) * scale;
      const a0 = (w.azimuth - w.opening / 2) * Math.PI / 180, a1 = (w.azimuth + w.opening / 2) * Math.PI / 180;
      const d = 'M' + fx(px) + ' ' + fx(py) + ' L' + fx(px + reach * Math.sin(a0)) + ' ' + fx(py - reach * Math.cos(a0)) + ' A' + fx(reach) + ' ' + fx(reach) + ' 0 ' + (w.opening > 180 ? 1 : 0) + ' 1 ' + fx(px + reach * Math.sin(a1)) + ' ' + fx(py - reach * Math.cos(a1)) + ' Z';
      kids.push(svg('path', { d, class: 'cm-sk-wedge cm-sk-wedge--' + w.quality + (on ? ' is-active' : s.serving ? ' is-serving' : '') }));
    }));
    const bySite = {};
    (view.sites || []).forEach(s => { bySite[s.key] = s; });
    const from = view.router || view.serving;
    (view.carriers || []).filter(x => x.kind === 'other' && bySite[x.site] && from).forEach(x => {
      const [x1, y1] = at(from), [x2, y2] = at(bySite[x.site]);
      kids.push(svg('line', { x1: fx(x1), y1: fx(y1), x2: fx(x2), y2: fx(y2), class: 'cm-sk-car' }));
    });
    if (view.router && view.serving) { const [x1, y1] = at(view.router), [x2, y2] = at(view.serving); kids.push(svg('line', { x1: fx(x1), y1: fx(y1), x2: fx(x2), y2: fx(y2), class: 'cm-sk-link' })); }
    (view.sites || []).slice().sort((a, b) => (a.serving ? 1 : 0) - (b.serving ? 1 : 0)).forEach(s => { const [px, py] = at(s); kids.push(svg('circle', { cx: fx(px), cy: fx(py), r: s.serving ? 6 : 4, class: 'cm-sk-mast' + (s.serving ? ' is-serving' : '') })); });
    if (view.router) { const [px, py] = at(view.router); kids.push(svg('rect', { x: fx(px - 4.5), y: fx(py - 4.5), width: 9, height: 9, rx: 2, class: 'cm-sk-router' })); }
    [['n', c, 12], ['e', S - 8, c + 4], ['s', c, S - 4], ['w', 8, c + 4]].forEach(([k, px, py]) => kids.push(Object.assign(svg('text', { x: px, y: py, 'text-anchor': 'middle', class: 'cm-sk-compass' }), { textContent: t('cell.compass.' + k) })));
    return h('div', { class: 'cm-sketch', dataset: { cmap: 'sketch' } }, svg('svg', { viewBox: '0 0 ' + S + ' ' + S, role: 'img', class: 'cm-sk', 'aria-label': t('cmap.aria', { n: (view.sites || []).length }) }, ...kids));
  }

  const TILE_ERR = /tile|pmtiles|range|fetch|load failed|network|404|416/i;
  async function draw(box, card, state, view) {
    destroy(card.id);
    const host = h('div', { class: 'cm-map', role: 'img', 'aria-label': t('cmap.aria', { n: (view.sites || []).length }), dataset: { cmap: 'map' } });
    const hint = h('p', { class: 'cm-hint', role: 'status', hidden: true, dataset: { cmap: 'hint' } }, t('cmap.tiles_missing'));
    const loading = h('p', { class: 'cm-loading muted', role: 'status', dataset: { cmap: 'loading' } }, t('cmap.loading'));       // the library's first load takes seconds on a phone
    host.append(loading);
    box.replaceChildren(hint, host);
    const fallback = (why) => { destroy(card.id); const sk = mapSketch(view); box.replaceChildren(...[h('p', { class: 'cm-hint', role: 'status' }, why), sk].filter(Boolean)); };
    let M;
    try { M = await library(); } catch (e) { fallback(t('cmap.sketch_lib')); return; }
    const dark = LL.effectiveTheme() === 'dark', tiles = !!(state.tiles && state.tiles.present);
    let style;
    try { style = await baseStyle(tiles, dark); } catch (e) { hint.hidden = !tiles; style = await baseStyle(false, dark); }
    if (!document.body.contains(host)) return;
    loading.remove();
    let map;
    try {
      map = new M.Map({ container: host, style, center: view.center ? [view.center.lon, view.center.lat] : [0, 0], zoom: view.center ? 10 : 1, minZoom: 0, maxZoom: Math.min(18, (state.tiles && state.tiles.maxzoom) || 18),
        attributionControl: false, dragRotate: false, maxPitch: 0, fadeDuration: 0, cooperativeGestures: true,
        locale: { 'NavigationControl.ZoomIn': t('cmap.ui.zoom_in'), 'NavigationControl.ZoomOut': t('cmap.ui.zoom_out'),
          'CooperativeGesturesHandler.WindowsHelpText': t('cmap.ui.gesture_win'), 'CooperativeGesturesHandler.MacHelpText': t('cmap.ui.gesture_mac'),
          'CooperativeGesturesHandler.MobileHelpText': t('cmap.ui.gesture_touch') } });
    } catch (e) { fallback(t('cmap.nowebgl')); return; }          // the browser has WebGL 2 but cannot start the map: the same data as a sketch
    map.touchZoomRotate.disableRotation();
    map.addControl(new M.NavigationControl({ showCompass: false }), 'top-right');
    const entry = { map, el: host, dark, tiles };
    maps.set(card.id, entry);
    map.on('error', ev => {                                                   // a missing tile or glyph never shows as an error page or a silent hole: a note above the map, masts and sectors stay
      const msg = String((ev && ev.error && ev.error.message) || 'error');
      host.dataset.error = msg.slice(0, 160);
      if (tiles && (ev && (ev.tile || ev.sourceId) || TILE_ERR.test(msg))) hint.hidden = false;
    });
    map.once('load', () => { addOverlay(map, view); frame(map, view); host.dataset.ready = '1'; });
    entry.ro = typeof ResizeObserver === 'function' ? new ResizeObserver(() => map.resize()) : null;
    if (entry.ro) entry.ro.observe(host);
  }

  // ------------------------------------------------------------------ setup (tile file, cell list, token)
  function upload(file, onProgress) {
    return new Promise((ok, fail) => {
      const x = new XMLHttpRequest();
      x.open('PUT', LL.url('/api/cellmap/tiles'));
      x.setRequestHeader('X-Lanloom', '1');
      x.setRequestHeader('Content-Type', 'application/octet-stream');
      const site = LL.pageSite && LL.pageSite();
      if (site) x.setRequestHeader('X-Lanloom-Site', site);
      x.withCredentials = true;
      x.upload.onprogress = ev => { if (ev.lengthComputable) onProgress(ev.loaded / ev.total); };
      x.onload = () => {
        let d = {};
        try { d = JSON.parse(x.responseText); } catch (e) { /* no body */ }
        if (x.status >= 200 && x.status < 300) ok(d); else { const err = new Error(d.error || ('HTTP ' + x.status)); err.key = d.error; fail(err); }
      };
      x.onerror = () => fail(new Error('network'));
      x.send(file);
    });
  }
  const jobText = job => {
    if (!job || job.state === 'idle') return '';
    if (job.state === 'error') return t(job.error || 'cmap.err.failed');
    if (job.state === 'done') return t('cmap.job.done', { n: LL.fmtNum(job.rows || 0, 0) });
    if (job.state === 'downloading') return t('cmap.job.downloading', { v: job.bytes ? LL.fmtBytes(job.bytes) : '…' });
    return t('cmap.job.importing', { n: LL.fmtNum(job.rows || 0, 0) });
  };

  function setup(card, state, refresh) {
    const id = card.id, msg = h('div', { class: 'msg', role: 'alert' });
    const fail = e => LL.msg(msg, e && e.key && /^cmap\./.test(e.key) ? t(e.key) : LL.errText(e), 'error');
    const tiles = state.tiles || {}, cells = state.cells || {}, job = state.job || {};
    const busy = job.state === 'downloading' || job.state === 'importing';

    // tile file
    const bar = h('progress', { class: 'cm-progress', max: '1', value: '0', hidden: true });
    const file = h('input', { type: 'file', class: 'cm-file', accept: '.pmtiles', 'aria-label': t('cmap.tiles.choose') });
    file.addEventListener('change', async () => {
      const f = file.files && file.files[0];
      if (!f) return;
      bar.hidden = false; bar.value = 0; file.disabled = true;
      try { await upload(f, p => { bar.value = p; }); LL.msg(msg, t('cmap.tiles.saved'), 'ok'); refresh(); } catch (e) { fail(e); bar.hidden = true; file.disabled = false; }
    });
    const tilesInfo = tiles.present
      ? h('p', { class: 'cl-hint' }, t('cmap.tiles.have', { size: LL.fmtBytes(tiles.bytes), date: tiles.stand, zoom: tiles.maxzoom }))
      : h('p', { class: 'cl-hint muted' }, tiles.broken ? t('cmap.tiles.broken') : t('cmap.tiles.none'));
    const tilesBox = h('div', { class: 'cm-set' }, h('h5', {}, t('cmap.tiles.title')), tilesInfo, h('p', { class: 'cl-hint muted' }, t('cmap.tiles.how')),
      h('div', { class: 'btn-row' }, file, tiles.present ? h('button', { type: 'button', class: 'btn btn--ghost btn--sm', onclick: async () => {
        try { await api('/api/cellmap/tiles', { method: 'DELETE' }); refresh(); } catch (e) { fail(e); } } }, t('cmap.tiles.remove')) : null), bar);

    // cell list
    const token = h('input', { class: 'input', type: 'password', autocomplete: 'off', spellcheck: 'false', placeholder: state.token ? t('cmap.token.stored') : '', 'aria-label': t('cmap.token.label') });
    const mcc = h('input', { class: 'input', type: 'text', inputmode: 'numeric', maxlength: '3', pattern: '[0-9]{3}', value: ui.mcc[id] || '', 'aria-label': t('cmap.mcc.label') });
    mcc.addEventListener('input', () => { ui.mcc[id] = mcc.value; });
    const act = (label, fn, o) => h('button', { type: 'button', class: 'btn btn--sm' + (o && o.kind ? ' btn--' + o.kind : ''), disabled: (o && o.off) !== undefined ? o.off : busy,
      onclick: async () => { try { await fn(); refresh(); } catch (e) { fail(e); } } }, label);
    const cellsInfo = cells.demo ? h('p', { class: 'cl-hint' }, t('cmap.cells.demo'))
      : cells.present ? h('p', { class: 'cl-hint' }, t('cmap.cells.have', { n: LL.fmtNum(cells.rows || 0, 0), date: cells.built }))
        : h('p', { class: 'cl-hint muted' }, cells.files ? t('cmap.cells.files', { n: cells.files }) : t('cmap.cells.none'));
    const jobLine = jobText(job) ? h('p', { class: 'cl-hint cm-job' + (job.state === 'error' ? ' is-error' : ''), role: 'status' }, jobText(job)) : null;
    const cellsBox = h('div', { class: 'cm-set' }, h('h5', {}, t('cmap.cells.title')), cellsInfo, h('p', { class: 'cl-hint muted' }, t('cmap.cells.how')),
      cells.demo ? null : h('div', { class: 'cm-grid' },
        LL.field(t('cmap.token.label'), token, t('cmap.token.hint')),
        LL.field(t('cmap.mcc.label'), mcc, t('cmap.mcc.hint'))),
      cells.demo ? null : h('div', { class: 'btn-row' },
        act(t('cmap.token.save'), async () => {
          if (!token.value.trim()) throw Object.assign(new Error('x'), { key: 'cmap.err.token_form' });
          await api('/api/cellmap/token', { method: 'PUT', body: { token: token.value.trim() } }); token.value = '';
        }),
        state.token ? act(t('cmap.token.forget'), () => api('/api/cellmap/token', { method: 'DELETE' }), { kind: 'ghost' }) : null,
        act(t('cmap.cells.download'), () => api('/api/cellmap/cells/download', { method: 'POST', body: { mcc: mcc.value.trim() } }), { off: busy || !state.token, kind: 'primary' }),
        act(t('cmap.cells.import'), () => api('/api/cellmap/cells/import', { method: 'POST', body: {} }), { off: busy || !cells.files }),
        cells.present ? act(t('cmap.cells.remove'), () => api('/api/cellmap/cells', { method: 'DELETE' }), { kind: 'ghost' }) : null),
      jobLine);
    return h('details', { class: 'cl-sub cm-setup', open: !!ui.setup[id], ontoggle: ev => { ui.setup[id] = ev.target.open; } },
      h('summary', {}, t('cmap.setup')), h('div', { class: 'cl-form__body' }, tilesBox, cellsBox, msg));
  }

  function attribution(state, view) {
    const parts = [];
    const tiles = state.tiles || {};
    parts.push(tiles.present ? (tiles.attribution || t('cmap.attr.file')) : t('cmap.attr.plain'));
    if (view.sites && view.sites.length) parts.push(view.demo ? t('cmap.attr.demo') : t('cmap.attr.cells', { licence: view.licence || 'CC BY-SA 4.0' }));
    return h('p', { class: 'cm-attr muted', dataset: { cmap: 'attribution' } }, parts.join(' · '));
  }
  function legend(view) {
    const item = (cls, text) => h('li', {}, h('i', { class: 'cm-key ' + cls, 'aria-hidden': 'true' }), text);
    const hasWedges = (view.sites || []).some(s => s.wedges && s.wedges.length);
    return h('ul', { class: 'cm-legend' }, item('cm-key--serving', t('cmap.legend.serving')), item('cm-key--mast', t('cmap.legend.mast')),
      view.router ? item('cm-key--router', t('cmap.legend.router_est')) : null, view.serving && view.serving.range_m ? item('cm-key--range', t('cmap.legend.range')) : null,
      hasWedges ? item('cm-key--wedge-on', t('cmap.legend.wedge_serving')) : null, hasWedges ? item('cm-key--wedge', t('cmap.legend.wedge')) : null,
      (view.carriers || []).some(c => c.kind === 'other') ? item('cm-key--car', t('cmap.legend.carrier')) : null);
  }
  const q = quality => h('span', { class: 'chip cm-q cm-q--' + quality }, t('cmap.q.' + quality));
  const dist = m => (m >= 1000 ? LL.fmtNum(m / 1000, m >= 10000 ? 0 : 1) + ' km' : LL.fmtNum(m, 0) + ' m');
  function facts(view) {
    const out = [];
    const site = (view.sites || []).find(s => s.serving);
    if (site && site.wedges && site.wedges.length) {
      out.push(h('div', { class: 'cm-fact', dataset: { cmap: 'sectors' } }, h('h5', {}, t('cmap.sectors.title', { mast: site.enb })),
        h('ul', { class: 'cm-rows' }, site.wedges.map(w => h('li', { class: 'cm-row' + (view.serving && w.id === view.serving.sector ? ' is-active' : '') },
          h('strong', {}, t('cmap.wedge.label', { n: w.id })), h('span', { class: 'muted mono' }, t('cmap.wedge.facts', { az: LL.fmtNum(w.azimuth, 0), open: LL.fmtNum(w.opening, 0), reach: dist(w.reach_m) })),
          q(w.quality), view.serving && w.id === view.serving.sector ? h('span', { class: 'chip chip--accent' }, t('cmap.wedge.serving')) : null))),
        h('p', { class: 'cl-hint muted' }, t('cmap.sectors.note', { pos: t('cmap.q.' + site.pos_quality) }))));
    }
    if (view.router_wedge) {
      const rw = view.router_wedge;
      out.push(h('p', { class: 'cm-fact cm-rw cm-rw--' + rw.state, role: 'status', dataset: { cmap: 'router-wedge' } }, t('cmap.rw.' + rw.state, { dev: LL.fmtNum(rw.deviation, 0) }), ' ', h('span', { class: 'muted' }, t('cmap.rw.note'))));
    }
    const cars = view.carriers || [];
    if (cars.length) {
      const bySite = {};
      (view.sites || []).forEach(s => { bySite[s.key] = s; });
      out.push(h('div', { class: 'cm-fact', dataset: { cmap: 'carriers' } }, h('h5', {}, t('cmap.car.title')),
        h('ul', { class: 'cm-rows' }, cars.map(c => {
          let where;
          if (c.kind === 'same') where = t('cmap.car.same') + (c.sector != null ? ' · ' + t('cmap.wedge.label', { n: c.sector }) : '');
          else if (c.kind === 'other') where = t('cmap.car.other', { mast: bySite[c.site] && bySite[c.site].enb != null ? bySite[c.site].enb : t('cmap.car.site') }) + (c.sector != null ? ' · ' + t('cmap.wedge.label', { n: c.sector }) : '') + (c.distance_m != null ? ' · ' + dist(c.distance_m) : '');
          else where = t('cmap.car.unknown');
          return h('li', { class: 'cm-row' }, h('strong', {}, (c.role ? t('cell.role.' + c.role) + ' ' : '') + (c.band || '')), h('span', { class: 'muted' }, where),
            c.quality ? h('span', { class: 'chip chip--muted cm-q cm-cq--' + c.quality }, t('cmap.car.q.' + c.quality)) : null);
        }))));
    }
    return out;
  }

  // ------------------------------------------------------------------ corrections (administrators) and the phone switch
  function corrections(card, state, view, refresh) {
    const id = card.id, msg = h('div', { class: 'msg', role: 'alert' });
    const fail = e => LL.msg(msg, e && e.key && /^cmap\./.test(e.key) ? t(e.key) : LL.errText(e), 'error');
    const serving = view.serving && view.serving.key && /^enb:/.test(view.serving.key) ? view.serving.key.slice(4) : '';
    const draft = ui.fix[id] = ui.fix[id] || { enb: serving };
    const num = (key, label, attrs) => {
      const inp = h('input', Object.assign({ class: 'input', type: 'number', inputmode: 'decimal', step: 'any', value: draft[key] || '', 'aria-label': label }, attrs));
      inp.addEventListener('input', () => { draft[key] = inp.value; });
      return LL.field(label, inp);
    };
    const send = async body => {
      try { await api('/api/cellmap/override', { method: 'PUT', body }); ui.fix[id] = { enb: draft.enb }; LL.msg(msg, t('cmap.ov.saved'), 'ok'); refresh(); } catch (e) { fail(e); }
    };
    const pos = h('div', { class: 'cm-grid3' }, num('enb', t('cmap.ov.mast'), { min: '0', step: '1' }), num('lat', t('cmap.ov.lat'), { min: '-90', max: '90' }), num('lon', t('cmap.ov.lon'), { min: '-180', max: '180' }));
    const sec = h('div', { class: 'cm-grid3' }, num('sector', t('cmap.ov.sector'), { min: '0', max: '255', step: '1' }), num('azimuth', t('cmap.ov.azimuth'), { min: '0', max: '360' }), num('opening', t('cmap.ov.opening'), { min: '10', max: '180' }));
    const list = (view.overrides || []).map(o => h('li', { class: 'cm-row' }, h('strong', {}, t('cmap.ov.mast_n', { n: o.enb })),
      h('span', { class: 'muted' }, [o.position ? t('cmap.ov.pos_set') : '', ...o.sectors.map(n => t('cmap.ov.sec_set', { n }))].filter(Boolean).join(' · ')),
      h('button', { type: 'button', class: 'btn btn--ghost btn--sm', 'aria-label': t('cmap.ov.remove_one', { n: o.enb }),
        onclick: async () => { try { await api('/api/cellmap/override/' + o.enb, { method: 'DELETE' }); refresh(); } catch (e) { fail(e); } } }, t('cmap.ov.remove'))));
    const phoneSwitch = h('label', { class: 'cm-check' }, h('input', { type: 'checkbox', checked: !!view.phone, onchange: async ev => {
      try { await api('/api/cellmap/phone', { method: 'PUT', body: { on: ev.target.checked } }); refresh(); } catch (e) { fail(e); } } }), h('span', {}, t('cmap.phone.switch')));
    return h('details', { class: 'cl-sub cm-setup cm-fix', open: !!ui.setup[id + ':fix'], ontoggle: ev => { ui.setup[id + ':fix'] = ev.target.open; } },
      h('summary', {}, t('cmap.ov.title')), h('div', { class: 'cl-form__body' },
        h('div', { class: 'cm-set' }, h('p', { class: 'cl-hint muted' }, t('cmap.ov.hint')),
          h('h5', {}, t('cmap.ov.pos_title')), pos, h('div', { class: 'btn-row' }, h('button', { type: 'button', class: 'btn btn--sm', onclick: () => {
            if (String(draft.enb || '') === '' || String(draft.lat || '') === '' || String(draft.lon || '') === '') { LL.msg(msg, t('cmap.err.coords'), 'error'); return; }
            send({ enb: Number(draft.enb), lat: Number(draft.lat), lon: Number(draft.lon) }); } }, t('cmap.ov.save'))),
          h('h5', {}, t('cmap.ov.sec_title')), sec, h('div', { class: 'btn-row' }, h('button', { type: 'button', class: 'btn btn--sm', onclick: () => {
            if (String(draft.enb || '') === '' || String(draft.sector || '') === '' || String(draft.azimuth || '') === '') { LL.msg(msg, t('cmap.err.azimuth'), 'error'); return; }
            send({ enb: Number(draft.enb), sector: Number(draft.sector), azimuth: Number(draft.azimuth), opening: String(draft.opening || '') === '' ? null : Number(draft.opening) }); } }, t('cmap.ov.save'))),
          list.length ? h('ul', { class: 'cm-rows' }, list) : null),
        h('div', { class: 'cm-set' }, h('h5', {}, t('cmap.phone.title')), h('p', { class: 'cl-hint muted' }, t('cmap.phone.hint')), phoneSwitch), msg));
  }
  function phoneLink(card, view) {
    if (!view.phone) return null;
    const secure = window.isSecureContext;
    return h('div', { class: 'cm-phone', dataset: { cmap: 'phone' } },
      secure ? h('a', { class: 'btn btn--sm cm-phonebtn', href: LL.url('/cellphone.html') + '?id=' + encodeURIComponent(card.id) }, t('cmap.phone.open'))
        : h('p', { class: 'cl-hint muted' }, t('cmap.phone.insecure')));
  }

  // ------------------------------------------------------------------ the part
  // One element per modem card for as long as the page lives: the card block is drawn again every few seconds, the map must not be.
  const parts = new Map();
  function sweep() { maps.forEach((m, id) => { if (!document.body.contains(m.el)) destroy(id); }); }
  window.addEventListener('hashchange', () => setTimeout(sweep, 600));

  LL.cellmapPart = function (card) {
    const id = card.id;
    if (parts.has(id)) return parts.get(id);
    const body = h('div', { class: 'cm-body' });
    const mapFrame = h('div', { class: 'cm-mapframe' });
    const part = h('details', { class: 'cl-part cl-part--map cm', dataset: { part: 'map' }, open: !!ui.open[id], ontoggle: ev => { ui.open[id] = ev.target.open; if (ev.target.open) load(); else destroy(id); } },
      h('summary', { class: 'cm-sum' }, h('h4', {}, t('cmap.title')), h('span', { class: 'muted' }, t('cmap.optin'))), body);
    let pending = 0, timer = 0;
    async function load() {
      const mine = ++pending;
      let state, view = { sites: [] };
      try {
        state = await api('/api/cellmap');
        if (state.cells && state.cells.present) view = await api('/api/cellmap/view?id=' + encodeURIComponent(id));
      } catch (e) { body.replaceChildren(h('p', { class: 'cl-empty muted' }, LL.errText(e))); return; }
      if (mine !== pending || !part.open) return;
      const busy = state.job && (state.job.state === 'downloading' || state.job.state === 'importing');
      clearTimeout(timer);
      if (busy) timer = setTimeout(() => { if (part.open) load(); }, 2500);
      const cellsHere = !!(state.cells && state.cells.present);
      const head = [h('p', { class: 'cl-hint' }, t('cmap.note')), setup(card, state, load)];
      const hasMap = (state.tiles && state.tiles.present) || (view.sites && view.sites.length);
      const fix = cellsHere ? corrections(card, state, view, load) : null;
      const note = view.found === false && cellsHere ? h('p', { class: 'cl-hint muted' }, t('cmap.nocell')) : null;
      if (!hasMap) { destroy(id); body.replaceChildren(...head, h('p', { class: 'cl-empty muted' }, note ? t('cmap.nocell') : t('cmap.empty'))); return; }
      const rest = [note, legend(view), ...facts(view), phoneLink(card, view), fix, attribution(state, view)].filter(Boolean);
      if (!webgl2()) {                                          // no WebGL 2: the same masts, sectors and carriers as a sketch, never an empty box
        destroy(id);
        body.replaceChildren(...[...head, h('p', { class: 'cm-hint', role: 'status' }, t('cmap.nowebgl')), mapSketch(view), ...rest].filter(Boolean));
        return;
      }
      body.replaceChildren(...[...head, mapFrame, ...rest]);
      draw(mapFrame, card, state, view);
    }
    if (part.open) load();
    parts.set(id, part);
    return part;
  };
})();
