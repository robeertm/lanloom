/* 3D room (pure part): device kinds → models, the room (racks, tables per network, access points on the ceiling), the cables and
   radio arcs, the models themselves, the palette from the design tokens, cable tubes, budget and camera. One JSON object;
   tests/test_scene3d.py checks it. */
'use strict';
const S = require('../../lanloom/web/board/scene3d.js');
const R = require('../../lanloom/web/board/room3d.js');
const M = require('../../lanloom/web/board/models3d.js');
const out = {};
const comp = (id, kind, title, extra) => Object.assign({ id, kind, title, subtitle: '', status: 'up', grade: 'realtime', metric: '', zone: 'net:a' }, extra || {});

// ---- device kinds → models
const cases = [['computer', 'Office laptop', 'radio'], ['computer', 'studio-desktop', 'cable'], ['computer', 'Kitchen', 'radio'], ['computer', 'Kitchen', 'cable'],
  ['phone', 'Kitchen tablet', 'radio'], ['phone', 'Phone 1', 'radio'], ['media', 'Kitchen speaker', 'radio'], ['media', 'Game console', 'cable'],
  ['media', 'Bedroom media player', 'radio'], ['tv', 'Living room TV', 'cable'], ['iot', 'plug-washer', 'radio'], ['iot', 'Light strip', 'radio'],
  ['iot', 'Thermostat hall', 'radio'], ['iot', 'Vacuum', 'radio'], ['iot', 'Front door cam', 'radio'], ['iot', 'Thing', 'radio'],
  ['server', 'pi4-garage', 'cable'], ['server', 'Backup', 'cable'], ['hub', 'Automation hub', 'cable'], ['hub', 'pi-hub', 'cable'], ['unknown', '', 'cable'],
  ['unknown', 'Inverter', 'radio'], ['printer', 'Office printer', 'cable'], ['camera', 'Garage', 'cable'], ['container', 'db', 'virtual'],
  ['server', 'Guest', 'virtual'], ['router', 'Gateway', 'uplink'], ['switch', 'Core', 'cable'], ['ap', 'Upstairs', 'cable'], ['internet', '', null]];
out.types = cases.map(c => R.deviceType(c[0], c[1], c[2]));
out.allTypesHaveModels = [...new Set(out.types)].every(t => M.TYPES.includes(t));

// ---- the maker as a clue: where the name says nothing, a small board still gets the board model
out.maker = {
  board: R.deviceType('computer', 'iperf / WOL', 'radio', 'Example Pi Works Ltd'),
  wired: R.deviceType('computer', 'iperf / WOL', 'cable', 'Example Single Board Systems'),
  server: R.deviceType('server', 'Backup', 'cable', 'Example SBC Systems'),
  unknown: R.deviceType('unknown', '', 'cable', 'Example Board Works'),
  nameWins: R.deviceType('computer', 'Office laptop', 'radio', 'Example Pi Works Ltd'),
  noMaker: R.deviceType('computer', 'iperf / WOL', 'radio', ''),
  otherMaker: R.deviceType('computer', 'iperf / WOL', 'radio', 'Example Pioneer Computers'),
  inWord: R.deviceType('computer', 'iperf / WOL', 'radio', 'Motherboard Api Corp'),
  hub: R.deviceType('hub', 'Automation hub', 'cable', 'Example Pi Works Ltd'),
  phone: R.deviceType('phone', 'Handset', 'radio', 'Example Pi Works Ltd'),
  nas: R.deviceType('nas', 'Storage', 'cable', 'Example Pi Works Ltd')
};
// the maker reaches the room: the vendor of a component picks the model of its node
{
  const v = { zones: [{ id: 'net:a', title: 'Home', order: 1 }],
    components: [comp('b1', 'computer', 'iperf / WOL', { vendor: 'Example Pi Works Ltd' }), comp('b2', 'computer', 'iperf / WOL')],
    traces: [] };
  const a = R.arrange(v, {});
  out.makerInRoom = Object.fromEntries(a.nodes.map(n => [n.id, n.type]));
}

