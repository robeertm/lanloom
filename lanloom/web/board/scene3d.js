/* Lanloom — 3D view of the network as a small data centre (core module, API = 2): racks with the network gear, one table per
   network with little models of the devices, real cables that sag and run along the floor, access points on the ceiling and
   the radio traffic as packets flying through the air. It is the third face of the Network view, next to the board and the tree.

   Where things stand and how cables run is board/room3d.js (pure); the models are board/models3d.js (pure). This file draws.

   It needs real graphics acceleration: a browser that only has a software renderer (or no WebGL at all) gets a short note and
   the flat board instead, so a small host never burns its processor on a picture. "Try anyway" stores ll-3d-soft=1 in this
   browser; the scene then draws fewer frames, no idle animation and fewer packets.

   Pure part (no DOM, tested under Node):
     layout(view, { zone, only })        the room (Room3D.arrange): nodes, links, racks, islands, room, order, levels, bounds
     gpuVerdict(rendererName)             false for software renderers
     palette(read, dark)                  the colours of the model tokens from the design tokens (read(name) → [r, g, b, a])
     tube(pts, radius, sides)             the triangles of a round cable along a path
     dotCount(quanta, carry, cap)         packets to start for one second of traffic on one link (the rest is carried)
     arrangeLabels(items, w, h, fixed)    names clamped into the picture, lifted or hidden when they would cover each other
     orbit, project, fitCamera, parseColor, budget, deviceType
   DOM part:
     available() → 'gpu' | 'soft' | ''    canTry() · allowSoft(on)
     mount(host, { view, t, locale, filter, onSelect, onLost, tokens })
       → { update(view), live(frame), highlight(id), setTheme(), focus(), stats(), camera(), destroy() }
       The scene is one focusable element (role="application") with its own keys: arrows turn and tilt, Shift+arrows move, + and -
       zoom, 0 resets the view, Page Down / Page Up walk the chain, Home / End jump to its ends, a letter jumps by name, Enter or
       Space opens the card of the element in focus. Mouse: drag turns, right drag or Shift+drag moves, the wheel zooms. Touch: one
       finger turns, two fingers zoom.
       Frame budget: nothing is drawn while nothing changes and nothing moves. The lights blink and the fans turn at a calm idle
       rate (ll-motion auto 12, full 24, saver 6 frames per second, off none); packets and camera flights draw at the motion
       ceiling (auto 30, full 60, saver 15, off = no packets) and step down on their own (30 → 20 → 15 → 10, then simpler models
       and fewer pixels) when a frame takes more than half of its time. Nothing is drawn while the tab is hidden or the scene is
       out of sight. With prefers-reduced-motion nothing flies, blinks or turns: the cables only glow with their traffic. */
