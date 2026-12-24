/* Port marks: a known port is never dropped silently (#51). Runs the real placement of portmarks.js under Node with a small fake
   host: a switch and an access point in one row, the cable between them ends at the side edge of the access point. In a narrow gap
   none of the usual spots fits (each would lie over one of the two tiles); the mark then takes the nearest free spot and hangs on a
   thin leash back to the cable end. With room in the gap nothing changes: the mark sits at the end, without a leash.
   Prints one JSON object; the pytest wrapper asserts on it. */
'use strict';
const path = require('path');
global.getComputedStyle = () => ({ fontFamily: 'system-ui' });
global.document = { hidden: false };
const PM = require(path.join(__dirname, '..', '..', 'lanloom', 'web', 'board', 'portmarks.js'));
PM._internals.setMeasure(t => t.length * 6);

const intersects = (a, b) => a.x0 < b.x1 && a.x1 > b.x0 && a.y0 < b.y1 && a.y1 > b.y0;
function row(gap, opts) {
  opts = opts || {};
  const sw = { id: 'sw', x: 500, y: 220, w: 196, h: 68 }, ap = { id: 'ap', x: 696 + gap, y: 220, w: 196, h: 68 };
  const tiles = { sw, ap };
  const E = [ap.x, ap.y + 8];                                // as the router draws it: 8 px below the top of both tiles
  const trace = { id: 'p:sw:ap', a: 'sw', b: 'ap', kind: 'lan', pts: [[sw.x + sw.w, E[1]], E], padA: { x: sw.x + sw.w, y: E[1], s: 'r' }, padB: { x: E[0], y: E[1], s: 'l' }, bundles: [] };
  const facts = [{ trace, end: 'b', link: 'uplink', parentName: 'Switch', deviceName: 'Access point', uplinkPort: '4', ownPort: '', radio: false }];
  const W = 1400, H = 700;
  const host = { el: { getBoundingClientRect: () => ({ left: 0, top: 0, right: W, bottom: H }) }, ready: () => true, size: () => ({ W, H }),
    view: () => ({ s: 1, x: 0, y: 0 }), measure() {}, animUntil: () => 0, tiles: () => tiles, labels: () => [], kindFilter: () => null, chain: () => null,
    highlighted: () => (opts.selected ? 'sw' : null), selectedId: () => (opts.selected ? 'sw' : null), obstacles: () => [], keepClear: () => [], color: () => '#3a8',
    traces: () => [trace], facts: () => facts, endmarkRects: () => opts.blocked || [], isTile: () => false, network: true, t: null,
    textRects: () => ({ free: [], tile: new Map([['sw', [{ x0: sw.x + 40, y0: sw.y + 12, x1: sw.x + 150, y1: sw.y + 28 }]], ['ap', [{ x0: ap.x + 40, y0: ap.y + 12, x1: ap.x + 170, y1: ap.y + 28 }]]]) }) };
  const pm = Object.create(PM.Portmarks.prototype);
  Object.assign(pm, { host, o: {}, dead: false, specs: [], marks: new Map(), list: [], alias: {}, hoverTrace: null, colors: new Map(), network: true,
    el: { style: { setProperty() {} } }, t: (k, v) => String(PM.STRINGS[k] || k).replace(/\{(\w+)\}/g, (m, x) => (v && v[x] != null ? v[x] : m)) });
  pm.draw = () => {};
  pm.content();
  const st = pm.state()[0] || null;
  if (!st) return { placed: false, known: pm.candidates().length };
  const r = { x0: st.x0, y0: st.y0, x1: st.x1, y1: st.y1 };
  const onEdge = st.leash && (Math.abs(st.leash[2] - r.x0) < 0.01 || Math.abs(st.leash[2] - r.x1) < 0.01 || Math.abs(st.leash[3] - r.y0) < 0.01 || Math.abs(st.leash[3] - r.y1) < 0.01);
  return { placed: true, known: pm.candidates().length, short: st.short, spot: st.spot, leash: st.leash, rect: r,
    overForeignTile: intersects(r, { x0: sw.x, y0: sw.y, x1: sw.x + sw.w, y1: sw.y + sw.h }),
    overOwnTile: intersects(r, { x0: ap.x + 10.5, y0: ap.y, x1: ap.x + ap.w, y1: ap.y + ap.h }),   // more than the edge band
    leashFromEnd: !!st.leash && st.leash[0] === E[0] && st.leash[1] === E[1], leashToMark: !!onEdge,
    dist: Math.hypot((r.x0 + r.x1) / 2 - E[0], (r.y0 + r.y1) / 2 - E[1]) };
}

const out = {};
out.wide = row(96);                       // room in the gap: as before, at the end, no leash
out.narrow = row(14);                     // no usual spot fits: last resort on a leash
out.narrowSelected = row(14, { selected: true });
// the usual spots taken by another label right at the end: still a mark, never over it
out.blocked = row(96, { blocked: [{ x0: 640, y0: 200, x1: 860, y1: 250 }] });
out.blockedClear = !!out.blocked.rect && !intersects({ x0: 638, y0: 198, x1: 862, y1: 252 }, out.blocked.rect);   // gap 2 kept
// the pure helper: everything taken → null; a free spot behind an obstacle is found, the leash starts at the end
{
  const LR = PM._internals.lastResort;
  out.pure = {
    none: LR([100, 100], [{ text: '4', w: 31 }], 15, () => false, null),
    found: LR([100, 100], [{ text: '4', w: 31 }], 15, r => r.y1 <= 90, null),
    radii: PM._internals.RESORT_RADII
  };
}
process.stdout.write(JSON.stringify(out));