// ---- the room of a small network
const view = {
  zones: [{ id: 'edge', order: 0 }, { id: 'cabling', order: 0.5, title: 'Switches' }, { id: 'net:a', title: 'Home', order: 1 }, { id: 'net:b', title: 'Things', order: 2 },
    { id: 'containers:nas', title: 'Containers on Storage', order: 3 }, { id: 'radio:1:mesh', title: 'Radio mesh', order: 4 }],
  components: [
    comp('net', 'internet', 'Internet', { zone: 'edge', status: 'unknown' }), comp('gw', 'router', 'Gateway', { zone: 'edge' }), comp('sw', 'switch', 'Switch', { zone: 'cabling' }),
    comp('ap', 'ap', 'Access point', { zone: 'cabling' }), comp('ap2', 'ap', 'Garden', { zone: 'cabling', status: 'down' }),
    comp('pc', 'computer', 'studio-desktop'), comp('ph', 'phone', 'Phone', { status: 'down' }), comp('nas', 'nas', 'Storage'), comp('host', 'unknown', 'Virtualization host'),
    comp('vm', 'server', 'Guest', { zone: 'guests:host' }), comp('tv', 'tv', 'Living room TV', { zone: 'net:b' }), comp('pl', 'iot', 'plug-washer', { zone: 'net:b' }),
    comp('lap', 'computer', 'Office laptop', { zone: 'net:b' }), comp('cam', 'camera', 'Garage cam', { zone: 'net:b' }),
    comp('ct1', 'container', 'db', { zone: 'containers:nas' }), comp('ct2', 'container', 'web', { zone: 'containers:nas' }),
    comp('rs', 'ap', 'Radio stick', { zone: 'radio:1:mesh', radio: 'mesh154' }), comp('s1', 'iot', 'Window sensor', { zone: 'radio:1:mesh' }), comp('s2', 'iot', 'Desk lamp', { zone: 'radio:1:mesh' }),
    comp('odd', 'unknown', '', { zone: 'net:a' })
  ],
  traces: [
    { id: 'u:gw', a: 'net', b: 'gw', kind: 'uplink' },
    { id: 'p:gw:sw', a: 'gw', b: 'sw', kind: 'cable', phys: { port: 'lan1', own_port: '24' } },
    { id: 'p:sw:ap', a: 'sw', b: 'ap', kind: 'cable', phys: { port: '2' } },
    { id: 'p:sw:pc', a: 'sw', b: 'pc', kind: 'cable', phys: { port: '5' } },
    { id: 'p:sw:nas', a: 'sw', b: 'nas', kind: 'cable', phys: { port: '6' } },
    { id: 'p:sw:host', a: 'sw', b: 'host', kind: 'cable', phys: { port: '7' } },
    { id: 'p:host:vm', a: 'host', b: 'vm', kind: 'virtual' },
    { id: 'p:ap:ph', a: 'ap', b: 'ph', kind: 'radio', phys: { band: '5ghz', signal: -52 } },
    { id: 'p:ap:tv', a: 'ap', b: 'tv', kind: 'radio', phys: { band: '2.4ghz', signal: -85 } },
    { id: 'p:ap:pl', a: 'ap', b: 'pl', kind: 'radio', phys: { band: '2.4ghz' } },
    { id: 'p:ap:lap', a: 'ap', b: 'lap', kind: 'radio', phys: { band: '6ghz', signal: -60 } },
    { id: 'p:ap:ap2', a: 'ap', b: 'ap2', kind: 'radio', phys: {} },
    { id: 'p:ap2:cam', a: 'ap2', b: 'cam', kind: 'radio', phys: { band: '2.4ghz' } },
    { id: 'ct:nas>ct1', a: 'nas', b: 'ct1', kind: 'virtual' }, { id: 'ct:nas>ct2', a: 'nas', b: 'ct2', kind: 'virtual' },
    { id: 'r:1:s1', a: 'rs', b: 's1', kind: 'radio', phys: { mesh: 'mesh154' } }, { id: 'r:1:s2', a: 'rs', b: 's2', kind: 'radio', phys: {} },
    { id: 'flow:1', a: 'pc', b: 'tv', kind: 'flow' }
  ]
};
const L = R.arrange(view, {});
const by = id => L.nodes.find(n => n.id === id);
out.place = Object.fromEntries(L.nodes.map(n => [n.id, n.place]));
out.type = Object.fromEntries(L.nodes.map(n => [n.id, n.type]));
out.rackOrder = L.nodes.filter(n => n.place === 'rack').sort((a, b) => a.unit - b.unit).map(n => n.id);
out.rackTopDown = L.nodes.filter(n => n.place === 'rack').sort((a, b) => a.unit - b.unit).map(n => n.y).every((y, i, a) => !i || y < a[i - 1]);
out.racks = L.racks.length;
out.islandOf = Object.fromEntries(L.nodes.filter(n => n.island != null && n.place === 'table').map(n => [n.id, L.islands[n.island].zone]));
out.islandTitles = L.islands.map(i => i.title);
out.islandLoose = Object.fromEntries(L.islands.map(i => [i.zone || i.key, !!i.loose]));
out.tones = Object.fromEntries(L.islands.map(i => [i.zone || i.key, i.tone]));
// the access point hangs above the table with most of its clients
const ap = by('ap'), apIsl = L.islands[ap.island];
out.apAbove = ap.y > 2 && ap.x >= apIsl.x0 && ap.x <= apIsl.x1 && ap.z >= apIsl.z0 && ap.z <= apIsl.z1 && apIsl.zone === 'net:b';
// every device stands on its table, and no two share a spot
out.onTables = L.nodes.filter(n => n.place === 'table').every(n => { const i = L.islands[n.island]; return n.x > i.x0 && n.x < i.x1 && n.z > i.z0 && n.z < i.z1 && n.y >= M.TABLE.h - 0.05; });
out.distinct = new Set(L.nodes.map(n => n.x.toFixed(3) + ':' + n.y.toFixed(3) + ':' + n.z.toFixed(3))).size === L.nodes.length;
// tables do not overlap, and stand in front of the racks
const isl = L.islands;
out.tablesApart = isl.every((a, i) => isl.every((b, j) => i >= j || a.x1 <= b.x0 || b.x1 <= a.x0 || a.z1 <= b.z0 || b.z1 <= a.z0));
out.tablesInFront = isl.every(i => i.z0 > L.room.aisle[1] - 0.01);
out.inRoom = L.nodes.every(n => n.x > L.room.x0 && n.x < L.room.x1 && n.z >= L.room.z0 && n.z < L.room.z1);
// links: physical links, uplink and the links that say where a device outside the chain belongs; never a flow line
out.linkIds = L.links.map(l => l.id).sort();
const lk = id => L.links.find(l => l.id === id);
out.media = Object.fromEntries(L.links.map(l => [l.id, l.medium + ':' + l.tone]));
out.widths = { uplink: lk('u:gw').width, trunk: lk('p:gw:sw').width, cable: lk('p:sw:pc').width };
const pc = by('pc'), sw = by('sw');
const cab = lk('p:sw:pc'), f = cab.pts[0], e = cab.pts[cab.pts.length - 1];
out.cableStartsAtPort = Math.abs(f[2] - (sw.z + 0.38)) < 0.05 && f[1] > sw.y && f[1] < sw.y + 0.11;
out.cableEndsAtDevice = Math.hypot(e[0] - pc.x, e[2] - pc.z) < 0.5 && Math.abs(e[1] - pc.y) < 0.3;
out.cableTouchesFloor = Math.min(...cab.pts.map(p => p[1])) < 0.05;
out.noneBelowFloor = L.links.every(l => l.pts.every(p => p[1] >= 0));
out.allInRoom = L.links.every(l => l.pts.every(p => p[0] >= L.room.x0 && p[0] <= L.room.x1 && p[2] >= L.room.z0 && p[2] <= L.room.z1));
const patch = lk('p:gw:sw');
out.patchSags = Math.min(...patch.pts.map(p => p[1])) < Math.min(patch.pts[0][1], patch.pts[patch.pts.length - 1][1]);
const air = lk('p:ap:ph');
out.airFromAp = Math.abs(air.pts[0][1] - (ap.y - 0.05)) < 1e-6 && air.pts[air.pts.length - 1][1] > by('ph').y;
out.quality = { strong: lk('p:ap:ph').quality, weak: lk('p:ap:tv').quality, none: lk('p:ap:pl').quality };
const apCable = lk('p:sw:ap');
out.apCableReachesCeiling = Math.max(...apCable.pts.map(p => p[1])) > R.CEIL - 0.1;
out.lengthsMatch = L.links.every(l => Math.abs(l.seg[l.seg.length - 1] - l.L) < 1e-9 && l.seg.every((s, i) => !i || s >= l.seg[i - 1]));
out.along = [R.along(cab, 0), R.along(cab, 1), R.along(cab, 0.5)].map(p => p.map(v => Math.round(v * 1000) / 1000));
out.alongEnds = R.along(cab, 0).every((v, i) => Math.abs(v - f[i]) < 1e-9) && R.along(cab, 1).every((v, i) => Math.abs(v - e[i]) < 1e-9);
out.order = L.order;
out.levels = L.levels;
// filters keep the way up (the tree does the filtering)
out.problems = R.arrange(view, { only: 'problems' }).nodes.map(n => n.id).sort();
out.empty = R.arrange({ components: [], traces: [] }, {}).nodes.length;
// path helpers
const rp = R.roundPath([[0, 0, 0], [1, 0, 0], [1, 0, 1]], 0.2, 0.05);
out.roundPath = { first: rp[0], last: rp[rp.length - 1], corner: Math.min(...rp.map(p => Math.hypot(p[0] - 1, p[2]))) };
const hg = R.hang([0, 1, 0], [2, 1, 0], 0.3, 10);
out.hang = { mid: hg[5][1], ends: [hg[0][1], hg[10][1]] };
const fl = R.hang([0, 0.1, 0], [3, 0.1, 0], 2, 10);
out.hangFloor = Math.min(...fl.map(p => p[1]));
out.bands = ['2.4ghz', '5ghz', '6ghz', '5', 'ng', '2412', '5180', '5955', null].map(b => R.bandTone(b).tone);

