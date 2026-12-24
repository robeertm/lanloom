/* Lanloom — the 3D view as a small data centre: where every device stands, and the way of every cable and radio link
   (core module, API = 1). Pure: no DOM, no WebGL, tested under Node; the renderer is board/scene3d.js.

   The room: a tiled floor, low walls, one or more racks along the back wall with the network gear (gateway at the top, then
   the switches, then storage and servers), and in front of them one table per network (VLAN or address range) with its
   devices as little models. Access points hang from the ceiling above the table that holds most of their clients. The
   Internet is a plate on the back wall above the gateway's rack.

   Every physical link is drawn the way a real one would run: a patch cable sags between two units of one rack, a cable to a
   table drops from its port to the floor, runs along the aisle in front of the racks, then straight to its table, climbs the
   table's back edge and ends at the back of the device; the cable of an access point climbs the rack and hangs across to the
   ceiling. Radio links are arcs through the air from the access point to the device (packets fly along them); guests on a
   host are a dotted arc. Device kinds become models from the kind the classifier gave and neutral words in the name (laptop,
   speaker, console, ...) and, where the name says nothing, the maker of the device; see deviceType().

   arrange(view, { zone, only }) → {
     nodes   { id, kind, type, title, status, grade, metric, level, zone, place: rack|table|ceiling|wall, rack, unit, island,
               x, y, z, yaw, scale, top, pick, parent, link, loose, infra }        (y is up; x, y, z = where the model stands)
     links   { id, a, b, kind, medium: cable|air|virtual, tone, width, band, quality, pts: [[x, y, z]…], seg, L }
     racks   { i, x, z, used: [[unit, units]…] }      islands { key, zone, title, tone, x, z, w, d, x0, x1, z0, z1, loose, n }
     room    { x0, x1, z0, z1, wall, ceil, aisle: [z0, z1] }     order (keyboard order)   levels (steps of the chain in use)
     bounds  { span, cx, cz, height } }
   Everything else here is small and pure as well: roundPath, hang, arc, along, budget, orbit, project, fitCamera. */
