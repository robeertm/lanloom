"""SQLite persistence (one file in the data directory, WAL mode).

Inventory, settings, accounts, the event journal and the nightly reports live here. Live byte counters stay in memory.
Secrets are stored encrypted (see crypto.py); this module never sees plaintext secrets.

Write load (B9): small hosts run from SD cards and NAS disks, so nothing is written that is already stored.
``set_setting`` keeps a checksum per key in memory and skips the write when the value is unchanged; every other write
to the settings table through this connection (``execute``, a rolled-back transaction) drops those checksums, so the
next ``set_setting`` writes again. Periodic writers put their rows into one transaction and write only changed rows.
"""
import hashlib
import json
import re
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Optional

SCHEMA_VERSION = 1

# a statement that may change the settings table outside set_setting (drops the checksums, see the module docstring)
_SETTINGS_WRITE = re.compile(r"\b(insert|replace|update|delete|drop|alter)\b[^;]*\bsettings\b", re.I | re.S)


def _digest(raw: str) -> bytes:
    return hashlib.blake2b(raw.encode("utf-8"), digest_size=16).digest()

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    pw_hash TEXT NOT NULL,
    user_handle BLOB NOT NULL,
    created REAL NOT NULL,
    role TEXT NOT NULL DEFAULT 'viewer',
    disabled INTEGER NOT NULL DEFAULT 0,
    source TEXT NOT NULL DEFAULT 'local',
    mfa_due REAL,
    totp_step INTEGER NOT NULL DEFAULT 0,
    last_login REAL,
    prefs TEXT NOT NULL DEFAULT '{}',
    sites TEXT NOT NULL DEFAULT '*'
);
CREATE TABLE IF NOT EXISTS passkeys (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    credential_id BLOB NOT NULL UNIQUE,
    public_key BLOB NOT NULL,
    sign_count INTEGER NOT NULL DEFAULT 0,
    name TEXT NOT NULL,
    created REAL NOT NULL,
    last_used REAL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created REAL NOT NULL,
    last_seen REAL NOT NULL,
    expires REAL NOT NULL,
    sid TEXT,
    ip TEXT NOT NULL DEFAULT '',
    agent TEXT NOT NULL DEFAULT '',
    foreign_pc INTEGER NOT NULL DEFAULT 0,
    stage TEXT NOT NULL DEFAULT 'full',
    method TEXT NOT NULL DEFAULT 'password',
    stepup_until REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS secrets (name TEXT PRIMARY KEY, nonce BLOB NOT NULL, ciphertext BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS integrations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    config TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS devices (
    id TEXT PRIMARY KEY,
    ip TEXT NOT NULL,
    mac TEXT,
    data TEXT NOT NULL,
    kind TEXT NOT NULL,
    confidence REAL NOT NULL,
    title TEXT NOT NULL,
    user_title TEXT,
    user_kind TEXT,
    hidden INTEGER NOT NULL DEFAULT 0,
    first_seen REAL NOT NULL,
    last_seen REAL NOT NULL,
    last_scan INTEGER
);
CREATE INDEX IF NOT EXISTS devices_ip ON devices(ip);
CREATE TABLE IF NOT EXISTS phys_manual (
    device_id TEXT PRIMARY KEY,
    parent_id TEXT NOT NULL,
    port TEXT,
    medium TEXT NOT NULL,
    updated REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS inventory (
    device_id TEXT PRIMARY KEY,
    data TEXT NOT NULL,
    updated REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS device_alive (
    device_id TEXT PRIMARY KEY,
    t REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS scans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started REAL NOT NULL,
    finished REAL,
    mode TEXT NOT NULL,
    cidrs TEXT NOT NULL,
    status TEXT NOT NULL,
    hosts INTEGER NOT NULL DEFAULT 0,
    stats TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    t REAL NOT NULL,
    kind TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_t ON events(t);
CREATE TABLE IF NOT EXISTS reports (
    day TEXT PRIMARY KEY,
    created REAL NOT NULL,
    since REAL NOT NULL,
    until REAL NOT NULL,
    data TEXT NOT NULL,
    read REAL,
    points INTEGER NOT NULL DEFAULT 0,
    delivery TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS recovery_codes (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    code_hash TEXT NOT NULL,
    used REAL,
    PRIMARY KEY (user_id, code_hash)
);
CREATE TABLE IF NOT EXISTS invites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    token_hash TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL,
    role TEXT NOT NULL,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    clear_2fa INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT '',
    created REAL NOT NULL,
    expires REAL NOT NULL,
    created_by TEXT NOT NULL DEFAULT '',
    used REAL,
    sites TEXT NOT NULL DEFAULT '*'
);
CREATE TABLE IF NOT EXISTS notices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    t REAL NOT NULL,
    kind TEXT NOT NULL,
    data TEXT NOT NULL DEFAULT '{}',
    seen REAL
);
CREATE INDEX IF NOT EXISTS notices_user ON notices(user_id, seen);
CREATE TABLE IF NOT EXISTS known_logins (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    value TEXT NOT NULL,
    first REAL NOT NULL,
    last REAL NOT NULL,
    PRIMARY KEY (user_id, kind, value)
);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY,
    t REAL NOT NULL,
    actor TEXT NOT NULL,
    actor_id INTEGER,
    role TEXT NOT NULL,
    action TEXT NOT NULL,
    target TEXT NOT NULL,
    outcome TEXT NOT NULL,
    ip TEXT NOT NULL,
    agent TEXT NOT NULL,
    detail TEXT NOT NULL,
    prev TEXT NOT NULL,
    hash TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS audit_t ON audit(t);
CREATE TABLE IF NOT EXISTS notify_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    t REAL NOT NULL,
    event TEXT NOT NULL,
    key TEXT NOT NULL,
    severity TEXT NOT NULL,
    data TEXT NOT NULL DEFAULT '{}',
    outcome TEXT NOT NULL DEFAULT '{}',
    maint TEXT
);
CREATE INDEX IF NOT EXISTS notify_log_t ON notify_log(t);
CREATE TABLE IF NOT EXISTS push_subs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created REAL NOT NULL,
    label TEXT NOT NULL DEFAULT '',
    last_ok REAL,
    last_err TEXT NOT NULL DEFAULT '',
    fails INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS report_marks (
    day TEXT NOT NULL,
    item TEXT NOT NULL,
    done REAL NOT NULL,
    PRIMARY KEY (day, item)
);
CREATE TABLE IF NOT EXISTS api_tokens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    scope TEXT NOT NULL,
    prefix TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    created REAL NOT NULL,
    expires REAL NOT NULL,
    rate INTEGER NOT NULL DEFAULT 300,
    last_used REAL,
    last_ip TEXT NOT NULL DEFAULT '',
    uses INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS api_tokens_user ON api_tokens(user_id);
CREATE TABLE IF NOT EXISTS webhook_deliveries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hook TEXT NOT NULL,
    event TEXT NOT NULL,
    created REAL NOT NULL,
    body TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    attempts INTEGER NOT NULL DEFAULT 0,
    next_at REAL NOT NULL DEFAULT 0,
    last_t REAL,
    last_code INTEGER,
    last_key TEXT NOT NULL DEFAULT '',
    ms INTEGER
);
CREATE INDEX IF NOT EXISTS webhook_deliveries_due ON webhook_deliveries(status, next_at);
CREATE TABLE IF NOT EXISTS api_ingest (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    t REAL NOT NULL,
    source TEXT NOT NULL,
    title TEXT NOT NULL,
    level TEXT NOT NULL,
    data TEXT NOT NULL,
    bytes INTEGER NOT NULL,
    token_id INTEGER,
    actor TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS api_ingest_t ON api_ingest(t);
CREATE TABLE IF NOT EXISTS sites (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT 'remote',
    created REAL NOT NULL,
    pos INTEGER NOT NULL DEFAULT 0
);
"""


class FairRLock:
    """A re-entrant lock that serves waiters in the order they came. A plain lock lets the thread that just released it take it
    again at once, so two busy workers can starve the event loop's short reads for seconds (B11 load probe at 1000 devices)."""

    def __init__(self):
        self._cond = threading.Condition(threading.Lock())
        self._owner = None
        self._depth = 0
        self._next = 0          # next ticket to hand out
        self._serving = 0       # ticket that may take the lock

    def acquire(self, blocking=True):
        me = threading.get_ident()
        with self._cond:
            if self._owner == me:
                self._depth += 1
                return True
            if not blocking and (self._owner is not None or self._serving != self._next):
                return False
            ticket = self._next
            self._next += 1
            while self._owner is not None or self._serving != ticket:
                self._cond.wait()
            self._owner = me
            self._depth = 1
            return True

    def release(self):
        with self._cond:
            if self._owner != threading.get_ident():
                raise RuntimeError("cannot release an un-acquired lock")
            self._depth -= 1
            if self._depth == 0:
                self._owner = None
                self._serving += 1
                self._cond.notify_all()

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *exc):
        self.release()


class Store:
    """Thread-safe wrapper around one SQLite connection."""

    def __init__(self, path: str):
        self.path = path
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = FairRLock()
        self._kv = {}                    # settings key -> checksum of the stored JSON text (B9)
        self.skipped_writes = 0          # set_setting calls that found the stored value unchanged
        self._data_version = None        # PRAGMA data_version when the checksums were last confirmed
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None, timeout=10)
        self._db.row_factory = sqlite3.Row
        with self._lock:
            if path != ":memory:":
                self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA foreign_keys=ON")
            self._db.execute("PRAGMA synchronous=NORMAL")
            self._db.executescript(_SCHEMA)
            self._migrate()
            self._data_version = self._db.execute("PRAGMA data_version").fetchone()[0]

    # ------------------------------------------------------------------ basics
    # columns added after 1.10 (users, roles, two-factor sign-in); the schema number stays 1 so an older version still
    # opens the database after a rollback - it simply ignores the extra columns and tables
    _ADDED_COLUMNS = {
        "users": (("role", "TEXT NOT NULL DEFAULT 'viewer'"), ("disabled", "INTEGER NOT NULL DEFAULT 0"),
                  ("source", "TEXT NOT NULL DEFAULT 'local'"), ("mfa_due", "REAL"), ("totp_step", "INTEGER NOT NULL DEFAULT 0"),
                  ("last_login", "REAL"), ("prefs", "TEXT NOT NULL DEFAULT '{}'"),
                  ("sites", "TEXT NOT NULL DEFAULT '*'")),          # released sites (M1): '*' = all, else a JSON list
        "invites": (("sites", "TEXT NOT NULL DEFAULT '*'"),),            # the sites an invited person will see (M1)
        "api_ingest": (("site", "TEXT NOT NULL DEFAULT 'home'"),),       # the site an external report was delivered for (M1T)
        "sessions": (("sid", "TEXT"), ("ip", "TEXT NOT NULL DEFAULT ''"), ("agent", "TEXT NOT NULL DEFAULT ''"),
                     ("foreign_pc", "INTEGER NOT NULL DEFAULT 0"), ("stage", "TEXT NOT NULL DEFAULT 'full'"),
                     ("method", "TEXT NOT NULL DEFAULT 'password'"), ("stepup_until", "REAL NOT NULL DEFAULT 0")),
    }

    def _add_columns(self) -> None:
        for table, cols in self._ADDED_COLUMNS.items():
            have = {r["name"] for r in self._db.execute("PRAGMA table_info(%s)" % table).fetchall()}
            for name, decl in cols:
                if name not in have:
                    self._db.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, name, decl))
        if not self._db.execute("SELECT value FROM meta WHERE key='access'").fetchone():
            # accounts from before roles existed: the one account there was becomes an administrator
            self._db.execute("UPDATE users SET role='admin'")
            # ... with the default time (48 h) to set up a second factor, so an update never locks anybody out at once
            self._db.execute("UPDATE users SET mfa_due=? WHERE mfa_due IS NULL", (time.time() + 48 * 3600,))
            self._db.execute("INSERT OR REPLACE INTO meta(key, value) VALUES('access', '1')")
        self._db.execute("UPDATE sessions SET sid=lower(hex(randomblob(12))) WHERE sid IS NULL")
        self._db.execute("CREATE UNIQUE INDEX IF NOT EXISTS sessions_sid ON sessions(sid)")

    def _migrate(self) -> None:
        self._add_columns()
        row = self._db.execute("SELECT value FROM meta WHERE key='schema'").fetchone()
        current = int(row["value"]) if row else 0
        if current > SCHEMA_VERSION:
            raise RuntimeError("database was written by a newer version (schema %d)" % current)
        if current < SCHEMA_VERSION:
            self._db.execute("INSERT OR REPLACE INTO meta(key, value) VALUES('schema', ?)", (str(SCHEMA_VERSION),))

    def execute(self, sql: str, args: tuple = ()) -> sqlite3.Cursor:
        with self._lock:
            if self._kv and _SETTINGS_WRITE.search(sql):
                self._kv.clear()         # a direct write to the settings table: the checksums no longer hold
            return self._db.execute(sql, args)

    def query(self, sql: str, args: tuple = ()) -> list:
        with self._lock:
            rows = self._db.execute(sql, args).fetchall()
        return [dict(r) for r in rows]      # turned into dicts after the lock is free: a big answer must not hold other readers

    def one(self, sql: str, args: tuple = ()) -> Optional[dict]:
        with self._lock:
            row = self._db.execute(sql, args).fetchone()
            return dict(row) if row else None

    def changes(self) -> int:
        """Rows changed through this connection so far (a cheap "did anything get written" marker for caches)."""
        with self._lock:
            return self._db.total_changes

    def transaction(self):
        return _Tx(self)

    def close(self) -> None:
        with self._lock:
            self._db.close()

    # ------------------------------------------------------------------ settings
    def get_setting(self, key: str, default: Any = None) -> Any:
        with self._lock:
            row = self._db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
            if row and self._db.in_transaction is False and self._sync():
                self._kv[key] = _digest(row["value"])    # what is stored now (outside a transaction: committed)
        if not row:
            return default
        try:
            return json.loads(row["value"])
        except ValueError:
            return default

    def set_setting(self, key: str, value: Any) -> bool:
        """Store a value; returns False (and writes nothing) when exactly this value is stored already."""
        raw = json.dumps(value)
        digest = _digest(raw)
        with self._lock:
            self._sync()
            if self._kv.get(key) == digest:
                self.skipped_writes += 1
                return False
            self._db.execute("INSERT OR REPLACE INTO settings(key, value) VALUES(?, ?)", (key, raw))
            self._kv[key] = digest
            return True

    def _sync(self) -> bool:
        """Drop the checksums when another connection (a second Store on this file) committed since they were made."""
        dv = self._db.execute("PRAGMA data_version").fetchone()[0]
        if dv != self._data_version:
            self._kv.clear()
            self._data_version = dv
        return True

    def forget_settings(self) -> None:
        """Drop the checksums (after the settings table was changed some other way)."""
        with self._lock:
            self._kv.clear()

    # ------------------------------------------------------------------ users
    def user_count(self) -> int:
        """Real accounts (the demo's sample users do not count: the first account still needs the setup code)."""
        return self.one("SELECT COUNT(*) AS n FROM users WHERE source != 'sample'")["n"]

    # ------------------------------------------------------------------ devices
    def devices(self, include_hidden: bool = True) -> list:
        rows = self.query("SELECT * FROM devices" + ("" if include_hidden else " WHERE hidden=0") + " ORDER BY ip")
        for r in rows:
            r["data"] = json.loads(r["data"])
        return rows

    def device(self, device_id: str) -> Optional[dict]:
        row = self.one("SELECT * FROM devices WHERE id=?", (device_id,))
        if row:
            row["data"] = json.loads(row["data"])
        return row

    def upsert_device(self, dev: dict, scan_id: Optional[int]) -> None:
        now = time.time()
        existing = self.one("SELECT id, first_seen FROM devices WHERE id=?", (dev["id"],))
        payload = json.dumps(dev["data"], separators=(",", ":"))
        if existing:
            self.execute(
                "UPDATE devices SET ip=?, mac=?, data=?, kind=?, confidence=?, title=?, last_seen=?, last_scan=? WHERE id=?",
                (dev["ip"], dev.get("mac"), payload, dev["kind"], dev["confidence"], dev["title"], now, scan_id, dev["id"]),
            )
        else:
            self.execute(
                "INSERT INTO devices(id, ip, mac, data, kind, confidence, title, first_seen, last_seen, last_scan)"
                " VALUES(?,?,?,?,?,?,?,?,?,?)",
                (dev["id"], dev["ip"], dev.get("mac"), payload, dev["kind"], dev["confidence"], dev["title"], now, now, scan_id),
            )


class _Tx:
    def __init__(self, store: Store):
        self.store = store

    def __enter__(self):
        self.store._lock.acquire()
        self.store._db.execute("BEGIN")
        return self.store

    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type:
                self.store._kv.clear()       # a set_setting inside the rolled-back transaction never happened
            self.store._db.execute("ROLLBACK" if exc_type else "COMMIT")
        finally:
            self.store._lock.release()
        return False