// ---- a large network: 1 gateway, 8 switches with 30 devices each (every third on a radio of the switch's access point)
const big = { zones: [], components: [comp('net', 'internet', 'Internet', { zone: 'edge' }), comp('gw', 'router', 'Gateway', { zone: 'edge' })], traces: [{ id: 'u', a: 'net', b: 'gw', kind: 'uplink' }] };
const kinds = ['computer', 'phone', 'iot', 'tv', 'printer', 'camera', 'media', 'unknown'];
for (let s = 0; s < 8; s++) {
  big.zones.push({ id: 'net:' + s, title: 'VLAN ' + (10 + s), order: s + 1 });
  big.components.push(comp('s' + s, 'switch', 'Switch ' + s, { zone: 'cabling' })); big.traces.push({ id: 'p:s' + s, a: 'gw', b: 's' + s, kind: 'cable', phys: { port: String(s + 1) } });
  big.components.push(comp('a' + s, 'ap', 'AP ' + s, { zone: 'cabling' })); big.traces.push({ id: 'p:a' + s, a: 's' + s, b: 'a' + s, kind: 'cable', phys: { port: '24' } });
  for (let d = 0; d < 30; d++) {
    const id = 'd' + s + '_' + d, radio = d % 3 === 0;
    big.components.push(comp(id, kinds[d % kinds.length], 'Device ' + id, { zone: 'net:' + s }));
    big.traces.push({ id: 'p:' + id, a: radio ? 'a' + s : 's' + s, b: id, kind: radio ? 'radio' : 'cable', phys: { port: String(d + 1), band: radio ? '5ghz' : null } });
  }
}
R.arrange(big, {});                       // the first run builds the model sizes once
const t0 = Date.now();
const BL = R.arrange(big, {});
out.bigMs = Date.now() - t0;
out.bigNodes = BL.nodes.length; out.bigLinks = BL.links.length; out.bigRacks = BL.racks.length; out.bigIslands = BL.islands.length;
out.bigAspect = (BL.room.x1 - BL.room.x0) / (BL.room.z1 - BL.room.z0);
out.bigDistinct = new Set(BL.nodes.map(n => n.x.toFixed(3) + ':' + n.y.toFixed(3) + ':' + n.z.toFixed(3))).size === BL.nodes.length;
out.bigInRoom = BL.links.every(l => l.pts.every(p => p[1] >= 0 && p[0] >= BL.room.x0 && p[0] <= BL.room.x1 && p[2] >= BL.room.z0 && p[2] <= BL.room.z1));
out.bigPoints = BL.links.reduce((s, l) => s + l.pts.length, 0);
out.budget = { small: R.budget(30, 30, 'gpu'), big: R.budget(258, 257, 'gpu'), huge: R.budget(1000, 999, 'gpu'), soft: R.budget(30, 30, 'soft') };

