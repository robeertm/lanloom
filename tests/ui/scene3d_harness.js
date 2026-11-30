/* Test bench of the 3D room (tests/ui/scene3d.html): the demo home network or a large synthetic one, live frames with packets,
   the same localisation as the Network view. Query: net=home|big, n=<devices of the big one>, theme=light|dark, lang=en|de|...,
   live=0|1, select=<id>. window.__s3d is the scene, window.__ready a promise with its first statistics. */
(function () {
  'use strict';
  const q = new URLSearchParams(location.search);
  const theme = q.get('theme') || 'light', lang = q.get('lang') || 'en', net = q.get('net') || 'home';
  document.documentElement.dataset.theme = theme;
  document.documentElement.lang = lang;
  if (q.get('palette')) document.documentElement.dataset.palette = q.get('palette');
  if (q.get('soft') === '1') try { localStorage.setItem('ll-3d-soft', '1'); } catch (e) { /* private */ }
  if (q.get('motion')) try { localStorage.setItem('ll-motion', q.get('motion')); } catch (e) { /* private */ }

  let rng = 7;
  const rand = () => { rng = (rng * 1103515245 + 12345) & 0x7fffffff; return rng / 0x7fffffff; };

  // a large network: gateway, six switches, four access points, storage and servers in the rack, six VLANs of devices
  function bigView(n) {
    const zones = [{ id: 'edge', title: 'Edge', order: 0 }, { id: 'cabling', title: 'Switches and access points', order: 0.5 }];
    const comps = [{ id: 'internet', kind: 'internet', title: 'Internet', zone: 'edge', status: 'unknown', grade: 'unknown' },
      { id: 'gw', kind: 'router', title: 'Gateway', zone: 'edge', status: 'up', grade: 'realtime' }];
    const traces = [{ id: 'u:internet:gw', a: 'internet', b: 'gw', kind: 'uplink' }];
    const nets = ['Office', 'Lab', 'Cameras', 'Smart home', 'Guests', 'Media'];
    nets.forEach((name, i) => zones.push({ id: 'net:10.' + i + '.0.0/24', title: name + ' · 10.' + i + '.0.0/24', order: i + 1 }));
    for (let s = 0; s < 6; s++) {
      comps.push({ id: 'sw' + s, kind: 'switch', title: 'Switch ' + (s + 1), zone: 'cabling', status: 'up', grade: 'realtime' });
      traces.push({ id: 'p:gw:sw' + s, a: s ? 'sw0' : 'gw', b: 'sw' + s, kind: 'cable', phys: { port: s ? String(20 + s) : 'lan1', own_port: '24' } });
    }
    for (let a = 0; a < 4; a++) {
      comps.push({ id: 'ap' + a, kind: 'ap', title: 'Access point ' + (a + 1), zone: 'cabling', status: a === 3 ? 'down' : 'up', grade: 'realtime' });
      traces.push({ id: 'p:sw' + a + ':ap' + a, a: 'sw' + a, b: 'ap' + a, kind: 'cable', phys: { port: '23', own_port: '1' } });
    }
    ['Storage', 'Backup', 'Hypervisor'].forEach((t, i) => {
      comps.push({ id: 'srv' + i, kind: i ? 'server' : 'nas', title: t, zone: 'net:10.0.0.0/24', status: 'up', grade: 'periodic' });
      traces.push({ id: 'p:sw0:srv' + i, a: 'sw0', b: 'srv' + i, kind: 'cable', phys: { port: String(10 + i) } });
    });
    const kinds = [['computer', 'Desk PC'], ['computer', 'Laptop'], ['phone', 'Phone'], ['phone', 'Tablet'], ['printer', 'Printer'], ['tv', 'TV'],
      ['media', 'Speaker'], ['media', 'Game console'], ['camera', 'Camera'], ['iot', 'Smart plug'], ['iot', 'Light'], ['iot', 'Climate sensor'],
      ['hub', 'Automation hub'], ['unknown', '']];
    const left = n - comps.length;
    for (let d = 0; d < left; d++) {
      const k = kinds[d % kinds.length], zi = d % nets.length, id = 'd' + d, radio = d % 3 !== 0;
      comps.push({ id, kind: k[0], title: k[1] ? k[1] + ' ' + (d + 1) : '', title_key: k[1] ? undefined : 'kind.unknown', zone: 'net:10.' + zi + '.0.0/24',
        status: d % 23 === 5 ? 'down' : 'up', grade: 'periodic' });
      if (radio) traces.push({ id: 'p:ap' + (d % 4) + ':' + id, a: 'ap' + (d % 4), b: id, kind: 'radio', phys: { band: ['2.4ghz', '5ghz', '6ghz'][d % 3], signal: -45 - (d * 7) % 45 } });
      else traces.push({ id: 'p:sw' + (d % 6) + ':' + id, a: 'sw' + (d % 6), b: id, kind: 'cable', phys: { port: String(1 + (d % 20)) } });
    }
    return { zones, components: comps, traces };
  }

  function localise(view, t) {
    const v = JSON.parse(JSON.stringify(view));
    v.zones.forEach(z => { if (z.title_key) z.title = t(z.title_key, z.vars || {}); });
    v.components = v.components.filter(c => !c.quiet_more);
    v.components.forEach(c => { if (c.title_key && !c.title) c.title = t(c.title_key, c.vars || {}) + (c.title_suffix ? ' ' + c.title_suffix : ''); });
    return v;
  }
  // a live frame: every link carries a little, some a lot; the grades stay
  function frame(view, tick) {
    const dots = [];
    view.traces.forEach((tr, i) => {
      if (!/^(p|u|r|m|ct):/.test(tr.id)) return;
      const busy = (i * 7 + tick) % 11 === 0 ? 6 : (i % 4 === 0 ? 2.5 : 0.6);
      if (rand() < 0.75) dots.push([tr.id, rand() < 0.5 ? 0 : 1, busy * (0.4 + rand())]);
    });
    return { q: 24000, dots };
  }

  async function start() {
    let dict = {};
    try { dict = await (await fetch('../../lanloom/i18n/' + lang + '.json')).json(); } catch (e) { dict = {}; }
    let board = {};
    try { board = await (await fetch('../../lanloom/i18n/board.' + lang + '.json')).json(); } catch (e) { board = {}; }
    const t = (k, vars) => { const s = dict[k] || board[k]; if (!s) return k; return vars ? s.replace(/\{(\w+)\}/g, (m, x) => (vars[x] != null ? vars[x] : m)) : s; };
    let raw;
    if (net === 'big') raw = bigView(+(q.get('n') || 140));
    else raw = await (await fetch('../fixtures/scene3d_home.json')).json();
    const view = localise(raw, t);
    window.__view = view;
    window.__selected = [];
    const host = document.getElementById('host');
    if (q.get('probe') === '1') { window.__probe = { available: Lanloom.Scene3D.available(), canTry: Lanloom.Scene3D.canTry() }; }
    const s3d = Lanloom.Scene3D.mount(host, { view, t, locale: lang, filter: () => ({}), onSelect: id => window.__selected.push(id) });
    window.__s3d = s3d;
    let tick = 0;
    window.__pump = () => { if (s3d) s3d.live(frame(view, tick++)); };
    if (q.get('live') !== '0') { window.__pump(); window.__timer = setInterval(window.__pump, 1000); }
    if (q.get('select') && s3d) s3d.highlight(q.get('select'));
    return s3d ? s3d.stats() : null;
  }
  window.__ready = start();
})();
