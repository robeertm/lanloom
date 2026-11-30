/* Lanloom — board layout: zones packed into a responsive grid, tiles in rows inside zones.
   Pure geometry (no DOM), usable in the window and under Node (tests). All numbers are CSS pixels. */
(function (root, factory) {
  const L = factory();
  if (typeof module === 'object' && module.exports) module.exports = L;
  else { root.Lanloom = root.Lanloom || {}; root.Lanloom.Layout = L; }
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  // Metrics. Tile size is fixed per mode; gaps are channels for the traces (multiples of the routing grid).
  const DESKTOP = {
    margin: 24, zoneGap: 24, padX: 24, padTop: 40, padBottom: 24,
    tileW: 196, tileH: 68, gapX: 44, gapY: 36, maxGapX: 96,
    // bus layout (zones with a parent): length of the drop line from the bus line onto a tile — longer than the port / band tag
    // that sits on it, so a stretch of the line stays visible above the tag; the zone gets the room (busPadTop, busGapY)
    drop: 24, busPadTop: 50, busGapY: 40,
    grid: 4, clearance: 2, legend: 72,
    // Router tuning of this board (host option of the core router): large tiles on a 4 px grid make the default, nearly exact
    // search far too slow, so the A* weighting is greedier; all costs stay at the router defaults (bundled traces need its
    // mostly orthogonal runs, which is also why the optional straightening pass stays off)
    router: { weight: 2.4 }
  };
  const COMPACT = {
    margin: 12, zoneGap: 18, padX: 12, padTop: 30, padBottom: 14,
    tileW: 0, tileH: 64, gapX: 16, gapY: 22, maxGapX: 16,
    drop: 11, busPadTop: 30, busGapY: 22,   // the phone layout has no bus lines (rails)
    grid: 3, clearance: 1.5, legend: 0, cols: 2
  };
  const COMPACT_MAX = 700;   // container widths up to this use the compact (phone) layout by default

  const KIND_ORDER = ['internet', 'router', 'switch', 'ap', 'hub', 'broker', 'nas', 'server', 'service', 'container', 'computer', 'self', 'phone', 'printer', 'tv', 'media', 'camera', 'iot', 'unknown'];

  function metrics(compact) { return Object.assign({}, compact ? COMPACT : DESKTOP); }

  // Group components into zones (unknown zone ids land in a synthetic "other" zone at the end)
  function groupZones(view) {
    const zones = (view.zones || []).map((z, i) => ({ id: String(z.id), title: z.title || '', kind: z.kind || null, span: z.span === 'full' ? 'full' : null, order: Number.isFinite(z.order) ? z.order : i, tier: Number.isFinite(z.tier) ? z.tier : null, parent: z.parent ? String(z.parent) : null, idx: i, items: [] }));
    const byId = new Map(zones.map(z => [z.id, z]));
    let other = null;
    (view.components || []).forEach(c => {
      let z = byId.get(String(c.zone));
      if (!z) {
        if (!other) { other = { id: '__other', title: null, kind: null, span: null, order: Infinity, idx: zones.length, items: [], synthetic: true }; zones.push(other); byId.set(other.id, other); }
        z = other;
      }
      z.items.push(c);
    });
    return zones.filter(z => z.items.length).sort((a, b) => (a.order - b.order) || (a.idx - b.idx));
  }

  const zoneWidth = (m, c) => 2 * m.padX + c * m.tileW + (c - 1) * m.gapX;
  // metrics of one zone: the boxes of the bus layout (with a parent) get more room for the drop lines onto their tiles
  const zoneMetrics = (m, z) => (z && z.parent && m.busPadTop ? Object.assign({}, m, { padTop: m.busPadTop, gapY: m.busGapY }) : m);
  const zoneHeight = (m, rows, z) => { const q = zoneMetrics(m, z); return q.padTop + rows * q.tileH + Math.max(0, rows - 1) * q.gapY + q.padBottom; };
  const colsFit = (m, w) => Math.max(1, Math.floor((w - 2 * m.padX + m.gapX) / (m.tileW + m.gapX)));

  // Pack non-full zones into rows: greedy by minimum width, then hand out remaining columns to the tallest zone.
  function packRow(m, zs, inner) {
    const cols = zs.map(z => Math.min(z.items.length, 2));
    const used = () => cols.reduce((s, c) => s + zoneWidth(m, c), 0) + (zs.length - 1) * m.zoneGap;
    for (let guard = 0; guard < 400; guard++) {
      let best = -1, bestRows = 0;
      zs.forEach((z, i) => {
        if (cols[i] >= z.items.length) return;
        const r = Math.ceil(z.items.length / cols[i]);
        if (r <= 1) return;
        if (r > bestRows || (r === bestRows && best >= 0 && z.items.length > zs[best].items.length)) { bestRows = r; best = i; }
      });
      if (best < 0) break;
      cols[best]++;
      if (used() > inner) { cols[best]--; break; }
    }
    return cols;
  }

  /* Bus layout (zones with a parent): a block of several tile rows is hung on ONE vertical line in a column gap (or beside the
     block), and that line should start right under the parent tile, so the way from the parent to the tiles has no detour.
     The block is moved sideways, as little as possible and never out of its box, until such a line lies under the parent. */
  function underParent(m, x0, gridW, cols, gap, box, parent, clear) {
    const lo = parent.x + 14, hi = parent.x + parent.w - 14;
    if (hi <= lo) return null;
    const offs = [-m.padX / 2];
    for (let k = 1; k < cols; k++) offs.push(k * (m.tileW + gap) - gap / 2);
    offs.push(gridW + m.padX / 2);
    const xmin = box.x + m.padX, xmax = box.x + box.w - m.padX - gridW;
    if (xmax < xmin) return null;
    // aim at the middle of the parent first (a line near the edge of the tile looks like an accident), the whole tile second;
    // the line must run down to the box without meeting a tile of a box in between (clear)
    const mid = parent.x + parent.w / 2;
    let best = null;
    [[Math.max(lo, mid - 40), Math.min(hi, mid + 40)], [lo, hi]].forEach(([a, b]) => {
      if (best !== null) return;
      offs.forEach(o => {
        for (let xl = Math.ceil(a / 4) * 4; xl <= b; xl += 4) {
          const nx = xl - o;
          if (nx < xmin - 0.01 || nx > xmax + 0.01 || (clear && !clear(xl))) continue;
          if (best === null || Math.abs(nx - x0) < Math.abs(best - x0)) best = nx;
        }
      });
    });
    return best === null ? null : Math.round(best);
  }

  /* Widths of the boxes of a row (left to right, parents' middles pxs): the border between two boxes lies in the middle between their
     parents, as far as the minimum widths allow. The widths add up to the row exactly. */
  function alignedWidths(m, mins, pxs, inner) {
    const n = mins.length, end = m.margin + inner, ws = [];
    let left = m.margin;
    for (let i = 0; i < n - 1; i++) {
      const lowest = left + mins[i];
      let highest = end - (n - 1 - i) * m.zoneGap;
      for (let j = i + 1; j < n; j++) highest -= mins[j];
      const target = (pxs[i] + pxs[i + 1]) / 2 - m.zoneGap / 2;
      const e = Math.round(Math.min(Math.max(target, lowest), Math.max(lowest, highest)));
      ws.push(e - left);
      left = e + m.zoneGap;
    }
    ws.push(end - left);
    return ws;
  }

  // Place the tiles of one zone into its box
  function placeTiles(m0, z, box, cols, centre, tiles) {
    const m = zoneMetrics(m0, z);
    const parentTile = z.parent ? tiles[z.parent] : null;
    const innerW = box.w - 2 * m.padX;
    const n = z.items.length, rows = Math.ceil(n / cols);
    const spread = () => {
      let gap = m.gapX, x0 = box.x + m.padX;
      if (cols > 1) {
        const spare = innerW - cols * m.tileW - (cols - 1) * m.gapX;
        gap = Math.min(m.maxGapX, m.gapX + Math.max(0, spare) / (cols - 1));
      }
      return { gap, gridW: cols * m.tileW + (cols - 1) * gap };
    };
    let { gap, gridW } = spread();
    const home = (g, w) => (centre || cols === 1 ? box.x + Math.round((box.w - w) / 2) : box.x + m.padX + Math.round((innerW - w) / 2));
    let x0 = home(gap, gridW);
    // bus layout (zones with a parent): a block of several rows hangs on one vertical line in a column gap; that line should start
    // under the parent tile. First by moving the block, then (tight columns) with more room to move.
    if (parentTile && Math.ceil(n / cols) > 1 && cols > 1) {
      const clear = x => !Object.values(tiles).some(t => t.id !== parentTile.id && x > t.x - 3 && x < t.x + t.w + 3 && t.y + t.h > parentTile.y + parentTile.h && t.y < box.y);
      let hit = underParent(m, x0, gridW, cols, gap, box, parentTile, clear);
      if (hit === null && gap > m.gapX) {
        const tight = cols * m.tileW + (cols - 1) * m.gapX;
        hit = underParent(m, home(m.gapX, tight), tight, cols, m.gapX, box, parentTile, clear);
        if (hit !== null) { gap = m.gapX; gridW = tight; }
      }
      if (hit !== null) x0 = hit;
    }
    // vertical: rows start at the top, a shorter zone in a row keeps its tiles at the top
    z.items.forEach((c, i) => {
      const r = Math.floor(i / cols), k = i % cols;
      // last row with fewer tiles: same columns, left-aligned (keeps the grid), centred for centred zones
      let xr = x0;
      if (centre && r === rows - 1) { const left = n - r * cols; if (left < cols) xr = box.x + Math.round((box.w - (left * m.tileW + (left - 1) * gap)) / 2); }
      const x = Math.round(xr + k * (m.tileW + gap)), y = Math.round(box.y + m.padTop + r * (m.tileH + m.gapY));
      tiles[c.id] = { id: c.id, zone: z.id, x, y, w: m.tileW, h: m.tileH };
    });
  }

  /* compute(view, {width, compact}) →
     { w, h, compact, m, zones:[{id,title,x,y,w,h,count,cols,synthetic}], tiles:{id:{x,y,w,h,zone}}, order:[ids] } */
  function compute(view, opts) {
    opts = opts || {};
    const width = Math.max(240, Math.floor(opts.width || 1200));
    const compact = opts.compact == null ? width <= COMPACT_MAX : !!opts.compact;
    const m = metrics(compact);
    const inner = width - 2 * m.margin;
    if (compact) m.tileW = Math.floor((inner - 2 * m.padX - m.gapX) / 2);
    const zs = groupZones(view);
    const tiles = {}, zones = [];
    let y = m.margin;
    const addZone = (z, box, cols, centre) => {
      zones.push({ id: z.id, title: z.title, synthetic: !!z.synthetic, x: box.x, y: box.y, w: box.w, h: box.h, count: z.items.length, cols });
      placeTiles(m, z, box, cols, centre, tiles);
    };
    if (compact) {
      zs.forEach(z => {
        const rows = Math.ceil(z.items.length / m.cols);
        const box = { x: m.margin, y, w: inner, h: zoneHeight(m, rows, z) };
        addZone(z, box, m.cols, false);   // never centred: the rails rely on exactly two tile columns
        y += box.h + m.zoneGap;
      });
    } else {
      let row = [];
      const flush = () => {
        if (!row.length) return;
        // bus layout: the boxes of a row follow the order of their parents in the row above (a box never lies on the far side of its parent)
        const px = z => { const t = z.parent && tiles[z.parent]; return t ? t.x + t.w / 2 : null; };
        if (row.some(z => px(z) != null)) {
          row = row.map((z, i) => ({ z, i, x: px(z) })).sort((a, b) => (a.x == null) - (b.x == null) || (a.x != null && b.x != null && a.x - b.x) || a.i - b.i).map(e => e.z);
        }
        const cols = packRow(m, row, inner);
        // bus layout: no more columns than the rows need (10 tiles in 2 rows are 5 + 5, not 6 + 4) — the spare room lets the block move under its parent
        row.forEach((z, i) => { if (z.parent && cols[i] > 1) { const r = Math.ceil(z.items.length / cols[i]); cols[i] = Math.ceil(z.items.length / r); } });
        const widths = cols.map(c => zoneWidth(m, c));
        const used = widths.reduce((s, w) => s + w, 0) + (row.length - 1) * m.zoneGap;
        const spare = Math.max(0, inner - used), total = widths.reduce((s, w) => s + w, 0);
        const h = Math.max(...row.map((z, i) => zoneHeight(m, Math.ceil(z.items.length / cols[i]), z)));
        // bus layout: the spare room is shared so that every box reaches under its parent (the middle between two parents is the border)
        const pxs = row.map(px);
        const aligned = row.length > 1 && pxs.every(v => v != null) ? alignedWidths(m, widths, pxs, inner) : null;
        let x = m.margin;
        row.forEach((z, i) => {
          const last = i === row.length - 1;
          const w = aligned ? aligned[i] : last ? (m.margin + inner - x) : Math.round(widths[i] + spare * widths[i] / total);
          addZone(z, { x, y, w, h }, cols[i], false);
          x += w + m.zoneGap;
        });
        y += h + m.zoneGap;
        row = [];
      };
      zs.forEach(z => {
        if (z.span === 'full') {
          flush();
          const maxCols = colsFit(m, inner);
          const cols = Math.min(maxCols, z.items.length);
          const rows = Math.ceil(z.items.length / cols);
          const centre = z.items.length < maxCols;
          addZone(z, { x: m.margin, y, w: inner, h: zoneHeight(m, rows, z) }, cols, centre);
          y += zoneHeight(m, rows, z) + m.zoneGap;
          return;
        }
        // zones with a tier (bus layout, board/tiers.js): every tier starts a row of its own, so the rows follow the chain
        if (row.length && z.tier != null && row[row.length - 1].tier !== z.tier) flush();
        const need = zoneWidth(m, Math.min(z.items.length, 2));
        const now = row.reduce((s, r) => s + zoneWidth(m, Math.min(r.items.length, 2)), 0) + row.length * m.zoneGap;
        if (row.length && now + need > inner) flush();
        row.push(z);
      });
      flush();
    }
    const h = Math.max(y - (zs.length ? m.zoneGap : 0) + m.margin + m.legend, 160);
    return { w: width, h, compact, m, zones, tiles, order: (view.components || []).map(c => c.id).filter(id => tiles[id]) };
  }

  // Router input from a layout and the view's traces (only traces whose both ends are visible)
  // opts = { Router, titleWidth: {zone: px}, groupOf(trace, end) → bundle key | null }
  function routerSpec(layout, view, opts) {
    opts = opts || {};
    const m = layout.m;
    const tiles = Object.values(layout.tiles).map(t => ({ id: t.id, x: t.x, y: t.y, w: t.w, h: t.h }));
    const soft = [], lines = [];
    layout.zones.forEach(z => {
      const tw = Math.min(z.w - 32, (opts.titleWidth && opts.titleWidth[z.id]) || 160);
      soft.push({ x: z.x + 10, y: z.y - 10, w: tw + 20, h: 22 });
      lines.push([z.x, z.y, z.x + z.w, z.y], [z.x, z.y + z.h, z.x + z.w, z.y + z.h], [z.x, z.y, z.x, z.y + z.h], [z.x + z.w, z.y, z.x + z.w, z.y + z.h]);
    });
    const seen = new Set();
    const nets = [];
    (view.traces || []).forEach(t => {
      if (!t || t.a === t.b || !layout.tiles[t.a] || !layout.tiles[t.b] || seen.has(t.id)) return;
      seen.add(t.id);
      const n = { id: String(t.id), a: t.a, b: t.b, kind: t.kind || 'lan' };
      // bundled traces: members of one group (same key at an end) may share cells and pads in the router
      if (opts.groupOf) { const ga = opts.groupOf(t, t.a), gb = opts.groupOf(t, t.b); if (ga) n.groupA = ga; if (gb) n.groupB = gb; }
      nets.push(n);
    });
    const R = opts.Router;
    const ordered = R ? R.orderNets(nets, layout.tiles) : nets;
    const spec = { w: layout.w, h: Math.ceil(layout.h), p: m.grid, kl: m.clearance, tiles, soft, lines, nets: ordered };
    if (m.router) Object.assign(spec, m.router);
    return spec;
  }

  // Structure key: changes only when ids or positions change (not on live frames or text edits)
  function structureKey(spec) {
    return JSON.stringify([spec.w, spec.h, spec.p, spec.tiles.map(t => [t.id, t.x, t.y, t.w, t.h]), spec.nets.map(n => [n.id, n.a, n.b])]);
  }

  return { compute, routerSpec, structureKey, groupZones, metrics, DESKTOP, COMPACT, COMPACT_MAX, KIND_ORDER };
});