// ---- the models
const mstats = {};
let normalsOk = true, inSpec = true;
M.TYPES.forEach(t => {
  const m0 = M.mesh(t, 0), m1 = M.mesh(t, 1), sp = M.spec(t), d = m0.data;
  const toks = new Set();
  for (let i = 0; i < d.length; i += M.FLOATS) {
    const l = Math.hypot(d[i + 3], d[i + 4], d[i + 5]);
    if (Math.abs(l - 1) > 1e-3) normalsOk = false;
    toks.add(M.TOKENS[d[i + 6]]);
  }
  const bb = M.bounds(m1.data);
  if (bb.hi[1] - sp.top > 1e-6) inSpec = false;
  mstats[t] = { v0: m0.count, v1: m1.count, tri: m0.count % 3 === 0 && m1.count % 3 === 0, toks: [...toks].sort(), h: Math.round(sp.h * 1000) / 1000, scale: sp.scale };
});
out.models = mstats; out.normalsOk = normalsOk; out.inSpec = inSpec;
out.tokenCount = M.TOKENS.length;
out.rackVerts = M.rack([[0, 1], [2, 2]]).count; out.tableVerts = M.table(3, 2, 'net1').count;
out.switchPorts = [1, 2, 3, 24, 25].map(i => M.spec('switch').port(i).map(v => Math.round(v * 1000) / 1000));

