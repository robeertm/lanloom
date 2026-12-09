/* Lanloom — data paths: where the devices send data on the internet, by country, on a calm world map.

   Data: GET /api/paths?window=24h|7d|30d (countries, devices, device x country matrix, unusual behaviour). Only countries and bytes,
   no addresses. Base map: Lanloom.worldmap (Natural Earth, offline). Arcs (SVG) from the home country to every destination, width by
   bytes; outside the EU amber, in the EU teal. Dots travel on the arcs on a canvas above the map: only while the map is on screen and
   the tab is visible, never with "reduce motion", and the drawing rate steps down by itself when frames come slowly (no GPU).
   Full screen: button at the map, Esc / close / back gesture close it; window switch, legend and selection stay usable.
   Two views (DW3, paths_cables.js): "Real cables" (default: ONLY lines, paths_infra.js - every country's traffic runs over sea cables,
   land lines, radio links or a satellite hop, bundled into strands that get thicker with the traffic; never an arc, never dashed) and
   "Rain" (the arcs). The
   sum of the map is the same in both views. */
(function () {
  'use strict';
  const LL = window.Lanloom;
  const { h, t, api } = LL;
  const PERIODS = ['24h', '7d', '30d'];
  const NS = 'http://www.w3.org/2000/svg';
  const FULL_ICON = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg>';
  const ICON = {
    new_country: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.6 2.8 3.9 5.8 3.9 9s-1.3 6.2-3.9 9c-2.6-2.8-3.9-5.8-3.9-9S9.4 5.8 12 3z"/></svg>',
    heavy: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20V5M6 11l6-6 6 6"/><path d="M5 20h14"/></svg>',
    offline_net: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l7 3v5c0 4.4-3 8.3-7 10-4-1.7-7-5.6-7-10V6z"/><path d="M9 9l6 6M15 9l-6 6"/></svg>'
  };
  LL.NAV_PATHS_ICON = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.6 2.8 3.9 5.8 3.9 9s-1.3 6.2-3.9 9c-2.6-2.8-3.9-5.8-3.9-9S9.4 5.8 12 3z"/></svg>';

  const map = () => LL.worldmap || { w: 1000, h: 438, countries: {}, points: {} };
  const point = cc => { const m = map(), c = m.countries[cc]; return c ? [c.x, c.y] : (m.points[cc] || null); };
  let names = null;
  function countryName(cc) {
    if (!cc) return '';
    if (cc === '~unassigned') return t('paths.unassigned');
    if (cc === '~anycast') return t('paths.anycast');
    try {
      if (!names || names.lang !== LL.lang) names = { lang: LL.lang, dn: new Intl.DisplayNames([LL.lang], { type: 'region' }) };
      return names.dn.of(cc) || cc;
    } catch (e) { return cc; }
  }
  LL.countryName = countryName;
  function browserRegion() {
    for (const l of (navigator.languages || [navigator.language || ''])) {
      const m = /^[a-z]{2,3}[-_]([A-Z]{2})\b/i.exec(l || '');
      if (m) return m[1].toUpperCase();
    }
    return '';
  }
  const pct = x => {
    const v = x * 100;
    return (v > 0 && v < 1 ? LL.fmtNum(v, 1) : LL.fmtNum(Math.round(v), 0)) + ' %';
  };
  const reduced = () => window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const CB = () => LL.pathsCables || null;
  const cablesOn = () => !!(CB() && CB().on());
  const INF = () => LL.pathsInfra || null;

  // ------------------------------------------------------------------ view state (kept across live redraws)
  const S = { window: '24h', d: null, sel: null, el: null, full: null, anims: new Set(), timer: 0, loading: false, error: null, zv: { page: null, full: null }, zc: { page: null, full: null } };
  try { const w = localStorage.getItem('lanloom-paths-window'); if (PERIODS.includes(w)) S.window = w; } catch (e) { /* private mode */ }

  const home = () => (S.d && S.d.home) || browserRegion();
  LL.pathsHomeCc = () => home();
  // a device no entry has any more (its id changed) shows its address or "Unknown device", never the raw id (lanloom#13)
  const devTitle = d => d ? (d.title || (d.self ? t('paths.this_host') : d.id === '~unknown' ? t('paths.unknown_device') : d.gone ? (d.ip || t('paths.unknown_device')) : (d.ip || t('kind.' + (d.kind || 'unknown'))))) : '';
  const deviceById = id => (S.d && S.d.devices.find(d => d.id === id)) || null;
  const countryRow = cc => (S.d && S.d.countries.find(c => c.cc === cc)) || null;
  const isEU = cc => !!(countryRow(cc) && countryRow(cc).eu);

  // one request at a time, but a request that never ends is given up after 30 s (O10) and the data is asked for again
  const gate = LL.fresh.gate(20000);
  let fw = null;        // the "Data stale since ..." watch of the page (set up with the view)
  async function load() {
    const k = gate.enter();
    if (!k) return;
    let good = false;
    try { const d = await api('/api/paths?window=' + S.window); if (gate.live(k)) { S.d = d; S.error = null; good = true; } }
    catch (e) { if (gate.live(k)) S.error = LL.errText(e); }
    gate.leave(k);
    if (!gate.live(k)) return;          // given up meanwhile: a newer request draws
    if (fw) { if (good) fw.ok(); else fw.fail(); }
    render();
  }
  function setWindow(w) {
    if (!PERIODS.includes(w) || w === S.window) return;
    S.window = w;
    try { localStorage.setItem('lanloom-paths-window', w); } catch (e) { /* ignore */ }
    load();
  }
  /* A country opens its detail sheet (paths_country.js); without that file the click selects as before. */
  function openCountry(cc) {
    if (LL.pathsCountry) LL.pathsCountry.open(cc, S.window);
    else select({ type: 'country', id: cc });
  }
  function select(sel) {
    if (sel && S.sel && sel.type === S.sel.type && sel.id === S.sel.id) sel = null;
    S.sel = sel;
    render();
  }

  // ------------------------------------------------------------------ what the map shows for the current selection
  function targets() {
    const d = S.d;
    if (!d) return [];
    const sel = S.sel;
    if (sel && sel.type === 'device') {
      return d.matrix.filter(m => m[0] === sel.id && !m[1].startsWith('~')).map(m => ({ cc: m[1], tx: m[2], rx: m[3] }));
    }
    return d.countries.map(c => ({ cc: c.cc, tx: c.tx, rx: c.rx }));
  }
  function arcGeom(a, b) {
    const [x0, y0] = a, [x1, y1] = b, dx = x1 - x0, dy = y1 - y0, dist = Math.hypot(dx, dy) || 1;
    let nx = -dy / dist, ny = dx / dist;
    if (ny > 0) { nx = -nx; ny = -ny; }                    // bulge towards the north
    const lift = Math.max(6, Math.min(150, dist * 0.3));
    return { x0, y0, x1, y1, cx: (x0 + x1) / 2 + nx * lift, cy: (y0 + y1) / 2 + ny * lift };
  }
  const arcD = g => 'M' + g.x0.toFixed(1) + ' ' + g.y0.toFixed(1) + 'Q' + g.cx.toFixed(1) + ' ' + g.cy.toFixed(1) + ' ' + g.x1.toFixed(1) + ' ' + g.y1.toFixed(1);
  const endR = w => (1.6 + w * 0.45).toFixed(1);
  const onArc = (g, u) => { const v = 1 - u; return [v * v * g.x0 + 2 * v * u * g.cx + u * u * g.x1, v * v * g.y0 + 2 * v * u * g.cy + u * u * g.y1]; };

  function svgEl(tag, attrs, kids) {
    const el = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) if (v != null) el.setAttribute(k, v);
    (kids || []).forEach(k => k && el.appendChild(k));
    return el;
  }
  function titled(el, text) { if (text) el.appendChild(svgEl('title', {}, [document.createTextNode(text)])); return el; }

  /* Builds the map SVG. Returns {svg, arcs} — arcs feed the dot canvas. */
  function buildMap(labels) {
    const m = map(), hc = home(), hp = point(hc);
    const list = targets(), by = new Map(list.map(x => [x.cc, x]));
    const others = list.filter(x => x.cc !== hc && point(x.cc));
    const max = Math.max(1, ...others.map(x => x.tx + x.rx));
    const selCC = S.sel && S.sel.type === 'country' ? S.sel.id : null;
    const shapes = svgEl('g', { class: 'pw-shapes' });
    for (const [cc, c] of Object.entries(m.countries)) {
      const x = by.get(cc), cls = ['pw-land'];
      let style = null;
      if (cc === hc) cls.push('pw-home');
      else if (x) { cls.push('pw-dest', isEU(cc) ? 'pw-eu' : 'pw-out'); style = '--pw-a:' + (0.2 + 0.6 * Math.sqrt((x.tx + x.rx) / max)).toFixed(2); }
      if (selCC === cc) cls.push('is-selected');
      const p = svgEl('path', { class: cls.join(' '), d: c.d, 'data-cc': cc, style });
      shapes.appendChild(titled(p, countryName(cc) + (x ? ' — ' + LL.fmtBytes(x.tx + x.rx) : '')));
      // far overseas parts of a country are drawn, but never lit with it (traffic goes to the main area)
      if (c.o) shapes.appendChild(titled(svgEl('path', { class: 'pw-land pw-overseas', d: c.o }), countryName(cc)));
    }
    const small = svgEl('g', { class: 'pw-small' });
    for (const x of others) {
      if (m.countries[x.cc]) continue;
      const [px, py] = m.points[x.cc];
      small.appendChild(titled(svgEl('circle', { class: 'pw-dot ' + (isEU(x.cc) ? 'pw-eu' : 'pw-out') + (selCC === x.cc ? ' is-selected' : ''),
        cx: px, cy: py, r: 3.2, 'data-r': 3.2, 'data-cc': x.cc }), countryName(x.cc) + ' — ' + LL.fmtBytes(x.tx + x.rx)));
    }
    const arcs = [], cables = cablesOn();
    let streams = [], shares = [];
    const arcG = svgEl('g', { class: 'pw-arcs' });
    const IN = cables ? INF() : null, N = IN ? IN.data() : null;
    if (IN) IN.need(S.d.infra_stand);
    const endOf = new Map(), seenAt = new Map();
    if (cables && N) {
      // Real cables: only lines. Every country's bytes run over its ways (measured ones, else the estimated way of the country).
      shares = IN.shares(N, others, S.d.routes || [], { out: cc => !isEU(cc), sel: selCC, point });
      const drawn = IN.draw(N, shares, { maxW: 4.2 });
      arcG.appendChild(drawn.g);
      streams = drawn.streams;
      for (const x of others) {                              // a way that ends where it was measured (anycast): the end moves there
        const mine = shares.filter(s => s.cc === x.cc);
        if (mine.length && mine.every(s => s.end)) { endOf.set(x.cc, mine[0].end); if (mine[0].conflict) seenAt.set(x.cc, mine[0].conflict.place); }
      }
    }
    if (cables && hp) {
      for (const x of others.slice().sort((a, b) => (a.tx + a.rx) - (b.tx + b.rx))) {
        const w = 1 + 4.6 * Math.sqrt((x.tx + x.rx) / max), side = isEU(x.cc) ? 'pw-eu' : 'pw-out', quiet = !!(selCC && selCC !== x.cc);
        const p = endOf.get(x.cc) || point(x.cc);
        const e = svgEl('circle', { class: 'pw-end ' + side + (quiet ? ' is-quiet' : ''), 'data-cc': x.cc, cx: p[0], cy: p[1], r: endR(w), 'data-r': endR(w) });
        arcG.appendChild(titled(e, countryName(x.cc) + ' \u2014 ' + LL.fmtBytes(x.tx + x.rx) + (N ? '\n' + IN.endText(x.cc, shares) : '')));
      }
    }
    if (hp && !cables) {
      for (const x of others.slice().sort((a, b) => (a.tx + a.rx) - (b.tx + b.rx))) {
        const g = arcGeom(hp, point(x.cc)), share = (x.tx + x.rx) / max, w = 1 + 4.6 * Math.sqrt(share);
        const quiet = !!(selCC && selCC !== x.cc), side = isEU(x.cc) ? 'pw-eu' : 'pw-out';
        arcs.push(Object.assign(g, { cc: x.cc, share, out: !isEU(x.cc), inbound: x.rx >= x.tx, quiet }));
        arcG.appendChild(svgEl('path', { class: 'pw-arc ' + side + (quiet ? ' is-quiet' : '') + (selCC === x.cc ? ' is-selected' : ''), 'data-cc': x.cc,
          d: arcD(g),
          style: 'stroke-width:calc(' + w.toFixed(2) + 'px / var(--pw-z, 1))' }));
        arcG.appendChild(svgEl('circle', { class: 'pw-end ' + side + (quiet ? ' is-quiet' : ''), cx: g.x1.toFixed(1), cy: g.y1.toFixed(1), r: endR(w), 'data-r': endR(w) }));
      }
    }
    const homeG = hp ? svgEl('g', { class: 'pw-homemark' }, [svgEl('circle', { class: 'pw-home-ring', cx: hp[0], cy: hp[1], r: 7, 'data-r': 7 }),
      svgEl('circle', { class: 'pw-home-core', cx: hp[0], cy: hp[1], r: 3.4, 'data-r': 3.4 })]) : null;
    const labelG = svgEl('g', { class: 'pw-labels' });
    /* Label candidates: every destination by bytes (top 24) + the selection; the layout runs per zoom level (placeLabels). */
    const labelItems = [];
    if (labels && hp) {
      const cand = others.slice().sort((a, b) => (b.tx + b.rx) - (a.tx + a.rx)).slice(0, 40);
      if (selCC && by.get(selCC) && !cand.some(x => x.cc === selCC) && selCC !== hc) cand.push(by.get(selCC));
      for (const x of cand) labelItems.push({ cc: x.cc, p: endOf.get(x.cc) || point(x.cc), t1: countryName(x.cc),
        t2: LL.fmtBytes(x.tx + x.rx) + (seenAt.get(x.cc) ? ' \u00b7 ' + t('infra.measured_at', { place: seenAt.get(x.cc) }) : ''), out: !isEU(x.cc), sel: x.cc === selCC });
      labelItems.sort((a, b) => (b.sel ? 1 : 0) - (a.sel ? 1 : 0));          // the selection is laid out first and always gets its label
    }
    const hx = labels && hp ? by.get(hc) : null;
    const homeLabel = hx ? { cc: hc, p: hp, t1: countryName(hc), t2: LL.fmtBytes(hx.tx + hx.rx) } : null;
    const svg = svgEl('svg', { class: 'pw-map', viewBox: '0 0 ' + m.w + ' ' + m.h, role: 'img', 'aria-label': t('paths.map.aria'), preserveAspectRatio: 'xMidYMid meet' },
      [shapes, small, arcG, homeG, labelG]);
    svg.addEventListener('click', ev => {
      // the strands of the Real cables view answer hover only: a click goes to the country under them
      let el = ev.target.closest('[data-cc]');
      if (!el && ev.target.closest('.in-layer')) el = document.elementsFromPoint(ev.clientX, ev.clientY).find(e => e.dataset && e.dataset.cc);
      if (el && (by.has(el.dataset.cc))) openCountry(el.dataset.cc);
    });
    svg._pw = { labelG, labelItems, homeLabel, hp };
    // network routes (DW2, an option): quiet polylines over the measured places, the chosen one stands out (Rain view; in the
    // Real cables view the routes are the paths the traffic runs on)
    if (!cables && LL.pathsRoutes && S.d && S.d.routes && S.d.routes.length && hp && m.project) {
      LL.pathsRoutes.drawOn(svg, S.d.routes, { project: (lon, lat) => m.project(lon, lat), point, home: hc, quiet: true, before: '.pw-labels' });
    }
    if (cables) CB().layer(svg, { before: '.pw-arcs', detached: true });
    S.sums = { view: cables ? 'cables' : 'rain', map: cables ? streams.reduce((a, x) => a + x.rx + x.tx, 0) : arcs.reduce((a, g) => a + (by.get(g.cc).tx + by.get(g.cc).rx), 0),
      streams: streams.length, routes: streams.filter(x => x.via === 'route').length, estimated: 0 };
    return { svg, arcs, streams };
  }


  // ------------------------------------------------------------------ zoom & pan (wheel inside the map, drag, pinch, double click = reset)
  function placeLabels(svg) {
    const P = svg._pw;
    if (!P) return;
    const m = map(), vb = svg.viewBox.baseVal, z = m.w / vb.width;
    P.labelG.replaceChildren();
    if (!P.hp) return;
    const hp = P.hp, k = 1 / z;
    const used = [[hp[0] - 6 * k, hp[1] - 6 * k, hp[0] + 6 * k, hp[1] + 6 * k]];
    const hl0 = P.homeLabel;
    if (hl0) {                                          // reserve the home label first, so nearby countries never cover it
      const hw = (Math.max(hl0.t1.length * 6.1, hl0.t2.length * 5.6) + 6) * k;
      used.push([hp[0] - 9 * k - hw, hp[1] + 8 * k, hp[0] - 6 * k, hp[1] + 34 * k]);
    }
    const inView = (x, y) => x > vb.x && x < vb.x + vb.width && y > vb.y && y < vb.y + vb.height;
    const mk = (cls, x, y, t1, t2, anchor, cc) => {
      const txt = svgEl('text', { class: cls, x: 0, y: 0, 'data-cc': cc, 'text-anchor': anchor || null,
        transform: 'translate(' + x.toFixed(2) + ' ' + y.toFixed(2) + ') scale(' + k.toFixed(4) + ')' }, [
        svgEl('tspan', { class: 'pw-label__name' }, [document.createTextNode(t1)]),
        svgEl('tspan', { class: 'pw-label__value', x: 0, dy: 12 }, [document.createTextNode(t2)])]);
      P.labelG.appendChild(txt);
    };
    let n = 0;
    for (const x of P.labelItems) {
      if (n >= 9 + Math.round(3 * Math.log2(z)) && !x.sel) continue;
      const [px, py] = x.p;
      if (!inView(px, py)) continue;
      if (!x.sel && Math.hypot(px - hp[0], py - hp[1]) * z < 75) continue;          // too close to home at this zoom level
      const bw = (Math.max(x.t1.length * 6.1, x.t2.length * 5.6) + 6) * k, bh = 24 * k;
      const spots = [[px + 7 * k, py - 20 * k], [px - 7 * k - bw, py - 20 * k], [px + 7 * k, py + 4 * k], [px - 7 * k - bw, py + 4 * k], [px - bw / 2, py - 30 * k], [px - bw / 2, py + 8 * k]];
      const spot = spots.find(([lx, ly]) => lx > vb.x + 2 * k && lx + bw < vb.x + vb.width - 2 * k && ly > vb.y + 2 * k && ly + bh < vb.y + vb.height - 2 * k
        && !used.some(r => lx < r[2] && lx + bw > r[0] && ly < r[3] && ly + bh > r[1]));
      if (!spot) continue;
      used.push([spot[0], spot[1], spot[0] + bw, spot[1] + bh]);
      mk('pw-label' + (x.out ? ' pw-out' : ''), spot[0] + 3 * k, spot[1] + 10 * k, x.t1, x.t2, null, x.cc);
      if (!x.sel) n++;
    }
    const hl = P.homeLabel;
    if (hl && inView(hp[0], hp[1])) mk('pw-label pw-label--home', hp[0] - 9 * k, hp[1] + 20 * k, hl.t1, hl.t2, 'end', hl.cc);
  }
  /* satellites and hub points of the Real cables view keep their screen size at every zoom step */
  function rescale(svg) {
    if (!INF()) return;
    const vb = svg.viewBox.baseVal, r = svg.getBoundingClientRect();
    if (r.width && vb.width) INF().scale(svg, r.width / vb.width);
  }
  function applyView(svg, v) {
    const m = map(), ratio = m.h / m.w;
    let w = Math.max(m.w / 16, Math.min(m.w, v.w)), hgt = w * ratio;
    let x = Math.max(0, Math.min(m.w - w, v.x)), y = Math.max(0, Math.min(m.h - hgt, v.y));
    svg.setAttribute('viewBox', x.toFixed(2) + ' ' + y.toFixed(2) + ' ' + w.toFixed(2) + ' ' + hgt.toFixed(2));
    const z = m.w / w;
    svg.style.setProperty('--pw-z', z.toFixed(4));
    svg.querySelectorAll('circle[data-r]').forEach(c => c.setAttribute('r', (parseFloat(c.dataset.r) / z).toFixed(3)));
    svg.classList.toggle('is-zoomed', z > 1.001);
    rescale(svg);
    placeLabels(svg);
    return { x, y, w };
  }
  const ZOOM_ICON = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5L20 20M8 10.5h5"/></svg>';
  /* Wires wheel / drag / pinch / double click onto one map. `host` is where the reset button goes (default: the stage, top left),
     `scroller` is an optional horizontally scrolling area around the stage (portrait full screen): a one-finger pan while zoomed
     scrolls that area first and only then moves the view, so both never fight. Returns a cleanup function. */
  function enableZoom(stage, svg, key, host, scroller) {
    const m = map(), ratio = m.h / m.w, minW = m.w / 16;
    stage.classList.add('pw-zoomable');
    const reset = h('button', { type: 'button', class: 'icon-btn pw-zoom-reset' + (host ? ' pw-zoom-reset--bar' : ''), title: t('paths.zoom.reset'), 'aria-label': t('paths.zoom.reset'), onclick: () => set(null) });
    reset.innerHTML = ZOOM_ICON;
    (host || stage).insertBefore(reset, host ? host.lastElementChild : null);
    const cur = () => { const vb = svg.viewBox.baseVal; return { x: vb.x, y: vb.y, w: vb.width }; };
    const set = v => {
      const r = applyView(svg, v || { x: 0, y: 0, w: m.w });
      S.zv[key] = r.w < m.w - 0.01 ? r : null;
      reset.hidden = !S.zv[key];
    };
    const zoomed = () => cur().w < m.w - 0.01;
    set(S.zv[key]);
    // client px -> map units
    const toMap = (cx, cy) => { const b = svg.getBoundingClientRect(), v = cur(); return [v.x + (cx - b.left) / b.width * v.w, v.y + (cy - b.top) / b.height * v.w * ratio]; };
    const zoomAt = (cx, cy, f) => {
      const v = cur(), [mx, my] = toMap(cx, cy), nw = Math.max(minW, Math.min(m.w, v.w / f)), s = nw / v.w;
      set({ x: mx - (mx - v.x) * s, y: my - (my - v.y) * s, w: nw });
    };
    const panBy = (dx, dy) => {                                  // dx, dy: finger movement in client px
      if (scroller && dx) { const before = scroller.scrollLeft; scroller.scrollLeft = before - dx; dx -= before - scroller.scrollLeft; }
      const v = cur(), s = v.w / svg.getBoundingClientRect().width;
      set({ x: v.x - dx * s, y: v.y - dy * s, w: v.w });
    };
    const on = [];
    const listen = (el, type, fn, opt) => { el.addEventListener(type, fn, opt); on.push([el, type, fn, opt]); };
    // keyboard: + / - zoom at the centre, 0 shows the whole world (the map takes the focus with Tab)
    if (!(window.matchMedia && window.matchMedia('(max-width: 700px)').matches)) svg.setAttribute('tabindex', '0');      // a phone has no Tab key: the map is a picture there, its lines are picked by the finger (js/paths_infra.js)
    listen(svg, 'keydown', ev => {
      if (ev.altKey || ev.ctrlKey || ev.metaKey) return;
      const b = svg.getBoundingClientRect(), cx = b.left + b.width / 2, cy = b.top + b.height / 2;
      if (ev.key === '+' || ev.key === '=') zoomAt(cx, cy, 1.6);
      else if (ev.key === '-' || ev.key === '_') { if (!zoomed()) return; zoomAt(cx, cy, 1 / 1.6); }
      else if (ev.key === '0') set(null);
      else return;
      ev.preventDefault();
    });
    listen(svg, 'wheel', ev => {
      if (ev.deltaY > 0 && !zoomed()) return;                    // fully out: let the page scroll
      if (!ev.deltaY) return;
      ev.preventDefault();
      zoomAt(ev.clientX, ev.clientY, Math.exp(-ev.deltaY * (ev.deltaMode === 1 ? 0.05 : 0.0018)));
    }, { passive: false });
    // mouse drag pans (only while zoomed); window listeners exist only during a drag; a drag never counts as a click
    let drag = null, moved = false;
    const mm = ev => {
      if (!drag) return;
      const dx = ev.clientX - drag.lx, dy = ev.clientY - drag.ly;
      drag.lx = ev.clientX; drag.ly = ev.clientY; drag.sum += Math.abs(dx) + Math.abs(dy);
      if (drag.sum > 3) { moved = true; svg.classList.add('is-panning'); }
      if (moved) panBy(dx, dy);
    };
    const mu = () => {
      drag = null; svg.classList.remove('is-panning');
      window.removeEventListener('mousemove', mm); window.removeEventListener('mouseup', mu);
    };
    listen(svg, 'mousedown', ev => {
      moved = false;
      if (ev.button !== 0 || !zoomed()) return;
      drag = { lx: ev.clientX, ly: ev.clientY, sum: 0 }; ev.preventDefault();
      window.addEventListener('mousemove', mm); window.addEventListener('mouseup', mu);
    });
    // capture phase, before the selection click of the map: a drag swallows its click; a double click resets (a dblclick event
    // would be lost when the first click's selection has already rebuilt the map)
    listen(svg, 'click', ev => {
      if (moved) { moved = false; ev.stopImmediatePropagation(); ev.preventDefault(); return; }
      if (ev.detail >= 2) { ev.stopImmediatePropagation(); ev.preventDefault(); set(null); }
    }, true);
    // touch: two fingers = pinch zoom + pan; one finger pans only while zoomed (otherwise the page scrolls as usual)
    let tp = null;
    const mid = ts => [(ts[0].clientX + ts[1].clientX) / 2, (ts[0].clientY + ts[1].clientY) / 2];
    const dist = ts => Math.hypot(ts[0].clientX - ts[1].clientX, ts[0].clientY - ts[1].clientY) || 1;
    const stop = ev => { if (ev.cancelable) ev.preventDefault(); };
    listen(svg, 'touchstart', ev => {
      const ts = ev.touches;
      if (ts.length === 1) moved = false;
      if (ts.length === 2) { stop(ev); const c = mid(ts); tp = { mode: 2, d: dist(ts), v: cur(), m0: toMap(c[0], c[1]) }; }
      else if (ts.length === 1 && zoomed()) { stop(ev); tp = { mode: 1, lx: ts[0].clientX, ly: ts[0].clientY, sum: 0 }; }
      else tp = null;
    }, { passive: false });
    listen(svg, 'touchmove', ev => {
      if (!tp) return;
      stop(ev);
      const ts = ev.touches, b = svg.getBoundingClientRect();
      if (tp.mode === 2 && ts.length === 2) {
        const nw = Math.max(minW, Math.min(m.w, tp.v.w * tp.d / dist(ts))), c = mid(ts);
        const fx = (c[0] - b.left) / b.width, fy = (c[1] - b.top) / b.height;
        set({ x: tp.m0[0] - fx * nw, y: tp.m0[1] - fy * nw * ratio, w: nw });
        moved = true;
      } else if (tp.mode === 1 && ts.length === 1) {
        const dx = ts[0].clientX - tp.lx, dy = ts[0].clientY - tp.ly;
        tp.lx = ts[0].clientX; tp.ly = ts[0].clientY;
        tp.sum += Math.abs(dx) + Math.abs(dy);
        if (tp.sum > 6) moved = true;
        panBy(dx, dy);
      }
    }, { passive: false });
    const end = ev => {
      if (ev.touches.length === 0) {
        // touchstart was cancelled to pan, so the browser sends no click: a tap (no movement) selects the country under the finger itself
        const c = ev.type === 'touchend' && tp && tp.mode === 1 && !moved && ev.changedTouches[0];
        tp = null;
        const hit = c && document.elementFromPoint(c.clientX, c.clientY);
        if (hit && svg.contains(hit)) hit.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, clientX: c.clientX, clientY: c.clientY }));
      } else if (ev.touches.length === 1 && tp && tp.mode === 2) tp = zoomed() ? { mode: 1, lx: ev.touches[0].clientX, ly: ev.touches[0].clientY, sum: 100 } : null;
    };
    listen(svg, 'touchend', end);
    listen(svg, 'touchcancel', end);
    return () => {
      mu();
      on.forEach(([el, type, fn, opt]) => el.removeEventListener(type, fn, opt));
      reset.remove();
    };
  }

  function unzoom(key) { const c = S.zc[key]; S.zc[key] = null; if (c) c(); }

  // ------------------------------------------------------------------ dots on the arcs (canvas, only while visible)
  function startDots(stage, svg, arcs) {
    if (reduced() || !arcs.length) return null;
    const m = map();
    const cv = h('canvas', { class: 'pw-canvas', 'aria-hidden': 'true' });
    stage.appendChild(cv);
    const css = getComputedStyle(stage);
    const color = { out: css.getPropertyValue('--pw-dot-out').trim() || '#C98600', eu: css.getPropertyValue('--pw-dot-eu').trim() || '#0C7A6A' };
    const anim = { raf: 0, ro: null, io: null, visible: true, cv };
    let scale = 1, dpr = 1, wiped = false;
    const gate = anim.gate = LL.frameGate();
    const size = () => {
      const r = stage.getBoundingClientRect(), rs = svg.getBoundingClientRect();
      dpr = Math.min(2, window.devicePixelRatio || 1);
      cv.style.left = (rs.left - r.left + stage.scrollLeft) + 'px'; cv.style.top = (rs.top - r.top + stage.scrollTop) + 'px';
      cv.style.width = rs.width + 'px'; cv.style.height = rs.height + 'px';
      cv.width = Math.max(1, Math.round(rs.width * dpr)); cv.height = Math.max(1, Math.round(rs.height * dpr));
      scale = rs.width / m.w;
    };
    size();
    anim.ro = new ResizeObserver(size); anim.ro.observe(stage);
    anim.io = new IntersectionObserver(e => { anim.visible = e[0].isIntersecting; }); anim.io.observe(stage);
    const plan = arcs.filter(a => !a.quiet).map(a => ({ a, n: Math.max(1, Math.min(5, Math.round(1 + 4 * Math.sqrt(a.share)))),
      dur: 2600 + Math.hypot(a.x1 - a.x0, a.y1 - a.y0) * 9, r: 1.4 + 1.3 * Math.sqrt(a.share) }));
    /* Self-throttling: without a GPU every canvas frame costs the whole area. When page frames come slower than ~45/s on
       average, draw only every 2nd (then 3rd) frame; after 10 s of smooth frames step back up. */
    const frame = ts => {
      anim.raf = requestAnimationFrame(frame);
      if (!cv.isConnected) { stopDots(anim); return; }
      if (document.hidden || !anim.visible) { gate.reset(); return; }
      if (!gate.draw(ts)) {
        if (gate.off() && !wiped) { wiped = true; cv.getContext('2d').clearRect(0, 0, cv.width, cv.height); }
        return;
      }
      wiped = false;
      const c = cv.getContext('2d');
      const vb = svg.viewBox.baseVal, kz = scale * m.w / vb.width;
      c.setTransform(1, 0, 0, 1, 0, 0);
      c.clearRect(0, 0, cv.width, cv.height);
      c.setTransform(dpr * kz, 0, 0, dpr * kz, -vb.x * dpr * kz, -vb.y * dpr * kz);
      for (const p of plan) {
        c.fillStyle = p.a.out ? color.out : color.eu;
        for (let i = 0; i < p.n; i++) {
          let u = ((ts / p.dur) + i / p.n) % 1;
          if (p.a.inbound) u = 1 - u;
          const [x, y] = onArc(p.a, u);
          c.globalAlpha = 0.25 + 0.75 * Math.sin(Math.PI * u);
          c.beginPath(); c.arc(x, y, p.r / Math.max(0.6, kz) * 0.9, 0, Math.PI * 2); c.fill();
        }
      }
      c.globalAlpha = 1;
    };
    anim.raf = requestAnimationFrame(frame);
    S.anims.add(anim);
    return anim;
  }
  function stopDots(anim) {
    if (!anim) return;
    if (anim.raf) cancelAnimationFrame(anim.raf);
    if (anim.ro) anim.ro.disconnect();
    if (anim.io) anim.io.disconnect();
    if (anim.cv) anim.cv.remove();
    S.anims.delete(anim);
  }
  function stopAllDots() { [...S.anims].forEach(stopDots); }
  /* the dots of either view: rain arcs here, real cables over their lines (paths_cables.js) */
  function startAny(stage, svg, built) {
    if (built.streams && built.streams.length && cablesOn()) {
      const a = CB().runDots(stage, svg, built.streams, { width: map().w });
      if (a) S.anims.add(a);
      return a;
    }
    return startDots(stage, svg, built.arcs);
  }
  LL.pathsMapSums = () => Object.assign({}, S.sums || {});        // for tests: the sum the map draws, per view
  LL.pathsAnimLevel = () => [...S.anims].map(a => a.gate ? a.gate.fps() : 0);   // for tests: current frames per second per running canvas

  // ------------------------------------------------------------------ building blocks
  function seg() {
    return h('div', { class: 'seg pw-seg', role: 'group', 'aria-label': t('paths.window.label') }, PERIODS.map(w =>
      h('button', { type: 'button', class: 'seg__btn' + (w === S.window ? ' is-active' : ''), 'aria-pressed': String(w === S.window), onclick: () => setWindow(w) }, t('paths.window.' + w))));
  }
  function legend() {
    const hc = home();
    return h('div', { class: 'pw-legend' },
      h('span', { class: 'pw-legend__item' }, h('i', { class: 'pw-swatch pw-swatch--out' }), t('paths.legend.out')),
      h('span', { class: 'pw-legend__item' }, h('i', { class: 'pw-swatch pw-swatch--eu' }), t('paths.legend.eu')),
      hc ? h('span', { class: 'pw-legend__item' }, h('i', { class: 'pw-swatch pw-swatch--home' }), t('paths.legend.home', { country: countryName(hc) })) : null,
      !cablesOn() && S.d && S.d.routes && S.d.routes.length ? h('span', { class: 'pw-legend__item' }, h('i', { class: 'pw-swatch pw-swatch--route' }), t('routes.legend.route')) : null,
      ...(cablesOn() ? CB().legendItems() : []),
      h('span', { class: 'pw-legend__item pw-legend__hint' }, t('paths.legend.width')),
      h('span', { class: 'pw-legend__item pw-legend__hint' }, t('paths.zoom.hint')));
  }
  function selChip() {
    if (!S.sel) return null;
    const label = S.sel.type === 'country' ? countryName(S.sel.id) : devTitle(deviceById(S.sel.id));
    return h('span', { class: 'chip chip--accent pw-selchip' }, h('span', { class: 'pw-selchip__text' }, t('paths.selection', { name: label })),
      h('button', { type: 'button', class: 'pw-selchip__x', 'aria-label': t('paths.selection.clear'), onclick: () => select(null) }, '×'));
  }
  function kpis(d) {
    const tt = d.totals, total = tt.tx + tt.rx + tt.unassigned + (tt.anycast || 0);
    const tile = (value, label, cls) => h('div', { class: 'pw-kpi' + (cls ? ' ' + cls : '') }, h('b', {}, value), h('span', {}, label));
    const share = tt.outside_eu_share == null ? t('paths.no_data') : pct(tt.outside_eu_share);
    return h('div', { class: 'pw-kpis' },
      tile(total ? LL.fmtBytes(total) : '–', t('paths.kpi.exchanged')),
      tile(String(tt.countries), t('paths.kpi.countries', { n: tt.countries })),
      tile(share, t('paths.kpi.outside_eu'), tt.outside_eu_share > 0 ? 'pw-kpi--out' : (tt.outside_eu_share == null ? 'pw-kpi--none' : '')),
      tile(String(tt.devices), t('paths.kpi.devices', { n: tt.devices })),
      tile(String(d.unusual.length), t('paths.kpi.unusual'), d.unusual.length ? 'pw-kpi--warn' : ''));
  }
  function note(d) {
    const tt = d.totals, parts = [];
    if (tt.own > 0 || tt.unassigned > 0 || tt.anycast > 0) parts.push(t('paths.note.share', { bytes: LL.fmtBytes(tt.attributable) }));
    if (tt.own > 0) parts.push(t('paths.note.own', { bytes: LL.fmtBytes(tt.own) }));
    if (tt.anycast > 0) parts.push(t('paths.note.anycast', { bytes: LL.fmtBytes(tt.anycast) }));
    if (tt.unassigned > 0) parts.push(t('paths.note.unassigned', { bytes: LL.fmtBytes(tt.unassigned) }));
    return parts.length ? h('p', { class: 'pw-note' }, parts.join(' ')) : null;
  }
  function bar(share, out) {
    return h('span', { class: 'pw-bar' }, h('i', { class: out ? 'pw-out' : 'pw-eu', style: 'width:' + Math.max(2, Math.round(share * 100)) + '%' }));
  }
  function unusualText(u) {
    const dev = devTitle(deviceById(u.device)) || t('paths.unknown_device');
    if (u.kind === 'new_country') return t('paths.unusual.new_country', { device: dev, country: countryName(u.cc), bytes: LL.fmtBytes(u.bytes) });
    if (u.kind === 'heavy') return t('paths.unusual.heavy', { device: dev, bytes: LL.fmtBytes(u.bytes), factor: u.typical ? Math.round(u.bytes / u.typical) : '>3', typical: LL.fmtBytes(u.typical) });
    return t('paths.unusual.offline_net', { device: dev, network: u.network, bytes: LL.fmtBytes(u.bytes) });
  }
  function unusualCard(d) {
    if (!d.unusual.length) return null;
    return h('section', { class: 'card pw-card pw-unusual' }, h('header', { class: 'pw-card__head' }, h('h2', {}, t('paths.unusual.title')),
      h('span', { class: 'muted pw-card__hint' }, t('paths.unusual.hint'))),
    h('ul', { class: 'pw-unusual__list' }, d.unusual.map(u => {
      const li = h('li', {}, h('button', { type: 'button', class: 'pw-unusual__row', onclick: () => select({ type: 'device', id: u.device }) },
        h('span', { class: 'pw-unusual__icon pw-unusual__icon--' + u.kind, 'aria-hidden': 'true' }),
        h('span', { class: 'pw-unusual__text' }, h('b', {}, t('paths.unusual.kind.' + u.kind)), h('span', {}, unusualText(u)))));
      li.querySelector('.pw-unusual__icon').innerHTML = ICON[u.kind] || '';
      return li;
    })));
  }
  function countriesCard(d) {
    let rows = d.countries.map(c => ({ cc: c.cc, b: c.tx + c.rx, devices: c.devices, eu: c.eu }));
    if (d.totals.anycast > 0) rows.push({ cc: '~anycast', b: d.totals.anycast, devices: d.totals.anycast_devices, eu: false });
    if (S.sel && S.sel.type === 'device') {
      rows = d.matrix.filter(m => m[0] === S.sel.id && m[1] !== '~own').map(m => ({ cc: m[1], b: m[2] + m[3], devices: null, eu: isEU(m[1]) }));
    }
    rows.sort((a, b) => b.b - a.b);
    const max = Math.max(1, ...rows.map(r => r.b));
    const selCC = S.sel && S.sel.type === 'country' ? S.sel.id : null;
    const title = S.sel && S.sel.type === 'device' ? t('paths.countries.of', { device: devTitle(deviceById(S.sel.id)) }) : t('paths.countries.title');
    return h('section', { class: 'card pw-card' }, h('header', { class: 'pw-card__head' }, h('h2', {}, title)),
      rows.length ? h('ul', { class: 'pw-list' }, rows.slice(0, 40).map(r => h('li', {}, h('button', { type: 'button',
        class: 'pw-row' + (selCC === r.cc ? ' is-selected' : ''), disabled: r.cc.startsWith('~') && r.cc !== '~anycast' ? true : null,
        title: r.cc === '~anycast' ? t('paths.anycast.hint') : null, onclick: () => (r.cc === '~anycast' ? select({ type: 'country', id: r.cc }) : openCountry(r.cc)) },
      h('span', { class: 'pw-row__cc mono' }, r.cc.startsWith('~') ? '–' : r.cc),
      h('span', { class: 'pw-row__name' }, countryName(r.cc)),
      h('span', { class: 'pw-row__meta muted' }, r.devices != null ? t('paths.n_devices', { n: r.devices }) : ''),
      h('span', { class: 'pw-row__value' }, LL.fmtBytes(r.b)),
      bar(r.b / max, !r.eu && !r.cc.startsWith('~')))))) : h('p', { class: 'muted pw-empty' }, t('paths.empty.list')));
  }
  function devicesCard(d) {
    let rows = d.devices.map(x => ({ id: x.id, b: x.tx + x.rx, n: x.countries, dev: x }));
    if (S.sel && S.sel.type === 'country') {
      rows = d.matrix.filter(m => m[1] === S.sel.id).map(m => ({ id: m[0], b: m[2] + m[3], n: null, dev: deviceById(m[0]) }));
    }
    rows.sort((a, b) => b.b - a.b);
    const max = Math.max(1, ...rows.map(r => r.b));
    const selDev = S.sel && S.sel.type === 'device' ? S.sel.id : null;
    const title = S.sel && S.sel.type === 'country' ? t('paths.devices.in', { country: countryName(S.sel.id) }) : t('paths.devices.title');
    return h('section', { class: 'card pw-card' }, h('header', { class: 'pw-card__head' }, h('h2', {}, title)),
      rows.length ? h('ul', { class: 'pw-list' }, rows.slice(0, 40).map(r => h('li', {}, h('button', { type: 'button',
        class: 'pw-row pw-row--device' + (selDev === r.id ? ' is-selected' : ''), onclick: () => select({ type: 'device', id: r.id }) },
      h('span', { class: 'pw-row__name' }, devTitle(r.dev) || t('paths.unknown_device')),
      h('span', { class: 'pw-row__meta muted' }, r.n != null ? t('paths.n_countries', { n: r.n }) : (r.dev && r.dev.ip) || ''),
      h('span', { class: 'pw-row__value' }, LL.fmtBytes(r.b)),
      bar(r.b / max, false))))) : h('p', { class: 'muted pw-empty' }, t('paths.empty.list')));
  }
  /* Where the numbers come from: this host's connections, NetFlow/IPFIX from the allowed exporters, or both. */
  function sourceText(d) {
    const src = (d && d.source) || {}, nf = src.netflow, ex = nf && nf.exporters && nf.exporters.length ? nf.exporters.join(', ') : '';
    if (src.kind === 'netflow') return t('paths.attr.source_netflow', { exporter: ex || '–' });
    if (src.kind === 'both') return t('paths.attr.source_both', { exporter: ex || '–' });
    if (src.kind === 'router') return t('paths.attr.source_router', { name: (src.router && src.router.name) || '–' });
    return t('paths.attr.source');
  }
  /* Every source with what it can honestly say: the whole network or not, per device or only in total, destinations or not. */
  const SRC_OK = { running: 'ok', ok: 'ok', waiting: 'muted', starting: 'muted', stopped: 'muted' };
  function srcFact(label, value) {
    const cls = value === 'yes' ? 'ok' : value === 'self' ? 'warn' : 'muted';
    return h('li', { class: 'pw-src__fact pw-src__fact--' + cls }, h('span', { class: 'pw-src__label' }, t('paths.src.' + label)),
      h('b', {}, t('paths.src.value.' + value)));
  }
  function sourceName(s) {
    if (s.kind === 'agents') return t('paths.src.kind.agents', { n: s.count || 0 });
    return t('paths.src.kind.' + s.kind) + (s.name ? ' · ' + s.name : '');
  }
  function sourcesCard(d) {
    const list = ((d && d.source) || {}).sources || [];
    if (!list.length) return null;
    const rows = list.map(s => {
      const state = SRC_OK[s.state] || (s.state ? 'warn' : 'muted');
      const extra = s.kind === 'counter' && (s.down_bps != null || s.up_bps != null)
        ? h('p', { class: 'pw-src__now muted' }, t('paths.src.now', { down: LL.fmtRate(s.down_bps || 0), up: LL.fmtRate(s.up_bps || 0) }))
        : s.kind === 'capture' && s.state !== 'running' ? h('p', { class: 'pw-src__now muted' }, t('paths.src.fix.' + s.state)) : null;
      return h('li', { class: 'pw-src__row' },
        h('div', { class: 'pw-src__top' }, h('span', { class: 'pw-src__name' }, sourceName(s)),
          h('span', { class: 'chip chip--' + state }, t('paths.src.state.' + (s.state || 'ok')))),
        h('ul', { class: 'pw-src__facts' }, srcFact('whole', s.whole ? 'yes' : 'no'),
          srcFact('per_device', s.per_device === 'self' ? 'self' : s.per_device ? 'yes' : 'no'), srcFact('destinations', s.destinations ? 'yes' : 'no')),
        extra);
    });
    return h('section', { class: 'card pw-card pw-src', id: 'pw-sources' }, h('header', { class: 'pw-card__head' }, h('h2', {}, t('paths.src.title')),
      h('span', { class: 'muted pw-card__hint' }, t('paths.src.hint'))), h('ul', { class: 'pw-src__list' }, rows));
  }
  /* Only this host's own connections reach the map: say so plainly, with the ways to see the whole network. */
  function onlyHostNote(d) {
    const src = (d && d.source) || {};
    if (src.whole || !(src.sources || []).some(s => s.kind === 'host')) return null;
    return h('div', { class: 'msg msg--info pw-only-host', role: 'note' }, h('p', {}, h('b', {}, t('paths.src.only_host.title')), ' ', t('paths.src.only_host.text')),
      LL.can('admin') ? h('p', {}, h('a', { href: '#/settings', class: 'pw-only-host__link' }, t('paths.src.only_host.action'))) : null);
  }
  function netflowNote(d) {
    const src = (d && d.source) || {};
    if (!src.netflow) return null;
    const nf = src.netflow;
    const text = nf.error || !nf.listening ? t('paths.netflow.not_listening') : !nf.last_flow ? t('paths.netflow.waiting') : t('paths.netflow.delay');
    return h('p', { class: 'pw-note pw-note--netflow' + (nf.error || !nf.listening ? ' pw-note--warn' : '') }, text);
  }
  function attribution(d) {
    const g = (d && d.geo) || {}, a = g.attribution || { text: 'IP Geolocation by DB-IP', url: 'https://db-ip.com', license: 'CC BY 4.0', license_url: 'https://creativecommons.org/licenses/by/4.0/' };
    return h('p', { class: 'pw-attr muted' },
      h('a', { href: a.url, target: '_blank', rel: 'noopener noreferrer' }, a.text), ' (', h('a', { href: a.license_url, target: '_blank', rel: 'noopener noreferrer' }, a.license),
      g.month ? ', ' + g.month : '', ') · ', t('paths.attr.map'), ' · ', sourceText(d),
      LL.can('admin') ? [' · ', h('a', { href: '#/settings', class: 'pw-attr__settings' }, t('paths.attr.settings'))] : null);
  }

  // ------------------------------------------------------------------ page
  function render() {
    if (!S.el) return;
    stopAllDots();
    unzoom('page');
    const page = S.el, d = S.d;
    const head = h('div', { class: 'nm-head' }, LL.netModes ? LL.netModes('paths') : null, h('div', { class: 'page__head pw-head' }, h('h1', {}, t('nav.paths')), seg()));
    const intro = h('p', { class: 'muted pw-intro' }, t('paths.intro'));
    if (!d) {
      page.replaceChildren(head, intro, h('p', { class: S.error ? 'msg msg--error' : 'muted' }, S.error || t('paths.loading')));
      return;
    }
    const kids = [head, intro];
    if (!d.geo.loaded) kids.push(h('p', { class: 'msg msg--info' }, t(d.geo.error ? 'paths.geo.broken' : 'paths.geo.loading')));
    kids.push(onlyHostNote(d));
    kids.push(kpis(d));
    const n = note(d);
    if (n) kids.push(n);
    const nfn = netflowNote(d);
    const wide = window.innerWidth >= 700;
    const built = buildMap(wide);
    const stage = h('div', { class: 'pw-stage' }, built.svg);
    S.zc.page = enableZoom(stage, built.svg, 'page');
    const fullBtn = h('button', { type: 'button', class: 'icon-btn pw-full-btn', title: t('paths.full.open'), 'aria-label': t('paths.full.open'), onclick: () => openFull() });
    fullBtn.innerHTML = FULL_ICON;
    const empty = !d.countries.length ? h('p', { class: 'pw-map-empty' }, t('paths.empty.map')) : null;
    const viewCtl = CB() ? h('div', { class: 'pw-board__view' }, CB().control()) : null;
    kids.push(h('section', { class: 'card pw-board' + (cablesOn() ? ' is-cables' : ''), 'data-view': CB() ? CB().view() : 'rain' }, viewCtl,
      h('div', { class: 'pw-board__top' }, legend(), h('div', { class: 'pw-board__tools' }, selChip(), fullBtn)), stage, empty,
      CB() ? CB().attribution('pw-board__attr') : null, nfn));
    const un = unusualCard(d);
    if (un) kids.push(un);
    kids.push(h('div', { class: 'pw-grid' }, countriesCard(d), devicesCard(d)));
    const rc = LL.pathsRoutes ? LL.pathsRoutes.card(Object.assign({ home_cc: home() }, d), { cls: 'pw', h: 'h2', title: 'routes.title_all', id: 'pw-routes', max: 10 }) : null;
    if (rc) kids.push(rc);
    kids.push(sourcesCard(d));
    kids.push(attribution(d));
    page.replaceChildren(...kids.filter(Boolean));
    rescale(built.svg);
    if (!S.full) requestAnimationFrame(() => { if (stage.isConnected && !S.full) startAny(stage, built.svg, built); });
    if (S.full) renderFull();
  }

  // ------------------------------------------------------------------ full screen
  function openFull() {
    if (S.full || !S.d) return;
    stopAllDots();                                      // the map below rests while the full screen is open
    const close = h('button', { type: 'button', class: 'icon-btn pw-full__close', 'aria-label': t('paths.full.close'), title: t('paths.full.close'), onclick: () => closeFull() }, '✕');
    const el = h('div', { class: 'pw-full', role: 'dialog', 'aria-modal': 'true', 'aria-label': t('paths.full.aria') },
      h('header', { class: 'pw-full__head' }, h('h2', {}, t('nav.paths')), h('div', { class: 'pw-full__seg' }), close),
      h('div', { class: 'pw-full__area' }, h('div', { class: 'pw-stage pw-full__stage' })),
      h('footer', { class: 'pw-full__foot' }, h('div', { class: 'pw-full__legend' }), h('div', { class: 'pw-full__sel' })));
    const f = S.full = { el, pushed: false, centred: false };
    f.key = ev => { if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); closeFull(); } };
    f.pop = () => teardownFull();
    f.hash = () => teardownFull();
    f.resize = () => fitFull();
    document.addEventListener('keydown', f.key, true);
    window.addEventListener('popstate', f.pop);
    window.addEventListener('hashchange', f.hash);
    window.addEventListener('resize', f.resize);
    try { history.pushState({ lanloomPathsFull: 1 }, '', location.href); f.pushed = true; } catch (e) { /* Esc and the button still close */ }
    document.body.appendChild(el);
    document.body.classList.add('pw-noscroll');
    renderFull();
    close.focus();
  }
  function closeFull() {
    const f = S.full;
    if (!f) return;
    if (f.pushed && history.state && history.state.lanloomPathsFull) { history.back(); return; }     // popstate tears down
    teardownFull();
  }
  function teardownFull() {
    const f = S.full;
    if (!f) return;
    S.full = null;
    document.removeEventListener('keydown', f.key, true);
    window.removeEventListener('popstate', f.pop);
    window.removeEventListener('hashchange', f.hash);
    window.removeEventListener('resize', f.resize);
    stopAllDots();
    unzoom('full');
    f.el.remove();
    document.body.classList.remove('pw-noscroll');
    if (S.el && S.el.isConnected) render();
  }
  function fitFull() {
    const f = S.full;
    if (!f) return;
    const area = f.el.querySelector('.pw-full__area'), stage = f.el.querySelector('.pw-full__stage'), m = map();
    const r = area.getBoundingClientRect(), ratio = m.w / m.h;
    const portrait = r.width < r.height && r.width < 700;
    let w = portrait ? Math.min(r.width * 2.6, r.height * ratio) : Math.min(r.width, r.height * ratio);
    w = Math.max(200, Math.floor(w));
    stage.style.width = w + 'px';
    stage.style.height = Math.floor(w / ratio) + 'px';
    area.classList.toggle('is-wide', portrait);
    const sv = stage.querySelector('svg'); if (sv) rescale(sv);
    if (portrait && !f.centred) {                       // start at the home country
      const hp = point(home());
      if (hp) area.scrollLeft = Math.max(0, hp[0] / m.w * w - r.width / 2);
      f.centred = true;
    }
  }
  function renderFull() {
    const f = S.full;
    if (!f) return;
    stopAllDots();
    unzoom('full');
    const built = buildMap(true);                                 // first: the legend names the lines this map draws
    f.el.querySelector('.pw-full__seg').replaceChildren(seg(), ...(CB() ? [CB().control('pv-seg--full')] : []));
    f.el.querySelector('.pw-full__legend').replaceChildren(legend(), ...[CB() ? CB().attribution('pw-full__attr') : null].filter(Boolean));
    f.el.querySelector('.pw-full__sel').replaceChildren(...[selChip()].filter(Boolean));
    const stage = f.el.querySelector('.pw-full__stage');
    stage.replaceChildren(built.svg);
    fitFull();
    S.zc.full = enableZoom(stage, built.svg, 'full', f.el.querySelector('.pw-full__head'), f.el.querySelector('.pw-full__area'));
    rescale(built.svg);
    requestAnimationFrame(() => { if (S.full === f && stage.isConnected) startAny(stage, built.svg, built); });
  }

  // ------------------------------------------------------------------ view
  async function pathsView(app, rest) {
    const fr = LL.frame(app, 'paths');
    const page = S.el = h('div', { class: 'page page--wide pw-page' });
    fr.main.append(page);
    S.d = null; S.sel = null; S.zv = { page: null, full: null };
    if (CB()) CB().fromAddress();
    render();
    fw = LL.fresh.watch(page, 20000, load);
    await load();
    // deep link #/paths/<ISO>: the country sheet opens on this very history entry
    const want = rest && rest[0] && /^[A-Za-z]{2}$/.test(rest[0]) ? rest[0].toUpperCase() : null;
    if (want && LL.pathsCountry) LL.pathsCountry.open(want, S.window, true);
    const onKey = ev => { if (ev.key === 'Escape' && S.sel && !S.full) select(null); };
    document.addEventListener('keydown', onKey);
    clearInterval(S.timer);
    // change channel: the live frame carries a version that rises when new hourly data was written; reload then
    // (at most every 20 s, never for a hidden tab - it catches up when it becomes visible)
    let pv = null, lastLoad = Date.now(), owed = false;
    const unsubLive = LL.liveSubscribe ? LL.liveSubscribe(f => {
      if (f.pathsver == null) return;
      if (pv != null && f.pathsver !== pv) owed = true;
      else if (!owed && S.d && fw) fw.ok();       // the data only changes with a new version: no change = the shown state is still current
      pv = f.pathsver;
      if (owed && !document.hidden && Date.now() - lastLoad > 20000) { owed = false; lastLoad = Date.now(); load(); }
    }) : null;
    S.timer = setInterval(() => { if (owed && !document.hidden) { owed = false; lastLoad = Date.now(); load(); } }, 20000);
    let lastW = window.innerWidth;
    const onResize = () => { if ((lastW >= 700) !== (window.innerWidth >= 700)) { lastW = window.innerWidth; render(); } };
    window.addEventListener('resize', onResize);
    const onView = () => { if (S.d) render(); };                 // Real cables | Rain switched (here, in the full screen or the sheet)
    document.addEventListener('lanloom-paths-view', onView);
    const onInfra = () => { if (S.d && cablesOn()) render(); };    // the ways of the Real cables view arrived
    document.addEventListener('lanloom-paths-infra', onInfra);
    return { destroy() {
      fr.destroy && fr.destroy();
      clearInterval(S.timer); S.timer = 0;
      if (fw) { fw.destroy(); fw = null; }
      if (unsubLive) unsubLive();
      document.removeEventListener('keydown', onKey);
      window.removeEventListener('resize', onResize);
      document.removeEventListener('lanloom-paths-view', onView);
      document.removeEventListener('lanloom-paths-infra', onInfra);
      teardownFull();
      stopAllDots();
      unzoom('page');
      if (LL.pathsCountry) LL.pathsCountry.close();
      S.el = null;
    } };
  }
  // ------------------------------------------------------------------ settings card (home country, own networks, networks without internet)
  LL.pathsSettingsCard = function (s) {
    const m = map();
    const codes = [...new Set(Object.keys(m.countries).concat(Object.keys(m.points)))].filter(c => /^[A-Z]{2}$/.test(c))
      .map(c => [c, countryName(c)]).sort((a, b) => a[1].localeCompare(b[1], LL.lang));
    const region = browserRegion();
    const homeSel = h('select', { class: 'select' }, h('option', { value: '' }, t('settings.paths.home.auto', { country: region ? countryName(region) : '\u2013' })),
      codes.map(([c, n]) => h('option', { value: c }, n)));
    homeSel.value = s.home_country || '';
    const own = h('textarea', { class: 'textarea mono', rows: '3', spellcheck: 'false', placeholder: '198.51.100.0/24' });
    own.value = (s.paths_own_networks || []).join('\n');
    const off = h('textarea', { class: 'textarea mono', rows: '3', spellcheck: 'false', placeholder: '192.168.50.48/28' });
    off.value = (s.paths_no_internet || []).join('\n');
    const msg = h('div', { class: 'msg' });
    const lines = v => v.split(/[\s,;]+/).map(x => x.trim()).filter(Boolean);
    const save = h('button', { class: 'btn btn--ghost', type: 'button', onclick: async () => {
      LL.msg(msg, '');
      try {
        await api('/api/settings', { method: 'PUT', body: { home_country: homeSel.value, paths_own_networks: lines(own.value), paths_no_internet: lines(off.value) } });
        LL.msg(msg, t('settings.saved'), 'ok');
      } catch (e) { LL.msg(msg, LL.errText(e), 'error'); }
    } }, t('settings.paths.save'));
    return h('section', { class: 'card settings-card' }, h('h2', {}, t('settings.paths.title')),
      h('p', { class: 'muted' }, t('settings.paths.text')),
      LL.field(t('settings.paths.home'), homeSel, t('settings.paths.home.hint')),
      h('div', { class: 'grid-2' }, LL.field(t('settings.paths.own'), own, t('settings.paths.own.hint')), LL.field(t('settings.paths.offline'), off, t('settings.paths.offline.hint'))),
      msg, h('div', { class: 'btn-row' }, save));
  };
  // ------------------------------------------------------------------ settings card: NetFlow / IPFIX receiver
  LL.netflowSettingsCard = function (s) {
    const lines = v => v.split(/[\s,;]+/).map(x => x.trim()).filter(Boolean);
    const on = h('input', { type: 'checkbox', checked: !!s.netflow_enabled });
    const port = h('input', { class: 'input mono', type: 'number', min: '1024', max: '65535', inputmode: 'numeric', value: String(s.netflow_port || 2055) });
    const ex = h('textarea', { class: 'textarea mono', rows: '2', spellcheck: 'false', placeholder: '192.0.2.1' });
    ex.value = (s.netflow_exporters || []).join('\n');
    const lan = h('textarea', { class: 'textarea mono', rows: '2', spellcheck: 'false', placeholder: '10.20.0.0/16' });
    lan.value = (s.netflow_lan_networks || []).join('\n');
    const status = h('div', { class: 'nf-status' });
    const msg = h('div', { class: 'msg' });
    const need = () => { ex.required = on.checked; ex.setAttribute('aria-required', String(on.checked)); };
    on.addEventListener('change', need); need();
    // the detected gateway is usually the exporter: offer it while the field is empty (never filled in silently)
    const suggest = h('div', { class: 'btn-row nf-suggest', hidden: true });
    api('/api/networks').then(r => {
      const gw = ((r && r.networks) || []).map(n => n.gateway).find(Boolean);
      if (!gw || lines(ex.value).length) return;
      suggest.replaceChildren(h('button', { class: 'btn btn--ghost btn--sm', type: 'button', onclick: () => { ex.value = gw; suggest.hidden = true; ex.focus(); } },
        t('settings.netflow.use_gateway', { ip: gw })));
      suggest.hidden = false;
    }).catch(() => {});
    async function refresh() {
      let st;
      try { st = await api('/api/netflow'); } catch (e) { status.replaceChildren(); return; }
      if (!st.enabled) { status.replaceChildren(h('p', { class: 'muted fineprint' }, t('settings.netflow.off'))); return; }
      const now = Date.now() / 1000;
      const state = st.error ? t(st.error, { port: st.port }) : st.listening ? t('settings.netflow.listening', { port: st.port }) : t('settings.netflow.not_listening');
      status.replaceChildren(...[LL.facts([
        [t('settings.netflow.state'), h('span', { class: st.error || !st.listening ? 'nf-bad' : 'nf-ok' }, state)],
        [t('settings.netflow.last_packet'), st.last_packet ? t('settings.netflow.ago', { age: LL.fmtAge(now - st.last_packet) }) : t('settings.netflow.none_yet')],
        [t('settings.netflow.flows'), t('settings.netflow.flows_value', { flows: LL.fmtNum(st.flows, 0), booked: LL.fmtNum(st.booked, 0), bytes: LL.fmtBytes(st.bytes) })],
        [t('settings.netflow.dropped'), LL.fmtNum(st.dropped_foreign, 0)],
        st.waiting ? [t('settings.netflow.waiting'), LL.fmtNum(st.waiting, 0)] : null,
        st.malformed ? [t('settings.netflow.malformed'), LL.fmtNum(st.malformed, 0)] : null]), exporterList(st, now), refusedList(st, now)].filter(Boolean));
    }
    // per exporter: protocol, state, last packet, flows, templates (v9/IPFIX), records waiting, unreadable packets
    function exporterList(st, now) {
      const ips = Object.keys(st.exporters || {}).sort();
      if (!ips.length) return null;
      const rows = ips.map(ip => {
        const x = st.exporters[ip];
        const age = x.last ? now - x.last : null;
        const state = age == null ? h('span', { class: 'chip chip--muted' }, t('settings.netflow.ex.never'))
          : age < 600 ? h('span', { class: 'chip chip--ok' }, t('settings.netflow.ex.sending'))
            : h('span', { class: 'chip chip--warn' }, t('settings.netflow.ex.quiet', { age: LL.fmtAge(age) }));
        const proto = x.version ? h('span', { class: 'chip chip--muted' }, t('settings.netflow.proto.' + x.version)) : null;
        const tplText = x.version && x.version !== 5 ? t('settings.netflow.ex.templates_value', { n: LL.fmtNum(x.templates || 0, 0) }) +
          (x.expired ? ' · ' + t('settings.netflow.ex.expired', { n: x.expired }) : '') +
          (x.restarts ? ' · ' + t('settings.netflow.ex.restarts', { n: x.restarts }) : '') : null;
        return h('li', { class: 'nf-ex__row', 'data-exporter': ip },
          h('div', { class: 'nf-ex__head' }, h('span', { class: 'mono nf-ex__ip' }, ip), proto, state),
          LL.facts([
            [t('settings.netflow.last_packet'), x.last ? t('settings.netflow.ago', { age: LL.fmtAge(age) }) : t('settings.netflow.none_yet')],
            x.packets ? [t('settings.netflow.flows'), t('settings.netflow.flows_value', { flows: LL.fmtNum(x.flows || 0, 0), booked: LL.fmtNum(x.booked || 0, 0), bytes: LL.fmtBytes(x.bytes || 0) })] : null,
            tplText ? [t('settings.netflow.ex.templates'), tplText] : null,
            x.waiting ? [t('settings.netflow.waiting'), LL.fmtNum(x.waiting, 0)] : null,
            x.malformed ? [t('settings.netflow.malformed'), LL.fmtNum(x.malformed, 0)] : null]));
      });
      return h('div', { class: 'nf-ex-wrap' }, h('h3', { class: 'nf-ex-h' }, t('settings.netflow.ex.title')), h('ul', { class: 'nf-ex' }, rows),
        h('p', { class: 'muted fineprint' }, t('settings.netflow.ex.templates_hint')));
    }
    // flow packets from addresses that are not allowed (often the router sends from another of its addresses): offered, never added silently
    function refusedList(st, now) {
      const list = st.refused_senders || [];
      if (!list.length || !LL.can('admin')) return null;
      return h('div', { class: 'callout callout--warn nf-refused' }, h('strong', {}, t('settings.netflow.refused.title')),
        h('p', {}, t('settings.netflow.refused.text')),
        h('ul', { class: 'nf-refused__list' }, list.map(r => h('li', { class: 'nf-refused__row' },
          h('span', { class: 'nf-refused__lead' }, h('span', { class: 'mono' }, r.ip),
            h('span', { class: 'muted fineprint' }, t('settings.netflow.refused.value', { n: r.packets, age: LL.fmtAge(now - r.last), proto: t('settings.netflow.proto.' + r.version) }))),
          h('button', { class: 'btn btn--ghost btn--sm', type: 'button', onclick: () => {
            const have = lines(ex.value);
            if (!have.includes(r.ip)) ex.value = have.concat([r.ip]).join('\n');
            save.click();
          } }, t('settings.netflow.refused.allow'))))));
    }
    const save = h('button', { class: 'btn btn--ghost', type: 'button', onclick: async () => {
      LL.msg(msg, '');
      const exporters = lines(ex.value);
      if (on.checked && !exporters.length) { LL.msg(msg, t('settings.netflow.exporter_required'), 'error'); ex.focus(); return; }
      try {
        await api('/api/settings', { method: 'PUT', body: { netflow_enabled: on.checked, netflow_port: Number(port.value), netflow_exporters: exporters, netflow_lan_networks: lines(lan.value) } });
        LL.msg(msg, t('settings.saved'), 'ok');
        setTimeout(refresh, 600);
      } catch (e) { LL.msg(msg, LL.errText(e), 'error'); }
    } }, t('settings.paths.save'));
    refresh();
    return h('section', { class: 'card settings-card nf-card' }, h('h2', {}, t('settings.netflow.title')),
      h('p', { class: 'muted' }, t('settings.netflow.text')),
      h('label', { class: 'check' }, on, h('span', {}, t('settings.netflow.enable'))),
      h('div', { class: 'grid-2' }, h('div', {}, LL.field(t('settings.netflow.exporters'), ex, t('settings.netflow.exporters.hint')), suggest), LL.field(t('settings.netflow.port'), port, t('settings.netflow.port.hint'))),
      LL.field(t('settings.netflow.lan'), lan, t('settings.netflow.lan.hint')),
      h('p', { class: 'muted fineprint' }, t('settings.netflow.delay')),
      status, msg, h('div', { class: 'btn-row' }, save));
  };
  LL.view('paths', pathsView);

  // ------------------------------------------------------------------ "Where does it talk to?" on a card (device) and on the Internet tile
  /* GET /api/paths/device/<id>?window=: for a device its countries (the internet) and the devices of the network it talks to; for the
     Internet tile (id "internet") the devices that talk to the internet with their sums. Only countries, device names and bytes. */
  LL.talkSection = function (id) {
    const isNet = id === 'internet';
    let win = '24h';
    try { const w = localStorage.getItem('lanloom-paths-window'); if (PERIODS.includes(w)) win = w; } catch (e) { /* private mode */ }
    const body = h('div', { class: 'talk__body' }, h('div', { class: 'skeleton' }));
    const sw = h('div', { class: 'talk__period', role: 'group', 'aria-label': t('talk.period') });
    const sec = h('section', { class: 'detail__sec talk', 'data-sec': 'talk' }, h('h3', {}, t(isNet ? 'talk.title_net' : 'talk.title')), sw, body);
    const bytes = (tx, rx) => h('span', { class: 'talk__bytes mono' }, h('span', {}, '↑ ' + LL.fmtBytes(tx)), h('span', {}, '↓ ' + LL.fmtBytes(rx)));
    const row = (label, tx, rx, extra) => h('li', { class: 'talk__row' + (extra ? ' ' + extra : '') }, label, bytes(tx, rx));
    const who = (r, link) => link && !r.gone ? h('a', { class: 'talk__name', href: '#/devices/' + encodeURIComponent(r.id) }, devTitle(r)) :
      h('span', { class: 'talk__name' }, devTitle(r));
    function drawSwitch() {
      sw.replaceChildren(...PERIODS.map(p => h('button', { class: 'mf-chip' + (p === win ? ' is-on' : ''), type: 'button', 'aria-pressed': p === win ? 'true' : 'false',
        onclick: () => { win = p; try { localStorage.setItem('lanloom-paths-window', p); } catch (e) { /* private mode */ } drawSwitch(); load(); } }, t('paths.window.' + p))));
    }
    async function load() {
      let d;
      try { d = await api('/api/paths/device/' + encodeURIComponent(id) + '?window=' + win); }
      catch (e) { body.replaceChildren(h('p', { class: 'msg msg--error' }, LL.errText(e))); return; }
      const kids = [];
      if (isNet) {
        kids.push(d.devices.length ? h('ul', { class: 'talk__list' }, d.devices.map(r => row(h('span', { class: 'talk__lead' }, who(r, !r.self && r.id !== '~unknown'),
          h('span', { class: 'muted talk__sub' }, t('talk.countries', { n: r.countries }))), r.tx, r.rx))) : h('p', { class: 'muted' }, t('talk.none_net')));
        if (d.devices.length) kids.push(h('p', { class: 'muted talk__sum' }, t('talk.sum_net', { n: d.totals.devices, up: LL.fmtBytes(d.totals.tx), down: LL.fmtBytes(d.totals.rx) })));
      } else {
        const net = [];
        (d.countries || []).forEach(c => net.push(row(h('span', { class: 'talk__lead' }, h('span', { class: 'talk__name' }, countryName(c.cc)),
          h('span', { class: 'chip ' + (c.eu ? 'chip--muted' : 'chip--warn') + ' talk__eu' }, t(c.eu ? 'talk.eu' : 'talk.outside_eu'))), c.tx, c.rx)));
        if (d.own) net.push(row(h('span', { class: 'talk__name' }, t('settings.paths.own')), d.own.tx, d.own.rx));
        if (d.anycast) net.push(row(h('span', { class: 'talk__name', title: t('paths.anycast.hint') }, t('paths.anycast')), d.anycast.tx, d.anycast.rx));
        if (d.unassigned) net.push(row(h('span', { class: 'talk__name' }, t('paths.unassigned')), d.unassigned.tx, d.unassigned.rx));
        kids.push(h('h4', { class: 'talk__sub-h' }, t('talk.internet')));
        kids.push(net.length ? h('ul', { class: 'talk__list' }, net) : h('p', { class: 'muted' }, t('talk.none_internet')));
        kids.push(h('h4', { class: 'talk__sub-h' }, t('talk.lan')));
        kids.push((d.lan || []).length ? h('ul', { class: 'talk__list' }, d.lan.map(r => row(who(r, !r.self && r.id !== '~unknown'), r.tx, r.rx)))
          : h('p', { class: 'muted' }, t(d.source && d.source.netflow ? 'talk.none_lan' : 'talk.none_lan_hint')));
        kids.push(h('p', { class: 'muted talk__sum' }, t('talk.note')));
      }
      kids.push(h('a', { class: 'talk__more', href: '#/paths' }, t('talk.open_map')));
      body.replaceChildren(...kids);
    }
    drawSwitch();
    load();
    return sec;
  };
})();
