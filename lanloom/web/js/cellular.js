/* Lanloom — the cellular card (M2): what a mobile modem tells, as parts one can read at a glance.

   Data: GET /api/cellular[?device=<id>] (the cards of /api/wan plus the signal history; an administrator also gets the mast sketch) and, for
   administrators, PUT /api/cellular/mast, DELETE /api/cellular/mast/<key>. Parts, each a function of one card:
     LL.cellularBlocks(card, onChanged)   carriers with their grade, signal plot with the cell changes marked, change timeline, mast sketch
     LL.cellularSection(deviceId)         the section of the device card (summary + the parts above); it removes itself when the device has no modem
   The control room page (js/controlroom.js) puts the same parts under its cellular card. Administrators also get the opt-in map (js/cellmap.js, M3).

   The signal line lives in the server's memory only. There is no position unless an administrator types a bearing (and a distance) or the
   coordinates of the router and the mast - the coordinates are turned into bearing and distance by the server and forgotten at once. The sketch
   is relative to the router: north up, the router in the middle. No map, no cell database, nothing is sent anywhere. Every grade has a word next to its colour. */
(function () {
  'use strict';
  const LL = window.Lanloom;
  const { h, t, api } = LL;
  const SVGNS = 'http://www.w3.org/2000/svg';
  const LIMITS = { rsrp: [-80, -90, -100, -110], rsrq: [-10, -15, -20, -25], sinr: [20, 13, 0, -5] };    // same table as the server: excellent / good / fair / poor lower limits
  const YRANGE = { rsrp: [-130, -70], rsrq: [-25, -5], sinr: [-10, 30] };
  const GRADE_LEVEL = { excellent: 'ok', good: 'ok', fair: 'ok', poor: 'warn', bad: 'danger' };
  const MEASURES = ['rsrp', 'rsrq', 'sinr'];
  const GAP_S = 240;                 // a hole longer than this in the line is shown as a hole, not as a straight stretch
  const SHOWN = 6;                   // changes listed before "show all"
  const ui = { measure: 'rsrp', all: {}, open: {}, draft: {} };      // what the reader chose; survives the page redrawing every few seconds
  const fx = v => String(Math.round(v * 10) / 10);
  const num = (v, d) => LL.fmtNum(v, d);
  const svg = (tag, attrs, ...kids) => {
    const el = document.createElementNS(SVGNS, tag);
    Object.entries(attrs || {}).forEach(([k, v]) => { if (v != null) el.setAttribute(k, String(v)); });
    kids.forEach(k => { if (k != null) el.append(k); });
    return el;
  };
  const lvOf = g => GRADE_LEVEL[g] || 'unknown';
  const unitText = (m, v) => (v == null ? '—' : t(m === 'rsrp' || m === 'rssi' ? 'cr.ui.unit.dbm' : 'cr.ui.unit.db', { v: num(v, 0) }));
  const gradeChip = g => h('span', { class: 'chip chip--' + (lvOf(g) === 'unknown' ? 'muted' : lvOf(g)) }, t('cr.grade.' + (g || 'none')));
  function gradeOf(m, v) {
    if (v == null || !LIMITS[m]) return null;
    const i = LIMITS[m].findIndex(l => v >= l);
    return ['excellent', 'good', 'fair', 'poor', 'bad'][i < 0 ? 4 : i];
  }

  // ------------------------------------------------------------------ carriers
  function carriers(card) {
    const cell = card.cell;
    if (!cell) return null;
    const rows = (cell.carriers || []).slice();
    if (cell.nr) rows.push(Object.assign({ role: 'NR' }, cell.nr));
    if (!rows.length) return null;
    const items = rows.map(c => {
      const sub = [c.bw_dl_mhz != null ? t('cr.ui.unit.mhz', { v: num(c.bw_dl_mhz, 0) }) : '',
        c.pci != null ? t('cell.fact.pci') + ' ' + c.pci : '', c.earfcn != null ? t('cell.fact.earfcn') + ' ' + c.earfcn : ''].filter(Boolean).join(' · ');
      return h('li', { class: 'cl-car cl-car--' + lvOf(c.grade), dataset: { band: c.band } },
        h('span', { class: 'cl-car__role chip chip--muted' }, t('cell.role.' + c.role)),
        h('span', { class: 'cl-car__band' }, h('strong', {}, c.band), sub ? h('span', { class: 'muted' }, sub) : null),
        h('span', { class: 'cl-car__fig mono', 'aria-label': t('cr.ui.sig.rsrp') }, unitText('rsrp', c.rsrp)),
        h('span', { class: 'cl-car__fig mono', 'aria-label': t('cr.ui.sig.sinr') }, unitText('sinr', c.sinr)),
        h('span', { class: 'cl-car__grade' }, c.grade ? gradeChip(c.grade) : null));
    });
    return h('div', { class: 'cl-part', dataset: { part: 'carriers' } },
      h('h4', {}, t('cell.carriers.title', { n: rows.length })),
      h('div', { class: 'cl-car cl-car--head muted', 'aria-hidden': 'true' }, h('span', {}, t('cell.carriers.role')), h('span', {}, t('cell.carriers.band')),
        h('span', { class: 'cl-car__fig' }, t('cr.ui.sig.rsrp')), h('span', { class: 'cl-car__fig' }, t('cr.ui.sig.sinr')), h('span', {}, '')),
      h('ul', { class: 'cl-cars' }, items));
  }

  // ------------------------------------------------------------------ signal plot
  function plot(card) {
    const hist = card.history || { points: [] };
    const m = ui.measure;
    const mi = 1 + MEASURES.indexOf(m);
    const pts = (hist.points || []).filter(p => p[mi] != null);
    let prevVal = null;
    const seg = h('div', { class: 'sn-seg cl-seg', role: 'tablist', 'aria-label': t('cell.plot.measure') },
      MEASURES.map(k => h('button', { type: 'button', role: 'tab', class: 'sn-seg__btn' + (k === m ? ' is-active' : ''), 'aria-selected': k === m ? 'true' : 'false',
        onclick: () => { ui.measure = k; redraw(card.id); } }, t('cr.ui.sig.' + k))));
    const head = h('div', { class: 'cl-part__head' }, h('h4', {}, t('cell.plot.title', { h: Math.round(((hist.t1 || 0) - (hist.t0 || 0)) / 3600) || 6 })), seg);
    if (pts.length < 2) return h('div', { class: 'cl-part', dataset: { part: 'plot' } }, head, h('p', { class: 'cl-empty muted' }, t('cell.plot.collecting')));
    const W = 360, H = 150, L = 38, R = 8, T = 10, B = 22, pw = W - L - R, ph = H - T - B;
    const vals = pts.map(p => p[mi]);
    let [lo, hi] = YRANGE[m];
    lo = Math.min(lo, Math.floor(Math.min(...vals)) - 2); hi = Math.max(hi, Math.ceil(Math.max(...vals)) + 2);
    const t0 = hist.t0, t1 = hist.t1;
    const x = tt => L + Math.max(0, Math.min(1, (tt - t0) / (t1 - t0))) * pw;
    const y = v => T + (hi - Math.max(lo, Math.min(hi, v))) / (hi - lo) * ph;
    const lim = LIMITS[m];
    const bands = [[hi, lim[2], 'ok'], [lim[2], lim[3], 'warn'], [lim[3], lo, 'danger']].map(([a, b, lv]) => {
      const ya = y(Math.min(hi, Math.max(lo, a))), yb = y(Math.min(hi, Math.max(lo, b)));
      return yb > ya ? svg('rect', { x: L, y: fx(ya), width: pw, height: fx(yb - ya), class: 'cl-band cl-band--' + lv }) : null;
    });
    const ticks = [lim[1], lim[3]].filter(v => v > lo && v < hi).map(v => svg('g', {},
      svg('line', { x1: L, x2: L + pw, y1: fx(y(v)), y2: fx(y(v)), class: 'cl-grid' }),
      Object.assign(svg('text', { x: L - 4, y: fx(y(v) + 3), 'text-anchor': 'end', class: 'cl-tick' }), { textContent: String(v) })));
    const strips = card.masts && card.masts.strips && card.masts.strips.masts.length > 1 ? card.masts.strips : null;      // two masts or more: one line style per mast
    const paths = [];
    let prev = null, prevIdx = null;
    pts.forEach(p => {
      const idx = strips ? mastIndexAt(strips, p[0]) : -1;
      let cur = paths[paths.length - 1];
      if (!cur || prev == null || p[0] - prev > GAP_S || idx !== prevIdx) { cur = { idx, d: '' }; paths.push(cur); if (prev != null && p[0] - prev <= GAP_S && cur.idx !== prevIdx) cur.d = ' M' + fx(x(prev)) + ' ' + fx(y(prevVal)); }
      cur.d += (cur.d ? ' L' : ' M') + fx(x(p[0])) + ' ' + fx(y(p[mi]));
      prev = p[0]; prevIdx = idx; prevVal = p[mi];
    });
    const marks = (card.cell && card.cell.changes || []).filter(c => c.t >= t0 && c.t <= t1 && c.kind !== 'state').map(c =>
      svg('g', { class: 'cl-chg' }, svg('line', { x1: fx(x(c.t)), x2: fx(x(c.t)), y1: T, y2: T + ph }),
        svg('path', { d: 'M' + fx(x(c.t) - 3.5) + ' ' + T + ' L' + fx(x(c.t) + 3.5) + ' ' + T + ' L' + fx(x(c.t)) + ' ' + (T + 6) + ' Z' })));
    const last = pts[pts.length - 1];
    const lastLv = lvOf(gradeOf(m, last[mi]));
    const sv = svg('svg', { class: 'cl-plot', viewBox: '0 0 ' + W + ' ' + H, role: 'img', preserveAspectRatio: 'xMidYMid meet',
      'aria-label': t('cell.plot.aria', { name: t('cr.ui.sig.' + m), now: unitText(m, last[mi]), min: unitText(m, Math.min(...vals)), max: unitText(m, Math.max(...vals)) }) },
    ...bands, ...ticks, ...paths.map(q => svg('path', { d: q.d.trim(), class: 'cl-line' + (q.idx >= 0 ? ' cl-line--m' + (q.idx % 4) : '') })), ...marks,
    svg('circle', { cx: fx(x(last[0])), cy: fx(y(last[mi])), r: 3.4, class: 'cl-dot cl-dot--' + lastLv }),
    Object.assign(svg('text', { x: L, y: H - 6, class: 'cl-tick' }), { textContent: t('cell.plot.ago', { h: Math.round((t1 - t0) / 3600) }) }),
    Object.assign(svg('text', { x: L + pw, y: H - 6, 'text-anchor': 'end', class: 'cl-tick' }), { textContent: t('cell.plot.now') }));
    const sum = h('ul', { class: 'cl-sum' },
      h('li', {}, h('span', { class: 'muted' }, t('cell.plot.last')), h('strong', { class: 'mono' }, unitText(m, last[mi]))),
      h('li', {}, h('span', { class: 'muted' }, t('cell.plot.min')), h('strong', { class: 'mono' }, unitText(m, Math.min(...vals)))),
      h('li', {}, h('span', { class: 'muted' }, t('cell.plot.max')), h('strong', { class: 'mono' }, unitText(m, Math.max(...vals)))),
      marks.length ? h('li', {}, h('span', { class: 'muted' }, t('cell.plot.changes')), h('strong', { class: 'mono' }, String(marks.length))) : null);
    const mastKey = strips ? h('ul', { class: 'cl-mastkey' }, strips.masts.map((k, i) => h('li', {}, h('i', { class: 'cl-swatch cl-swatch--m' + (i % 4), 'aria-hidden': 'true' }), mastName(k)))) : null;
    return h('div', { class: 'cl-part', dataset: { part: 'plot' } }, head, h('div', { class: 'cl-plotbox' }, sv), mastKey, sum,
      marks.length ? h('p', { class: 'cl-legend muted' }, h('i', { class: 'cl-legend__mark', 'aria-hidden': 'true' }), t('cell.plot.legend')) : null);
  }

  // ------------------------------------------------------------------ masts over time (administrators): a strip per mast, medians, the best mast
  function mastName(key) {
    const m = /^enb:(\d+)$/.exec(key || ''), p = /^pci:(\d+):(.*)$/.exec(key || '');
    if (m) return t('cell.fact.enb') + ' ' + m[1];
    if (p) return t('cell.fact.pci') + ' ' + p[1] + (p[2] && p[2] !== '-' ? ' ' + p[2] : '');
    return t('cell.polar.mast');
  }
  function mastIndexAt(strips, tt) {
    for (const r of strips.runs) if (tt >= r[1] - 1 && tt <= r[2] + 1) return r[0];
    return -1;
  }
  function mastStrips(card) {
    const m = card.masts;
    if (!m || !m.strips || !m.strips.masts.length) return null;
    const st = m.strips, W = 360, span = Math.max(1, st.t1 - st.t0);
    const stat = key => m.masts.find(x => x.key === key) || {};
    const rows = st.masts.map((key, i) => {
      const s = stat(key), best = m.best === key;
      const bar = svg('svg', { class: 'cl-strip', viewBox: '0 0 ' + W + ' 14', preserveAspectRatio: 'none', role: 'img', 'aria-label': t('cell.masts.strip_aria', { name: mastName(key), min: Math.round((s.seconds || 0) / 60) }) },
        svg('rect', { x: 0, y: 0, width: W, height: 14, class: 'cl-strip__bg' }),
        ...st.runs.filter(r => r[0] === i).map(r => svg('rect', { x: fx(((r[1] - st.t0) / span) * W), y: 1, width: fx(Math.max(1.5, ((r[2] - r[1]) / span) * W)), height: 12, class: 'cl-strip__run cl-strip__run--m' + (i % 4) })));
      const facts = [t('cell.masts.time', { m: Math.round((s.seconds || 0) / 60) }),
        s.sinr != null ? t('cell.masts.sinr', { v: num(s.sinr, 1) }) : '', s.ping != null ? t('cell.masts.ping', { v: num(s.ping, 0) }) : '',
        s.bps != null ? t('cell.masts.bps', { v: LL.fmtBytes(s.bps / 8) + '/s' }) : ''].filter(Boolean).join(' · ');
      return h('li', { class: 'cl-mastline' + (best ? ' is-best' : '') },
        h('span', { class: 'cl-mastline__name' }, h('i', { class: 'cl-swatch cl-swatch--m' + (i % 4), 'aria-hidden': 'true' }), h('strong', {}, mastName(key)), best ? h('span', { class: 'chip chip--ok' }, t('cell.masts.best')) : null),
        bar, h('span', { class: 'muted cl-mastline__facts' }, facts));
    });
    const enough = m.masts.filter(x => x.enough).length;
    return h('div', { class: 'cl-part', dataset: { part: 'masts' } }, h('h4', {}, t('cell.masts.title')), h('ul', { class: 'cl-mastlines' }, rows),
      m.best ? h('p', { class: 'cl-hint' }, t('cell.masts.best_is', { name: mastName(m.best) }))
        : h('p', { class: 'cl-hint muted' }, enough < 2 ? t('cell.masts.need', { min: Math.round(m.min_s / 60) }) : t('cell.masts.none')),
      h('p', { class: 'cl-foot muted' }, t('cell.tl.memory')));
  }

  // ------------------------------------------------------------------ timeline of cell changes
  function sideText(kind, s) {
    if (!s) return '';
    if (kind === 'cell') {
      return [s.band, s.enb != null ? t('cell.fact.enb') + ' ' + s.enb + (s.sector != null ? '/' + s.sector : '') : (s.eci != null ? t('cell.fact.eci') + ' ' + s.eci : ''),
        s.pci != null ? t('cell.fact.pci') + ' ' + s.pci : ''].filter(Boolean).join(' ');
    }
    if (kind === 'band') return s.band || '—';
    if (kind === 'tech') return s.tech || '—';
    if (kind === 'carriers') return (s.bands || []).join(' ') || '—';
    return t('cell.state.' + (s.state || 'unknown'));
  }
  function timeline(card) {
    const all = ((card.cell && card.cell.changes) || []).slice().reverse();
    const full = !!ui.all[card.id];
    const rows = full ? all : all.slice(0, SHOWN);
    const items = rows.map(c => {
      const text = c.from || c.to ? sideText(c.kind, c.from) + '  →  ' + sideText(c.kind, c.to) : '';
      return h('li', { class: 'cl-tl__row' },
        h('time', { class: 'cl-tl__time mono muted', datetime: new Date(c.t * 1000).toISOString() }, LL.fmtDate(c.t)),
        h('span', { class: 'chip ' + (c.kind === 'state' ? 'chip--warn' : 'chip--muted') }, t('cell.kind.' + c.kind)),
        text ? h('span', { class: 'cl-tl__text' }, text) : null);
    });
    return h('div', { class: 'cl-part', dataset: { part: 'timeline' } },
      h('h4', {}, t('cell.tl.title')),
      all.length ? h('ol', { class: 'cl-tl' }, items) : h('p', { class: 'cl-empty muted' }, t('cell.tl.none')),
      all.length > SHOWN ? h('button', { type: 'button', class: 'btn btn--ghost btn--sm cl-more', onclick: () => { ui.all[card.id] = !full; redraw(card.id); } },
        full ? t('cell.tl.less') : t('cell.tl.all', { n: all.length })) : null,
      h('p', { class: 'cl-foot muted' }, t('cell.tl.memory')));
  }

  // ------------------------------------------------------------------ mast sketch (administrators)
  const niceMax = m => { for (const s of [500, 1000, 2000, 5000, 10000, 20000, 50000, 100000, 200000, 400000]) if (m <= s) return s; return 400000; };
  const km = m => (m >= 1000 ? num(m / 1000, m >= 10000 ? 0 : 1) + ' km' : num(m, 0) + ' m');
  function mastLabel(m) {
    return m.enb != null ? t('cell.fact.enb') + ' ' + m.enb : m.pci != null ? t('cell.fact.pci') + ' ' + m.pci + (m.band ? ' ' + m.band : '') : t('cell.polar.mast');
  }
  function sketch(masts) {
    const S = 240, c = S / 2, R = 92;
    const known = masts.filter(m => m.distance_m != null);
    const maxD = niceMax(known.length ? Math.max(...known.map(m => m.distance_m)) : 1);
    const pos = (bearing, dist) => {
      const a = bearing * Math.PI / 180, r = dist == null ? R : Math.max(10, R * Math.min(1, dist / maxD));
      return [c + r * Math.sin(a), c - r * Math.cos(a)];
    };
    const ring = f => svg('circle', { cx: c, cy: c, r: fx(R * f), class: 'cl-ring' });
    const kids = [ring(1), ring(2 / 3), ring(1 / 3),
      svg('line', { x1: c, x2: c, y1: c - R - 4, y2: c + R + 4, class: 'cl-axisline' }), svg('line', { x1: c - R - 4, x2: c + R + 4, y1: c, y2: c, class: 'cl-axisline' })];
    [['n', c, 12], ['e', S - 7, c + 4], ['s', c, S - 4], ['w', 7, c + 4]].forEach(([k, px, py]) =>
      kids.push(Object.assign(svg('text', { x: px, y: py, 'text-anchor': 'middle', class: 'cl-compass' }), { textContent: t('cell.compass.' + k) })));
    if (known.length) kids.push(Object.assign(svg('text', { x: c + 3, y: fx(c - R + 11), class: 'cl-tick' }), { textContent: km(maxD) }));
    masts.slice().sort((a, b) => (a.serving ? 1 : 0) - (b.serving ? 1 : 0)).forEach(m => {
      const [px, py] = pos(m.bearing, m.distance_m);
      kids.push(svg('line', { x1: c, y1: c, x2: fx(px), y2: fx(py), class: 'cl-ray' + (m.serving ? ' is-serving' : '') + (m.distance_m == null ? ' is-open' : '') }));
      kids.push(svg('circle', { cx: fx(px), cy: fx(py), r: m.serving ? 6 : 4.5, class: 'cl-mast' + (m.serving ? ' is-serving' : '') + (m.distance_m == null ? ' is-open' : '') }));
    });
    kids.push(svg('rect', { x: c - 4.5, y: c - 4.5, width: 9, height: 9, rx: 2, class: 'cl-router' }));
    return svg('svg', { class: 'cl-polar', viewBox: '0 0 ' + S + ' ' + S, role: 'img', 'aria-label': t('cell.polar.aria', { n: masts.length }) }, ...kids);
  }
  function polar(card, onChanged) {
    const p = card.polar;
    if (!p) return null;
    const id = card.id;
    const draft = ui.draft[id] = ui.draft[id] || {};
    const msg = h('div', { class: 'msg', role: 'alert' });
    const field = (key, label, attrs, hint) => {
      const inp = h('input', Object.assign({ class: 'input', type: 'number', inputmode: 'decimal', step: 'any', value: draft[key] || '' }, attrs));
      inp.addEventListener('input', () => { draft[key] = inp.value; });
      return LL.field(label, inp, hint);
    };
    const bearing = field('bearing', t('cell.polar.bearing'), { min: '0', max: '360' }, t('cell.polar.bearing.hint'));
    const dist = field('dist', t('cell.polar.distance'), { min: '0.01', max: '400' }, t('cell.polar.distance.hint'));
    const coords = [['rlat', 'cell.polar.router_lat'], ['rlon', 'cell.polar.router_lon'], ['mlat', 'cell.polar.mast_lat'], ['mlon', 'cell.polar.mast_lon']]
      .map(([k, key]) => field(k, t(key), { min: k.endsWith('lat') ? '-90' : '-180', max: k.endsWith('lat') ? '90' : '180' }));
    const useCoords = h('details', { class: 'cl-sub', open: !!ui.open[id + ':c'], ontoggle: ev => { ui.open[id + ':c'] = ev.target.open; } },
      h('summary', {}, t('cell.polar.coords')), h('p', { class: 'muted cl-hint' }, t('cell.polar.coords.hint')), h('div', { class: 'cl-grid2' }, coords));
    async function save() {
      let body;
      const filled = ['rlat', 'rlon', 'mlat', 'mlon'].filter(k => String(draft[k] || '').trim() !== '');
      if (filled.length) {
        if (filled.length < 4) { LL.msg(msg, t('cell.err.coords'), 'error'); return; }
        body = { id, router: { lat: Number(draft.rlat), lon: Number(draft.rlon) }, mast: { lat: Number(draft.mlat), lon: Number(draft.mlon) } };
      } else {
        if (String(draft.bearing || '').trim() === '') { LL.msg(msg, t('cell.err.bearing'), 'error'); return; }
        body = { id, bearing: Number(draft.bearing) };
        if (String(draft.dist || '').trim() !== '') body.distance_m = Number(draft.dist) * 1000;
      }
      try {
        await api('/api/cellular/mast', { method: 'PUT', body });
        ui.draft[id] = {}; ui.open[id + ':f'] = false; ui.open[id + ':c'] = false;     // the typed values are gone from the browser as well as the coordinates from the server
        onChanged && onChanged();
      } catch (e) { LL.msg(msg, LL.errText(e), 'error'); }
    }
    const saveBtn = h('button', { type: 'button', class: 'btn btn--primary btn--sm', onclick: save }, t('cell.polar.save'));
    const form = p.serving ? h('details', { class: 'cl-sub cl-form', open: !!ui.open[id + ':f'], ontoggle: ev => { ui.open[id + ':f'] = ev.target.open; } },
      h('summary', {}, t(p.placed ? 'cell.polar.change' : 'cell.polar.place')),
      h('div', { class: 'cl-form__body' }, h('div', { class: 'cl-grid2' }, bearing, dist), useCoords, msg, h('div', { class: 'btn-row' }, saveBtn)))
      : h('p', { class: 'cl-empty muted' }, t('cell.polar.no_cell'));
    const list = p.masts.length ? h('ul', { class: 'cl-masts' }, p.masts.map(m => h('li', { class: 'cl-mastrow' + (m.serving ? ' is-serving' : '') },
      h('span', { class: 'cl-mastrow__name' }, h('strong', {}, mastLabel(m)), m.serving ? h('span', { class: 'chip chip--accent' }, t('cell.polar.serving')) : null),
      h('span', { class: 'muted mono' }, [t('cell.polar.bearing_of', { v: num(m.bearing, 0) }), m.distance_m != null ? km(m.distance_m) : t('cell.polar.no_distance')].join(' · ')),
      h('button', { type: 'button', class: 'btn btn--ghost btn--sm', 'aria-label': t('cell.polar.remove_one', { name: mastLabel(m) }),
        onclick: async () => { try { await api('/api/cellular/mast/' + encodeURIComponent(m.key), { method: 'DELETE' }); onChanged && onChanged(); } catch (e) { LL.msg(msg, LL.errText(e), 'error'); } } },
      t('cell.polar.remove'))))) : null;
    return h('div', { class: 'cl-part cl-part--polar', dataset: { part: 'polar' } },
      h('h4', {}, t('cell.polar.title')),
      h('p', { class: 'muted cl-hint' }, t('cell.polar.note')),
      p.masts.length ? h('div', { class: 'cl-polarbox' }, sketch(p.masts), list) : h('p', { class: 'cl-empty muted' }, t('cell.polar.none')),
      form);
  }

  // ------------------------------------------------------------------ the parts together
  const registry = new Map();      // card id -> redraw function of the live block
  function redraw(id) { const f = registry.get(id); if (f) f(); }
  LL.cellularBlocks = function (card, onChanged) {
    const box = h('div', { class: 'cl-blocks', dataset: { cell: card.id } });
    function draw() {
      const parts = [carriers(card), plot(card), mastStrips(card), timeline(card), polar(card, onChanged), card.polar && LL.cellmapPart ? LL.cellmapPart(card) : null].filter(Boolean);
      box.replaceChildren(...parts);
    }
    registry.set(card.id, draw);
    draw();
    return box;
  };

  // ------------------------------------------------------------------ section of the device card
  function summary(card) {
    const sig = card.signal || {}, q = (card.quality || {}).measures || {};
    const rows = MEASURES.map(m => h('li', { class: 'cl-val cl-val--' + lvOf(q[m]) },
      h('span', { class: 'cl-val__name' }, t('cr.ui.sig.' + m)), h('strong', { class: 'cl-val__num mono' }, unitText(m, sig[m])), gradeChip(q[m])));
    const facts = [card.carrier, card.tech].filter(Boolean).join(' · ');
    return h('div', { class: 'cl-sumhead' },
      h('div', { class: 'cl-sumhead__title' }, h('strong', {}, card.name || t('cr.ui.cell.title')), facts ? h('span', { class: 'muted' }, facts) : null,
        card.quality && card.quality.grade ? gradeChip(card.quality.grade) : null),
      h('ul', { class: 'cl-vals' }, rows));
  }
  LL.cellularSection = function (deviceId) {
    const body = h('div', { class: 'cl-dev' });
    const sec = h('section', { class: 'detail__sec', 'data-sec': 'cellular' }, h('h3', {}, t('cell.title')), body);
    async function load() {
      let d;
      try { d = await api('/api/cellular?device=' + encodeURIComponent(deviceId)); } catch (e) { sec.remove(); return; }
      if (!d.cards || !d.cards.length) { sec.remove(); return; }
      body.replaceChildren(...d.cards.map(c => h('div', { class: 'cl-card' }, summary(c), LL.cellularBlocks(c, load))));
    }
    load();
    const timer = setInterval(() => { if (!document.body.contains(sec) && sec.dataset.seen) { clearInterval(timer); return; } sec.dataset.seen = '1'; if (!document.hidden) load(); }, 30000);
    return sec;
  };
})();
