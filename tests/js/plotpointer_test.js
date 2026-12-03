/* lanloom/web/js/plotpointer.js with a tiny fake DOM and fake timers. Prints one JSON object. */
const fs = require('fs'), path = require('path'), vm = require('vm');
const src = fs.readFileSync(path.join(__dirname, '..', '..', 'lanloom', 'web', 'js', 'plotpointer.js'), 'utf8');
function el() { const l = {}; return { on: l, addEventListener(n, f, c) { (l[n] = l[n] || []).push(f); }, fire(n, ev) { (l[n] || []).forEach(f => f(Object.assign({ target: this }, ev))); } }; }
const doc = el(), timers = []; let now = 0;
const ctx = { window: { Lanloom: {} }, document: doc,
  setTimeout: (f, ms) => { const t = { f, at: now + ms, id: timers.length }; timers.push(t); return t.id; },
  clearTimeout: id => { if (timers[id]) timers[id].dead = true; } };
vm.runInNewContext(src, ctx);
const LL = ctx.window.Lanloom;
function advance(ms) { now += ms; timers.forEach(t => { if (!t.dead && t.at <= now) { t.dead = true; t.f(); } }); }
function plot() { const c = el(), log = { shown: 0, hidden: 0 }; LL.plotPointer(c, () => { log.shown++; }, () => { log.hidden++; }); return { c, log }; }
const touch = { pointerType: 'touch' }, mouse = { pointerType: 'mouse' };
const out = {};
let a = plot(), b = plot();
a.c.fire('pointerdown', touch); doc.fire('pointerdown', { target: a.c, ...touch }); a.c.fire('pointermove', touch);
a.c.fire('pointerup', touch); a.c.fire('pointerleave', touch);       // touch sends leave right after up
out.afterLift = a.log.hidden;                                         // must stay shown
advance(4900); out.at4900 = a.log.hidden; advance(200); out.at5100 = a.log.hidden;
// tap beside ends it
a = plot(); a.c.fire('pointerdown', touch); a.c.fire('pointerup', touch);
doc.fire('pointerdown', { target: el(), ...touch }); out.tapBeside = a.log.hidden;
// another plot ends it
a = plot(); b = plot(); a.c.fire('pointerdown', touch); a.c.fire('pointerup', touch); b.c.fire('pointerdown', touch);
doc.fire('pointerdown', { target: b.c, ...touch }); out.otherPlot = a.log.hidden;
// pointercancel (page scroll)
a = plot(); a.c.fire('pointerdown', touch); a.c.fire('pointercancel', touch); out.cancel = a.log.hidden;
// mouse: follows, leave hides at once, no hold
a = plot(); a.c.fire('pointermove', mouse); a.c.fire('pointerleave', mouse); out.mouse = { shown: a.log.shown, hidden: a.log.hidden };
// a stray touch move without a press shows nothing
a = plot(); a.c.fire('pointermove', touch); out.stray = a.log.shown;
console.log(JSON.stringify(out));
