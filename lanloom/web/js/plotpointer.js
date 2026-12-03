/* Lanloom — pointer rule shared by every plot with a crosshair (traffic plot, sensor chart). */
(function () {
  'use strict';
  const LL = window.Lanloom;
  /* One pointer rule for every plot with a crosshair. Mouse: the value follows the pointer and goes when it leaves.
     Touch: shown on tap and drag, kept for 5 s after the finger lifts (touch fires pointerleave right after pointerup,
     which used to wipe it at once); a tap elsewhere, another plot or pointercancel (page scroll) ends it. */
  const HOLD_MS = 5000;
  let kept = null;                                             // the plot that currently keeps a touch reading
  function dropKept() { if (kept) { const k = kept; kept = null; clearTimeout(k.timer); k.hide(); } }
  document.addEventListener('pointerdown', ev => { if (kept && ev.target !== kept.canvas) dropKept(); }, true);
  LL.plotPointer = function (canvas, show, hide) {
    const me = { canvas, hide, timer: 0 };
    const take = () => { if (kept !== me) dropKept(); kept = me; clearTimeout(me.timer); };
    canvas.addEventListener('pointerdown', ev => { if (ev.pointerType === 'mouse') return; take(); show(ev); });
    canvas.addEventListener('pointermove', ev => { if (ev.pointerType !== 'mouse') { if (kept !== me) return; clearTimeout(me.timer); } show(ev); });
    canvas.addEventListener('pointerup', ev => { if (ev.pointerType === 'mouse' || kept !== me) return; me.timer = setTimeout(dropKept, HOLD_MS); });
    canvas.addEventListener('pointercancel', () => { if (kept === me) dropKept(); else hide(); });
    canvas.addEventListener('pointerleave', ev => { if (ev.pointerType === 'mouse') hide(); });
  };
})();