(function (root, factory) {
  const isNode = typeof module === 'object' && module.exports;
  const S = factory(isNode ? require('./room3d.js') : null, isNode ? require('./models3d.js') : null);
  if (isNode) module.exports = S;
  else {
    root.Lanloom = root.Lanloom || {};
    root.Lanloom.Scene3D = S;
  }
})(typeof self !== 'undefined' ? self : this, function (RoomArg, ModelsArg) {
  'use strict';

  const room = () => RoomArg || (typeof self !== 'undefined' && self.Lanloom && self.Lanloom.Room3D) || null;
  const models = () => ModelsArg || (typeof self !== 'undefined' && self.Lanloom && self.Lanloom.Models3D) || null;
  const GRADES = ['realtime', 'near', 'periodic', 'sluggish', 'interrupted', 'unknown'];
  const STEPS = [60, 30, 20, 15, 10];
  const MOTION = { auto: 30, full: 60, saver: 15, off: 0 };
  const IDLE = { auto: 12, full: 24, saver: 6, off: 0 };
  const ZZZ_MAX = 40;                 // sleeping marks at most
  const NAME_PX = 15;                 // a device on a table shows its name from this size on screen (radius in pixels)
  const PAL_N = 48;
  const RING_FLOATS = 6 * 10;         // floats of one wave ring (two triangles, position, ring parameters and colour per corner)

  // ---------------------------------------------------------------- pure part
  /* Labels: items [{x, y (bottom middle), w, h, pri}] in priority order -> [{item, x, y, hidden}]. The label is clamped entirely into
     the picture (w x h); one that would cover a placed label is lifted up to `lifts` times (default four) by its own height, and
     hidden when it still covers one; the ones in focus (pri) are always shown. */
  function arrangeLabels(items, w, h, fixed, lifts) {
    const boxes = (fixed || []).slice(), out = [], up = lifts == null ? 4 : lifts;
    const hit = r => boxes.some(b => r[0] < b[2] && r[2] > b[0] && r[1] < b[3] && r[3] > b[1]);
    items.forEach(it => {
      const hw = Math.min(it.w, w) / 2, x = Math.max(hw, Math.min(w - hw, it.x));
      let y = Math.max(it.h, Math.min(h, it.y)), placed = null;
      for (let k = 0; k <= up; k++) {
        const yy = y - k * (it.h + 2);
        if (yy < it.h) break;                                    // would leave the picture at the top
        const r = [x - hw, yy - it.h, x + hw, yy];
        if (!hit(r)) { placed = { r, y: yy }; break; }
      }
      if (!placed && it.pri) placed = { r: [x - hw, y - it.h, x + hw, y], y };
      if (!placed) { out.push({ item: it, x, y, hidden: true }); return; }
      boxes.push(placed.r);
      out.push({ item: it, x, y: placed.y, hidden: false });
    });
    return out;
  }
  function gpuVerdict(name) {
    return !/swiftshader|llvmpipe|softpipe|software|basic render/i.test(String(name || ''));
  }
  // a hex colour with 3 or 6 digits or an rgb or rgba value (as the design tokens hold them) → [r, g, b, a] in 0..1
  function parseColor(s, dflt) {
    s = String(s || '').trim();
    let m = s.match(/^#([0-9a-f]{3}|[0-9a-f]{6})$/i);
    if (m) {
      let h = m[1]; if (h.length === 3) h = h.split('').map(c => c + c).join('');
      return [parseInt(h.slice(0, 2), 16) / 255, parseInt(h.slice(2, 4), 16) / 255, parseInt(h.slice(4, 6), 16) / 255, 1];
    }
    m = s.match(/^rgba?\(\s*([\d.]+)[\s,]+([\d.]+)[\s,]+([\d.]+)(?:[\s,/]+([\d.]+%?))?\s*\)$/i);
    if (m) {
      const a = m[4] == null ? 1 : (m[4].endsWith('%') ? parseFloat(m[4]) / 100 : parseFloat(m[4]));
      return [+m[1] / 255, +m[2] / 255, +m[3] / 255, a];
    }
    return dflt || [0.5, 0.5, 0.5, 1];
  }
  // packets: q-sized quanta of one second on one link and direction → how many to start (capped), the rest is carried
  function dotCount(quanta, carry, cap) {
    const total = Math.max(0, quanta || 0) + Math.max(0, carry || 0);
    const n = Math.min(cap, Math.floor(total));
    return { n, carry: Math.min(total - n, Math.max(8, (quanta || 0) * 4)), big: total > cap * 4 };
  }

  /* The design tokens the picture reads (another app passes its own names in mount(..., { tokens })): every colour of the room is
     mixed from these, nothing is a colour of its own, so light, dark and every colour theme follow. */
  const TOKENS = {
    surface: '--ll-surface', surface3: '--ll-surface-3', bg: '--ll-bg', text: '--ll-text', text2: '--ll-text-2', accent: '--ll-accent',
    ok: '--ll-ok', warn: '--ll-warn', danger: '--ll-danger', copper: '--ll-pcb-copper', board: '--ll-pcb-board', core: '--ll-pcb-dot-core',
    lan: '--ll-pcb-trace-lan', service: '--ll-pcb-trace-service', integration: '--ll-pcb-trace-integration', flow: '--ll-pcb-trace-flow',
    radio: '--ll-pcb-trace-radio', virtual: '--ll-pcb-trace-virtual', uplink: '--ll-pcb-trace-uplink', near: '--ll-grade-near',
    g_realtime: '--ll-grade-realtime', g_near: '--ll-grade-near', g_periodic: '--ll-grade-periodic', g_sluggish: '--ll-grade-sluggish',
    g_interrupted: '--ll-grade-interrupted', g_unknown: '--ll-grade-unknown'
  };
  // the token a cable or packet colour comes from (also the swatches of the legend)
  const TONE_TOKEN = { net0: 'lan', net1: 'service', net2: 'integration', net3: 'flow', net4: 'radio', net5: 'near', uplink: 'uplink',
    b24: 'warn', b5: 'radio', b6: 'flow', mesh: 'integration', virtual: 'virtual', danger: 'danger' };
  const mix = (a, b, f) => [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f, 1];
  const lum = c => 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2];
  /* The palette of the model tokens: read(key) → [r, g, b, a] of a design token (keys of TOKENS). Returns { pal: Float32Array(PAL_N * 4)
     with rgb and the glow (0 = lit like a surface, 1 = a light), and the room colours (floor, lines, sky, ground, fog, shadow) }. */
  function palette(read, dark) {
    const M = models();
    const v = k => read(k) || [0.5, 0.5, 0.5, 1];
    const sf = v('surface'), s3 = v('surface3'), bg = v('bg'), tx = v('text'), t2 = v('text2'), ac = v('accent'), ok = v('ok'), wa = v('warn'),
      da = v('danger'), cu = v('copper'), radio = v('radio'), white = [1, 1, 1, 1];
    const ink = lum(tx) < lum(bg) ? tx : bg, paper = lum(tx) < lum(bg) ? sf : tx;
    const P = {
      body: dark ? mix(sf, paper, 0.42) : mix(paper, bg, 0.45), body2: dark ? mix(sf, paper, 0.24) : mix(paper, ink, 0.18),
      face: mix(ink, paper, dark ? 0.1 : 0.2), port: mix(ink, paper, 0.03), metal: mix(ink, paper, dark ? 0.36 : 0.56), rubber: mix(ink, paper, 0.13),
      glass: mix(ink, radio, 0.3), lens: mix(radio, white, 0.3), pcb: mix(ok, ink, 0.42), chip: mix(ink, paper, 0.07), gold: cu,
      paper: dark ? mix(paper, bg, 0.12) : paper, wood: dark ? mix(cu, ink, 0.58) : mix(cu, paper, 0.58), cardboard: dark ? mix(cu, ink, 0.18) : mix(cu, paper, 0.3),
      fabric: mix(ink, paper, dark ? 0.3 : 0.42), mark: mix(ink, cu, 0.15), wall: dark ? mix(sf, bg, 0.25) : mix(paper, s3, 0.6),
      white: paper, trunk: mix(t2, ac, 0.3), danger: da,
      led: v('g_unknown'), blink: ok, screen: dark ? mix(radio, ink, 0.2) : mix(radio, paper, 0.4), beacon: da, ring: ac,
      lamp: mix(wa, white, 0.55), globe: mix(radio, white, 0.2), accent: ac
    };
    P.wall2 = mix(P.wall, ink, 0.22);
    Object.keys(TONE_TOKEN).forEach(k => { if (!P[k]) P[k] = v(TONE_TOKEN[k]); });
    GRADES.forEach(g => { P['g_' + g] = v('g_' + g); });
    const glow = { led: 0.9, blink: 0.95, screen: dark ? 0.8 : 0.55, beacon: 1, ring: 0.85, lamp: 1, globe: 0.45, wall: 0.55, wall2: 0.45 };
    const pal = new Float32Array(PAL_N * 4);
    const names = M ? M.TOKENS : Object.keys(P);
    names.forEach((n, i) => {
      if (i >= PAL_N) return;
      const c = P[n] || P.body;
      pal.set([c[0], c[1], c[2], glow[n] || 0], i * 4);
    });
    const floor = dark ? mix(bg, sf, 0.55) : mix(v('board'), paper, 0.35);
    return {
      pal, dark, colors: P,
      floor0: floor, floor1: mix(floor, dark ? paper : ink, 0.035), line: mix(floor, dark ? paper : ink, dark ? 0.1 : 0.12),
      sky: dark ? mix(paper, ac, 0.08).map((x, i) => (i < 3 ? x * 0.62 : 1)) : mix(white, ac, 0.04).map((x, i) => (i < 3 ? x * 0.78 : 1)),
      ground: dark ? mix(bg, sf, 0.5).map((x, i) => (i < 3 ? x * 1.6 + 0.08 : 1)) : mix(bg, ink, 0.12).map((x, i) => (i < 3 ? x * 0.5 : 1)),
      key: dark ? 0.42 : 0.4, rim: dark ? 0.55 : 0.25, fog: bg, shadow: ink, shadowA: dark ? 0.55 : 0.22, hl: ac
    };
  }

  /* a round cable along a path: triangles of [x, y, z, nx, ny, nz] (rings of `sides` vertices carried along the path without twisting) */
  function tube(pts, r, sides) {
    const out = [];
    if (!pts || pts.length < 2) return out;
    sides = sides || 6;
    const n = pts.length, rings = [];
    let prevN = null;
    for (let i = 0; i < n; i++) {
      const a = pts[Math.max(0, i - 1)], b = pts[Math.min(n - 1, i + 1)];
      let t = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
      const tl = Math.hypot(t[0], t[1], t[2]) || 1; t = [t[0] / tl, t[1] / tl, t[2] / tl];
      let nn;
      if (!prevN) { const up = Math.abs(t[1]) > 0.9 ? [1, 0, 0] : [0, 1, 0]; nn = [up[1] * t[2] - up[2] * t[1], up[2] * t[0] - up[0] * t[2], up[0] * t[1] - up[1] * t[0]]; }
      else { const d = prevN[0] * t[0] + prevN[1] * t[1] + prevN[2] * t[2]; nn = [prevN[0] - t[0] * d, prevN[1] - t[1] * d, prevN[2] - t[2] * d]; }
      const nl = Math.hypot(nn[0], nn[1], nn[2]) || 1; nn = [nn[0] / nl, nn[1] / nl, nn[2] / nl];
      const bb = [t[1] * nn[2] - t[2] * nn[1], t[2] * nn[0] - t[0] * nn[2], t[0] * nn[1] - t[1] * nn[0]];
      prevN = nn;
      const ring = [];
      for (let k = 0; k < sides; k++) {
        const th = k / sides * Math.PI * 2, c = Math.cos(th), s = Math.sin(th);
        const d = [nn[0] * c + bb[0] * s, nn[1] * c + bb[1] * s, nn[2] * c + bb[2] * s];
        ring.push([pts[i][0] + d[0] * r, pts[i][1] + d[1] * r, pts[i][2] + d[2] * r, d[0], d[1], d[2]]);
      }
      rings.push(ring);
    }
    for (let i = 0; i < n - 1; i++) for (let k = 0; k < sides; k++) {
      const a = rings[i][k], b = rings[i][(k + 1) % sides], c = rings[i + 1][(k + 1) % sides], d = rings[i + 1][k];
      for (const q of [a, b, c, a, c, d]) out.push(q[0], q[1], q[2], q[3], q[4], q[5]);
    }
    return out;
  }

  // ---------------------------------------------------------------- DOM part
  let probeCache = null;
  function probe() {
    if (probeCache != null) return probeCache;
    probeCache = '';
    try {
      const c = document.createElement('canvas');
      let gl = c.getContext('webgl', { failIfMajorPerformanceCaveat: true });
      let hard = !!gl;
      if (!gl) gl = c.getContext('webgl');
      if (!gl) return probeCache;
      const ext = gl.getExtension('WEBGL_debug_renderer_info');
      const name = ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
      hard = hard && gpuVerdict(name);
      probeCache = hard ? 'gpu' : 'soft-only';
      const lose = gl.getExtension('WEBGL_lose_context'); if (lose) lose.loseContext();
    } catch (e) { probeCache = ''; }
    return probeCache;
  }
  const softAllowed = () => { try { return localStorage.getItem('ll-3d-soft') === '1'; } catch (e) { return false; } };
  // 'gpu' = real acceleration · 'soft' = only a software renderer, and the person chose to try anyway · '' = flat board
  function available() {
    const p = probe();
    if (p === 'gpu') return 'gpu';
    if (p === 'soft-only' && softAllowed()) return 'soft';
    return '';
  }
  // is there WebGL at all (then "Try anyway" makes sense)?
  const canTry = () => probe() === 'soft-only';
  function allowSoft(on) { try { if (on) localStorage.setItem('ll-3d-soft', '1'); else localStorage.removeItem('ll-3d-soft'); } catch (e) { /* private mode */ } }

  function shaders(M) {
    const tk = n => M.tok(n) + '';
    const VS_MESH = 'attribute vec3 a_p;attribute vec3 a_n;attribute vec2 a_t;attribute vec2 a_g;' +
      'attribute vec4 i_a;attribute vec4 i_b;attribute vec4 i_c;attribute vec4 i_d;' +
      'uniform mat4 u_vp;uniform vec4 u_pal[' + PAL_N + '];uniform float u_time;uniform float u_anim;uniform vec3 u_eye;' +
      'uniform vec3 u_sky;uniform vec3 u_gnd;uniform vec2 u_lit;uniform vec3 u_fog;uniform vec2 u_fogr;uniform vec3 u_hl;' +
      'varying vec3 v_c;' +
      'void main(){vec3 p=a_p;vec3 n=a_n;' +
      'if(i_b.z!=0.0||i_b.w!=0.0){float ag=i_b.z+i_b.w*u_time;float c=cos(ag),s=sin(ag);' +
      'if(i_b.x<0.0){p.xz=vec2(p.x*c-p.z*s,p.x*s+p.z*c);n.xz=vec2(n.x*c-n.z*s,n.x*s+n.z*c);}else{p.xy=vec2(p.x*c-p.y*s,p.x*s+p.y*c);n.xy=vec2(n.x*c-n.y*s,n.x*s+n.y*c);}}' +
      'p*=abs(i_b.x);float cy=cos(i_a.w),sy=sin(i_a.w);p=vec3(p.x*cy+p.z*sy,p.y,-p.x*sy+p.z*cy);n=vec3(n.x*cy+n.z*sy,n.y,-n.x*sy+n.z*cy);' +
      'float act=i_c.z;float seed=fract(i_c.w);float bob=step(1.5,i_c.w)*u_anim*act*0.016*sin(u_time*8.0+seed*40.0);' +
      'vec3 w=p+i_a.xyz+vec3(0.0,i_b.y+bob,0.0);gl_Position=u_vp*vec4(w,1.0);' +
      'int t=int(a_t.x+0.5);vec4 pc=u_pal[t];' +
      'if(t==' + tk('accent') + ')pc=vec4(u_pal[int(i_c.x+0.5)].rgb,0.0);' +
      'if(t==' + tk('body') + ')pc.rgb=mix(pc.rgb,u_pal[int(i_c.x+0.5)].rgb,0.13);' +
      'if(t==' + tk('led') + ')pc=vec4(u_pal[int(i_c.y+0.5)].rgb,0.9);' +
      'vec3 L=normalize(vec3(0.38,0.86,0.42));vec3 amb=mix(u_gnd,u_sky,0.5+0.5*n.y);float key=max(dot(n,L),0.0)*u_lit.x;' +
      'vec3 V=normalize(u_eye-w);float rim=pow(1.0-max(dot(n,V),0.0),3.0)*u_lit.y;' +
      'vec3 lit=pc.rgb*(amb+key)+rim*u_sky*0.3;float e=pc.a;float on=1.0;' +
      'if(t==' + tk('blink') + '){float rate=0.6+9.0*act;on=u_anim>0.5?mix(0.25,1.0,step(0.42,fract(u_time*rate+a_t.y*7.31+seed*3.1))):1.0;on*=mix(0.35,1.0,min(1.0,act*3.0+0.2));}' +
      'if(t==' + tk('beacon') + ')on=0.55+0.45*sin(u_time*7.0);' +
      'if(t==' + tk('ring') + ')on=0.75+0.25*act;' +
      'if(t==' + tk('screen') + ')on=0.9+u_anim*(0.08*sin(u_time*1.3+seed*17.0)+0.05*sin(u_time*5.1+seed*41.0)+0.12*act*sin(u_time*9.0+seed*7.0));' +
      'vec3 col=mix(lit,pc.rgb*(0.55+0.6*on),e);' +
      'float sl=i_d.y;float g=dot(col,vec3(0.3,0.59,0.11));' +
      'col=mix(col,e>0.0?u_pal[' + tk('face') + '].rgb*amb:vec3(g)*0.8,sl*0.88);' +
      'col=mix(col,u_pal[' + tk('danger') + '].rgb*(e>0.0?1.0:0.6+key),i_d.z*(e>0.0?0.9:0.34));' +
      'col+=u_hl*0.16*act*(1.0-e)*(1.0-sl);' +
      'col=mix(col,u_hl*(amb+key)*1.1,0.3*i_d.w);' +
      'col=mix(col,vec3(1.0),a_g.x*0.38);' +
      'col=mix(col,u_fog,min(0.6,i_d.x*0.48+a_g.y*0.48));' +
      'v_c=mix(col,u_fog,clamp((length(u_eye-w)-u_fogr.x)/(u_fogr.y-u_fogr.x),0.0,1.0)*0.5);}';
    // the fog is mixed in per vertex: a uniform shared by both stages would need the same precision in both
    const FS_MESH = 'precision mediump float;varying vec3 v_c;void main(){gl_FragColor=vec4(v_c,1.0);}';
    const VS_FLOOR = 'attribute vec3 a_p;uniform mat4 u_vp;varying vec2 v_w;void main(){v_w=a_p.xz;gl_Position=u_vp*vec4(a_p,1.0);}';
    const FS_FLOOR = '#ifdef GL_FRAGMENT_PRECISION_HIGH\nprecision highp float;\n#else\nprecision mediump float;\n#endif\n' +
      'varying vec2 v_w;uniform vec3 u_f0;uniform vec3 u_f1;uniform vec3 u_line;uniform vec4 u_room;uniform vec4 u_perf;uniform vec3 u_fog;uniform vec3 u_eye;uniform vec2 u_fogr;' +
      'void main(){vec2 g=v_w/0.6;vec2 f=fract(g);vec2 id=floor(g);float h=fract(sin(dot(id,vec2(12.9898,78.233)))*43758.5453);' +
      'vec3 c=mix(u_f0,u_f1,h);float m=min(min(f.x,1.0-f.x),min(f.y,1.0-f.y));float ln=1.0-smoothstep(0.0,0.04,m);c=mix(c,u_line,ln*0.85);' +
      'float inP=step(u_perf.x,v_w.x)*step(v_w.x,u_perf.z)*step(u_perf.y,v_w.y)*step(v_w.y,u_perf.w);vec2 q=fract(g*5.0)-0.5;float dd=1.0-smoothstep(0.1,0.17,length(q));c=mix(c,u_line,dd*0.6*(1.0-ln)*inP);' +
      'float e=min(min(v_w.x-u_room.x,u_room.z-v_w.x),min(v_w.y-u_room.y,u_room.w-v_w.y));c*=mix(0.84,1.0,smoothstep(0.0,1.0,e));' +
      'float fg=clamp((length(u_eye-vec3(v_w.x,0.0,v_w.y))-u_fogr.x)/(u_fogr.y-u_fogr.x),0.0,1.0)*0.5;gl_FragColor=vec4(mix(c,u_fog,fg),1.0);}';
    const VS_BLOB = 'attribute vec3 a_p;attribute vec3 a_u;uniform mat4 u_vp;varying vec3 v_u;void main(){v_u=a_u;gl_Position=u_vp*vec4(a_p,1.0);}';
    const FS_BLOB = 'precision mediump float;varying vec3 v_u;uniform vec4 u_sh;void main(){float d=length(v_u.xy);float a=(1.0-smoothstep(0.25,1.0,d))*v_u.z*u_sh.a;if(a<0.004)discard;gl_FragColor=vec4(u_sh.rgb,a);}';
    const VS_DOT = 'attribute vec3 a_p;attribute vec4 a_c;attribute vec2 a_s;uniform mat4 u_vp;uniform float u_k;uniform float u_min;uniform float u_max;uniform vec3 u_eye;varying vec4 v_c;varying float v_s;' +
      'void main(){vec3 p=a_p+normalize(u_eye-a_p)*0.06;gl_Position=u_vp*vec4(p,1.0);gl_PointSize=clamp(a_s.x*u_k/gl_Position.w,u_min,u_max);v_c=a_c;v_s=a_s.y;}';
    const FS_DOT = 'precision mediump float;varying vec4 v_c;varying float v_s;void main(){vec2 q=gl_PointCoord*2.0-1.0;float r=length(q);vec3 c=v_c.rgb;float a;' +
      'if(v_s<0.5){vec2 aq=abs(q);float d=length(max(aq-vec2(0.34),0.0))-0.26;a=1.0-smoothstep(-0.06,0.06,d);c=mix(c,vec3(1.0),(1.0-smoothstep(0.0,0.55,max(aq.x,aq.y)))*0.65);}' +
      'else if(v_s<1.5){a=max((1.0-smoothstep(0.3,0.55,r))*0.95,(1.0-smoothstep(0.05,0.14,abs(r-0.8)))*0.8);c=mix(c,vec3(1.0),(1.0-smoothstep(0.0,0.35,r))*0.6);}' +
      'else if(v_s<2.5){a=1.0-smoothstep(0.25,1.0,r);}else{a=pow(1.0-smoothstep(0.0,1.0,r),2.0);}' +
      'a*=v_c.a;if(a<0.01)discard;gl_FragColor=vec4(c,a);}';
    const VS_RING = 'attribute vec3 a_p;attribute vec4 a_u;attribute vec3 a_c;uniform mat4 u_vp;varying vec4 v_u;varying vec3 v_c;void main(){v_u=a_u;v_c=a_c;gl_Position=u_vp*vec4(a_p,1.0);}';
    const FS_RING = 'precision mediump float;varying vec4 v_u;varying vec3 v_c;void main(){float d=length(v_u.xy);float a=(1.0-smoothstep(0.02,0.06,abs(d-v_u.z)))*v_u.w;if(a<0.01)discard;gl_FragColor=vec4(v_c,a);}';
    return { VS_MESH, FS_MESH, VS_FLOOR, FS_FLOOR, VS_BLOB, FS_BLOB, VS_DOT, FS_DOT, VS_RING, FS_RING };
  }

  function mount(host, opts) {
    const R = room(), M = models();
    if (!R || !M) return null;
    const doc = host.ownerDocument || document;
    const win = doc.defaultView || self;
    const t = opts.t || (k => k);
    const tokens = Object.assign({}, TOKENS, opts.tokens || {});
    const st = { view: opts.view, filter: opts.filter || (() => ({})), onSelect: opts.onSelect || (() => {}), locale: opts.locale, dead: false,
      L: null, cam: null, aim: null, selected: null, focus: null, hover: null, metrics: {}, grades: {}, level: new Map(), act: new Map(),
      dots: [], rings: [], carry: new Map(), raf: 0, last: 0, need: true, inView: true, typed: '', typedAt: 0, lift: new Map(), sig: '',
      motion: 'auto', fpsCap: 30, fpsNow: 30, idleFps: 12, quality: 0, t0: performance.now(), clock: 0, lastTick: 0, lodKey: '',
      stats: { fps: 0, drawMs: 0, frames: 0, cap: 30, steps: 0, dots: 0, air: 0, rings: 0, mode: '', idle: 0, quality: 0, verts: 0, gpuBytes: 0, lod: [0, 0] },
      fpsT: 0, fpsN: 0 };
    const el = (tag, cls, text) => { const e = doc.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };

    const rootEl = el('div', 's3d');
    const stage = el('div', 's3d-stage');
    stage.tabIndex = 0;
    stage.setAttribute('role', 'application');
    stage.setAttribute('aria-roledescription', t('s3d.role'));
    stage.setAttribute('aria-label', t('s3d.label'));
    const canvas = el('canvas', 's3d-canvas');
    canvas.setAttribute('aria-hidden', 'true');
    const labels = el('div', 's3d-labels'); labels.setAttribute('aria-hidden', 'true');
    const status = el('div', 'sr-only'); status.setAttribute('role', 'status'); status.setAttribute('aria-live', 'polite');
    const hint = el('p', 's3d-hint muted', t('s3d.hint'));
    hint.id = 's3d-hint-' + Math.random().toString(36).slice(2, 8);
    stage.setAttribute('aria-describedby', hint.id);
    const focusCard = el('div', 's3d-focus'); focusCard.hidden = true; focusCard.setAttribute('aria-hidden', 'true');
    const tools = el('div', 's3d-tools');
    const toolBtn = (key, sym, fn) => {
      const b = el('button', 's3d-tool', sym); b.type = 'button';
      b.setAttribute('aria-label', t(key)); b.title = t(key);
      b.addEventListener('click', () => { fn(); stage.focus({ preventScroll: true }); });
      return b;
    };
    tools.append(toolBtn('s3d.zoom_in', '+', () => zoom(1 / 1.25)), toolBtn('s3d.zoom_out', '−', () => zoom(1.25)),
      toolBtn('s3d.turn_left', '⟲', () => turn(-0.35, 0)), toolBtn('s3d.turn_right', '⟳', () => turn(0.35, 0)), toolBtn('s3d.reset', '⌂', () => reset()));
    const keyList = el('ul', 's3d-key'); keyList.setAttribute('aria-label', t('s3d.key'));
    const softNote = el('p', 's3d-soft muted'); softNote.hidden = true;
    stage.append(canvas, labels, focusCard);
    rootEl.append(stage, tools, keyList, softNote, hint, status);
    host.appendChild(rootEl);

    // ---- WebGL
    st.stats.mode = available() || 'soft';
    const soft = st.stats.mode === 'soft';
    const gl = canvas.getContext('webgl', { antialias: !soft, alpha: true, premultipliedAlpha: false, preserveDrawingBuffer: false, powerPreference: 'default' });
    if (!gl) { rootEl.remove(); return null; }
    if (soft) { softNote.hidden = false; softNote.textContent = t('s3d.soft_note'); }
    const inst = gl.getExtension('ANGLE_instanced_arrays');
    const SH = shaders(M);
    const prog = (vs, fs, attrs) => {
      const p = gl.createProgram();
      [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]].forEach(([k, src]) => { const s = gl.createShader(k); gl.shaderSource(s, src); gl.compileShader(s); gl.attachShader(p, s); });
      attrs.forEach((a, i) => gl.bindAttribLocation(p, i, a));
      gl.linkProgram(p);
      if (!gl.getProgramParameter(p, gl.LINK_STATUS) && !gl.isContextLost()) {
        const logs = gl.getAttachedShaders(p).map(x => gl.getShaderInfoLog(x)).concat([gl.getProgramInfoLog(p)]).filter(Boolean).join(' | ');
        if (win.console) win.console.warn('scene3d: shader program not linked: ' + logs.slice(0, 400));
      }
      const loc = {}, uni = {};
      attrs.forEach(a => { loc[a] = gl.getAttribLocation(p, a); });
      return { p, loc, uni: name => (name in uni ? uni[name] : (uni[name] = gl.getUniformLocation(p, name))) };
    };
    const P = {
      mesh: prog(SH.VS_MESH, SH.FS_MESH, ['a_p', 'a_n', 'a_t', 'a_g', 'i_a', 'i_b', 'i_c', 'i_d']),
      floor: prog(SH.VS_FLOOR, SH.FS_FLOOR, ['a_p']),
      blob: prog(SH.VS_BLOB, SH.FS_BLOB, ['a_p', 'a_u']),
      dot: prog(SH.VS_DOT, SH.FS_DOT, ['a_p', 'a_c', 'a_s']),
      ring: prog(SH.VS_RING, SH.FS_RING, ['a_p', 'a_u', 'a_c'])
    };
    const buf = () => gl.createBuffer();
    const G = { meshes: new Map(), stat: buf(), statN: 0, walls: [], wallBuf: buf(), cable: buf(), cableG: buf(), cableN: 0, cableRange: [],
      floor: buf(), blob: buf(), blobN: 0, trail: buf(), trailN: 0, halo: buf(), haloN: 0, dots: buf(), rings: buf(), one: buf(), inst: new Map() };
    let theme = null;
    gl.bindBuffer(gl.ARRAY_BUFFER, G.one);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]), gl.STATIC_DRAW);

    function readTheme() {
      const cs = win.getComputedStyle(doc.documentElement);
      const read = k => { const name = tokens[k]; const raw = name ? cs.getPropertyValue(name) : ''; return raw && raw.trim() ? parseColor(raw, null) : null; };
      const bg = read('bg') || [0.95, 0.96, 0.95, 1];
      theme = palette(read, lum(bg) < 0.4);
      gl.clearColor(0, 0, 0, 0);
    }
    const meshOf = (type, lod) => {
      const key = type + ':' + lod;
      if (!G.meshes.has(key)) {
        const m = M.mesh(type, lod), b = buf();
        gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, m.data, gl.STATIC_DRAW);
        G.meshes.set(key, { buf: b, n: m.count, bytes: m.data.byteLength });
      }
      return G.meshes.get(key);
    };

    // ---- static room: walls, racks, tables, rods, floor, shadows, cables, radio trails
    const pushMesh = (out, m, x, y, z, yaw) => {
      const d = m.data, c = Math.cos(yaw || 0), s = Math.sin(yaw || 0);
      for (let i = 0; i < d.length; i += 8) {
        const px = d[i], pz = d[i + 2], nx = d[i + 3], nz = d[i + 5];
        out.push(x + px * c + pz * s, y + d[i + 1], z - px * s + pz * c, nx * c + nz * s, d[i + 4], -nx * s + nz * c, d[i + 6], d[i + 7]);
      }
    };
    function buildStatic() {
      const L = st.L, out = [], TB = M.TABLE;
      L.racks.forEach(r => pushMesh(out, M.rack(r.used), r.x, 0, r.z, 0));
      L.islands.forEach(isl => pushMesh(out, M.table(isl.w, isl.d, isl.tone), isl.x, 0, isl.z, 0));
      L.islands.filter(isl => isl.tray).forEach(isl => pushMesh(out, M.tray(isl.w - 0.16, isl.d - 0.14), isl.x, 0, isl.z, 0));
      L.nodes.filter(n => n.place === 'ceiling').forEach(n => pushMesh(out, M.rod(R.CEIL - n.y - 0.03), n.x, n.y + 0.03, n.z, 0));
      gl.bindBuffer(gl.ARRAY_BUFFER, G.stat); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(out), gl.STATIC_DRAW); G.statN = out.length / 8;
      // walls: one piece per side, drawn only when it stands between nothing and the camera (a doll's house: the near walls open)
      const rm = L.room, wt = M.tok('wall'), w2 = M.tok('wall2'), H = rm.wall, walls = [], wout = [];
      const quad = (a, b, c, d, n, tk) => { for (const p of [a, b, c, a, c, d]) wout.push(p[0], p[1], p[2], n[0], n[1], n[2], tk, 0); };
      const side = (p0, p1, n) => {
        const start = wout.length / 8, i = [n[0] * 0.012, 0, n[2] * 0.012];
        quad([p0[0], 0, p0[1]], [p1[0], 0, p1[1]], [p1[0], H, p1[1]], [p0[0], H, p0[1]], n, wt);
        quad([p0[0] + i[0], 0, p0[1] + i[2]], [p1[0] + i[0], 0, p1[1] + i[2]], [p1[0] + i[0], 0.13, p1[1] + i[2]], [p0[0] + i[0], 0.13, p0[1] + i[2]], n, w2);
        quad([p0[0] + i[0], H - 0.05, p0[1] + i[2]], [p1[0] + i[0], H - 0.05, p1[1] + i[2]], [p1[0] + i[0], H, p1[1] + i[2]], [p0[0] + i[0], H, p0[1] + i[2]], n, w2);
        // the top edge of the wall (seen from above)
        quad([p0[0], H, p0[1]], [p1[0], H, p1[1]], [p1[0] - n[0] * 0.1, H, p1[1] - n[2] * 0.1], [p0[0] - n[0] * 0.1, H, p0[1] - n[2] * 0.1], [0, 1, 0], w2);
        walls.push({ start, n: wout.length / 8 - start, p: [(p0[0] + p1[0]) / 2, H / 2, (p0[1] + p1[1]) / 2], nrm: n });
      };
      side([rm.x0, rm.z0], [rm.x1, rm.z0], [0, 0, 1]);
      side([rm.x1, rm.z1], [rm.x0, rm.z1], [0, 0, -1]);
      side([rm.x0, rm.z1], [rm.x0, rm.z0], [1, 0, 0]);
      side([rm.x1, rm.z0], [rm.x1, rm.z1], [-1, 0, 0]);
      G.walls = walls;
      gl.bindBuffer(gl.ARRAY_BUFFER, G.wallBuf); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(wout), gl.STATIC_DRAW);
      // floor
      gl.bindBuffer(gl.ARRAY_BUFFER, G.floor);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([rm.x0, 0, rm.z0, rm.x1, 0, rm.z0, rm.x1, 0, rm.z1, rm.x0, 0, rm.z0, rm.x1, 0, rm.z1, rm.x0, 0, rm.z1]), gl.STATIC_DRAW);
      // soft shadows under the racks, tables and the devices on them
      const bl = [], blob = (x, y, z, rx, rz, a) => {
        const v = [[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]];
        v.forEach(q => bl.push(x + q[0] * rx, y, z + q[1] * rz, q[0], q[1], a));
      };
      L.racks.forEach(r => blob(r.x, 0.003, r.z + 0.05, M.RACK.w * 0.75, M.RACK.d * 0.75, 0.9));
      L.islands.forEach(i => blob(i.x, 0.003, i.z + 0.1, i.w * 0.62, i.d * 0.62, 0.8));
      L.nodes.forEach(n => {
        if (n.place !== 'table') return;
        const sp = M.spec(n.type), s = n.scale;
        blob(n.x, TB.h + 0.003, n.z, Math.max(0.12, sp.w * s * 0.62), Math.max(0.1, sp.d * s * 0.62), 0.75);
      });
      gl.bindBuffer(gl.ARRAY_BUFFER, G.blob); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(bl), gl.STATIC_DRAW); G.blobN = bl.length / 6;
      buildCables();
    }
    function buildCables() {
      const L = st.L, out = [], ranges = [], trail = [], halo = [], bud = R.budget(L.nodes.length, L.links.length, st.stats.mode);
      L.links.forEach((lk, i) => {
        const start = out.length / 8;
        if (lk.hidden) { /* drawn once for its group (the blades of one tray) */ } else if (lk.medium === 'cable' || lk.medium === 'virtual') {
          const tk = M.tok(lk.tone), sides = st.quality >= 2 ? 3 : bud.tubeSides;
          const pieces = [];
          if (lk.medium === 'virtual') {          // guests: a dashed line
            for (let d = 0; d < lk.L; d += 0.2) {
              const a = R.along(lk, d / lk.L), b = R.along(lk, Math.min(lk.L, d + 0.11) / lk.L);
              pieces.push([a, b]);
            }
          } else pieces.push(lk.pts);
          pieces.forEach(pts => {
            const tri = tube(pts, lk.width / 2, sides);
            for (let k = 0; k < tri.length; k += 6) out.push(tri[k], tri[k + 1], tri[k + 2], tri[k + 3], tri[k + 4], tri[k + 5], tk, i);
          });
        } else {
          // radio: a faint dotted trail shows which access point a device talks to; packets fly along it
          const c = theme.pal.subarray(M.tok(lk.tone) * 4, M.tok(lk.tone) * 4 + 3);
          for (let d = 0.1; d < lk.L - 0.05; d += 0.16) { const p = R.along(lk, d / lk.L); trail.push(p[0], p[1], p[2], c[0], c[1], c[2], 0.14 + 0.18 * lk.quality, 0.03, 2); }
        }
        ranges.push([start, out.length / 8 - start]);
      });
      G.cableRange = ranges;
      gl.bindBuffer(gl.ARRAY_BUFFER, G.cable); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(out), gl.STATIC_DRAW); G.cableN = out.length / 8;
      G.cableGlow = new Float32Array(G.cableN * 2);
      gl.bindBuffer(gl.ARRAY_BUFFER, G.cableG); gl.bufferData(gl.ARRAY_BUFFER, G.cableGlow, gl.DYNAMIC_DRAW);
      // screens glow a little into the room (a soft halo in front of TVs, monitors and laptops)
      const sc = theme.pal.subarray(M.tok('screen') * 4, M.tok('screen') * 4 + 3), HALO = { tv: [0, 0.48, 0.06, 0.95], desktop: [-0.12, 0.34, -0.02, 0.7], laptop: [0, 0.2, -0.1, 0.55] };
      L.nodes.forEach(n => {
        const hp = HALO[n.type]; if (!hp || asleep(n)) return;
        const s2 = n.scale || 1, c2 = Math.cos(n.yaw || 0), sn = Math.sin(n.yaw || 0), x = hp[0] * s2, z = hp[2] * s2;
        halo.push(n.x + x * c2 + z * sn, n.y + hp[1] * s2, n.z - x * sn + z * c2, sc[0], sc[1], sc[2], theme.dark ? 0.32 : 0.14, hp[3] * s2, 3);
      });
      gl.bindBuffer(gl.ARRAY_BUFFER, G.trail); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(trail), gl.STATIC_DRAW); G.trailN = trail.length / 9;
      gl.bindBuffer(gl.ARRAY_BUFFER, G.halo); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(halo), gl.STATIC_DRAW); G.haloN = halo.length / 9;
      cableState();
    }
    // the glow of a cable (its measured traffic) and the step back of cables outside the chain in focus
    function cableState() {
      if (!G.cableGlow) return;
      const chain = chainSet(), g = G.cableGlow;
      st.L.links.forEach((lk, i) => {
        const r = G.cableRange[i]; if (!r || !r[1]) return;
        const glow = st.level.get(lk.id || lk.b) || 0, dim = chain && !(chain.has(lk.a) && chain.has(lk.b)) ? 1 : 0;
        for (let k = r[0]; k < r[0] + r[1]; k++) { g[k * 2] = glow; g[k * 2 + 1] = dim; }
      });
      gl.bindBuffer(gl.ARRAY_BUFFER, G.cableG); gl.bufferSubData(gl.ARRAY_BUFFER, 0, g);
    }

    // ---- instances: one list per model (near: full model, far: the simple one)
    const gradeOf = n => (n.status === 'down' ? 'interrupted' : (st.grades[n.id] || n.grade || 'unknown'));
    const asleep = n => (n.status === 'down' || n.status === 'off') && !n.infra;
    const alarm = n => (n.status === 'down' || n.status === 'off') && n.infra;
    function instances() {
      const L = st.L, chain = chainSet(), lists = new Map(), bud = R.budget(L.nodes.length, L.links.length, st.stats.mode);
      const eye = st.eye || [0, 10, 10];
      const add = (type, lod, row) => { const k = type + ':' + lod; if (!lists.has(k)) lists.set(k, []); lists.get(k).push(row); };
      let hi = 0, lo = 0;
      L.nodes.forEach(n => {
        const lift = st.lift.get(n.id) || 0;
        let x = n.x, y = n.y, z = n.z;
        if (n.place === 'rack') z += 0.16 * lift; else if (n.place === 'ceiling') y -= 0.1 * lift; else y += 0.1 * lift;
        const far = st.quality >= 2 || Math.hypot(eye[0] - x, eye[1] - y, eye[2] - z) > bud.lodFrom * (st.cam ? Math.max(1, st.cam.home / 14) : 1);
        const act = Math.min(1, st.act.get(n.id) || 0), seed = (n.id.length * 0.137 + (n.x * 1.7 + n.z * 2.3)) % 1;
        const on = n.id === st.selected || n.id === st.focus ? 1 : n.id === st.hover ? 0.6 : 0;
        // a device takes a hint of its table's colour; containers are as colourful as real ones
        const tone = n.tone || 'body';
        const row = [x, y, z, n.yaw || 0, n.scale || 1, 0, 0, 0,
          M.tok(tone), M.tok('g_' + gradeOf(n)), act, Math.abs(seed) + (n.place === 'table' ? 2 : 0),
          chain && !chain.has(n.id) ? 1 : 0, asleep(n) ? 1 : 0, alarm(n) ? 1 : 0, on];
        add(n.type, far ? 1 : 0, row);
        if (far) lo++; else hi++;
        // the fans of a server turn, and a network device that is gone gets a warning light (on its rack, under its disc, on top)
        if (n.type === 'server' && bud.rotors && st.quality < 2) M.spec('server').fans.forEach((f, k) => add('rotor', 0, [x + f[0], y + f[1], z + f[2], 0, 1, 0, k * 0.7 + seed * 6, (asleep(n) ? 0 : 7 + 9 * act) * (k ? -1 : 1), 0, 0, 0, 0, row[12], row[13], 0, on]));
      });
      // the fans in the roof of every rack turn, a little faster when the gear in it is busy
      if (bud.rotors && st.quality < 2) L.racks.forEach(r => {
        const busy = Math.min(1, Math.max(0, ...L.nodes.filter(n => n.rack === r.i && n.place === 'rack').map(n => st.act.get(n.id) || 0)));
        M.RACK.fans.forEach((fx, k) => add('fantop', 0, [r.x + fx, M.RACK.h + 0.01, r.z + M.RACK.fanZ, 0, -1, 0, k * 1.1, (5 + 8 * busy) * (k ? 1 : -1), 0, 0, 0, 0, 0, 0, 0, 0]));
      });
      const racksDown = new Set(L.nodes.filter(n => n.place === 'rack' && alarm(n)).map(n => n.rack));
      L.racks.forEach(r => { if (racksDown.has(r.i)) add('beacon', 0, [r.x + 0.3, M.RACK.h + 0.01, r.z + 0.25, 0, 1.4, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0]); });
      L.nodes.forEach(n => {
        if (!alarm(n) || n.place === 'rack') return;
        if (n.place === 'ceiling') add('beacon', 0, [n.x, n.y - 0.17, n.z, 0, 1.2, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0]);
        else add('beacon', 0, [n.x, n.y + n.top + 0.01, n.z, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0]);
      });
      G.inst.forEach(v => { v.n = 0; });
      lists.forEach((rows, k) => {
        let v = G.inst.get(k);
        if (!v) { v = { buf: buf(), cap: 0, n: 0 }; G.inst.set(k, v); }
        const data = new Float32Array(rows.length * 16);
        rows.forEach((r, i) => data.set(r, i * 16));
        gl.bindBuffer(gl.ARRAY_BUFFER, v.buf);
        if (data.length > v.cap) { gl.bufferData(gl.ARRAY_BUFFER, data, gl.DYNAMIC_DRAW); v.cap = data.length; } else gl.bufferSubData(gl.ARRAY_BUFFER, 0, data);
        v.n = rows.length; v.data = data;
      });
      st.stats.lod = [hi, lo];
    }

    // ---- labels (DOM: crisp text; placed again only when the camera moves)
    const labelEls = new Map();
    function buildLabels() {
      labels.replaceChildren(); labelEls.clear();
      const L = st.L, many = L.nodes.length > R.budget(L.nodes.length, L.links.length, st.stats.mode).labelsMax;
      st.signs = L.islands.map(isl => {
        // the sign: the network's name in bold, the rest of its title (VLAN, address range) small below
        const title = isl.title || (isl.loose ? t('tree.other.title') : t('zone.other_net'));
        const parts = title.split(' · ');
        const e = el('span', 's3d-sign');
        e.append(el('b', 's3d-sign__name', parts[0]));
        if (parts.length > 1) e.append(el('span', 's3d-sign__sub', parts.slice(1).join(' · ')));
        e.style.setProperty('--s3d-tone', 'var(' + (tokens[TONE_TOKEN[isl.tone]] || tokens.text2) + ')');
        labels.appendChild(e);
        return { e, p: [isl.x, M.TABLE.h, isl.z1 + 0.02], a: [isl.x0, M.TABLE.h, isl.z1], b: [isl.x1, M.TABLE.h, isl.z1], i: isl.i };
      });
      // one card beside each rack names its units from top to bottom (instead of a stack of names over the rack)
      st.rackCards = L.racks.map(r => {
        const e = el('ul', 's3d-rack');
        const units = L.nodes.filter(n => n.place === 'rack' && n.rack === r.i).sort((a, b) => a.unit - b.unit);
        units.forEach(n => { const li = el('li', 's3d-rack__unit', n.title || n.id); li.dataset.id = n.id; e.appendChild(li); });
        labels.appendChild(e);
        return { e, r, units };
      });
      L.nodes.forEach(n => {
        const e = el('span', 's3d-label s3d-label--l' + n.level, n.title || n.id);
        e.dataset.id = n.id; e.dataset.always = (!many || n.level <= 2) ? '1' : '';
        labels.appendChild(e); labelEls.set(n.id, e);
      });
      st.zzz = [];
      stateLabels();
    }
    // the names of devices that sleep or are gone, and the "zzz" above a sleeping device
    function stateLabels() {
      const L = st.L;
      labelEls.forEach((e, id) => {
        const n = st.nodeById.get(id); if (!n) return;
        e.classList.toggle('is-asleep', asleep(n)); e.classList.toggle('is-alarm', alarm(n));
      });
      (st.rackCards || []).forEach(rc => rc.e.querySelectorAll('li').forEach(li => {
        const n = st.nodeById.get(li.dataset.id); if (!n) return;
        li.classList.toggle('is-asleep', asleep(n)); li.classList.toggle('is-alarm', alarm(n));
        li.style.setProperty('--s3d-dot', 'var(' + tokens['g_' + gradeOf(n)] + ')');
      }));
      (st.zzz || []).forEach(z => z.e.remove());
      st.zzz = L.nodes.filter(asleep).slice(0, ZZZ_MAX).map(n => {
        const e = el('span', 's3d-zzz');
        ['z', 'z', 'z'].forEach(ch => e.appendChild(el('span', '', ch)));
        labels.appendChild(e);
        return { e, n };
      });
    }
    function measure(e, fresh) {
      if (e._size && !fresh) return e._size;
      const wasHidden = e.hidden, vis = e.style.visibility;
      if (wasHidden) { e.style.visibility = 'hidden'; e.hidden = false; }
      const r = { w: e.offsetWidth, h: e.offsetHeight };
      if (wasHidden) { e.hidden = true; e.style.visibility = vis; }
      if (r.w > 0 && r.h > 0) e._size = r;
      return r.w > 0 && r.h > 0 ? r : { w: Math.min(160, 7 * e.textContent.length + 10), h: 22 };
    }
    const liftY = n => { const l = st.lift.get(n.id) || 0; return n.place === 'table' ? 0.1 * l : n.place === 'ceiling' ? -0.1 * l : 0; };
    // how much of the stage, from its top, no bar covers (a phone's tab bar lies over the bottom of the view): measured when the
    // size changes, so names and signs stay where they can be read
    let freeH = null, freeKey = '';
    function usableHeight(w, h) {
      const key = w + 'x' + h;
      if (key === freeKey && freeH != null) return freeH;
      freeKey = key; freeH = h;
      try {
        const r = stage.getBoundingClientRect(), x = r.left + r.width / 2;
        for (let y = Math.min(r.bottom, win.innerHeight) - 2, k = 0; y > r.top + h * 0.5 && k < 40; y -= 8, k++) {
          const e2 = doc.elementFromPoint(x, y);
          if (!e2 || rootEl.contains(e2)) { freeH = Math.max(h * 0.5, y - r.top); break; }
        }
      } catch (e) { freeH = h; }
      return freeH;
    }
    function placeLabels(m, w, h) {
      h = usableHeight(w, h);
      const signs = [];
      const focusIsl = new Set([st.focus, st.hover, st.selected].map(id => id && st.nodeById.get(id)).filter(Boolean).map(n => n.island));
      (st.signs || []).forEach(s => {
        const p = R.project(m, s.p, w, h), pa = R.project(m, s.a, w, h), pb = R.project(m, s.b, w, h);
        if (!p || p.x < -80 || p.x > w + 80 || p.y < -20 || p.y > h + 20) { s.e.hidden = true; return; }
        const sz = measure(s.e, true);
        // a table too small on screen for its sign keeps quiet (zoom in and it speaks), unless it holds the device in focus
        const span = pa && pb ? Math.hypot(pa.x - pb.x, pa.y - pb.y) : 0;
        if (span < sz.w * 0.7 && !focusIsl.has(s.i)) { s.e.hidden = true; return; }
        signs.push({ s, x: p.x, y: p.y, w: sz.w, h: sz.h });
      });
      const items = [], pri = new Set([st.focus, st.hover, st.selected].filter(Boolean));
      const want = [...st.L.nodes].sort((a, b) => (pri.has(b.id) ? 1 : 0) - (pri.has(a.id) ? 1 : 0) || a.level - b.level);
      const f = lastM ? lastM.proj[5] * h / 2 : h;
      // the rack cards: beside the rack (right, or left when there is no room), only while the rack is large enough to read
      const sr = stage.getBoundingClientRect(), chrome = [];
      [keyList, tools, focusCard, softNote].forEach(e2 => {
        if (e2.hidden || !e2.isConnected) return;
        const r = e2.getBoundingClientRect();
        if (r.width && r.height) chrome.push([r.left - sr.left - 4, r.top - sr.top - 4, r.right - sr.left + 4, r.bottom - sr.top + 4]);
      });
      const cards = [];
      (st.rackCards || []).forEach(rc => {
        const RK = M.RACK, fz = rc.r.z + RK.d / 2;
        const ps = [[rc.r.x - RK.w / 2, RK.h, fz], [rc.r.x + RK.w / 2, RK.h, fz], [rc.r.x - RK.w / 2, 0, fz], [rc.r.x + RK.w / 2, 0, fz],
          [rc.r.x + RK.w / 2, RK.h, rc.r.z - RK.d / 2]].map(q => R.project(m, q, w, h));
        if (ps.some(q => !q) || !rc.units.length) { rc.e.hidden = true; return; }
        const x0 = Math.min(...ps.map(q => q.x)), x1 = Math.max(...ps.map(q => q.x)), y0 = Math.min(...ps.map(q => q.y)), y1 = Math.max(...ps.map(q => q.y));
        rc.e.hidden = false;
        const sz = measure(rc.e, true);
        if (y1 - y0 < Math.max(80, sz.h * 0.8) || x1 < -20 || x0 > w + 20 || y1 < 0 || y0 > h) { rc.e.hidden = true; return; }
        let left = x1 + 10;
        if (left + sz.w > w - 64) left = x0 - 10 - sz.w;
        const top = Math.max(8, Math.min(h - sz.h - 8, y0 + (y1 - y0) * 0.12));
        left = Math.max(8, Math.min(w - sz.w - 8, left));
        rc.e.style.transform = 'translate(' + Math.round(left) + 'px,' + Math.round(top) + 'px)';
        rc.e.querySelectorAll('li').forEach(li => li.classList.toggle('is-focus', pri.has(li.dataset.id)));
        cards.push([left - 4, top - 4, left + sz.w + 4, top + sz.h + 4]);
        rc.shown = true;
      });
      const cardUnits = new Set((st.rackCards || []).filter(rc => !rc.e.hidden).flatMap(rc => rc.units.map(n => n.id)));
      want.forEach(n => {
        const e = labelEls.get(n.id); if (!e) return;
        const top = n.place === 'ceiling' ? n.y + 0.13 : n.place === 'wall' ? n.y + 0.32 : n.y + n.top + 0.1;
        const p = R.project(m, [n.x, top + liftY(n), n.place === 'rack' ? n.z + 0.4 : n.z], w, h);
        // a device on a table gets its name once it is large enough on screen to be told apart (zoom in and the names come);
        // a unit in a rack is named on its rack's card (its own name only when it is in focus)
        const big = p && n.place === 'table' ? n.pick * f / p.w >= NAME_PX : true;
        const own = !(cardUnits.has(n.id) && !pri.has(n.id));
        const show = own && p && (pri.has(n.id) || (e.dataset.always === '1' && big)) && p.x > -40 && p.x < w + 40 && p.y > -10 && p.y < h + 10;
        if (!show) { if (!e.hidden) e.hidden = true; return; }
        const sz = measure(e);
        items.push({ e, id: n.id, x: p.x, y: p.y - 2, w: sz.w, h: sz.h, pri: pri.has(n.id) });
      });
      // the signs (the main table's and the focused table's always, the others only where they fit), then the names around them;
      // a name that would cover another is lifted once, otherwise it waits until the camera comes closer
      const main = st.L.main;
      signs.sort((a, b) => ((b.s.i === main || focusIsl.has(b.s.i)) - (a.s.i === main || focusIsl.has(a.s.i))) || (st.L.islands[b.s.i].n - st.L.islands[a.s.i].n));
      const placedSigns = arrangeLabels(signs.map(sg => ({ sg, x: sg.x, y: sg.y + sg.h, w: sg.w, h: sg.h, pri: sg.s.i === main || focusIsl.has(sg.s.i) })), w, h, chrome.concat(cards), 1);
      const fixed = chrome.concat(cards, placedSigns.filter(o => !o.hidden).map(o => [o.x - o.item.w / 2, o.y - o.item.h, o.x + o.item.w / 2, o.y]));
      const out = arrangeLabels(items, w, h, fixed, 1);
      placedSigns.forEach(o => {
        const e = o.item.sg.s.e;
        if (o.hidden) { e.hidden = true; return; }
        e.hidden = false; e.style.transform = 'translate(' + Math.round(o.x) + 'px,' + Math.round(o.y) + 'px) translate(-50%,-100%)';
      });
      out.forEach(o => {
        const e = o.item.e;
        if (o.hidden) { if (!e.hidden) e.hidden = true; return; }
        e.hidden = false;
        e.classList.toggle('is-focus', o.item.pri);
        e.style.transform = 'translate(' + Math.round(o.x) + 'px,' + Math.round(o.y) + 'px) translate(-50%,-100%)';
      });
      (st.zzz || []).forEach(z => {
        const n = z.n, p = R.project(m, [n.x + 0.12, n.y + n.top + 0.05, n.z], w, h);
        // the letters rise up to 26 px and drift 13 px to the right: shown only where all of them stay inside the picture
        if (!p || p.x < 4 || p.x > w - 28 || p.y < 32 || p.y > h - 4) { z.e.hidden = true; return; }
        z.e.hidden = false;
        z.e.style.transform = 'translate(' + Math.round(p.x) + 'px,' + Math.round(p.y) + 'px)';
      });
    }

    // ---- the legend: what the colours and marks mean (only what the room shows)
    function renderKey() {
      const L = st.L, items = [];
      const sw = (cls, tok) => { const s = el('span', 's3d-key__sw ' + cls); if (tok) s.style.setProperty('--s3d-c', 'var(' + tokens[tok] + ')'); return s; };
      const item = (swatch, text) => { const li = el('li', 's3d-key__item'); li.append(swatch, el('span', '', text)); items.push(li); };
      if (L.links.some(l => l.medium === 'cable' && /^net/.test(l.tone))) item(sw('s3d-key__sw--cable', 'lan'), t('s3d.key.cable'));
      if (L.links.some(l => l.tone === 'uplink')) item(sw('s3d-key__sw--uplink', 'uplink'), t('s3d.key.uplink'));
      ['b24', 'b5', 'b6'].forEach(b => {
        if (L.links.some(l => l.medium === 'air' && l.tone === b)) item(sw('s3d-key__sw--air', TONE_TOKEN[b]), t('s3d.key.band', { band: fmtBand(b === 'b24' ? 2.4 : b === 'b5' ? 5 : 6) }));
      });
      if (L.links.some(l => l.medium === 'air' && l.tone === 'mesh')) item(sw('s3d-key__sw--air', TONE_TOKEN.mesh), t('s3d.key.mesh'));
      if (L.links.some(l => l.medium === 'virtual')) item(sw('s3d-key__sw--virtual', 'virtual'), t('s3d.key.virtual'));
      if (L.nodes.some(asleep)) item(sw('s3d-key__sw--zzz'), t('s3d.key.asleep'));
      if (L.nodes.some(alarm)) item(sw('s3d-key__sw--alarm', 'danger'), t('s3d.key.alarm'));
      keyList.replaceChildren(...items);
      keyList.hidden = !items.length;
    }
    function fmtBand(f) { try { return new Intl.NumberFormat(st.locale || undefined).format(f); } catch (e) { return String(f); } }

    // ---- the element in focus: a small card in the corner and an announcement
    function placeOf(n) {
      if (n.loose) return t('tree.other.title');
      if (n.place === 'rack') return t('s3d.place.rack', { n: n.rack + 1 });
      if (n.place === 'ceiling') return t('s3d.place.ceiling');
      if (n.place === 'wall') return t('s3d.place.wall');
      const isl = st.L.islands[n.island];
      return isl && isl.title ? t('s3d.place.table', { name: isl.title }) : '';
    }
    function describe(n) {
      const g = gradeOf(n);
      const kind = t('board.kind.' + n.kind) !== 'board.kind.' + n.kind ? t('board.kind.' + n.kind) : '';
      const m = st.metrics[n.id] != null ? st.metrics[n.id] : n.metric;
      return [n.title || n.id, kind, placeOf(n), m ? localiseMetric(String(m)) : '', (n.status === 'down' ? t('board.status.down') + ' · ' : '') + t('board.grade.' + g)].filter(Boolean).join(', ');
    }
    function localiseMetric(s) {
      if (!/\d\.\d/.test(s)) return s;
      let dec = '.';
      try { const p = new Intl.NumberFormat(st.locale || undefined).formatToParts(1.1).find(x => x.type === 'decimal'); if (p) dec = p.value; } catch (e) { /* keep */ }
      return dec === '.' ? s : s.replace(/(\d)\.(\d)/g, '$1' + dec + '$2');
    }
    function showFocusCard() {
      const n = st.focus && st.nodeById.get(st.focus);
      if (!n) { focusCard.hidden = true; return; }
      focusCard.hidden = false;
      focusCard.replaceChildren(el('strong', '', n.title || n.id), el('span', 'muted', describe(n).split(', ').slice(1).join(' · ')));
    }

    // ---- structure
    const signature = v => {
      const L = R.arrange(v, st.filter());
      return { L, sig: JSON.stringify([L.nodes.map(n => [n.id, n.type, n.place, n.parent, n.island, n.rack, n.title, n.loose]), L.links.map(l => [l.id, l.tone, Math.round(l.L * 100)]), L.islands.map(i => i.title)]) };
    };
    function setLayout(L, keepCam) {
      st.L = L;
      st.nodeById = new Map(L.nodes.map(n => [n.id, n]));
      st.linkIdx = new Map();
      L.links.forEach((lk, i) => { if (lk.id) st.linkIdx.set(lk.id, i); });
      if (!keepCam || !st.cam) {
        st.cam = R.fitCamera(L.bounds, aspectNow());
        st.aim = null;
        if (!reduced() && !keepCam) {             // a short flight into the room
          const h = st.cam;
          st.aim = { yaw: h.yaw, pitch: h.pitch, dist: h.dist, tx: h.tx, ty: h.ty, tz: h.tz };
          st.cam = Object.assign({}, h, { yaw: h.yaw - 0.75, pitch: 1.05, dist: h.dist * 1.45 });
        }
      }
      st.cam.far = R.fitCamera(L.bounds, aspectNow(), 'room').dist;     // zooming out reaches the whole room
      st.dots = st.dots.filter(d => L.links[d.li] && L.links[d.li].id === d.id);
      st.rings = [];
      buildStatic(); instances(); buildLabels(); renderKey();
      if (st.focus && !st.nodeById.has(st.focus)) st.focus = null;
      showFocusCard();
      st.stats.verts = G.statN + G.cableN + [...G.meshes.values()].reduce((s, m) => s + m.n, 0);
      want();
    }
    const aspectNow = () => (stage.clientWidth && stage.clientHeight ? stage.clientWidth / stage.clientHeight : 16 / 10);
    const clampCam = () => {
      const c = st.cam, b = st.L.bounds, rm = st.L.room;
      c.pitch = Math.max(0.16, Math.min(1.45, c.pitch));
      c.dist = Math.max(2.2, Math.min(Math.max(c.far || 0, c.home * 1.6) * 1.12, c.dist));
      c.tx = Math.max(rm.x0, Math.min(rm.x1, c.tx)); c.tz = Math.max(rm.z0, Math.min(rm.z1, c.tz));
      c.ty = Math.max(0, Math.min(b.height + 1, c.ty));
    };
    function turn(dy, dp) { st.cam.yaw += dy; st.cam.pitch += dp; clampCam(); st.aim = null; want(); }
    function zoom(f) { st.cam.dist *= f; clampCam(); st.aim = null; want(); }
    function pan(dx, dz) {
      const c = st.cam, s = c.dist * 0.0016;
      c.tx += (Math.cos(c.yaw) * dx - Math.sin(c.yaw) * dz) * s; c.tz += (-Math.sin(c.yaw) * dx - Math.cos(c.yaw) * dz) * s;
      clampCam(); st.aim = null; want();
    }
    function fly(to) {
      if (reduced()) { Object.assign(st.cam, to); clampCam(); st.aim = null; } else st.aim = to;
      want();
    }
    function reset() { const h = R.fitCamera(st.L.bounds, aspectNow()); fly({ yaw: h.yaw, pitch: h.pitch, dist: h.dist, tx: h.tx, ty: h.ty, tz: h.tz }); }
    function aimAt(id) {
      const n = st.nodeById.get(id); if (!n) return;
      const c = st.cam;
      fly({ yaw: c.yaw, pitch: Math.min(c.pitch, 0.9), dist: Math.min(c.dist, Math.max(4.5, c.home * 0.42)), tx: n.x, ty: Math.max(0.4, n.y + n.top / 2), tz: n.place === 'rack' ? n.z + 0.4 : n.z });
    }
    const reduced = () => !!(win.matchMedia && win.matchMedia('(prefers-reduced-motion: reduce)').matches);

    // ---- frame loop
    function readMotion() {
      let m = 'auto';
      try { const v = localStorage.getItem('ll-motion'); if (MOTION[v] != null) m = v; } catch (e) { /* default */ }
      st.motion = m;
      st.fpsCap = m === 'auto' && soft ? 15 : MOTION[m];
      st.idleFps = reduced() || soft ? 0 : IDLE[m];
      if (st.fpsNow > st.fpsCap || !st.fpsNow) st.fpsNow = st.fpsCap || 15;
      st.stats.idle = st.idleFps;
    }
    function want() { st.need = true; wake(); }
    function wake() {
      if (st.raf || st.dead || doc.hidden || !st.inView) return;
      st.raf = win.requestAnimationFrame(loop);
    }
    function size() {
      const dpr = Math.min(2, win.devicePixelRatio || 1);
      const w = Math.max(1, stage.clientWidth), h = Math.max(1, stage.clientHeight);
      // software rendering draws every pixel on the processor: fewer pixels there, and on the lower quality steps
      const k = soft ? Math.min(1, dpr) * 0.75 : st.quality >= 2 ? Math.min(1, dpr) * 0.8 : st.quality >= 1 ? Math.min(1.25, dpr) : dpr;
      const cw = Math.round(w * k), ch = Math.round(h * k);
      if (canvas.width !== cw || canvas.height !== ch) { canvas.width = cw; canvas.height = ch; }
      return { w, h, k };
    }
    const lifting = () => {
      let moving = false;
      st.L.nodes.forEach(n => {
        const want2 = n.id === st.selected || n.id === st.focus ? 1 : n.id === st.hover ? 0.5 : 0, cur = st.lift.get(n.id) || 0;
        if (Math.abs(want2 - cur) > 0.01) moving = true;
      });
      return moving;
    };
    function stepLift(dt) {
      let changed = false;
      const k = reduced() ? 1 : 1 - Math.exp(-dt / 90);
      st.L.nodes.forEach(n => {
        const want2 = n.id === st.selected || n.id === st.focus ? 1 : n.id === st.hover ? 0.5 : 0, cur = st.lift.get(n.id) || 0;
        if (Math.abs(want2 - cur) > 0.005) { st.lift.set(n.id, cur + (want2 - cur) * k); changed = true; }
        else if (cur !== want2) { if (want2) st.lift.set(n.id, want2); else st.lift.delete(n.id); changed = true; }
      });
      return changed;
    }
    function loop(now) {
      st.raf = 0;
      if (st.dead) return;
      const busy = !!st.aim || st.dots.length > 0 || st.rings.length > 0 || lifting();
      const rate = busy || st.need ? (st.fpsNow || 15) : st.idleFps;
      if (!rate) { st.stats.fps = 0; return; }
      const gapMs = 1000 / rate - 2;
      if (now - st.last < gapMs) { st.raf = win.requestAnimationFrame(loop); return; }
      const dt = Math.min(200, st.last ? now - st.last : 16);
      st.last = now;
      if (st.idleFps || busy) st.clock += dt / 1000;
      let camMoved = st.need;
      if (st.aim) {
        const c = st.cam, a = st.aim, k = 1 - Math.exp(-dt / 170);
        let done = true;
        ['yaw', 'pitch', 'dist', 'tx', 'ty', 'tz'].forEach(key => { const d = a[key] - c[key]; if (Math.abs(d) > 0.002) { c[key] += d * k; done = false; } else c[key] = a[key]; });
        if (done) st.aim = null;
        camMoved = true;
      }
      if (stepLift(dt)) { instances(); camMoved = true; }
      st.dots = st.dots.filter(d => now < d.t0 + d.du);
      st.rings = st.rings.filter(r => now < r.t0 + r.du);
      const t0 = performance.now();
      draw(now, camMoved);
      const ms = performance.now() - t0;
      st.stats.drawMs = Math.round(ms * 10) / 10; st.stats.frames++;
      const gapNow = st.prevDraw && now - st.prevDraw < 1500 ? now - st.prevDraw : 0;
      st.prevDraw = now;
      if (busy) budget(ms, gapNow);
      st.need = false;
      st.fpsN++;
      if (now - st.fpsT >= 1000) { st.stats.fps = Math.round(st.fpsN * 1000 / (now - st.fpsT)); st.fpsT = now; st.fpsN = 0; }
      const more = !!st.aim || st.dots.length > 0 || st.rings.length > 0 || lifting() || st.idleFps > 0;
      if (more) st.raf = win.requestAnimationFrame(loop);
      else st.stats.fps = 0;
    }
    let slowRun = 0, fastRun = 0;
    function budget(ms, gapNow) {
      if (!st.fpsCap) return;
      const frame = 1000 / Math.max(1, st.fpsNow), i = STEPS.indexOf(st.fpsNow);
      if (ms > frame * 0.5 || gapNow > frame * 1.8) {
        fastRun = 0;
        // far too slow (a frame takes three of its slots or more): step after two frames, not six
        if (++slowRun >= (gapNow > frame * 3 || ms > frame * 1.5 ? 2 : 6)) {
          slowRun = 0;
          if (i >= 0 && i < STEPS.length - 1) { st.fpsNow = STEPS[i + 1]; st.stats.steps++; }
          else if (st.quality < 2) { st.quality++; st.stats.steps++; buildCables(); instances(); }    // below 10 frames: simpler models, fewer pixels
        }
      } else if (ms < frame * 0.2 && (!gapNow || gapNow < frame * 1.2)) {
        slowRun = 0;
        if (++fastRun >= 90) { fastRun = 0; if (i > 0 && STEPS[i - 1] <= st.fpsCap) st.fpsNow = STEPS[i - 1]; }
      }
      st.stats.cap = st.fpsNow; st.stats.quality = st.quality;
    }
    let lastM = null;
    function bindMesh(m) {
      const p = P.mesh, l = p.loc;
      gl.bindBuffer(gl.ARRAY_BUFFER, m);
      gl.enableVertexAttribArray(l.a_p); gl.vertexAttribPointer(l.a_p, 3, gl.FLOAT, false, 32, 0);
      gl.enableVertexAttribArray(l.a_n); gl.vertexAttribPointer(l.a_n, 3, gl.FLOAT, false, 32, 12);
      gl.enableVertexAttribArray(l.a_t); gl.vertexAttribPointer(l.a_t, 2, gl.FLOAT, false, 32, 24);
    }
    const IN = ['i_a', 'i_b', 'i_c', 'i_d'];
    function drawInst(b, n, count) {
      const l = P.mesh.loc;
      if (inst) {
        gl.bindBuffer(gl.ARRAY_BUFFER, b);
        IN.forEach((a, k) => { gl.enableVertexAttribArray(l[a]); gl.vertexAttribPointer(l[a], 4, gl.FLOAT, false, 64, k * 16); inst.vertexAttribDivisorANGLE(l[a], 1); });
        inst.drawArraysInstancedANGLE(gl.TRIANGLES, 0, count, n);
        IN.forEach(a => { inst.vertexAttribDivisorANGLE(l[a], 0); gl.disableVertexAttribArray(l[a]); });
      } else {
        // no instancing in this browser: one draw per instance with the instance values as constant attributes
        const d = b === G.one ? new Float32Array([0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]) : (b.__data || null);
        if (!d) return;
        IN.forEach(a => gl.disableVertexAttribArray(l[a]));
        for (let i = 0; i < n; i++) { IN.forEach((a, k) => gl.vertexAttrib4f(l[a], d[i * 16 + k * 4], d[i * 16 + k * 4 + 1], d[i * 16 + k * 4 + 2], d[i * 16 + k * 4 + 3])); gl.drawArrays(gl.TRIANGLES, 0, count); }
      }
    }
    function draw(now, camChanged) {
      const sz = size();
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      const m = R.orbit(st.cam, sz.w / sz.h), eye = m.eye;
      if (camChanged) {
        st.eye = eye;
        // far devices switch to the simple model: decided again when the camera has moved a little
        const key = Math.round(eye[0] * 2) + ':' + Math.round(eye[1] * 2) + ':' + Math.round(eye[2] * 2);
        if (key !== st.lodKey && st.L.nodes.length > 40) { st.lodKey = key; instances(); }
      }
      lastM = { vp: m.vp, proj: m.proj, w: sz.w, h: sz.h };
      const th = theme, fogr = [st.cam.dist * 1.15, st.cam.dist * 3.2];
      gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LEQUAL); gl.disable(gl.BLEND); gl.depthMask(true);
      // floor
      let p = P.floor; gl.useProgram(p.p);
      gl.uniformMatrix4fv(p.uni('u_vp'), false, m.vp);
      gl.uniform3fv(p.uni('u_f0'), th.floor0.slice(0, 3)); gl.uniform3fv(p.uni('u_f1'), th.floor1.slice(0, 3)); gl.uniform3fv(p.uni('u_line'), th.line.slice(0, 3));
      const rm = st.L.room;
      gl.uniform4f(p.uni('u_room'), rm.x0, rm.z0, rm.x1, rm.z1);
      gl.uniform4f(p.uni('u_perf'), rm.x0 + 0.4, rm.aisle[0] + 0.25, rm.x1 - 0.4, rm.aisle[1] - 0.2);
      gl.uniform3fv(p.uni('u_fog'), th.fog.slice(0, 3)); gl.uniform3fv(p.uni('u_eye'), eye); gl.uniform2fv(p.uni('u_fogr'), fogr);
      gl.bindBuffer(gl.ARRAY_BUFFER, G.floor);
      gl.enableVertexAttribArray(p.loc.a_p); gl.vertexAttribPointer(p.loc.a_p, 3, gl.FLOAT, false, 12, 0);
      gl.drawArrays(gl.TRIANGLES, 0, 6);
      // everything solid with the model shader
      p = P.mesh; gl.useProgram(p.p);
      gl.uniformMatrix4fv(p.uni('u_vp'), false, m.vp);
      gl.uniform4fv(p.uni('u_pal'), th.pal);
      gl.uniform1f(p.uni('u_time'), st.clock);
      gl.uniform1f(p.uni('u_anim'), st.idleFps > 0 ? 1 : 0);
      gl.uniform3fv(p.uni('u_eye'), eye);
      gl.uniform3fv(p.uni('u_sky'), th.sky.slice(0, 3)); gl.uniform3fv(p.uni('u_gnd'), th.ground.slice(0, 3));
      gl.uniform2f(p.uni('u_lit'), th.key, th.rim);
      gl.uniform3fv(p.uni('u_fog'), th.fog.slice(0, 3)); gl.uniform2fv(p.uni('u_fogr'), fogr); gl.uniform3fv(p.uni('u_hl'), th.hl.slice(0, 3));
      const l = p.loc;
      gl.disableVertexAttribArray(l.a_g); gl.vertexAttrib2f(l.a_g, 0, 0);
      // walls that face the camera
      bindMesh(G.wallBuf);
      G.walls.forEach(w => {
        const d = (eye[0] - w.p[0]) * w.nrm[0] + (eye[2] - w.p[2]) * w.nrm[2];
        if (d > 0) drawRange(w.start, w.n);
      });
      if (G.statN) { bindMesh(G.stat); drawRange(0, G.statN); }
      G.inst.forEach((v, key) => {
        if (!v.n) return;
        const [type, lod] = key.split(':');
        const mm = meshOf(type, +lod);
        bindMesh(mm.buf);
        if (!inst) v.buf.__data = v.data;
        drawInst(v.buf, v.n, mm.n);
      });
      if (G.cableN) {
        bindMesh(G.cable);
        gl.bindBuffer(gl.ARRAY_BUFFER, G.cableG);
        gl.enableVertexAttribArray(l.a_g); gl.vertexAttribPointer(l.a_g, 2, gl.FLOAT, false, 8, 0);
        drawRange(0, G.cableN);
        gl.disableVertexAttribArray(l.a_g); gl.vertexAttrib2f(l.a_g, 0, 0);
      }
      ['a_p', 'a_n', 'a_t'].forEach(a => gl.disableVertexAttribArray(l[a]));
      // soft shadows, then the radio rings, the trails and the packets (see-through, no depth written)
      gl.enable(gl.BLEND); gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false);
      if (G.blobN && st.quality < 2 && !soft) {
        p = P.blob; gl.useProgram(p.p);
        gl.uniformMatrix4fv(p.uni('u_vp'), false, m.vp);
        gl.uniform4f(p.uni('u_sh'), th.shadow[0], th.shadow[1], th.shadow[2], th.shadowA);
        gl.bindBuffer(gl.ARRAY_BUFFER, G.blob);
        gl.enableVertexAttribArray(p.loc.a_p); gl.vertexAttribPointer(p.loc.a_p, 3, gl.FLOAT, false, 24, 0);
        gl.enableVertexAttribArray(p.loc.a_u); gl.vertexAttribPointer(p.loc.a_u, 3, gl.FLOAT, false, 24, 12);
        gl.drawArrays(gl.TRIANGLES, 0, G.blobN);
        gl.disableVertexAttribArray(p.loc.a_u);
      }
      drawRings(now, m);
      drawDots(now, m);
      gl.depthMask(true);
      if (camChanged) placeLabels(m.vp, sz.w, sz.h);
    }
    // the static draws use one identity instance
    function drawRange(start, n) {
      const l = P.mesh.loc;
      if (inst) {
        gl.bindBuffer(gl.ARRAY_BUFFER, G.one);
        IN.forEach((a, k) => { gl.enableVertexAttribArray(l[a]); gl.vertexAttribPointer(l[a], 4, gl.FLOAT, false, 64, k * 16); inst.vertexAttribDivisorANGLE(l[a], 1); });
        inst.drawArraysInstancedANGLE(gl.TRIANGLES, start, n, 1);
        IN.forEach(a => { inst.vertexAttribDivisorANGLE(l[a], 0); gl.disableVertexAttribArray(l[a]); });
      } else {
        IN.forEach(a => gl.disableVertexAttribArray(l[a]));
        gl.vertexAttrib4f(l.i_a, 0, 0, 0, 0); gl.vertexAttrib4f(l.i_b, 1, 0, 0, 0); gl.vertexAttrib4f(l.i_c, 0, 0, 0, 0); gl.vertexAttrib4f(l.i_d, 0, 0, 0, 0);
        gl.drawArrays(gl.TRIANGLES, start, n);
      }
    }
    let dotBuf = new Float32Array(0), ringBuf = new Float32Array(0);
    function drawDots(now, m) {
      const live = st.dots.filter(d => now >= d.t0);
      st.stats.dots = live.length; st.stats.air = live.filter(d => d.air).length;
      const n = live.length + G.trailN + G.haloN;
      if (!n) return;
      const p = P.dot; gl.useProgram(p.p);
      gl.uniformMatrix4fv(p.uni('u_vp'), false, m.vp);
      gl.uniform1f(p.uni('u_k'), canvas.height * m.proj[5] / 2);
      const dpr = canvas.height / Math.max(1, stage.clientHeight);
      gl.uniform3fv(p.uni('u_eye'), st.eye || [0, 10, 10]);
      const bindDot = b => {
        gl.bindBuffer(gl.ARRAY_BUFFER, b);
        gl.enableVertexAttribArray(p.loc.a_p); gl.vertexAttribPointer(p.loc.a_p, 3, gl.FLOAT, false, 36, 0);
        gl.enableVertexAttribArray(p.loc.a_c); gl.vertexAttribPointer(p.loc.a_c, 4, gl.FLOAT, false, 36, 12);
        gl.enableVertexAttribArray(p.loc.a_s); gl.vertexAttribPointer(p.loc.a_s, 2, gl.FLOAT, false, 36, 28);
      };
      // the glow of the screens (large and soft), the dotted radio trails (small, never blots up close), then the packets
      if (G.haloN) { gl.uniform1f(p.uni('u_min'), 2 * dpr); gl.uniform1f(p.uni('u_max'), 150 * dpr); bindDot(G.halo); gl.drawArrays(gl.POINTS, 0, G.haloN); }
      if (G.trailN) { gl.uniform1f(p.uni('u_min'), 1.5 * dpr); gl.uniform1f(p.uni('u_max'), 3.5 * dpr); bindDot(G.trail); gl.drawArrays(gl.POINTS, 0, G.trailN); }
      gl.uniform1f(p.uni('u_min'), 4 * dpr); gl.uniform1f(p.uni('u_max'), 40 * dpr);
      if (live.length) {
        if (dotBuf.length < live.length * 9) dotBuf = new Float32Array(Math.max(256, live.length * 2) * 9);
        let k = 0;
        const pal = theme.pal;
        for (const d of live) {
          const lk = st.L.links[d.li]; if (!lk) continue;
          const u = (now - d.t0) / d.du, pt = R.along(lk, d.rev ? 1 - u : u), ti = M.tok(lk.tone) * 4;
          dotBuf[k++] = pt[0]; dotBuf[k++] = pt[1]; dotBuf[k++] = pt[2];
          dotBuf[k++] = pal[ti]; dotBuf[k++] = pal[ti + 1]; dotBuf[k++] = pal[ti + 2];
          dotBuf[k++] = d.air ? (0.45 + 0.55 * lk.quality) * Math.min(1, Math.sin(Math.PI * Math.min(1, u)) * 3) : 0.96;
          dotBuf[k++] = (d.air ? 0.16 : 0.11) * (d.big ? 1.4 : 1); dotBuf[k++] = d.air ? 1 : 0;
        }
        bindDot(G.dots);
        const data = dotBuf.subarray(0, k);
        gl.bufferData(gl.ARRAY_BUFFER, data, gl.STREAM_DRAW);
        gl.drawArrays(gl.POINTS, 0, Math.floor(data.length / 9));
      }
      ['a_p', 'a_c', 'a_s'].forEach(a => gl.disableVertexAttribArray(p.loc[a]));
    }
    // wave rings around an access point that sends: horizontal circles that grow and fade
    function drawRings(now, m) {
      st.stats.rings = st.rings.length;
      if (!st.rings.length) return;
      // a ring is one square of two triangles: 6 corners of 10 floats each (the buffer always holds every ring that is drawn)
      if (ringBuf.length < st.rings.length * RING_FLOATS) ringBuf = new Float32Array(st.rings.length * RING_FLOATS * 2);
      let k = 0;
      const R0 = 1.25, pal = theme.pal;
      st.rings.forEach(r => {
        const u = Math.max(0, Math.min(1, (now - r.t0) / r.du)), ti = M.tok(r.tone) * 4;
        const v = [[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]];
        v.forEach(q => {
          ringBuf[k++] = r.x + q[0] * R0; ringBuf[k++] = r.y; ringBuf[k++] = r.z + q[1] * R0;
          ringBuf[k++] = q[0]; ringBuf[k++] = q[1]; ringBuf[k++] = 0.12 + u * 0.82; ringBuf[k++] = (1 - u) * 0.75 * r.a;
          ringBuf[k++] = pal[ti]; ringBuf[k++] = pal[ti + 1]; ringBuf[k++] = pal[ti + 2];
        });
      });
      const p = P.ring; gl.useProgram(p.p);
      gl.uniformMatrix4fv(p.uni('u_vp'), false, m.vp);
      const data = ringBuf.subarray(0, k);
      gl.bindBuffer(gl.ARRAY_BUFFER, G.rings); gl.bufferData(gl.ARRAY_BUFFER, data, gl.STREAM_DRAW);
      gl.enableVertexAttribArray(p.loc.a_p); gl.vertexAttribPointer(p.loc.a_p, 3, gl.FLOAT, false, 40, 0);
      gl.enableVertexAttribArray(p.loc.a_u); gl.vertexAttribPointer(p.loc.a_u, 4, gl.FLOAT, false, 40, 12);
      gl.enableVertexAttribArray(p.loc.a_c); gl.vertexAttribPointer(p.loc.a_c, 3, gl.FLOAT, false, 40, 28);
      gl.drawArrays(gl.TRIANGLES, 0, Math.floor(data.length / 10));          // what was uploaded, never more
      ['a_p', 'a_u', 'a_c'].forEach(a => gl.disableVertexAttribArray(p.loc[a]));
    }

    // ---- picking: the device nearest to the pointer on screen (within its own size)
    function pick(x, y) {
      if (!lastM) return null;
      let best = null, bd = Infinity;
      const f = lastM.proj[5] * lastM.h / 2;
      st.L.nodes.forEach(n => {
        const p = R.project(lastM.vp, [n.x, n.y + (n.place === 'ceiling' ? 0 : n.top / 2) + liftY(n), n.place === 'rack' ? n.z + 0.3 : n.z], lastM.w, lastM.h); if (!p) return;
        const r = Math.max(22, n.pick * f / p.w * (n.place === 'rack' ? 0.5 : 0.9));
        const d = Math.hypot(p.x - x, p.y - y);
        if (d < r && d - r < bd) { bd = d - r; best = n.id; }
      });
      return best;
    }
    const ptrs = new Map();
    let drag = null;
    stage.addEventListener('pointerdown', ev => {
      stage.focus({ preventScroll: true });
      ptrs.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
      try { stage.setPointerCapture(ev.pointerId); } catch (e) { /* old browsers */ }
      drag = { x: ev.clientX, y: ev.clientY, moved: 0, panMode: ev.button === 2 || ev.shiftKey, pinch: ptrs.size === 2 ? pinchDist() : 0 };
    });
    const pinchDist = () => { const a = [...ptrs.values()]; return a.length < 2 ? 0 : Math.hypot(a[0].x - a[1].x, a[0].y - a[1].y); };
    const hoverTo = id => { if (id === st.hover) return; st.hover = id; stage.style.cursor = id ? 'pointer' : ''; instances(); cableState(); want(); };
    stage.addEventListener('pointermove', ev => {
      const r = stage.getBoundingClientRect();
      if (!drag) { if (ev.pointerType === 'mouse') hoverTo(pick(ev.clientX - r.left, ev.clientY - r.top)); return; }
      if (!ptrs.has(ev.pointerId)) return;
      ptrs.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
      if (ptrs.size === 2) {
        const d = pinchDist();
        if (drag.pinch && d) zoom(drag.pinch / d);
        drag.pinch = d; drag.moved += 10;
        return;
      }
      const dx = ev.clientX - drag.x, dy = ev.clientY - drag.y;
      drag.x = ev.clientX; drag.y = ev.clientY; drag.moved += Math.abs(dx) + Math.abs(dy);
      if (drag.panMode) pan(-dx, -dy); else turn(-dx * 0.008, dy * 0.006);
    });
    const end = ev => {
      ptrs.delete(ev.pointerId);
      if (!drag) return;
      const was = drag;
      if (ptrs.size === 0) drag = null;
      if (ev.type === 'pointerup' && was.moved < 6 && ptrs.size === 0) {
        const r = stage.getBoundingClientRect();
        const id = pick(ev.clientX - r.left, ev.clientY - r.top);
        if (id) { setFocus(id, false); select(id); }
      }
    };
    stage.addEventListener('pointerup', end);
    stage.addEventListener('pointercancel', end);
    stage.addEventListener('pointerleave', () => { if (st.hover && !drag) hoverTo(null); });
    stage.addEventListener('contextmenu', ev => ev.preventDefault());
    stage.addEventListener('wheel', ev => { ev.preventDefault(); zoom(Math.exp(Math.max(-60, Math.min(60, ev.deltaY)) * 0.004)); }, { passive: false });

    function select(id) { st.selected = id; instances(); cableState(); want(); st.onSelect(id); }
    function setFocus(id, move) {
      st.focus = id || null;
      instances(); cableState(); showFocusCard();
      if (id && move !== false) aimAt(id);
      const n = id && st.nodeById.get(id);
      if (n) status.textContent = describe(n);
      want();
    }
    // the chain of the element in focus (its way up to the Internet and its direct children) stays bright, the rest steps back
    function chainSet() {
      const id = st.focus || st.hover || st.selected;
      if (!id || !st.L) return null;
      const by = st.nodeById, n = by.get(id); if (!n) return null;
      const s = new Set([id]);
      for (let p = n.parent; p; p = by.get(p) ? by.get(p).parent : null) s.add(p);
      st.L.nodes.forEach(c => { if (c.parent === id) s.add(c.id); });
      return s;
    }
    stage.addEventListener('keydown', ev => {
      if (ev.ctrlKey || ev.metaKey || ev.altKey) return;
      const order = st.L.order, i = st.focus ? order.indexOf(st.focus) : -1;
      let handled = true;
      const step = 0.12;
      switch (ev.key) {
        case 'ArrowLeft': if (ev.shiftKey) pan(-60, 0); else turn(-step, 0); break;
        case 'ArrowRight': if (ev.shiftKey) pan(60, 0); else turn(step, 0); break;
        case 'ArrowUp': if (ev.shiftKey) pan(0, -60); else turn(0, step * 0.6); break;
        case 'ArrowDown': if (ev.shiftKey) pan(0, 60); else turn(0, -step * 0.6); break;
        case '+': case '=': zoom(1 / 1.2); break;
        case '-': case '_': zoom(1.2); break;
        case '0': reset(); break;
        case 'PageDown': if (order.length) setFocus(order[Math.min(order.length - 1, i + 1)]); break;
        case 'PageUp': if (order.length) setFocus(order[Math.max(0, i < 0 ? 0 : i - 1)]); break;
        case 'Home': if (order.length) setFocus(order[0]); break;
        case 'End': if (order.length) setFocus(order[order.length - 1]); break;
        case 'Enter': case ' ': if (st.focus) select(st.focus); else if (order.length) setFocus(order[0]); break;
        default: {
          if (ev.key.length === 1 && /\S/.test(ev.key) && !/[0-9+\-=_]/.test(ev.key)) {   // a letter jumps to the next element whose name starts with it
            const t2 = Date.now();
            st.typed = (t2 - st.typedAt < 700 ? st.typed : '') + ev.key.toLowerCase(); st.typedAt = t2;
            const names = order.map(id => ((st.nodeById.get(id) || {}).title || id).toLowerCase());
            let hit = -1;
            for (let k = 1; k <= order.length && hit < 0; k++) { const j = (Math.max(0, i) + k) % order.length; if (names[j].startsWith(st.typed)) hit = j; }
            if (hit >= 0) setFocus(order[hit]);
          } else handled = false;
        }
      }
      if (handled) ev.preventDefault();
    });
    stage.addEventListener('focus', () => {
      // only a keyboard arrival picks an element; a click or a finger that turns the room leaves the room as it is
      let kb = true;
      try { kb = stage.matches(':focus-visible'); } catch (e) { /* old browsers: as before */ }
      if (kb && !st.focus && st.L.order.length) setFocus(st.selected && st.nodeById.has(st.selected) ? st.selected : st.L.order[0], false);
    });

    // ---- sight, size, theme, motion setting, lost context
    const io = typeof IntersectionObserver === 'function' ? new IntersectionObserver(es => { st.inView = es.some(e => e.isIntersecting); if (st.inView) want(); }) : null;
    if (io) io.observe(stage);
    const ro = typeof ResizeObserver === 'function' ? new ResizeObserver(() => want()) : null;
    if (ro) ro.observe(stage);
    const onVis = () => { if (!doc.hidden) { st.last = 0; want(); } };
    doc.addEventListener('visibilitychange', onVis);
    const onMotion = ev => { if (!ev || ev.key == null || ev.key === 'll-motion') { readMotion(); want(); } };
    win.addEventListener('storage', onMotion);
    const mq = win.matchMedia ? win.matchMedia('(prefers-reduced-motion: reduce)') : null;
    const onReduce = () => { readMotion(); if (reduced()) { st.dots = []; st.rings = []; } want(); };
    if (mq && mq.addEventListener) mq.addEventListener('change', onReduce);
    canvas.addEventListener('webglcontextlost', ev => { ev.preventDefault(); st.dead = true; if (opts.onLost) opts.onLost(); });

    // sizes measured before the web font arrived are a little off: measure every name, sign and card again once it is there
    if (doc.fonts && doc.fonts.ready) doc.fonts.ready.then(() => {
      if (st.dead) return;
      labels.querySelectorAll('*').forEach(e2 => { delete e2._size; });
      st.need = true; want();
    });
    readTheme(); readMotion();
    const first = signature(st.view);
    st.sig = first.sig;
    setLayout(first.L, false);

    // the activity of a device: the strongest measured rate on its own links (0..1, log scale)
    function activity() {
      const act = new Map();
      st.L.links.forEach(lk => {
        const v = st.level.get(lk.id || lk.b) || 0; if (!v) return;
        act.set(lk.b, Math.max(act.get(lk.b) || 0, v));
        act.set(lk.a, Math.max(act.get(lk.a) || 0, v * 0.8));
      });
      let changed = act.size !== st.act.size;
      act.forEach((v, k) => { if (Math.abs((st.act.get(k) || 0) - v) > 0.03) changed = true; });
      st.act = act;
      return changed;
    }
    const api = {
      update(view) {
        if (st.dead) return;
        st.view = view;
        const next = signature(view);
        if (next.sig === st.sig) {
          // the same room: only states (online, offline, live grade, signal) change; no geometry is built again
          next.L.nodes.forEach(n => { const o = st.nodeById.get(n.id); if (o) { o.status = n.status; o.grade = n.grade; o.metric = n.metric; } });
          next.L.links.forEach((lk, i) => { if (st.L.links[i]) st.L.links[i].quality = lk.quality; });
          instances(); stateLabels(); renderKey(); showFocusCard(); want();
          return;
        }
        st.sig = next.sig;
        setLayout(next.L, true);
      },
      live(frame) {
        if (st.dead || !frame) return;
        let inst2 = false;
        if (frame.grades) for (const id in frame.grades) { const g = GRADES.includes(frame.grades[id]) ? frame.grades[id] : 'unknown'; if (st.grades[id] !== g) { st.grades[id] = g; inst2 = true; } }
        if (frame.metrics) for (const id in frame.metrics) st.metrics[id] = frame.metrics[id];
        // glow: the measured rate of a link brightens its cable (log scale, like the flat board); it fades without reports
        const q = frame.q || 1, seen = new Set();
        let glow = false;
        if (frame.dots) for (const d of frame.dots) {
          const id = String(d[0]); if (!st.linkIdx.has(id)) continue;
          const v = Math.min(1, Math.log10(1 + (d[2] || 0) * q / 1024) / 4.6);
          if (!seen.has(id)) { seen.add(id); if (Math.abs((st.level.get(id) || 0) - v) > 0.04) { st.level.set(id, v); glow = true; } }
          else if (v > st.level.get(id)) { st.level.set(id, v); glow = true; }
        }
        st.level.forEach((v, id) => { if (!seen.has(id) && v > 0.01) { st.level.set(id, v * 0.6); glow = true; } });
        if (glow) { cableState(); if (activity()) inst2 = true; }
        if (inst2) instances();
        if (glow || inst2) want();
        if (st.focus && frame.metrics && frame.metrics[st.focus] !== undefined) showFocusCard();
        // packets along the cables and through the air, the same quanta as on the board; nothing flies with reduced motion or motion off
        if (!frame.dots || reduced() || !st.fpsCap || doc.hidden || !st.inView) return;
        const now = performance.now(), bud = R.budget(st.L.nodes.length, st.L.links.length, st.stats.mode);
        const cap = st.motion === 'saver' ? Math.min(6, bud.perLink) : bud.perLink;
        const total = Math.round(bud.maxPackets / (st.quality >= 1 ? 2 : 1));
        const apSend = new Map();
        for (const d of frame.dots) {
          const id = String(d[0]), li = st.linkIdx.get(id); if (li == null) continue;
          const lk = st.L.links[li], key = id + (d[1] ? '<' : '>');
          const r = dotCount(d[2], st.carry.get(key), cap);
          st.carry.set(key, r.carry);
          if (!r.n) continue;
          const air = lk.medium === 'air', speed = air ? 1.7 * (0.45 + 0.55 * lk.quality) : 2.6;
          const du = Math.max(air ? 800 : 700, Math.min(4200, lk.L / speed * 1000));
          for (let k = 0; k < r.n && st.dots.length < total; k++) st.dots.push({ li, id, rev: !!d[1], t0: now + (k + 0.15 + Math.random() * 0.7) / r.n * 1000, du, big: r.big, air });
          if (air) { const ap = st.nodeById.get(lk.a); if (ap && ap.place === 'ceiling') { const cur = apSend.get(ap.id) || { n: 0, tone: lk.tone }; cur.n += r.n; apSend.set(ap.id, cur); } }
        }
        // an access point that sends shows a ring or three per second
        apSend.forEach((s, id) => {
          const ap = st.nodeById.get(id), rings = Math.min(3, 1 + Math.floor(s.n / 8));
          for (let k = 0; k < rings && st.rings.length < 60; k++) st.rings.push({ x: ap.x, y: ap.y - 0.06, z: ap.z, t0: now + k * 1000 / rings, du: 1500, tone: s.tone, a: 1 });
        });
        wake();
      },
      highlight(id) {
        st.selected = id || null;
        if (id && st.nodeById.has(id)) { st.focus = id; aimAt(id); showFocusCard(); }
        instances(); cableState(); want();
      },
      focus() { stage.focus({ preventScroll: true }); },
      setTheme() { if (st.dead) return; readTheme(); buildCables(); instances(); want(); },
      stats() {
        const L = st.L, bytes = [...G.meshes.values()].reduce((s, m) => s + m.bytes, 0) + (G.statN + G.cableN) * 32 + G.cableN * 8 + (G.trailN + G.haloN) * 36 + G.blobN * 24
          + [...G.inst.values()].reduce((s, v) => s + v.cap * 4, 0);
        return Object.assign({}, st.stats, { nodes: L ? L.nodes.length : 0, links: L ? L.links.length : 0, layers: L ? L.levels : 0, racks: L ? L.racks.length : 0,
          islands: L ? L.islands.length : 0, airLinks: L ? L.links.filter(x => x.medium === 'air').length : 0, asleep: L ? L.nodes.filter(asleep).length : 0,
          alarms: L ? L.nodes.filter(alarm).length : 0, gpuBytes: bytes, instancing: !!inst, motion: st.motion, reduced: reduced(),
          types: L ? [...new Set(L.nodes.map(n => n.type))].sort() : [] });
      },
      camera() { return Object.assign({}, st.cam); },
      destroy() {
        st.dead = true;
        if (st.raf) win.cancelAnimationFrame(st.raf);
        if (io) io.disconnect(); if (ro) ro.disconnect();
        doc.removeEventListener('visibilitychange', onVis); win.removeEventListener('storage', onMotion);
        if (mq && mq.removeEventListener) mq.removeEventListener('change', onReduce);
        const lose = gl.getExtension('WEBGL_lose_context'); if (lose) lose.loseContext();
        rootEl.remove();
      }
    };
    rootEl.__s3d = api;            // for the test bench: frame statistics and camera of the scene on the page
    return api;
  }

  return {
    API: 2, layout: (v, o) => room().arrange(v, o), along: (l, u) => room().along(l, u), orbit: (c, a) => room().orbit(c, a), project: (m, p, w, h) => room().project(m, p, w, h),
    fitCamera: (b, a, m) => room().fitCamera(b, a, m), budget: (n, l, m) => room().budget(n, l, m), deviceType: (k, ti, l, mk) => room().deviceType(k, ti, l, mk),
    gpuVerdict, parseColor, dotCount, arrangeLabels, palette, tube, TOKENS, TONE_TOKEN, MOTION, IDLE, available, canTry, allowSoft, mount
  };
});
