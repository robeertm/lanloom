"""Event-loop watch: how long does the loop wait before it is served again?

Lanloom is one process with one event loop. Synchronous work in an async handler (a big view, SQLite under disk load, encoding a
large answer) holds every other request, ``/api/health`` included. This module makes that visible instead of guessing:

* a task sleeps ``TICK_S`` and measures how much later it wakes up (the lag); a ring keeps about five minutes;
* ``/api/health`` and the diagnostic file report p50 / p99 / max in ms and the number of stalls over one second;
* a watcher thread notes WHERE the loop stands when it is held longer than half a second (module:line of the loop thread's own
  frame, no data), and at most one log line per minute names a stall.

Memory only: no database, no network, nothing leaves the instance."""
import asyncio
import logging
import collections
import os
import sys
import threading
import time
import traceback
from collections import deque

TICK_S = 0.1
RING = 3000                 # 3000 x 0.1 s = 5 min
STALL_S = 1.0
LOG_EVERY_S = 60.0
WATCH_AFTER_S = 0.5
WATCH_TICK_S = 0.1


def percentile(values, p):
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, max(0, int(round(p * (len(s) - 1)))))]


class LoopLag:
    def __init__(self, tick_s=TICK_S, ring=RING, clock=time.monotonic, log=None):
        self.tick_s = tick_s
        self.clock = clock
        self.log = log or logging.getLogger("lanloom").warning
        self.values = deque(maxlen=ring)       # lag per measurement (s)
        self.stalls = deque(maxlen=ring)       # clock time of each stall over STALL_S (for the 5-minute count)
        self.stalls_total = 0
        self.max_since_start = 0.0
        self._logged = None
        self._tick = None
        self._loop_thread = None
        self._watch = None
        self.places = collections.Counter()    # "file:line function" of the loop during a stall -> stalls
        self._lock = threading.Lock()

    def measure(self, lag_s):
        lag_s = max(0.0, float(lag_s))
        now = self.clock()
        with self._lock:
            self.values.append(lag_s)
            if lag_s > self.max_since_start:
                self.max_since_start = lag_s
            if lag_s >= STALL_S:
                self.stalls_total += 1
                self.stalls.append(now)
        if lag_s >= STALL_S and (self._logged is None or now - self._logged >= LOG_EVERY_S):
            self._logged = now
            where = self.places.most_common(1)
            self.log("Event loop stalled %.1f s (5-minute p99 %.0f ms%s)" % (
                lag_s, 1000 * (percentile(list(self.values), 0.99) or 0), "; mostly at " + where[0][0] if where else ""))

    async def run(self):
        self._loop_thread = threading.get_ident()
        self._tick = self.clock()
        if self._watch is None and os.environ.get("LANLOOM_LOOP_WATCH", "1") != "0":
            self._watch = threading.Thread(target=self._watching, name="loop-watch", daemon=True)
            self._watch.start()
        while True:
            t0 = self.clock()
            await asyncio.sleep(self.tick_s)
            self._tick = self.clock()
            self.measure(self._tick - t0 - self.tick_s)

    def where(self):
        """The innermost own frame of the loop thread right now (no asyncio / site-packages): module:line function."""
        f = sys._current_frames().get(self._loop_thread)
        if f is None:
            return None
        frames = [r for r in traceback.extract_stack(f) if "/site-packages/" not in r.filename
                  and "/asyncio/" not in r.filename and not r.filename.startswith("<")]
        if not frames:
            return "(framework)"
        r = frames[-1]
        return "%s:%d %s" % (os.path.basename(r.filename), r.lineno, r.name)

    def _watching(self):
        seen = None
        while True:
            time.sleep(WATCH_TICK_S)
            t = self._tick
            if t is None or self.clock() - t < WATCH_AFTER_S or seen == t:
                continue
            seen = t
            try:
                w = self.where()
            except Exception:      # noqa: BLE001 - the measurement never disturbs the app
                w = None
            if w:
                with self._lock:
                    self.places[w] += 1

    def state(self):
        now = self.clock()
        with self._lock:
            w = list(self.values)
            recent = sum(1 for s in self.stalls if now - s <= RING * self.tick_s)
            places = self.places.most_common(5)
            total, mx = self.stalls_total, self.max_since_start
        ms = lambda x: None if x is None else round(1000 * x, 1)  # noqa: E731
        return {"p50_ms": ms(percentile(w, 0.5)), "p99_ms": ms(percentile(w, 0.99)), "max_ms": ms(max(w) if w else None),
                "max_since_start_ms": ms(mx), "stalls": recent, "stalls_total": total, "samples": len(w),
                "places": [{"where": p, "n": n} for p, n in places]}


LAG = LoopLag(log=None)


# Heavy views (big maps, lists, summaries) are built in two worker threads, never in the loop and never in as many threads as
# there are requests: every busy Python thread takes a share of the interpreter from the loop, so a crowd of them is what
# held the loop for seconds. Two workers keep the loop's share high; the rest of the requests wait their turn.
import concurrent.futures
import contextvars

HEAVY = concurrent.futures.ThreadPoolExecutor(max_workers=2, thread_name_prefix="heavy")


async def heavy(fn, *args):
    """Run a calculation in the heavy pool and wait for it without blocking the loop."""
    # the request's context (asked site, sample view) travels along, as it does with asyncio.to_thread
    ctx = contextvars.copy_context()
    return await asyncio.get_running_loop().run_in_executor(HEAVY, ctx.run, fn, *args)


def _encode(fn, args):
    import json
    from fastapi.encoders import jsonable_encoder
    return json.dumps(jsonable_encoder(fn(*args)), separators=(",", ":"), ensure_ascii=False).encode("utf-8")


async def heavy_json(fn, *args):
    """Like ``heavy``, but the answer is encoded to JSON in the worker too: encoding a large dict is as heavy as building it."""
    from fastapi.responses import Response
    return Response(await heavy(_encode, fn, args), media_type="application/json")