// ---- palette from the design tokens (no colour of its own: a different accent gives a different light ring)
const tokensLight = { surface: [1, 1, 1, 1], surface3: [0.93, 0.95, 0.93, 1], bg: [0.95, 0.96, 0.95, 1], text: [0.07, 0.1, 0.08, 1], text2: [0.26, 0.31, 0.29, 1],
  accent: [0.05, 0.48, 0.42, 1], ok: [0.12, 0.62, 0.33, 1], warn: [0.73, 0.49, 0, 1], danger: [0.84, 0.27, 0.27, 1], copper: [0.69, 0.5, 0.25, 1],
  board: [0.93, 0.95, 0.93, 1], radio: [0.1, 0.47, 0.71, 1], lan: [0.05, 0.52, 0.45, 1], service: [0.17, 0.4, 0.83, 1], integration: [0.74, 0.23, 0.48, 1],
  flow: [0.45, 0.27, 0.83, 1], virtual: [0.42, 0.43, 0.55, 1], uplink: [0.71, 0.45, 0.05, 1], near: [0.38, 0.59, 0.07, 1], g_realtime: [0.12, 0.62, 0.33, 1],
  g_near: [0.38, 0.59, 0.07, 1], g_periodic: [0.71, 0.49, 0, 1], g_sluggish: [0.88, 0.4, 0.1, 1], g_interrupted: [0.84, 0.27, 0.27, 1], g_unknown: [0.49, 0.54, 0.58, 1] };
const tokensDark = Object.assign({}, tokensLight, { surface: [0.06, 0.1, 0.08, 1], bg: [0.03, 0.06, 0.05, 1], text: [0.9, 0.93, 0.91, 1], text2: [0.7, 0.75, 0.72, 1] });
const pl = S.palette(k => tokensLight[k], false), pd = S.palette(k => tokensDark[k], true);
const p2 = S.palette(k => (k === 'accent' ? [0.6, 0.2, 0.8, 1] : tokensLight[k]), false);
const at = (p, name) => Array.from(p.pal.slice(M.tok(name) * 4, M.tok(name) * 4 + 4)).map(v => Math.round(v * 1000) / 1000);
out.pal = { finite: Array.from(pl.pal).every(Number.isFinite) && Array.from(pd.pal).every(Number.isFinite), glow: ['led', 'blink', 'screen', 'beacon', 'ring', 'lamp', 'body', 'wood'].map(n => at(pl, n)[3]),
  ringFollowsAccent: at(p2, 'ring').join() !== at(pl, 'ring').join(), bodyLight: at(pl, 'body'), bodyDark: at(pd, 'body'), floorLight: pl.floor0, floorDark: pd.floor0,
  danger: at(pl, 'danger'), b5: at(pl, 'b5'), size: pl.pal.length };