(function (root, factory) {
  const isNode = typeof module === 'object' && module.exports;
  const R = factory(isNode ? require('./tree.js') : null, isNode ? require('./models3d.js') : null);
  if (isNode) module.exports = R;
  else {
    root.Lanloom = root.Lanloom || {};
    root.Lanloom.Room3D = R;
  }
})(typeof self !== 'undefined' ? self : this, function (TreeArg, ModelsArg) {
  'use strict';

  const tree = () => TreeArg || (typeof self !== 'undefined' && self.Lanloom && self.Lanloom.Tree) || null;
  const models = () => ModelsArg || (typeof self !== 'undefined' && self.Lanloom && self.Lanloom.Models3D) || null;

  const GRADES = ['realtime', 'near', 'periodic', 'sluggish', 'interrupted', 'unknown'];
  const KIND_LEVEL = { internet: 0, router: 1, gateway: 1, firewall: 1, switch: 2, ap: 2 };
  const GATEWAYS = new Set(['router', 'gateway', 'firewall']);
  const RACKABLE = new Set(['nas', 'server', 'self']);
  const NET_DEVICES = new Set(['router', 'gateway', 'firewall', 'switch', 'ap']);     // gone = red with a warning light
  const NET_TONES = ['net0', 'net1', 'net2', 'net3', 'net4', 'net5'];
  const SOFT = { ct: 'virtual', r: 'radio', m: 'radio' };   // links outside the chain that still say where a device belongs
  const CELL_X = 0.92, CELL_Z = 0.86, PAD = 0.24;     // one device per cell on a table, the border of the table
  const TABLE_ZOOM = 1.3;                              // devices on a table are shown this much larger than life (a miniature)
  const BLADE_X = 0.17, BLADE_Z = 0.62;                // containers stand as blades side by side in a tray
  const AISLE = 1.45;                                  // between the rack fronts and the first row of tables
  const GAP_X = 0.62, GAP_Z = 0.8;                     // between two tables
  const AP_Y = 2.35, CEIL = 2.95, WALL = 2.6;          // access point disc, ceiling (top of the rods), wall height
  const FLOOR_Y = 0.022;                               // a cable lying on the floor
  const WIDTH = { uplink: 0.042, trunk: 0.032, cable: 0.024, patch: 0.02 };

  // ---------------------------------------------------------------- device kinds → models
  const W = re => new RegExp('(^|[^a-z0-9])(' + re + ')([^a-z]|$)');
  const WORDS = {
    console: W('console|gaming|games?|game ?box'),
    laptop: W('laptop|notebook|book'),
    desktop: W('desktop|workstation|tower|pc|studio|computer'),
    tablet: W('tablet|pad|tab|e-?reader'),
    phone: W('phone|mobile|handset|smartphone'),
    speaker: W('speaker|sound ?bar|soundbar|audio|sound|stereo|amp|radio'),
    sbc: W('sbc|pi\\d?|pi\\d-\\w+|single[- ]?board|board'),
    minipc: W('mini ?pc|mini|micro|tiny|nano|box ?pc'),
    plug: W('plug|socket|outlet|relay|power ?strip|switch ?plug'),
    bulb: W('light|lights|lamp|bulb|strip|led|led ?strip|dimmer'),
    sensor: W('sensor|thermo\\w*|thermostat|meter|air|climate|humidity|temp\\w*|weather|inverter|solar|battery|smoke|leak'),
    robot: W('vacuum|robot|mower|hoover|cleaner'),
    tv: W('tv|television|telly|display|beamer|projector|screen'),
    camera: W('cam|camera|doorbell|webcam|nvr|cctv'),
    printer: W('printer|print|scanner|mfp|plotter'),
    mediabox: W('player|stream\\w*|receiver|media|box|stick'),
    hub: W('hub|bridge|coordinator|controller|gateway')
  };
  const has = (k, s) => WORDS[k].test(s);
  /* the model of a device: from its kind and neutral words in its name; `link` is the kind of its link (cable, radio, virtual).
     `maker` (optional) is the manufacturer: where no word of the name picks a model, a maker that reads like a small board still
     gives the board model, but only where that model is one of the choices for the kind (never for a hub) */
  function deviceType(kind, title, link, maker) {
    const s = String(title || '').toLowerCase();
    const pick = list => list.find(k => has(k, s));
    const board = has('sbc', String(maker || '').toLowerCase());
    const pickOr = list => pick(list) || (board && list.includes('sbc') ? 'sbc' : undefined);
    if (link === 'virtual' && !['router', 'switch', 'ap', 'internet'].includes(kind)) return kind === 'container' ? 'container' : 'vm';
    switch (kind) {
      case 'internet': return 'internet';
      case 'router': case 'gateway': case 'firewall': return 'gateway';
      case 'switch': return 'switch';
      case 'ap': return 'ap';
      case 'nas': return 'nas';
      case 'server': case 'self': case 'broker': case 'service': return pickOr(['sbc', 'desktop', 'minipc']) || 'server';
      case 'computer': return pickOr(['console', 'tablet', 'laptop', 'sbc', 'minipc', 'desktop']) || (link === 'radio' ? 'laptop' : 'desktop');
      case 'phone': return has('tablet', s) ? 'tablet' : 'phone';
      case 'printer': return 'printer';
      case 'tv': return has('console', s) ? 'console' : 'tv';
      case 'media': return pick(['console', 'speaker', 'tv']) || 'mediabox';
      case 'camera': return 'camera';
      case 'hub': return has('sbc', s) ? 'sbc' : 'hub';
      case 'container': return 'container';
      case 'iot': return pick(['camera', 'robot', 'speaker', 'bulb', 'plug', 'sensor', 'printer', 'tv']) || 'plug';
      default: return pickOr(['console', 'laptop', 'tablet', 'phone', 'printer', 'camera', 'tv', 'speaker', 'robot', 'bulb', 'plug', 'sensor', 'sbc', 'desktop']) || 'unknown';
    }
  }
  const levelOfKind = k => (KIND_LEVEL[k] != null ? KIND_LEVEL[k] : 3);
  const hash = s => { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return (h >>> 0) / 4294967296; };
  const portNo = v => { const m = String(v == null ? '' : v).match(/(\d+)(?!.*\d)/); return m ? parseInt(m[1], 10) : 0; };
  function bandTone(band) {
    const m = String(band == null ? '' : band).replace(',', '.').match(/(\d+(?:\.\d+)?)/);
    const f = m ? parseFloat(m[1]) : 0;
    if (!f) return { tone: 'b5', band: '' };
    if (f < 3 || (f > 2000 && f < 3000)) return { tone: 'b24', band: '2.4' };
    if (f >= 5.9 && f < 8 || f > 5900) return { tone: 'b6', band: '6' };
    return { tone: 'b5', band: '5' };
  }
  /* signal strength in dBm → 0.15 (very weak) … 1 (strong); no reading counts as good */
  const quality = dbm => (typeof dbm === 'number' && dbm === dbm ? Math.max(0.15, Math.min(1, (dbm + 90) / 35)) : 1);

  // ---------------------------------------------------------------- paths
  const lerp3 = (a, b, f) => [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f];
  const dist3 = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
  /* a polyline through corner points with every inner corner rounded (radius r, at most half of each leg), sampled about every
     `step`: the way a cable bends */
  function roundPath(pts, r, step) {
    pts = pts.filter((p, i) => i === 0 || dist3(p, pts[i - 1]) > 1e-6);
    if (pts.length < 3) return pts.map(p => p.slice());
    step = step || 0.06;
    const out = [pts[0].slice()];
    const line = (a, b) => { const n = Math.max(1, Math.ceil(dist3(a, b) / (step * 3))); for (let k = 1; k <= n; k++) out.push(lerp3(a, b, k / n)); };
    let from = pts[0];
    for (let i = 1; i < pts.length - 1; i++) {
      const a = pts[i - 1], c = pts[i], b = pts[i + 1];
      const la = dist3(a, c), lb = dist3(c, b);
      const k = Math.min(r, la / 2, lb / 2);
      const p0 = lerp3(c, a, k / (la || 1)), p1 = lerp3(c, b, k / (lb || 1));
      line(from, p0);
      const n = Math.max(2, Math.ceil((k * 1.6) / step));
      for (let j = 1; j <= n; j++) {
        const t = j / n, u = 1 - t;
        out.push([u * u * p0[0] + 2 * u * t * c[0] + t * t * p1[0], u * u * p0[1] + 2 * u * t * c[1] + t * t * p1[1], u * u * p0[2] + 2 * u * t * c[2] + t * t * p1[2]]);
      }
      from = p1;
    }
    line(from, pts[pts.length - 1]);
    return out;
  }
  /* a hanging span from a to b: a parabola (close to a catenary for a light sag) that never goes through the floor */
  function hang(a, b, sag, n) {
    n = n || Math.max(8, Math.ceil(dist3(a, b) / 0.12));
    const out = [];
    for (let k = 0; k <= n; k++) { const t = k / n, p = lerp3(a, b, t); p[1] = Math.max(FLOOR_Y, p[1] - sag * 4 * t * (1 - t)); out.push(p); }
    return out;
  }
  /* an arc through the air from a to b (a quadratic curve whose middle is `lift` above the higher end) */
  function arc(a, b, lift, n) {
    n = n || Math.max(10, Math.ceil(dist3(a, b) / 0.1));
    const c = lerp3(a, b, 0.5); c[1] = Math.max(a[1], b[1]) + lift;
    const out = [];
    for (let k = 0; k <= n; k++) { const t = k / n, u = 1 - t; out.push([u * u * a[0] + 2 * u * t * c[0] + t * t * b[0], u * u * a[1] + 2 * u * t * c[1] + t * t * b[1], u * u * a[2] + 2 * u * t * c[2] + t * t * b[2]]); }
    return out;
  }
  function cubic(a, c1, c2, b, n) {
    const out = [];
    for (let k = 0; k <= n; k++) {
      const t = k / n, u = 1 - t, w0 = u * u * u, w1 = 3 * u * u * t, w2 = 3 * u * t * t, w3 = t * t * t;
      out.push([0, 1, 2].map(i => w0 * a[i] + w1 * c1[i] + w2 * c2[i] + w3 * b[i]));
    }
    return out;
  }
  function withLength(pts) {
    const seg = [0];
    for (let i = 1; i < pts.length; i++) seg.push(seg[i - 1] + dist3(pts[i], pts[i - 1]));
    return { pts, seg, L: seg[seg.length - 1] || 0 };
  }
  // the point at fraction u (0..1) of a path
  function along(link, u) {
    const p = link.pts, s = link.seg;
    if (!p.length) return [0, 0, 0];
    if (p.length === 1 || !link.L) return p[0].slice();
    const d = Math.max(0, Math.min(1, u)) * link.L;
    let lo = 1, hi = s.length - 1;
    while (lo < hi) { const m = (lo + hi) >> 1; if (s[m] < d) lo = m + 1; else hi = m; }
    const i = lo, len = s[i] - s[i - 1] || 1, f = (d - s[i - 1]) / len;
    return lerp3(p[i - 1], p[i], f);
  }

  // ---------------------------------------------------------------- the room
  function arrange(view, opts) {
    const M = models(), Tr = tree();
    const b = Tr ? Tr.build(view, opts || {}) : { roots: [], other: null, items: [] };
    const comps = new Map(((view && view.components) || []).map(c => [c.id, c]));
    const zoneList = ((view && view.zones) || []).slice();
    const zoneInfo = new Map(zoneList.map((z, i) => [z.id, { i, order: z.order != null ? z.order : i, title: z.title || '' }]));
    const nodes = [], byId = new Map(), kids = new Map();
    let looseNow = false;
    const walk = (n, parentLevel, parent) => {
      const level = n.group ? 3 : Math.max(parentLevel, levelOfKind(n.kind));
      if (!n.group) {
        const c = comps.get(n.id) || {};
        const node = { id: n.id, kind: n.kind || 'unknown', title: n.title || '', subtitle: n.subtitle || '', status: n.status || 'unknown',
          grade: GRADES.includes(n.grade) ? n.grade : 'unknown', metric: c.metric || '', level, zone: c.zone || n.zone || '', parent: parent || null,
          link: n.link || null, loose: looseNow, count: n.count || 0, x: 0, y: 0, z: 0, yaw: 0, scale: 1 };
        nodes.push(node); byId.set(n.id, node);
        if (parent) { if (!kids.has(parent)) kids.set(parent, []); kids.get(parent).push(node); }
      }
      (n.children || []).forEach(ch => walk(ch, level, n.group ? null : n.id));
    };
    b.roots.forEach(n => walk(n, 0, null));
    if (b.other) { looseNow = true; walk(b.other, 0, null); looseNow = false; }
    /* a device outside the physical chain may still hang on something: a container on its host, a guest on its hypervisor, a
       device of a smart-home radio network on its coordinator. Those links come along as radio or dotted guest links (never a
       cable), so the device stands next to its kin instead of on a heap; it still counts as "not in the chain yet". */
    const soft = new Map();
    ((view && view.traces) || []).forEach(tr => {
      const pre = String(tr.id || '').split(':')[0];
      if (!SOFT[pre] || soft.has(tr.b) || tr.a === tr.b) return;
      const c = byId.get(tr.b), p = byId.get(tr.a);
      if (!c || !p || !c.loose || c.parent) return;
      soft.set(tr.b, { parent: tr.a, link: { id: tr.id, kind: SOFT[pre], port: null, own_port: null, band: null, signal: null, mesh: (tr.phys || {}).mesh || 'mesh' } });
    });
    soft.forEach((v, id) => {
      // no loops: the new parent must not hang below the device itself
      for (let cur = v.parent, k = 0; cur && k < 64; k++) { if (cur === id) return; const x = soft.get(cur); cur = x ? x.parent : (byId.get(cur) || {}).parent; }
      const n = byId.get(id);
      n.parent = v.parent; n.link = v.link;
      if (!kids.has(v.parent)) kids.set(v.parent, []);
      kids.get(v.parent).push(n);
    });
    const hostOf = new Set();
    kids.forEach((list, pid) => { if (list.some(k => k.link && k.link.kind === 'virtual')) hostOf.add(pid); });

    // where each device goes (chain order: a parent is placed before its children)
    nodes.forEach(n => {
      const p = n.parent ? byId.get(n.parent) : null, lk = n.link ? n.link.kind : null;
      const host = hostOf.has(n.id) && ['unknown', 'computer', 'server', 'self'].includes(n.kind);
      const coordinator = n.kind === 'ap' && (n.loose || (comps.get(n.id) || {}).radio);
      if (n.kind === 'internet') n.place = 'wall';
      else if (n.kind === 'ap' && !coordinator) n.place = 'ceiling';
      else if (!n.loose && GATEWAYS.has(n.kind) && (!p || p.place === 'wall' || p.place === 'rack')) n.place = 'rack';
      else if (!n.loose && n.kind === 'switch' && (!p || p.place === 'rack' || p.place === 'wall') && lk !== 'radio') n.place = 'rack';
      else if (!n.loose && (RACKABLE.has(n.kind) || host) && p && p.place === 'rack' && lk !== 'radio' && lk !== 'virtual') n.place = 'rack';
      else n.place = 'table';
      n.type = host ? 'server' : coordinator ? ((comps.get(n.id) || {}).radio || /^rn:/.test(n.id) ? 'hub' : 'ap') : deviceType(n.kind, n.title, lk, (comps.get(n.id) || {}).vendor);
      n.coordinator = !!coordinator;
      if (n.place === 'rack') n.type = GATEWAYS.has(n.kind) ? 'gateway' : n.kind === 'switch' ? 'switch' : n.kind === 'nas' ? 'nas' : 'server';
      else if (n.place === 'table') n.type = { gateway: 'deskswitch', switch: 'deskswitch', nas: 'nasdesk', server: 'minipc' }[n.type] || n.type;
      n.infra = NET_DEVICES.has(n.kind);
      // a container on the table of its host's containers is a blade in a tray
      if (n.type === 'container' && /^containers:/.test(n.zone || '')) n.type = 'blade';
      const sp = M ? M.spec(n.type) : { top: 0.2, pick: 0.2, scale: 1, w: 0.4, d: 0.4 };
      // larger than life on a table, but never wider or deeper than its cell
      n.scale = n.place !== 'table' || n.type === 'blade' ? 1
        : Math.max(0.6, Math.min((sp.scale || 1) * TABLE_ZOOM, 1.75, CELL_X * 0.9 / Math.max(0.05, sp.w), CELL_Z * 0.92 / Math.max(0.05, sp.d)));
      n.top = sp.top * n.scale; n.pick = sp.pick * n.scale; n.lift0 = n.place === 'table' ? -(sp.bottom || 0) * n.scale : 0;
    });

    // racks: gateway first, then the switches, storage, servers; a free unit between the groups when there is room
    const RK = M ? M.RACK : { w: 1, d: 0.94, h: 2.12, plinth: 0.1, units: 16, U: 0.11, unitD: 0.72 };
    const prio = n => (n.type === 'gateway' ? 0 : n.type === 'switch' ? 1 : n.type === 'nas' ? 2 : 3);
    const inRack = nodes.filter(n => n.place === 'rack').map((n, i) => [n, i]).sort((x, y) => prio(x[0]) - prio(y[0]) || x[1] - y[1]).map(x => x[0]);
    const racks = [];
    let cur = null;
    inRack.forEach(n => {
      const u = (M ? M.spec(n.type).rackU : 1) || 1;
      if (!cur || cur.fill + u > RK.units) { cur = { i: racks.length, fill: 0, used: [], last: -1 }; racks.push(cur); }
      if (cur.used.length && cur.last !== prio(n) && cur.fill + 1 + u <= RK.units) cur.fill += 1;
      n.rack = cur.i; n.unit = cur.fill; cur.used.push([cur.fill, u]); cur.fill += u; cur.last = prio(n);
    });
    const rackGap = 0.14, rackRow = racks.length ? racks.length * RK.w + (racks.length - 1) * rackGap : 0;
    const rackTop = RK.plinth + 0.04 + RK.units * RK.U, front = RK.d / 2;
    racks.forEach(r => { r.x = (r.i - (racks.length - 1) / 2) * (RK.w + rackGap); r.z = 0; delete r.fill; delete r.last; });
    inRack.forEach(n => {
      const r = racks[n.rack], u = (M ? M.spec(n.type).rackU : 1) || 1;
      n.x = r.x; n.z = front - (RK.unitD || 0.72) / 2 - 0.03; n.y = rackTop - (n.unit + u) * RK.U + 0.006;
    });

    // tables: one per network (zone); a desk switch joins the network of most of its devices; devices in no chain get their own
    const tabled = nodes.filter(n => n.place === 'table');
    const majority = n => {
      const c = new Map();
      (kids.get(n.id) || []).forEach(k => { if (k.zone) c.set(k.zone, (c.get(k.zone) || 0) + 1); });
      let best = n.zone, bn = 0;
      c.forEach((v, z) => { if (v > bn) { bn = v; best = z; } });
      return best;
    };
    const islands = [], islandOf = new Map(), firstSeen = new Map();
    tabled.forEach((n, i) => {
      const key = (n.type === 'deskswitch' ? majority(n) : n.zone) || (n.loose ? '__loose' : '__other');
      if (!islandOf.has(key)) { islandOf.set(key, { key, zone: key.startsWith('__') ? '' : key, members: [], loose: key === '__loose' }); firstSeen.set(key, i); }
      islandOf.get(key).members.push(n);
    });
    const zOrder = k => (k === '__loose' ? 1e9 : zoneInfo.has(k) ? zoneInfo.get(k).order : 1e6);
    [...islandOf.values()].sort((x, y) => zOrder(x.key) - zOrder(y.key) || firstSeen.get(x.key) - firstSeen.get(y.key)).forEach((isl, i) => {
      isl.i = i;
      isl.title = isl.zone && zoneInfo.has(isl.zone) ? zoneInfo.get(isl.zone).title : '';
      const zk = isl.zone.split(':')[0];
      isl.tone = isl.loose ? 'trunk' : zk === 'radio' ? 'mesh' : zk === 'containers' || zk === 'guests' ? 'virtual'
        : NET_TONES[islands.filter(x => !x.loose && /^(net|cabling)/.test(x.zone || 'net')).length % NET_TONES.length];
      // a table of devices that are all outside the chain says so on its sign
      isl.loose = isl.loose || isl.members.every(m => m.loose);
      const n = isl.members.length;
      isl.tray = isl.members.every(m => m.type === 'blade');
      isl.cx = isl.tray ? BLADE_X : CELL_X; isl.cz = isl.tray ? BLADE_Z : CELL_Z;
      isl.cols = isl.tray ? Math.min(12, n) : Math.max(1, Math.min(9, Math.ceil(Math.sqrt(n * 1.7))));
      isl.rows = Math.ceil(n / isl.cols);
      isl.cols = Math.min(isl.cols, n);
      const pad = isl.tray ? PAD + 0.1 : PAD;
      isl.w = Math.max(isl.tray ? 1.0 : 0, isl.cols * isl.cx + 2 * pad); isl.d = isl.rows * isl.cz + 2 * PAD; isl.n = n;
      islands.push(isl);
    });
    // rows of tables in front of the racks, about as wide as the whole is deep, so the room stays roughly square
    const area = islands.reduce((s, x) => s + (x.w + GAP_X) * (x.d + GAP_Z), 0);
    const target = Math.max(rackRow + 1, Math.sqrt(area) * 1.2, ...islands.map(x => x.w), 4);
    const rows = [];
    let row = null;
    islands.forEach(isl => {
      if (!row || (row.w + GAP_X + isl.w > target && row.items.length)) { row = { w: -GAP_X, d: 0, items: [] }; rows.push(row); }
      row.w += GAP_X + isl.w; row.d = Math.max(row.d, isl.d); row.items.push(isl);
    });
    let zz = front + AISLE;
    rows.forEach(r => {
      let x = -r.w / 2;
      r.items.forEach(isl => {
        isl.x0 = x; isl.x1 = x + isl.w; isl.z0 = zz; isl.z1 = zz + isl.d; isl.x = x + isl.w / 2; isl.z = zz + isl.d / 2;
        x += isl.w + GAP_X;
      });
      zz += r.d + GAP_Z;
    });
    const TH = M ? M.TABLE.h : 0.62;
    islands.forEach(isl => {
      isl.members.forEach((n, k) => {
        const col = k % isl.cols, rw = Math.floor(k / isl.cols);
        // a short last row is centred, so the table does not look half empty on one side
        const inRow = rw === isl.rows - 1 ? isl.n - rw * isl.cols : isl.cols;
        const off = (isl.w - isl.cols * isl.cx) / 2 + (isl.cols - inRow) * isl.cx / 2;
        n.island = isl.i; n.x = isl.x0 + off + (col + 0.5) * isl.cx; n.z = isl.z0 + PAD + (rw + 0.5) * isl.cz; n.y = TH + n.lift0 + (isl.tray ? 0.035 : 0);
        n.yaw = isl.tray ? 0 : (hash(n.id) - 0.5) * 0.22;
      });
      delete isl.members;
    });

    // the colour each device carries: its table's network; a container blade the network of its host; a container elsewhere varies
    const toneOfZone = new Map(islands.filter(i => i.zone).map(i => [i.zone, i.tone]));
    nodes.forEach(n => {
      const isl = n.island != null ? islands[n.island] : null;
      if (n.type === 'blade') { const h = n.parent ? byId.get(n.parent) : null; n.tone = (h && toneOfZone.get(h.zone)) || (isl ? isl.tone : 'net0'); }
      else if (n.type === 'container') n.tone = NET_TONES[Math.floor(hash(n.id) * NET_TONES.length) % NET_TONES.length];
      else n.tone = isl ? isl.tone : 'body';
    });

    // access points: above the table with most of their clients, spread when several share one; else above the aisle
    const aps = nodes.filter(n => n.place === 'ceiling');
    const apAt = new Map();
    aps.forEach(ap => {
      const c = new Map();
      (kids.get(ap.id) || []).forEach(k => { if (k.island != null) c.set(k.island, (c.get(k.island) || 0) + 1); });
      let best = null, bn = 0;
      c.forEach((v, i) => { if (v > bn) { bn = v; best = i; } });
      ap.island = best;
      const key = best == null ? 'aisle' : 'i' + best;
      if (!apAt.has(key)) apAt.set(key, []);
      apAt.get(key).push(ap);
    });
    apAt.forEach((list, key) => {
      const isl = key === 'aisle' ? null : islands[+key.slice(1)];
      list.forEach((ap, k) => {
        const m = list.length;
        if (isl) { const sp = Math.min(1.8, isl.w / m); ap.x = isl.x + (k - (m - 1) / 2) * sp; ap.z = isl.z; }
        else { ap.x = (k - (m - 1) / 2) * 1.4; ap.z = front + AISLE * 0.5; }
        ap.y = AP_Y; ap.yaw = 0;
      });
    });

    // the room around it all
    const xs = [], zs = [];
    racks.forEach(r => { xs.push(r.x - RK.w / 2, r.x + RK.w / 2); });
    islands.forEach(i => { xs.push(i.x0, i.x1); zs.push(i.z1); });
    aps.forEach(a => { xs.push(a.x - 0.4, a.x + 0.4); zs.push(a.z + 0.4); });
    const x0 = Math.min(-2.5, ...xs) - 0.75, x1 = Math.max(2.5, ...xs) + 0.75;
    const z0 = -RK.d / 2 - 0.32, z1 = Math.max(front + AISLE + 2, ...zs) + 0.85;
    const room = { x0, x1, z0, z1, wall: WALL, ceil: CEIL, aisle: [front, front + AISLE], rackTop: RK.h, front };

    // the Internet: a plate on the back wall above the gateway's rack
    const gw = inRack.find(n => n.type === 'gateway');
    nodes.filter(n => n.place === 'wall').forEach((n, k) => {
      n.x = (gw ? gw.x : 0) + k * 0.8; n.y = RK.h + 0.42; n.z = z0 + 0.03; n.yaw = 0;
    });

    // ---- links
    const world = (n, p) => {
      const s = n.scale || 1, c = Math.cos(n.yaw || 0), sn = Math.sin(n.yaw || 0), x = p[0] * s, z = p[2] * s;
      return [n.x + x * c + z * sn, n.y + p[1] * s, n.z - x * sn + z * c];
    };
    const spec = n => (M ? M.spec(n.type) : { port: () => [0, 0.05, 0], jack: [0, 0.05, 0], wan: null, top: 0.2 });
    const lanes = new Map();
    const laneOf = id => { if (!lanes.has(id)) lanes.set(id, lanes.size); return lanes.get(id); };
    const links = [];
    const order = new Map(), trayArc = new Set();
    nodes.forEach(n => {
      if (!n.parent) return;
      const p = byId.get(n.parent); if (!p) return;
      const lk = n.link || { kind: 'cable' };
      const medium = lk.kind === 'radio' ? 'air' : lk.kind === 'virtual' ? 'virtual' : 'cable';
      const sib = (order.get(p.id) || 0) + 1; order.set(p.id, sib);
      const pPort = portNo(lk.port) || sib, cPort = portNo(lk.own_port);
      let pts, tone, width = WIDTH.cable, band = '', q = 1, hidden = false;
      if (medium === 'air') {
        const bt = bandTone(lk.band); tone = lk.mesh ? 'mesh' : bt.tone; band = lk.mesh ? '' : bt.band; q = quality(lk.signal);
        const a = p.place === 'ceiling' ? [p.x, p.y - 0.05, p.z] : [p.x, p.y + p.top + 0.06, p.z];
        const e = n.place === 'ceiling' ? [n.x, n.y - 0.05, n.z] : [n.x, n.y + n.top + 0.06, n.z];
        pts = arc(a, e, n.place === 'ceiling' && p.place === 'ceiling' ? 0.35 : 0.22 + 0.04 * dist3(a, e));
      } else if (medium === 'virtual') {
        tone = 'virtual'; width = WIDTH.patch;
        const a = [p.x, p.y + p.top + 0.04, p.z];
        if (n.type === 'blade' && n.island != null) {
          // the blades of one host share one dashed arc to the middle of their tray
          const t = islands[n.island], key = p.id + '>' + n.island;
          const e = [t.x, n.y + n.top + 0.06, t.z];
          pts = arc(a, e, 0.5 + 0.1 * dist3(a, e));
          if (trayArc.has(key)) hidden = true; else trayArc.add(key);
        } else {
          const e = [n.x, n.y + n.top + 0.04, n.z];
          pts = arc(a, e, 0.5 + 0.1 * dist3(a, e));
        }
      } else {
        const ps = spec(p), cs = spec(n);
        let S = world(p, p.type === 'internet' ? ps.jack : ps.port(pPort));
        let E = world(n, n.place === 'rack' ? (n.type === 'gateway' && ps && p.place === 'wall' ? cs.wan : cPort ? cs.port(cPort) : cs.jack) : cs.jack);
        tone = lk.kind === 'uplink' || p.place === 'wall' ? 'uplink' : (n.place !== 'table' || n.infra) ? 'trunk' : (islands[n.island] || {}).tone || 'net0';
        width = tone === 'uplink' ? WIDTH.uplink : tone === 'trunk' ? WIDTH.trunk : WIDTH.cable;
        const fz = front + 0.11, jit = (hash(n.id) - 0.5) * 0.08;
        const onTable = (isl, x, e) => {                     // from the floor behind a table up its back edge and across to the device
          const t = isl ? islands[isl] : null;
          if (!t) return [[x, FLOOR_Y, e[2] - 0.3], e];
          return [[x, FLOOR_Y, t.z0 - 0.2], [x, TH - 0.035, t.z0 - 0.025], [x, TH + 0.014, t.z0 + 0.1], [e[0], TH + 0.014, Math.max(t.z0 + 0.1, e[2] - 0.08)], e];
        };
        if (p.place === 'wall' && n.place === 'rack') {
          const rz = -RK.d / 2;
          pts = roundPath([S, [S[0], S[1] - 0.08, S[2] + 0.06], [S[0] - 0.32, RK.h + 0.1, rz + 0.08], [S[0] - 0.32, RK.h + 0.1, fz], [E[0], E[1] + 0.22, fz], [E[0], E[1], fz], E], 0.12);
        } else if (p.place === 'rack' && n.place === 'rack') {
          if (p.rack === n.rack) {
            const k = 0.12 + 0.35 * Math.abs(S[1] - E[1]);
            pts = cubic(S, [S[0], S[1] - k, S[2] + 0.26], [E[0], E[1] - k, E[2] + 0.26], E, 18);
            width = WIDTH.patch;
          } else pts = roundPath([S, [S[0], S[1], fz], [S[0], RK.h + 0.12, fz], [E[0], RK.h + 0.12, fz], [E[0], E[1], fz], E], 0.1);
        } else if (p.place === 'rack' && n.place === 'table') {
          const lane = front + 0.42 + (laneOf(p.id) % 8) * 0.065, x = E[0] + jit;
          pts = roundPath([S, [S[0], S[1], fz], [S[0] + jit * 0.5, 0.16, fz + 0.08], [S[0] + jit * 0.5, FLOOR_Y, lane], [x, FLOOR_Y, lane]].concat(onTable(n.island, x, E)), 0.13);
        } else if (n.place === 'ceiling') {
          // the cable of an access point climbs to the ceiling and runs along it (nearly taut), then down the rod: it never hangs
          // through the room in front of the camera
          const top = [n.x, CEIL - 0.03, n.z], rod = [n.x, n.y + 0.05, n.z];
          const ti = n.island != null ? islands[n.island] : null;
          if (p.place === 'rack' && ti) {
            // along the floor like a table cable, then up a riser behind the access point's table and across to its rod
            const lane = front + 0.42 + (laneOf(p.id) % 8) * 0.065, rz = ti.z0 - 0.22, x = n.x;
            pts = roundPath([S, [S[0], S[1], fz], [S[0], 0.16, fz + 0.08], [S[0], FLOOR_Y, lane], [x, FLOOR_Y, lane], [x, FLOOR_Y, rz],
              [x, CEIL - 0.03, rz], [x, CEIL - 0.03, n.z], rod], 0.12);
          } else {
            let up;
            if (p.place === 'rack') up = roundPath([S, [S[0], S[1], fz], [S[0], RK.h + 0.16, fz], [S[0], CEIL - 0.03, fz]], 0.1);
            else up = roundPath([S, [S[0], S[1] + 0.12, S[2]], [S[0], CEIL - 0.03, S[2]]], 0.1);
            const from = up[up.length - 1];
            pts = up.concat(hang(from, top, 0.04 + 0.01 * dist3(from, top)).slice(1), [rod]);
          }
          width = WIDTH.patch;
        } else if (p.place === 'ceiling') {
          pts = hang([p.x, p.y - 0.05, p.z], E, 0.15);
        } else if (p.place === 'table' && n.place === 'table') {
          if (p.island === n.island) {
            const y = TH + 0.014;
            pts = cubic(S, [S[0], y, S[2] + 0.28], [E[0], y, E[2] - 0.28], E, 16);
          } else {
            const a = islands[p.island], c = islands[n.island], zm = Math.min(a.z0, c.z0) - 0.35, x = E[0] + jit;
            pts = roundPath([S, [S[0], TH + 0.014, a.z0 + 0.1], [S[0], TH - 0.035, a.z0 - 0.025], [S[0], FLOOR_Y, a.z0 - 0.2], [S[0], FLOOR_Y, zm], [x, FLOOR_Y, zm]].concat(onTable(n.island, x, E)), 0.12);
          }
        } else {
          pts = hang(S, E, 0.2 + 0.08 * dist3(S, E));
        }
      }
      links.push(Object.assign({ id: lk.id != null ? String(lk.id) : '', a: p.id, b: n.id, kind: lk.kind || 'cable', medium, tone, width, band, quality: q, hidden }, withLength(pts)));
    });

    // what the starting camera looks at: the racks and the main table (the network table with most devices), close and slanted
    const netIsl = islands.filter(i => /^net:/.test(i.zone || '') && !i.loose);
    const main = (netIsl.length ? netIsl : islands).reduce((a, i) => (!a || i.n > a.n ? i : a), null);
    const fx = [], fz = [];
    racks.forEach(r => { fx.push(r.x - RK.w / 2, r.x + RK.w / 2); fz.push(-RK.d / 2, front); });
    if (main) { fx.push(main.x0, main.x1); fz.push(main.z0, main.z1); }
    if (!fx.length) { fx.push(x0, x1); fz.push(z0, z1); }
    const focus = [Math.min(...fx), Math.max(...fx), Math.min(...fz), Math.max(...fz), RK.h + 0.5];
    // an upright phone: the rack and the middle of the main table (its sides may run off the screen), so the picture uses its height
    const tx = [], tz = [];
    racks.forEach(r => { tx.push(r.x - RK.w / 2, r.x + RK.w / 2); tz.push(-RK.d / 2, front); });
    if (main) { tx.push(main.x - 1.4, main.x + 1.4); tz.push(main.z0, main.z1); }
    const focusTall = tx.length ? [Math.min(...tx), Math.max(...tx), Math.min(...tz), Math.max(...tz), RK.h + 0.5] : focus;
    const ids = b.items.filter(n => !n.group).map(n => n.id).filter(id => byId.has(id));
    const levels = new Set(nodes.map(n => n.level)).size;
    const span = Math.max(x1 - x0, z1 - z0);
    return { nodes, links, racks, islands, room, order: ids, levels,
      main: main ? main.i : null,
      bounds: { span, cx: (x0 + x1) / 2, cz: (z0 + z1) / 2, box: [x0, x1, z0, z1, WALL], focus, focusTall, height: Math.max(RK.h, nodes.length ? Math.max(...nodes.map(n => n.y + n.top)) : 1) } };
  }

  // ---------------------------------------------------------------- budget and camera
  /* what a scene of this size may cost: names for any device (once it is large enough on screen) up to 600 devices, thinner cable tubes and a lower packet ceiling for
     large networks, far devices with the simple model from 40 devices on; a software renderer gets far less */
  const LABELS_MAX = 600;
  function budget(nNodes, nLinks, mode) {
    const soft = mode === 'soft', big = nNodes > 120 || nLinks > 150;
    return { labelsAll: nNodes <= LABELS_MAX, labelsMax: LABELS_MAX, tubeSides: soft || big ? 4 : 6, maxPackets: soft ? 300 : big ? 1200 : 1500, perLink: soft ? 6 : 14,
      lodFrom: nNodes > 40 ? (big ? 9 : 14) : Infinity, shadows: !soft, rotors: !soft && nNodes <= 200 };
  }
  // small matrix helpers (column-major, as WebGL expects)
  function perspective(fovy, aspect, near, far) {
    const f = 1 / Math.tan(fovy / 2), nf = 1 / (near - far);
    return new Float32Array([f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) * nf, -1, 0, 0, 2 * far * near * nf, 0]);
  }
  function lookAt(e, c, up) {
    let zx = e[0] - c[0], zy = e[1] - c[1], zz = e[2] - c[2];
    let l = Math.hypot(zx, zy, zz) || 1; zx /= l; zy /= l; zz /= l;
    let xx = up[1] * zz - up[2] * zy, xy = up[2] * zx - up[0] * zz, xz = up[0] * zy - up[1] * zx;
    l = Math.hypot(xx, xy, xz) || 1; xx /= l; xy /= l; xz /= l;
    const yx = zy * xz - zz * xy, yy = zz * xx - zx * xz, yz = zx * xy - zy * xx;
    return new Float32Array([xx, yx, zx, 0, xy, yy, zy, 0, xz, yz, zz, 0,
      -(xx * e[0] + xy * e[1] + xz * e[2]), -(yx * e[0] + yy * e[1] + yz * e[2]), -(zx * e[0] + zy * e[1] + zz * e[2]), 1]);
  }
  function mul(a, b) {
    const o = new Float32Array(16);
    for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) { let s = 0; for (let k = 0; k < 4; k++) s += a[k * 4 + r] * b[c * 4 + k]; o[c * 4 + r] = s; }
    return o;
  }
  function orbit(cam, aspect) {
    const cp = Math.cos(cam.pitch), eye = [cam.tx + cam.dist * cp * Math.sin(cam.yaw), cam.ty + cam.dist * Math.sin(cam.pitch), cam.tz + cam.dist * cp * Math.cos(cam.yaw)];
    const view = lookAt(eye, [cam.tx, cam.ty, cam.tz], [0, 1, 0]);
    const proj = perspective(FOV, Math.max(0.2, aspect), Math.max(0.05, cam.dist / 150), cam.dist * 6 + 120);
    return { view, proj, vp: mul(proj, view), eye };
  }
  function project(m, p, w, h) {
    const x = m[0] * p[0] + m[4] * p[1] + m[8] * p[2] + m[12], y = m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13];
    const ww = m[3] * p[0] + m[7] * p[1] + m[11] * p[2] + m[15];
    if (ww <= 0.0001) return null;
    return { x: (x / ww * 0.5 + 0.5) * w, y: (1 - (y / ww * 0.5 + 0.5)) * h, w: ww };
  }
  /* The starting camera: close and slanted on the racks and the main table (the rest of the room runs out of the picture and is
     reached by zooming out or turning); mode 'room' fits the whole room instead (the farthest the camera may go). The distance is
     the smallest that keeps the box in the picture with a margin, and the box is centred on the screen. */
  const FOV = 0.72;
  function fitCamera(bounds, aspect, mode) {
    aspect = Math.max(0.3, aspect || 1.6);
    const half = (bounds.span || 8) / 2;
    const roomBox = bounds.box || [-half, half, -half, half, WALL];
    const whole = mode === 'room' || !bounds.focus;
    const tall = aspect < 0.9;
    const [x0, x1, z0, z1, h] = whole ? roomBox : (tall && bounds.focusTall) || bounds.focus;
    const cam = whole ? { yaw: tall ? 0.22 : 0.36, pitch: tall ? 0.9 : 0.72, dist: 10, tx: (x0 + x1) / 2, ty: 0.5, tz: (z0 + z1) / 2 }
      : { yaw: tall ? 0.3 : 0.62, pitch: tall ? 0.86 : 0.5, dist: 10, tx: (x0 + x1) / 2, ty: 0.7, tz: (z0 + z1) / 2 };
    const pts = whole ? [[x0, 0, z0], [x1, 0, z0], [x0, 0, z1], [x1, 0, z1], [x0, h, z0], [x1, h, z0], [x0, h * 0.5, z1], [x1, h * 0.5, z1]]
      : [[x0, 0.6, z0], [x1, 0.6, z0], [x0, 0.6, z1], [x1, 0.6, z1], [x0, h, z0], [x1, h, z0]];
    const W = 1000 * aspect, H = 1000, mx = W * (whole ? 0.03 : 0.06), my = H * (whole ? 0.05 : 0.1);
    const box2 = () => {
      const m = orbit(cam, aspect).vp;
      let a = Infinity, b = -Infinity, c = Infinity, d = -Infinity, ok = true;
      pts.forEach(p => { const q = project(m, p, W, H); if (!q) { ok = false; return; } a = Math.min(a, q.x); b = Math.max(b, q.x); c = Math.min(c, q.y); d = Math.max(d, q.y); });
      return { ok, a, b, c, d };
    };
    for (let pass = 0; pass < 3; pass++) {
      let lo = 1.5, hi = 600;
      for (let i = 0; i < 26; i++) {
        cam.dist = (lo + hi) / 2;
        const r = box2();
        if (r.ok && r.a >= mx && r.b <= W - mx && r.c >= my && r.d <= H - my) hi = cam.dist; else lo = cam.dist;
      }
      cam.dist = hi;
      // centre the box: move the target by the offset of the picture's middle (in world units at the target's distance)
      const r = box2(), per = 2 * cam.dist * Math.tan(FOV / 2) / H;
      const dx = ((r.a + r.b) / 2 - W / 2) * per, dy = ((r.c + r.d) / 2 - H / 2) * per;
      const rx = Math.cos(cam.yaw), rz = -Math.sin(cam.yaw);                    // the screen's right on the floor
      const fx = -Math.sin(cam.yaw), fz = -Math.cos(cam.yaw);                   // forward on the floor (into the screen)
      cam.tx += rx * dx - fx * dy / Math.max(0.3, Math.sin(cam.pitch)); cam.tz += rz * dx - fz * dy / Math.max(0.3, Math.sin(cam.pitch));
    }
    cam.dist = Math.max(4, cam.dist);
    cam.home = cam.dist;
    return cam;
  }

  return { arrange, layout: arrange, deviceType, bandTone, quality, roundPath, hang, arc, along, budget, orbit, project, fitCamera,
    GRADES, NET_TONES, AP_Y, CEIL, WALL };
});
