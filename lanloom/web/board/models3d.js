/* Lanloom — miniature device models of the 3D room (core module, API = 1). Pure: no DOM, no WebGL, tested under Node.

   Every kind of device has a small model of its own, built from a handful of soft-edged boxes, cylinders and spheres (low poly,
   flat shaded): a router and switches as 19-inch units with port rows and lights, an access point as a disc on the ceiling, a
   storage box with drive bays, a server with fans, a single-board computer, a printer, a TV, a phone and a tablet on a stand, a
   laptop, a desk computer, a smart plug, a bulb, a sensor, a robot vacuum, a camera, a speaker, a game console, a hub, a shipping
   container for a container, and an unknown device as a cardboard box with a question mark. No maker's logo, no maker's name and
   no copy of a real product: only the generic shape of the kind of thing.

   Colours are never stored here. Every face carries a token (body, face, port, led, screen, ...); the renderer turns the tokens
   into colours from the design tokens of the theme, so light, dark and every colour theme follow (and another app can bring its
   own token table).

   API
     TOKENS                        token names; tok(name) → index (the index the vertices carry)
     EMISSIVE                      tokens that glow (lights, screens): the renderer draws them unlit
     TYPES                         model types
     mesh(type, lod)               → { data: Float32Array, count } vertices of [x, y, z, nx, ny, nz, token, seed], the device standing
                                     on y = 0 and facing +z (lod 0 = full detail, 1 = for far away and large networks)
     spec(type)                    → { w, h, d, top, rackU, ports, port(i), jack, fans }  size, ports and cable anchors (local)
     rack(units, used), table(w, d, tone), wallPlate()   static pieces in the same vertex format
     FLOATS                        floats per vertex (8) */
