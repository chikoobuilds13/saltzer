"""Transactional shipment register and approval history."""
import sqlite3
import time
import uuid
from contextlib import contextmanager, closing


class Conflict(Exception):
    pass


class Register:
    def __init__(self, path, clock=time.time):
        self.path = path
        self.clock = clock
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS loads(
                    ref TEXT PRIMARY KEY, route TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('clear','held')),
                    revision INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS requests(
                    id TEXT PRIMARY KEY, idem TEXT UNIQUE NOT NULL,
                    ref TEXT NOT NULL REFERENCES loads(ref),
                    revision INTEGER NOT NULL, action TEXT CHECK(action IN ('hold','release')),
                    reason TEXT NOT NULL, created INTEGER, expires INTEGER,
                    state TEXT CHECK(state IN ('pending','applied','rejected','expired','stale')));
                CREATE TABLE IF NOT EXISTS events(
                    seq INTEGER PRIMARY KEY, request_id TEXT REFERENCES requests(id),
                    actor TEXT, event TEXT, at INTEGER);
                CREATE INDEX IF NOT EXISTS timeline ON events(request_id, seq);
                CREATE INDEX IF NOT EXISTS expiry ON requests(state, expires);
            """)

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            now = int(self.clock())
            expired = db.execute("""UPDATE requests SET state='expired'
                WHERE state='pending' AND expires<=? RETURNING id""", (now,)).fetchall()
            for row in expired:
                self.log(db, row["id"], "system", "expired", now)
            yield db, now

    @staticmethod
    def log(db, rid, actor, event, now):
        db.execute("INSERT INTO events(request_id,actor,event,at) VALUES(?,?,?,?)",
                   (rid, actor, event, now))

    def add(self, ref, route, status="clear"):
        with self.transaction() as (db, _):
            db.execute("INSERT INTO loads(ref,route,status) VALUES(?,?,?)", (ref, route, status))

    @staticmethod
    def one(db, sql, value):
        row = db.execute(sql, (value,)).fetchone()
        if row is None:
            raise KeyError(value)
        return dict(row)

    def shipment(self, ref):
        with self.transaction() as (db, _):
            return self.one(db, "SELECT * FROM loads WHERE ref=?", ref)

    def propose(self, idem, ref, action, reason, revision):
        with self.transaction() as (db, now):
            prev = db.execute("SELECT * FROM requests WHERE idem=?", (idem,)).fetchone()
            if prev:
                if tuple(prev[k] for k in ("ref","action","reason","revision")) != (
                        ref, action, reason, revision):
                    raise Conflict("Key already used for a different request.")
                return dict(prev)
            load = self.one(db, "SELECT * FROM loads WHERE ref=?", ref)
            if load["revision"] != revision:
                raise Conflict("Shipment changed. Read it again.")
            if (action, load["status"]) not in {("hold","clear"), ("release","held")}:
                raise Conflict("Action incompatible with current shipment status.")
            rid = uuid.uuid4().hex
            db.execute("INSERT INTO requests VALUES(?,?,?,?,?,?,?,?,'pending')",
                       (rid, idem, ref, revision, action, reason, now, now+1800))
            self.log(db, rid, "agent", "proposed", now)
            return self.one(db, "SELECT * FROM requests WHERE id=?", rid)

    def decide(self, rid, decision):
        if decision not in ("approve", "reject"):
            raise ValueError("Unknown decision")
        with self.transaction() as (db, now):
            req = self.one(db, "SELECT * FROM requests WHERE id=?", rid)
            if req["state"] != "pending":
                return req
            state = "rejected"
            if decision == "approve":
                target = {"hold":"held", "release":"clear"}[req["action"]]
                changed = db.execute("""UPDATE loads SET status=?,revision=revision+1
                    WHERE ref=? AND revision=? AND status<>?""",
                    (target, req["ref"], req["revision"], target)).rowcount
                state = "applied" if changed else "stale"
                if changed:
                    others = db.execute("""UPDATE requests SET state='stale'
                        WHERE ref=? AND state='pending' AND id<>? RETURNING id""",
                        (req["ref"], rid)).fetchall()
                    for other in others:
                        self.log(db, other["id"], "system", "stale", now)
            db.execute("UPDATE requests SET state=? WHERE id=?", (state, rid))
            self.log(db, rid, "dispatcher", state, now)
            return dict(req, state=state)

    def request(self, rid):
        with self.transaction() as (db, _):
            req = self.one(db, "SELECT * FROM requests WHERE id=?", rid)
            req["events"] = [dict(r) for r in db.execute(
                "SELECT * FROM events WHERE request_id=? ORDER BY seq", (rid,))]
            return req

    def inbox(self):
        with self.transaction() as (db, now):
            rows = db.execute("""SELECT r.*,l.route,l.status FROM requests r
                JOIN loads l USING(ref) ORDER BY (state='pending') DESC, created DESC, r.rowid DESC""")
            return {"requests":[dict(row) for row in rows], "now":now}