// ---- cable tube
const tb = S.tube([[0, 0, 0], [1, 0, 0], [1, 1, 0], [1, 1, 1]], 0.02, 6);
let tn = true; for (let i = 0; i < tb.length; i += 6) if (Math.abs(Math.hypot(tb[i + 3], tb[i + 4], tb[i + 5]) - 1) > 1e-6) tn = false;
let tr = 0; for (let i = 0; i < tb.length; i += 6) tr = Math.max(tr, Math.min(Math.hypot(tb[i + 1], tb[i + 2]), Math.hypot(tb[i] - 1, tb[i + 2]), Math.hypot(tb[i] - 1, tb[i + 1] - 1)));
out.tube = { verts: tb.length / 6, normals: tn, radiusOk: tr < 0.0201 };
// ---- smaller helpers (unchanged contracts)
out.gpu = ['ANGLE (Vendor, Integrated GPU, OpenGL 4.1)', 'V3D 7.1', 'SwiftShader Device (Subzero)', 'llvmpipe (LLVM 15.0.7, 128 bits)', 'Basic Render Driver', 'Mali-G610'].map(S.gpuVerdict);
out.colors = [S.parseColor('#0C8574'), S.parseColor('#abc'), S.parseColor('rgba(38, 72, 56, .14)'), S.parseColor('nonsense', [1, 2, 3, 4])];
out.dots = [S.dotCount(3.5, 0, 14), S.dotCount(100, 0, 14), S.dotCount(0.4, 0.7, 14)];
const cam = S.fitCamera(L.bounds, 16 / 9), m = S.orbit(cam, 16 / 9), c = S.project(m.vp, [cam.tx, cam.ty, cam.tz], 1600, 900);
out.centre = [Math.round(c.x), Math.round(c.y)];
out.behind = S.project(m.vp, [m.eye[0] * 3 - cam.tx * 2, m.eye[1] * 3 - cam.ty * 2, m.eye[2] * 3 - cam.tz * 2], 1600, 900);
// the starting camera is close and slanted: the rack and the main table fill the picture; mode 'room' shows the whole room
const inPic = (mm, p, W, H, mg) => { const q = S.project(mm.vp, p, W, H); return !!q && q.x > -mg && q.x < W + mg && q.y > -mg && q.y < H + mg; };
const mainIsl = L.islands[L.main];
out.mainZone = mainIsl ? mainIsl.zone : null;
const rackTop = [0, 2.1, 0.47], rackFoot = [0, 0, 0.47];
const tableC = [[mainIsl.x0, 0.62, mainIsl.z0], [mainIsl.x1, 0.62, mainIsl.z0], [mainIsl.x0, 0.62, mainIsl.z1], [mainIsl.x1, 0.62, mainIsl.z1]];
out.focusInView = [rackTop, rackFoot].concat(tableC).every(p => inPic(m, p, 1600, 900, 2));
const pT = S.project(m.vp, rackTop, 1600, 900), pF = S.project(m.vp, rackFoot, 1600, 900);
out.rackPx = Math.round(Math.abs(pF.y - pT.y));                                // the rack stands tall in the picture
const camR = S.fitCamera(L.bounds, 16 / 9, 'room'), mR = S.orbit(camR, 16 / 9);
const corners = [[L.room.x0, 0, L.room.z1], [L.room.x1, 0, L.room.z1], [L.room.x0, 0, L.room.z0], [L.room.x1, 2.1, L.room.z0]];
out.roomInView = corners.every(p => inPic(mR, p, 1600, 900, 40)) && camR.dist > cam.dist;
const camP = S.fitCamera(L.bounds, 390 / 700), mP = S.orbit(camP, 390 / 700);
out.roomInViewPhone = [rackTop, rackFoot].every(p => inPic(mP, p, 390, 700, 2)) && camP.dist < S.fitCamera(L.bounds, 390 / 700, 'room').dist;
// containers of a host stand as blades in a tray, in the colour of the host's network; devices never outgrow their cell
const ct = by('ct1'), trayIsl = L.islands[ct.island];
out.blades = { type: ct.type, tray: !!trayIsl.tray, tone: ct.tone, hostTone: (L.islands.find(i => i.zone === 'net:a') || {}).tone, spacing: Math.round(Math.abs(by('ct2').x - ct.x) * 100) / 100 };
out.scaleOk = L.nodes.filter(n => n.place === 'table' && n.type !== 'blade').every(n => { const sp = M.spec(n.type); return sp.w * n.scale <= 0.92 * 0.9 + 1e-9 && sp.d * n.scale <= 0.86 * 0.92 + 1e-9; });
out.bigger = { phone: by('ph').scale, laptop: by('lap').scale, tv: by('tv').scale };
process.stdout.write(JSON.stringify(out));
