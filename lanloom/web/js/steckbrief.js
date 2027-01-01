/* Lanloom — the one sentence on top of a device card (LG33): "Printer in the guest network, known since 3 Dec, in the last
   24 hours seen talking only to the router." The facts come from the server (lanloom/steckbrief.py). */
(function (root) {
  'use strict';

  // opts: t (translate), date(ts) -> short date text
  function summaryText(s, opts) {
    const t = opts.t;
    let subject = t('kind.' + s.kind);
    if (s.vendor && s.kind !== 'self') subject = t('sum.by_vendor', { kind: subject, vendor: s.vendor });
    if (s.guest) subject = t('sum.in_guest', { what: subject });
    else if (s.net) subject = t('sum.in_net', { what: subject, net: s.net });
    const parts = [subject];
    if (s.first_seen) parts.push(t('sum.since', { date: opts.date(s.first_seen) }));
    const k = s.talk;
    if (k && k.only) {
      const o = k.only;
      if (o.kind === 'router' && !o.self) parts.push(t('sum.only_router'));
      else parts.push(t('sum.only_one', { name: o.self ? t('kind.self') : o.title || (o.kind ? t('kind.' + o.kind) : t('sum.another')) }));
    } else if (k) {
      if (!k.n) parts.push(t('sum.only_net'));
      else parts.push(t(k.internet ? 'sum.net_and_devices' : 'sum.devices', { n: k.n }));
    }
    return parts.join(', ') + '.';
  }

  if (typeof module === 'object' && module.exports) { module.exports = { summaryText }; return; }

  const LL = root.Lanloom = root.Lanloom || {};
  function shortDate(ts) {
    const d = new Date(ts * 1000), o = { day: 'numeric', month: 'short' };
    if (d.getFullYear() !== new Date().getFullYear()) o.year = 'numeric';
    try { return d.toLocaleDateString(LL.locale(), o); } catch (e) { return d.toISOString().slice(0, 10); }
  }
  LL.cardSummary = s => LL.h('p', { class: 'detail__summary' }, summaryText(s, { t: LL.t, date: shortDate }));
})(typeof window === 'object' ? window : this);