(function (root, factory) {
  const M = factory();
  if (typeof module === 'object' && module.exports) module.exports = M;
  else {
    root.Lanloom = root.Lanloom || {};
    root.Lanloom.Models3D = M;
  }
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  const TOKENS = ['body', 'body2', 'face', 'port', 'metal', 'led', 'blink', 'screen', 'accent', 'glass', 'rubber', 'pcb', 'chip', 'gold',
    'paper', 'wood', 'cardboard', 'fabric', 'lens', 'beacon', 'ring', 'mark', 'lamp', 'globe', 'wall', 'wall2', 'white',
    'net0', 'net1', 'net2', 'net3', 'net4', 'net5', 'trunk', 'uplink', 'b24', 'b5', 'b6', 'mesh', 'virtual', 'danger',
    'g_realtime', 'g_near', 'g_periodic', 'g_sluggish', 'g_interrupted', 'g_unknown'];
  const T = {};
  TOKENS.forEach((n, i) => { T[n] = i; });
  const tok = n => (T[n] != null ? T[n] : T.body);
  const EMISSIVE = ['led', 'blink', 'screen', 'beacon', 'ring', 'lamp', 'globe'];
  const FLOATS = 8;
  const U = 0.11;                      // one rack unit
  const RW = 0.84, RD = 0.72;          // a 19-inch unit: width and depth

  // ---------------------------------------------------------------- geometry builder
  function rot(p, rx, ry, rz) {
    let [x, y, z] = p;
    if (rz) { const c = Math.cos(rz), s = Math.sin(rz); [x, y] = [x * c - y * s, x * s + y * c]; }
    if (rx) { const c = Math.cos(rx), s = Math.sin(rx); [y, z] = [y * c - z * s, y * s + z * c]; }
    if (ry) { const c = Math.cos(ry), s = Math.sin(ry); [x, z] = [x * c + z * s, -x * s + z * c]; }
    return [x, y, z];
  }
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const norm = a => { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };

  function builder() {
    const v = [];
    let parts = 0;
    /* one convex polygon of a shape centred on the origin: the normal points away from the centre; then the part is turned (about its
       centre or a pivot) and moved to c */
    function poly(pts, t, seed, o) {
      let n = norm(cross(sub(pts[1], pts[0]), sub(pts[2], pts[0])));
      const m = pts.reduce((s, p) => [s[0] + p[0], s[1] + p[1], s[2] + p[2]], [0, 0, 0]);
      if (n[0] * m[0] + n[1] * m[1] + n[2] * m[2] < 0) { pts = pts.slice().reverse(); n = [-n[0], -n[1], -n[2]]; }
      const pv = o.pivot ? sub(o.pivot, o.c) : null;
      const xf = p => {
        let q = p;
        if (o.rx || o.ry || o.rz) {
          if (pv) q = sub(q, pv);
          q = rot(q, o.rx, o.ry, o.rz);
          if (pv) q = [q[0] + pv[0], q[1] + pv[1], q[2] + pv[2]];
        }
        return [q[0] + o.c[0], q[1] + o.c[1], q[2] + o.c[2]];
      };
      const nn = o.rx || o.ry || o.rz ? rot(n, o.rx, o.ry, o.rz) : n;
      const w = pts.map(xf);
      for (let i = 1; i < w.length - 1; i++) {
        for (const p of [w[0], w[i], w[i + 1]]) v.push(p[0], p[1], p[2], nn[0], nn[1], nn[2], t, seed);
      }
    }
    function nextSeed() { parts++; return (parts * 0.6180339887) % 1; }
    /* a box with chamfered edges ("soft corners"): c = centre, s = size, o.r = chamfer */
    function box(c, s, name, o) {
      o = Object.assign({}, o || {}, { c });
      const t = tok(name), seed = o.seed != null ? o.seed : nextSeed();
      const X = s[0] / 2, Y = s[1] / 2, Z = s[2] / 2;
      const b = Math.max(0, Math.min(o.r || 0, X * 0.9, Y * 0.9, Z * 0.9));
      if (b < 0.0005) {
        const q = (a, bb, cc, d) => poly([a, bb, cc, d], t, seed, o);
        q([X, -Y, -Z], [X, Y, -Z], [X, Y, Z], [X, -Y, Z]); q([-X, -Y, -Z], [-X, -Y, Z], [-X, Y, Z], [-X, Y, -Z]);
        q([-X, Y, -Z], [-X, Y, Z], [X, Y, Z], [X, Y, -Z]); q([-X, -Y, -Z], [X, -Y, -Z], [X, -Y, Z], [-X, -Y, Z]);
        q([-X, -Y, Z], [X, -Y, Z], [X, Y, Z], [-X, Y, Z]); q([-X, -Y, -Z], [-X, Y, -Z], [X, Y, -Z], [X, -Y, -Z]);
        return;
      }
      // the 6 faces (inset by the chamfer), the 12 edge strips and the 8 corner triangles of the chamfered box
      const sg = [-1, 1];
      for (const a of sg) {
        poly([[a * X, -Y + b, -Z + b], [a * X, Y - b, -Z + b], [a * X, Y - b, Z - b], [a * X, -Y + b, Z - b]], t, seed, o);
        poly([[-X + b, a * Y, -Z + b], [X - b, a * Y, -Z + b], [X - b, a * Y, Z - b], [-X + b, a * Y, Z - b]], t, seed, o);
        poly([[-X + b, -Y + b, a * Z], [X - b, -Y + b, a * Z], [X - b, Y - b, a * Z], [-X + b, Y - b, a * Z]], t, seed, o);
      }
      for (const a of sg) for (const e of sg) {
        poly([[a * X, e * (Y - b), -Z + b], [a * (X - b), e * Y, -Z + b], [a * (X - b), e * Y, Z - b], [a * X, e * (Y - b), Z - b]], t, seed, o);
        poly([[a * X, -Y + b, e * (Z - b)], [a * (X - b), -Y + b, e * Z], [a * (X - b), Y - b, e * Z], [a * X, Y - b, e * (Z - b)]], t, seed, o);
        poly([[-X + b, a * Y, e * (Z - b)], [-X + b, a * (Y - b), e * Z], [X - b, a * (Y - b), e * Z], [X - b, a * Y, e * (Z - b)]], t, seed, o);
      }
      for (const a of sg) for (const e of sg) for (const f of sg) {
        poly([[a * X, e * (Y - b), f * (Z - b)], [a * (X - b), e * Y, f * (Z - b)], [a * (X - b), e * (Y - b), f * Z]], t, seed, o);
      }
    }
    /* a cylinder: c = centre, r = radius, h = height along its axis ('y' upright, 'z' facing forward, 'x' sideways), o.n segments,
       o.r a chamfer on both rims */
    function cyl(c, r, h, name, o) {
      o = Object.assign({}, o || {}, { c });
      const t = tok(name), seed = o.seed != null ? o.seed : nextSeed();
      const n = o.n || 12, b = Math.max(0, Math.min(o.r || 0, r * 0.4, h * 0.45)), H = h / 2;
      const axis = o.axis || 'y';
      const P = (ang, y, rr) => {
        const x = Math.cos(ang) * rr, z = Math.sin(ang) * rr;
        return axis === 'y' ? [x, y, z] : axis === 'z' ? [x, z, y] : [y, x, z];
      };
      const rings = b ? [[-H, r - b], [-H + b, r], [H - b, r], [H, r - b]] : [[-H, r], [H, r]];
      for (let i = 0; i < n; i++) {
        const a0 = i / n * Math.PI * 2, a1 = (i + 1) / n * Math.PI * 2;
        for (let k = 0; k < rings.length - 1; k++) {
          const [y0, r0] = rings[k], [y1, r1] = rings[k + 1];
          poly([P(a0, y0, r0), P(a1, y0, r0), P(a1, y1, r1), P(a0, y1, r1)], t, seed, o);
        }
      }
      const top = [], bot = [];
      const rt = rings[rings.length - 1][1], rb = rings[0][1];
      for (let i = 0; i < n; i++) { const a = i / n * Math.PI * 2; top.push(P(a, H, rt)); bot.push(P(a, -H, rb)); }
      poly(top, t, seed, o); poly(bot, t, seed, o);
    }
    /* a low-poly sphere (flat faces) */
    function sph(c, r, name, o) {
      o = Object.assign({}, o || {}, { c });
      const t = tok(name), seed = o.seed != null ? o.seed : nextSeed();
      const nl = o.lat || 5, nn = o.lon || 9, sy = o.sy || 1;
      const P = (i, j) => { const th = i / nl * Math.PI, ph = j / nn * Math.PI * 2; return [Math.sin(th) * Math.cos(ph) * r, Math.cos(th) * r * sy, Math.sin(th) * Math.sin(ph) * r]; };
      for (let i = 0; i < nl; i++) for (let j = 0; j < nn; j++) {
        const a = P(i, j), b = P(i, j + 1), cc = P(i + 1, j + 1), d = P(i + 1, j);
        if (i === 0) poly([a, cc, d], t, seed, o);
        else if (i === nl - 1) poly([a, b, d], t, seed, o);
        else poly([a, b, cc, d], t, seed, o);
      }
    }
    return { box, cyl, sph, data: () => new Float32Array(v), count: () => v.length / FLOATS };
  }

  // ---------------------------------------------------------------- the models
  // helpers: a light in the front face of a unit, a row of ports
  const frontLed = (b, x, y, z, name, s) => b.box([x, y, z], [s || 0.016, s || 0.016, 0.008], name);

  const M = {};
  // a 1U gateway: WAN port with the uplink colour, eight LAN ports, status and activity lights
  M.gateway = (b, lod) => {
    const h = U - 0.012, fz = RD / 2;
    b.box([0, h / 2, 0], [RW, h, RD], 'body', { r: 0.01 });
    b.box([0, h / 2, fz + 0.003], [RW - 0.05, h - 0.022, 0.006], 'face');
    b.box([-0.2, h * 0.45, fz + 0.007], [0.05, 0.042, 0.004], 'uplink');
    b.box([-0.2, h * 0.45, fz + 0.01], [0.036, 0.03, 0.006], 'port');
    if (lod) b.box([0.115, h * 0.45, fz + 0.008], [0.39, 0.03, 0.006], 'port');
    else for (let i = 0; i < 8; i++) {
      b.box([-0.06 + i * 0.05, h * 0.45, fz + 0.008], [0.036, 0.03, 0.006], 'port');
      frontLed(b, -0.06 + i * 0.05, h * 0.8, fz + 0.007, 'blink', 0.01);
    }
    frontLed(b, -0.36, h * 0.6, fz + 0.007, 'led', 0.02);
    frontLed(b, -0.32, h * 0.6, fz + 0.007, 'blink', 0.014);
    if (!lod) for (let i = 0; i < 4; i++) b.box([0.31 + i * 0.022, h * 0.5, fz + 0.007], [0.008, h * 0.5, 0.004], 'port');
  };
  // a 1U switch: 24 ports in two rows with a light each, two fibre cages, status light
  M.switch = (b, lod) => {
    const h = U - 0.012, fz = RD / 2;
    b.box([0, h / 2, 0], [RW, h, RD], 'body', { r: 0.01 });
    b.box([0, h / 2, fz + 0.003], [RW - 0.05, h - 0.022, 0.006], 'face');
    if (lod) {
      b.box([-0.047, h * 0.33, fz + 0.008], [0.55, 0.026, 0.006], 'port');
      b.box([-0.047, h * 0.67, fz + 0.008], [0.55, 0.026, 0.006], 'port');
    } else {
      for (let i = 0; i < 24; i++) {
        const col = Math.floor(i / 2), row = i % 2, x = -0.3 + col * 0.046;
        b.box([x, row ? h * 0.33 : h * 0.67, fz + 0.008], [0.036, 0.026, 0.006], 'port');
        frontLed(b, x, row ? h * 0.12 : h * 0.9, fz + 0.007, 'blink', 0.009);
      }
    }
    b.box([0.29, h * 0.5, fz + 0.008], [0.04, 0.03, 0.008], 'metal');
    b.box([0.34, h * 0.5, fz + 0.008], [0.04, 0.03, 0.008], 'metal');
    frontLed(b, -0.37, h * 0.5, fz + 0.007, 'led', 0.02);
  };
  // a 2U storage unit: four drive trays with a light each
  M.nas = (b, lod) => {
    const h = 2 * U - 0.012, fz = RD / 2;
    b.box([0, h / 2, 0], [RW, h, RD], 'body', { r: 0.012 });
    b.box([0, h / 2, fz + 0.003], [RW - 0.05, h - 0.022, 0.006], 'face');
    for (let i = 0; i < 4; i++) {
      const x = -0.3 + i * 0.13;
      b.box([x, h / 2, fz + 0.008], [0.115, h - 0.05, 0.008], 'body2', { r: 0.004 });
      if (!lod) b.box([x, h * 0.32, fz + 0.013], [0.08, 0.008, 0.004], 'face');
      frontLed(b, x + 0.035, h * 0.8, fz + 0.013, 'blink', 0.012);
    }
    b.cyl([0.3, h * 0.6, fz + 0.01], 0.018, 0.01, 'metal', { axis: 'z', n: 10 });
    frontLed(b, 0.3, h * 0.32, fz + 0.008, 'led', 0.02);
    frontLed(b, 0.355, h * 0.32, fz + 0.008, 'port', 0.024);
  };
  // a 2U server: a grille, two fans (the rotors are instances of their own, see spec.fans), drive bays, lights
  M.server = (b, lod) => {
    const h = 2 * U - 0.012, fz = RD / 2;
    b.box([0, h / 2, 0], [RW, h, RD], 'body', { r: 0.012 });
    b.box([0, h / 2, fz + 0.003], [RW - 0.05, h - 0.022, 0.006], 'face');
    for (const x of [-0.28, -0.12]) {
      b.cyl([x, h / 2, fz + 0.008], 0.068, 0.008, 'port', { axis: 'z', n: lod ? 8 : 14 });
      b.cyl([x, h / 2, fz + 0.01], 0.072, 0.004, 'metal', { axis: 'z', n: lod ? 8 : 14 });
    }
    if (!lod) for (let i = 0; i < 6; i++) b.box([0.08, 0.035 + i * 0.026, fz + 0.008], [0.12, 0.008, 0.004], 'port');
    b.box([0.24, h * 0.62, fz + 0.008], [0.1, 0.05, 0.008], 'body2', { r: 0.004 });
    b.box([0.24, h * 0.3, fz + 0.008], [0.1, 0.05, 0.008], 'body2', { r: 0.004 });
    frontLed(b, 0.34, h * 0.7, fz + 0.008, 'led', 0.02);
    frontLed(b, 0.34, h * 0.5, fz + 0.008, 'blink', 0.016);
    frontLed(b, 0.34, h * 0.3, fz + 0.008, 'port', 0.024);
  };
  // a fan rotor (instance of its own, turns about its z axis)
  M.rotor = (b) => {
    b.cyl([0, 0, 0.002], 0.02, 0.012, 'metal', { axis: 'z', n: 8 });
    for (let k = 0; k < 5; k++) b.box([0, 0.033, 0], [0.022, 0.044, 0.004], 'fabric', { rz: k * Math.PI * 2 / 5, pivot: [0, 0, 0] });
  };
  // a small switch on a desk: eight ports with lights
  M.deskswitch = (b, lod) => {
    const h = 0.07, fz = 0.12;
    b.box([0, h / 2, 0], [0.44, h, 0.24], 'body', { r: 0.012 });
    b.box([0, h / 2, fz + 0.002], [0.4, h - 0.02, 0.004], 'face');
    for (let i = 0; i < 8; i++) {
      b.box([-0.14 + i * 0.04, h * 0.42, fz + 0.006], [0.03, 0.026, 0.006], 'port');
      if (!lod) frontLed(b, -0.14 + i * 0.04, h * 0.78, fz + 0.005, 'blink', 0.008);
    }
    frontLed(b, -0.185, h * 0.5, fz + 0.005, 'led', 0.014);
    for (const x of [-0.18, 0.18]) for (const z of [-0.09, 0.09]) b.box([x, 0.004, z], [0.03, 0.008, 0.03], 'rubber');
  };
  // an access point: a disc hanging from the ceiling with a light ring on top (the rod is drawn with the room)
  M.ap = (b, lod) => {
    b.cyl([0, 0, 0], 0.27, 0.06, 'body', { n: lod ? 12 : 20, r: 0.02 });
    b.cyl([0, 0.032, 0], 0.205, 0.006, 'ring', { n: lod ? 12 : 20 });
    b.cyl([0, 0.036, 0], 0.18, 0.006, 'body', { n: lod ? 12 : 20 });
    b.cyl([0, 0.04, 0], 0.03, 0.006, 'led', { n: 10 });
    b.cyl([0, -0.034, 0], 0.12, 0.008, 'body2', { n: lod ? 10 : 16 });
  };
  M.nasdesk = (b, lod) => {
    b.box([0, 0.17, 0], [0.3, 0.34, 0.4], 'body2', { r: 0.03 });
    for (let i = 0; i < 2; i++) {
      b.box([-0.065 + i * 0.13, 0.17, 0.202], [0.11, 0.26, 0.008], 'face', { r: 0.004 });
      frontLed(b, -0.065 + i * 0.13, 0.27, 0.208, 'blink', 0.012);
    }
    frontLed(b, 0.11, 0.315, 0.204, 'led', 0.016);
    if (!lod) b.cyl([0.11, 0.05, 0.205], 0.014, 0.008, 'metal', { axis: 'z', n: 10 });
  };
  M.minipc = (b, lod) => {
    b.box([0, 0.065, 0], [0.34, 0.11, 0.34], 'body', { r: 0.03 });
    b.box([0, 0.123, 0], [0.29, 0.008, 0.29], 'body2', { r: 0.01 });
    frontLed(b, -0.11, 0.07, 0.172, 'led', 0.016);
    frontLed(b, -0.075, 0.07, 0.172, 'blink', 0.012);
    if (!lod) for (const x of [0.06, 0.11]) b.box([x, 0.06, 0.172], [0.03, 0.016, 0.006], 'port');
    for (const x of [-0.13, 0.13]) for (const z of [-0.13, 0.13]) b.box([x, 0.005, z], [0.03, 0.01, 0.03], 'rubber');
  };
  // a single-board computer: a bare green board on standoffs with a chip, network and USB jacks and a pin header
  M.sbc = (b, lod) => {
    const y = 0.04;
    b.box([0, y, 0], [0.42, 0.022, 0.28], 'pcb', { r: 0.006 });
    for (const x of [-0.18, 0.18]) for (const z of [-0.11, 0.11]) b.cyl([x, y / 2 - 0.006, z], 0.012, y - 0.012, 'metal', { n: 6 });
    b.box([-0.05, y + 0.018, 0.02], [0.085, 0.014, 0.085], 'chip', { r: 0.004 });
    b.box([0.165, y + 0.045, -0.075], [0.09, 0.068, 0.08], 'metal', { r: 0.004 });
    b.box([0.165, y + 0.045, 0.045], [0.09, 0.068, 0.065], 'metal', { r: 0.004 });
    if (!lod) {
      b.box([0.165, y + 0.045, 0.112], [0.09, 0.068, 0.05], 'metal', { r: 0.004 });
      b.box([-0.06, y + 0.018, -0.11], [0.26, 0.014, 0.03], 'chip');
      b.box([-0.06, y + 0.034, -0.11], [0.25, 0.016, 0.014], 'gold');
      b.box([0.05, y + 0.016, 0.07], [0.05, 0.01, 0.05], 'chip');
    }
    frontLed(b, -0.17, y + 0.016, 0.1, 'led', 0.014);
    frontLed(b, -0.17, y + 0.016, 0.07, 'blink', 0.012);
  };
  M.printer = (b, lod) => {
    b.box([0, 0.13, 0], [0.56, 0.26, 0.42], 'body', { r: 0.035 });
    b.box([0, 0.272, 0], [0.52, 0.028, 0.38], 'body2', { r: 0.012 });
    b.box([0, 0.15, 0.212], [0.36, 0.026, 0.01], 'face');
    b.box([0, 0.115, 0.27], [0.34, 0.012, 0.14], 'body2', { rx: 0.14, r: 0.004 });
    b.box([0, 0.128, 0.255], [0.28, 0.004, 0.12], 'paper', { rx: 0.14 });
    b.box([0, 0.36, -0.15], [0.3, 0.2, 0.006], 'paper', { rx: -0.42, pivot: [0, 0.27, -0.17] });
    b.box([0.17, 0.296, 0.12], [0.15, 0.02, 0.09], 'face', { r: 0.004 });
    b.box([0.17, 0.307, 0.12], [0.08, 0.004, 0.05], 'screen');
    frontLed(b, 0.235, 0.307, 0.12, 'led', 0.014);
    if (!lod) for (const x of [-0.22, 0.22]) for (const z of [-0.16, 0.16]) b.box([x, 0.004, z], [0.04, 0.008, 0.04], 'rubber');
  };
  M.tv = (b, lod) => {
    b.box([0, 0.012, 0.0], [0.34, 0.024, 0.18], 'metal', { r: 0.008 });
    b.box([0, 0.12, -0.03], [0.05, 0.2, 0.035], 'metal');
    b.box([0, 0.47, 0], [0.92, 0.53, 0.036], 'face', { r: 0.012 });
    b.box([0, 0.475, 0.019], [0.86, 0.47, 0.004], 'screen');
    if (!lod) {
      b.box([-0.18, 0.39, 0.022], [0.36, 0.02, 0.003], 'ring');          // a little picture on the screen: a bar and two blocks
      b.box([0.22, 0.56, 0.022], [0.16, 0.12, 0.003], 'white');
      b.box([-0.2, 0.56, 0.022], [0.3, 0.12, 0.003], 'body2');
    }
    frontLed(b, 0.4, 0.22, 0.02, 'led', 0.012);
  };
  M.phone = (b, lod) => {
    b.box([0, 0.02, -0.015], [0.13, 0.04, 0.09], 'rubber', { r: 0.012 });
    const o = { rx: -0.3, pivot: [0, 0.03, 0.02] };
    b.box([0, 0.2, 0.02], [0.16, 0.33, 0.022], 'body2', Object.assign({ r: 0.02 }, o));
    b.box([0, 0.205, 0.032], [0.142, 0.29, 0.004], 'screen', o);
    if (!lod) b.box([0, 0.345, 0.033], [0.03, 0.008, 0.003], 'face', o);
  };
  M.tablet = (b, lod) => {
    b.box([0, 0.02, -0.02], [0.2, 0.04, 0.11], 'rubber', { r: 0.012 });
    const o = { rx: -0.32, pivot: [0, 0.03, 0.02] };
    b.box([0, 0.18, 0.02], [0.44, 0.3, 0.022], 'body2', Object.assign({ r: 0.022 }, o));
    b.box([0, 0.18, 0.032], [0.4, 0.26, 0.004], 'screen', o);
    if (!lod) b.box([0, 0.315, 0.033], [0.02, 0.01, 0.003], 'face', o);
  };
  M.laptop = (b, lod) => {
    b.box([0, 0.0125, 0], [0.5, 0.025, 0.34], 'body', { r: 0.01 });
    b.box([0, 0.026, -0.035], [0.42, 0.004, 0.16], 'face');
    b.box([0, 0.026, 0.11], [0.15, 0.003, 0.08], 'body2');
    const o = { rx: -0.3, pivot: [0, 0.025, -0.165] };
    b.box([0, 0.025 + 0.16, -0.165 + 0.009], [0.5, 0.32, 0.018], 'body', Object.assign({ r: 0.01 }, o));
    b.box([0, 0.025 + 0.165, -0.165 + 0.0195], [0.45, 0.27, 0.004], 'screen', o);
    if (!lod) b.box([0.2, 0.027, 0.155], [0.012, 0.004, 0.008], 'led');
  };
  M.desktop = (b, lod) => {
    b.box([-0.12, 0.008, -0.05], [0.22, 0.016, 0.14], 'metal', { r: 0.006 });
    b.box([-0.12, 0.1, -0.08], [0.04, 0.17, 0.03], 'metal');
    b.box([-0.12, 0.33, -0.06], [0.58, 0.35, 0.03], 'face', { r: 0.01 });
    b.box([-0.12, 0.335, -0.044], [0.54, 0.31, 0.004], 'screen');
    b.box([0.33, 0.19, -0.04], [0.17, 0.38, 0.36], 'body2', { r: 0.02 });
    b.box([0.33, 0.19, 0.142], [0.13, 0.34, 0.006], 'face');
    frontLed(b, 0.33, 0.33, 0.147, 'led', 0.016);
    frontLed(b, 0.33, 0.3, 0.147, 'blink', 0.012);
    b.box([-0.12, 0.008, 0.2], [0.38, 0.016, 0.11], 'body', { r: 0.006 });
    if (!lod) b.box([-0.12, 0.017, 0.2], [0.34, 0.003, 0.08], 'face');
  };
  M.plug = (b, lod) => {
    b.box([0, 0.012, 0], [0.22, 0.024, 0.14], 'body2', { r: 0.01 });
    b.box([0, 0.1, 0], [0.15, 0.15, 0.11], 'body', { r: 0.035 });
    b.cyl([0, 0.1, 0.057], 0.066, 0.006, 'ring', { axis: 'z', n: 16 });
    b.cyl([0, 0.1, 0.06], 0.058, 0.008, 'body', { axis: 'z', n: 16 });
    if (!lod) for (const x of [-0.022, 0.022]) b.cyl([x, 0.1, 0.064], 0.011, 0.004, 'port', { axis: 'z', n: 8 });
    frontLed(b, 0.05, 0.155, 0.056, 'led', 0.01);
  };
  M.bulb = (b, lod) => {
    b.cyl([0, 0.02, 0], 0.075, 0.04, 'body', { n: 14, r: 0.01 });
    b.cyl([0, 0.07, 0], 0.04, 0.06, 'metal', { n: 10 });
    if (!lod) for (let k = 0; k < 3; k++) b.cyl([0, 0.05 + k * 0.016, 0], 0.044, 0.004, 'body2', { n: 10 });
    b.sph([0, 0.18, 0], 0.105, 'lamp', { lat: lod ? 4 : 6, lon: lod ? 7 : 10 });
    frontLed(b, 0.05, 0.03, 0.06, 'led', 0.01);
  };
  M.sensor = (b, lod) => {
    b.box([0, 0.016, 0], [0.13, 0.032, 0.07], 'body2', { r: 0.01 });
    b.cyl([0, 0.125, 0], 0.095, 0.045, 'body', { axis: 'z', n: lod ? 12 : 18, r: 0.012 });
    b.cyl([0, 0.125, 0.023], 0.078, 0.004, 'ring', { axis: 'z', n: lod ? 12 : 18 });
    b.cyl([0, 0.125, 0.026], 0.06, 0.005, 'screen', { axis: 'z', n: lod ? 12 : 18 });
    frontLed(b, 0, 0.05, 0.034, 'led', 0.01);
  };
  M.robot = (b, lod) => {
    b.cyl([0, 0.04, 0], 0.22, 0.07, 'body2', { n: lod ? 12 : 22, r: 0.015 });
    b.cyl([0, 0.078, 0], 0.185, 0.008, 'body', { n: lod ? 12 : 22 });
    b.cyl([0, 0.1, -0.04], 0.05, 0.036, 'body2', { n: 12, r: 0.006 });
    b.box([0, 0.05, 0.2], [0.24, 0.035, 0.03], 'rubber', { r: 0.008 });
    frontLed(b, -0.05, 0.085, 0.12, 'led', 0.014);
    frontLed(b, 0.05, 0.085, 0.12, 'blink', 0.012);
  };
  M.camera = (b, lod) => {
    b.cyl([0, 0.012, 0], 0.07, 0.024, 'body', { n: 12, r: 0.006 });
    b.box([0, 0.09, -0.01], [0.032, 0.15, 0.032], 'body', { rx: 0.25 });
    const o = { rx: 0.2, pivot: [0, 0.18, 0] };
    b.cyl([0, 0.18, 0.05], 0.06, 0.24, 'body', Object.assign({ axis: 'z', n: lod ? 10 : 14, r: 0.01 }, o));
    b.box([0, 0.248, 0.07], [0.15, 0.012, 0.26], 'body2', Object.assign({ r: 0.004 }, o));
    b.cyl([0, 0.18, 0.172], 0.045, 0.008, 'glass', Object.assign({ axis: 'z', n: 12 }, o));
    b.cyl([0, 0.18, 0.176], 0.022, 0.006, 'lens', Object.assign({ axis: 'z', n: 10 }, o));
    if (!lod) for (const x of [-0.034, 0.034]) b.box([x, 0.18, 0.175], [0.008, 0.008, 0.004], 'blink', o);
    frontLed(b, 0.035, 0.012, 0.062, 'led', 0.01);
  };
  M.speaker = (b, lod) => {
    b.cyl([0, 0.012, 0], 0.095, 0.024, 'rubber', { n: lod ? 10 : 16 });
    b.cyl([0, 0.135, 0], 0.1, 0.24, 'fabric', { n: lod ? 10 : 16, r: 0.012 });
    b.cyl([0, 0.262, 0], 0.096, 0.016, 'body', { n: lod ? 10 : 16, r: 0.006 });
    b.cyl([0, 0.271, 0], 0.06, 0.004, 'ring', { n: lod ? 10 : 16 });
    frontLed(b, 0, 0.05, 0.1, 'led', 0.01);
  };
  M.console = (b, lod) => {
    b.box([0, 0.042, -0.08], [0.42, 0.084, 0.3], 'body', { r: 0.016 });
    b.box([0, 0.042, 0.072], [0.38, 0.012, 0.004], 'face');
    frontLed(b, 0.17, 0.065, 0.072, 'led', 0.012);
    // the controller in front of it
    b.box([0, 0.02, 0.2], [0.16, 0.034, 0.08], 'body2', { r: 0.016 });
    for (const s of [-1, 1]) b.box([s * 0.075, 0.02, 0.225], [0.055, 0.034, 0.075], 'body2', { r: 0.018, ry: -s * 0.4 });
    if (!lod) {
      for (const s of [-1, 1]) b.cyl([s * 0.035, 0.04, 0.215], 0.012, 0.014, 'face', { n: 8 });
      b.box([0, 0.038, 0.168], [0.06, 0.004, 0.01], 'ring');
    }
  };
  M.mediabox = (b, lod) => {
    b.box([-0.04, 0.0225, 0], [0.24, 0.045, 0.18], 'body2', { r: 0.012 });
    frontLed(b, 0.05, 0.03, 0.092, 'led', 0.01);
    b.box([0.17, 0.008, 0.02], [0.045, 0.016, 0.15], 'face', { r: 0.008, ry: 0.3 });
    if (!lod) b.box([0.162, 0.017, 0.045], [0.014, 0.003, 0.014], 'blink', { ry: 0.3 });
  };
  M.hub = (b, lod) => {
    b.cyl([0, 0.03, 0], 0.13, 0.06, 'body', { n: lod ? 12 : 18, r: 0.014 });
    b.cyl([0, 0.061, 0], 0.095, 0.004, 'ring', { n: lod ? 12 : 18 });
    b.cyl([0, 0.064, 0], 0.075, 0.004, 'body', { n: lod ? 12 : 18 });
    b.box([0.07, 0.1, -0.09], [0.022, 0.13, 0.022], 'body2', { rx: -0.25, r: 0.006 });
    frontLed(b, 0, 0.03, 0.128, 'led', 0.012);
  };
  M.container = (b, lod) => {
    b.box([0, 0.1, 0], [0.46, 0.2, 0.22], 'accent', { r: 0.006 });
    if (!lod) for (let i = 0; i < 8; i++) for (const s of [-1, 1]) b.box([-0.19 + i * 0.054, 0.1, s * 0.112], [0.018, 0.17, 0.006], 'accent');
    b.box([0.232, 0.1, 0], [0.006, 0.17, 0.19], 'body2');
    for (const x of [-0.22, 0.22]) for (const z of [-0.1, 0.1]) b.box([x, 0.19, z], [0.024, 0.024, 0.024], 'metal');
    frontLed(b, 0.237, 0.16, 0.06, 'led', 0.012);
  };
  M.vm = (b, lod) => {
    b.box([0, 0.11, 0], [0.26, 0.2, 0.26], 'body2', { r: 0.03 });
    b.box([0, 0.12, 0.131], [0.18, 0.11, 0.004], 'screen');
    b.box([0, 0.212, 0], [0.2, 0.006, 0.05], 'accent');
    if (!lod) frontLed(b, 0.09, 0.04, 0.132, 'led', 0.012);
  };
  // the unknown device: an open cardboard box with a question mark
  M.unknown = (b, lod) => {
    b.box([0, 0.13, 0], [0.36, 0.26, 0.3], 'cardboard', { r: 0.008 });
    b.box([0, 0.262, 0], [0.37, 0.006, 0.06], 'body2');
    b.box([0, 0.27, 0.12], [0.34, 0.006, 0.13], 'cardboard', { rx: -0.75, pivot: [0, 0.26, 0.15] });
    b.box([0, 0.27, -0.12], [0.34, 0.006, 0.13], 'cardboard', { rx: 0.75, pivot: [0, 0.26, -0.15] });
    const z = 0.152;
    [[0, 0.19, 0.08, 0.022], [0.035, 0.165, 0.022, 0.05], [-0.035, 0.18, 0.022, 0.025], [0.014, 0.14, 0.05, 0.022],
      [0, 0.117, 0.022, 0.03], [0, 0.075, 0.024, 0.024]].forEach(q => b.box([q[0], q[1], z], [q[2], q[3], 0.006], 'mark'));
    if (!lod) frontLed(b, 0.15, 0.03, z, 'led', 0.012);
  };
  // the Internet: a plate on the back wall with a little globe and the fibre socket (faces +z, centre at y = 0)
  M.internet = (b, lod) => {
    b.box([0, 0, 0], [0.52, 0.52, 0.04], 'body', { r: 0.03 });
    b.sph([0, 0.04, 0.14], 0.13, 'globe', { lat: lod ? 5 : 7, lon: lod ? 8 : 12 });
    b.cyl([0, 0.04, 0.14], 0.137, 0.014, 'ring', { n: lod ? 10 : 16 });
    if (!lod) b.cyl([0, 0.04, 0.14], 0.137, 0.012, 'ring', { axis: 'x', n: 16 });
    b.box([0, -0.19, 0.03], [0.07, 0.06, 0.03], 'uplink', { r: 0.006 });
    b.box([0, -0.19, 0.046], [0.04, 0.03, 0.004], 'port');
    b.box([0, 0.04, 0.025], [0.05, 0.12, 0.05], 'body2');
  };
  // a container as a small server blade standing in a tray: front in the colour of its network, a strip of lights, a handle
  M.blade = (b, lod) => {
    b.box([0, 0.16, 0], [0.13, 0.32, 0.44], 'body2', { r: 0.008 });
    b.box([0, 0.16, 0.222], [0.12, 0.3, 0.008], 'accent', { r: 0.004 });
    for (let i = 0; i < 4; i++) frontLed(b, -0.03, 0.08 + i * 0.05, 0.228, 'blink', 0.016);
    frontLed(b, -0.03, 0.29, 0.228, 'led', 0.018);
    b.box([0.035, 0.16, 0.232], [0.018, 0.16, 0.012], 'metal', { r: 0.004 });
    if (!lod) for (let i = 0; i < 5; i++) b.box([0.035, 0.035 + i * 0.012, 0.228], [0.04, 0.005, 0.004], 'face');
  };
  // a fan in the roof of a rack: blades flat, turning about the up axis (an instance of its own)
  M.fantop = (b) => {
    b.cyl([0, 0.004, 0], 0.03, 0.012, 'metal', { n: 8 });
    for (let k = 0; k < 5; k++) b.box([0, 0.004, 0.06], [0.034, 0.004, 0.08], 'fabric', { ry: k * Math.PI * 2 / 5, rx: 0.25, pivot: [0, 0.004, 0] });
  };
  // the warning light of a network device that is gone (an instance of its own, only while the device is down)
  M.beacon = (b) => {
    b.cyl([0, 0.014, 0], 0.055, 0.028, 'rubber', { n: 12 });
    b.sph([0, 0.06, 0], 0.048, 'beacon', { lat: 4, lon: 10, sy: 1.15 });
  };

  const TYPES = Object.keys(M);
  const meshCache = new Map();
  function mesh(type, lod) {
    const ty = M[type] ? type : 'unknown', key = ty + ':' + (lod ? 1 : 0);
    if (meshCache.has(key)) return meshCache.get(key);
    const b = builder();
    M[ty](b, lod ? 1 : 0);
    const out = { data: b.data(), count: b.count() };
    meshCache.set(key, out);
    return out;
  }
  function boundsOf(d) {
    const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
    for (let i = 0; i < d.length; i += FLOATS) for (let k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], d[i + k]); hi[k] = Math.max(hi[k], d[i + k]); }
    return { lo, hi };
  }

  /* ports and cable anchors in model coordinates (front = +z). A unit in a rack is plugged in at its front; a device on a table at
     its back (the "jack"), the access point at the top of its disc (its rod goes up to the ceiling). */
  const RACK_U = { gateway: 1, switch: 1, nas: 2, server: 2 };
  // the display size on a table: small things are shown a little larger than life, so a phone or a plug stays readable next to a
  // printer (a miniature, not a scale model)
  const SHOW = { phone: 1.45, tablet: 1.15, plug: 1.6, bulb: 1.15, sensor: 1.6, speaker: 1.4, camera: 1.15, mediabox: 1.4, hub: 1.45,
    sbc: 1.25, minipc: 1.25, robot: 1.1, container: 1.15, vm: 1.3, unknown: 1.3, console: 1.25, nasdesk: 1.2, deskswitch: 1.2 };
  const PORTS = { gateway: 8, switch: 24, deskswitch: 8 };
  function portAt(type, i, h) {
    const n = PORTS[type] || 0, fz = RD / 2 + 0.012;
    const k = n ? ((Math.max(1, i) - 1) % n) : 0;
    if (type === 'gateway') return [-0.06 + k * 0.05, h * 0.45, fz];
    if (type === 'switch') { const col = Math.floor(k / 2), row = k % 2; return [-0.3 + col * 0.046, row ? h * 0.33 : h * 0.67, fz]; }
    if (type === 'deskswitch') return [-0.14 + k * 0.04, 0.03, 0.126];
    return null;
  }
  const specCache = new Map();
  function spec(type) {
    const ty = M[type] ? type : 'unknown';
    if (specCache.has(ty)) return specCache.get(ty);
    const bb = boundsOf(mesh(ty, 1).data);
    const w = bb.hi[0] - bb.lo[0], h = bb.hi[1] - Math.min(0, bb.lo[1]), d = bb.hi[2] - bb.lo[2];
    const s = { type: ty, w, h, d, top: bb.hi[1], bottom: bb.lo[1], rackU: RACK_U[ty] || 0, scale: SHOW[ty] || 1, ports: PORTS[ty] || 0, fans: [], wan: null,
      jack: [0, Math.min(0.06, bb.hi[1] * 0.4), bb.lo[2] - 0.004], pick: Math.max(w, d, bb.hi[1] - bb.lo[1]) / 2 };
    s.port = i => portAt(ty, i, bb.hi[1]) || s.jack;
    if (s.rackU) s.jack = ty === 'gateway' || ty === 'switch' ? portAt(ty, PORTS[ty], bb.hi[1]) : [0.355, bb.hi[1] * 0.32, RD / 2 + 0.012];
    if (ty === 'gateway') s.wan = [-0.2, bb.hi[1] * 0.45, RD / 2 + 0.012];
    if (ty === 'server') s.fans = [[-0.28, bb.hi[1] / 2, RD / 2 + 0.014], [-0.12, bb.hi[1] / 2, RD / 2 + 0.014]];
    if (ty === 'ap') s.jack = [0, 0.04, 0];
    if (ty === 'internet') s.jack = [0, -0.19, 0.05];
    if (ty === 'laptop') s.jack = [-0.25, 0.013, 0.02];
    if (ty === 'sbc') s.jack = [0.21, 0.085, -0.075];
    if (ty === 'desktop') s.jack = [0.33, 0.06, -0.22];
    specCache.set(ty, s);
    return s;
  }

  // ---------------------------------------------------------------- static pieces of the room
  const RACK = { w: 1.0, d: 0.94, h: 2.12, plinth: 0.1, units: 16, U, unitW: RW, unitD: RD, fans: [-0.22, 0.22], fanZ: 0.06 };
  /* a rack standing on y = 0 at the origin, open front (+z): plinth, posts, side panels, back, top with a cable brush, a light on top;
     `used` is a list of [firstUnit, units] (counted from the top); the free rows get a blank panel every other unit */
  function rack(used) {
    const b = builder(), W = RACK.w, D = RACK.d, H = RACK.h, P = RACK.plinth;
    b.box([0, P / 2, 0], [W - 0.02, P, D - 0.02], 'rubber', { r: 0.01 });
    for (const x of [-1, 1]) {
      b.box([x * (W / 2 - 0.015), P + (H - P) / 2, 0], [0.03, H - P, D], 'body2', { r: 0.008 });
      for (const z of [-1, 1]) b.box([x * (W / 2 - 0.06), P + (H - P) / 2, z * (D / 2 - 0.035)], [0.035, H - P, 0.035], 'metal');
    }
    b.box([0, P + (H - P) / 2, -D / 2 + 0.012], [W - 0.06, H - P, 0.02], 'face');
    b.box([0, H - 0.02, 0], [W, 0.04, D], 'body2', { r: 0.01 });
    b.box([0, H + 0.003, -0.3], [0.32, 0.01, 0.1], 'rubber');
    for (const x of RACK.fans) {                            // two fan openings in the roof (the turning rotors are instances)
      b.cyl([x, H + 0.001, RACK.fanZ], 0.175, 0.006, 'metal', { n: 16 });
      b.cyl([x, H + 0.003, RACK.fanZ], 0.155, 0.008, 'port', { n: 16 });
    }
    b.box([0.38, H - 0.06, D / 2 - 0.004], [0.02, 0.02, 0.008], 'blink');
    const top = P + 0.04 + RACK.units * U, free = new Array(RACK.units).fill(true);
    (used || []).forEach(([u0, n]) => { for (let k = u0; k < u0 + n && k < RACK.units; k++) free[k] = false; });
    free.forEach((f, k) => {
      if (!f || k % 2) return;
      const y = top - (k + 0.5) * U;
      b.box([0, y, D / 2 - 0.05], [RW, U - 0.01, 0.012], 'body2');
      b.box([-0.3, y, D / 2 - 0.042], [0.12, 0.012, 0.004], 'face');
    });
    return { data: b.data(), count: b.count(), top };
  }
  /* a table for one network: legs, the top with soft corners and a band of the network's colour along the front edge */
  const TABLE = { h: 0.62, top: 0.05 };
  function table(w, d, tone) {
    const b = builder(), H = TABLE.h, t = TABLE.top;
    for (const x of [-1, 1]) for (const z of [-1, 1]) b.box([x * (w / 2 - 0.1), (H - t) / 2, z * (d / 2 - 0.1)], [0.05, H - t, 0.05], 'metal');
    b.box([0, (H - t) / 2 + 0.05, 0], [w - 0.24, 0.03, 0.03], 'metal');
    b.box([0, H - t / 2, 0], [w, t, d], 'wood', { r: 0.018 });
    b.box([0, H - t * 0.55, d / 2 + 0.002], [w - 0.08, t * 0.45, 0.006], tone || 'net0');
    return { data: b.data(), count: b.count() };
  }
  /* a server tray on a table: a flat metal chassis with low side walls, the blades of the containers stand in it */
  function tray(w, d) {
    const b = builder(), H = TABLE.h, t = 0.035;
    b.box([0, H + t / 2, 0], [w, t, d], 'metal', { r: 0.008 });
    for (const x of [-1, 1]) b.box([x * (w / 2 - 0.012), H + t + 0.05, 0], [0.024, 0.1, d], 'body2', { r: 0.006 });
    b.box([0, H + t + 0.03, -d / 2 + 0.012], [w - 0.05, 0.06, 0.024], 'body2', { r: 0.006 });
    b.box([w / 2 - 0.06, H + t / 2, d / 2 + 0.002], [0.03, 0.012, 0.006], 'blink');
    return { data: b.data(), count: b.count(), top: H + t };
  }
  /* the rod of an access point from the top of its disc up to the ceiling, with a small mounting plate */
  function rod(len) {
    const b = builder();
    b.cyl([0, len / 2, 0], 0.014, len, 'metal', { n: 6 });
    b.cyl([0, len - 0.01, 0], 0.07, 0.02, 'body2', { n: 10 });
    return { data: b.data(), count: b.count() };
  }

  return { TOKENS, tok, EMISSIVE, FLOATS, TYPES, U, RACK, TABLE, mesh, spec, rack, table, tray, rod, builder, bounds: boundsOf };
});
