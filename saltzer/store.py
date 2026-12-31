"""Transactional shipment register and approval history."""
from .policy import Policy
import sqlite3
import time
import uuid
from contextlib import contextmanager, closing


class Conflict(Exception):
    pass


class Register:
    def __init__(self, path, clock=time.time, policy=Policy()):
        self.policy = policy
        self.path = path
        self.clock = clock
        with closing(sqlite3.connect(path)) as db:
            db.execute("PRAGMA foreign_keys=OFF")
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 1:
                db.commit()
                return
            if version != 0:
                raise RuntimeError("Unknown register version")
            legacy = db.execute("PRAGMA table_info(loads)").fetchall()
            db.execute("""CREATE TABLE loads_new(
                ref TEXT PRIMARY KEY, route TEXT NOT NULL, status TEXT NOT NULL,
                revision INTEGER NOT NULL DEFAULT 0, kind TEXT NOT NULL DEFAULT 'shipment',
                cents INTEGER, production INTEGER, passed INTEGER,
                CHECK((kind='shipment' AND status IN ('clear','held')) OR
                      (kind='refund' AND status IN ('open','authorized') AND cents IS NOT NULL AND cents>0) OR
                      (kind='deployment' AND status IN ('ready','blocked','authorized') AND
                       production IS NOT NULL AND passed IS NOT NULL)))""")
            db.execute("""CREATE TABLE requests_new(
                id TEXT PRIMARY KEY, idem TEXT UNIQUE NOT NULL, ref TEXT NOT NULL REFERENCES loads(ref),
                revision INTEGER NOT NULL, action TEXT NOT NULL CHECK(action IN ('hold','release','refund','deploy')),
                reason TEXT NOT NULL, created INTEGER, expires INTEGER,
                state TEXT CHECK(state IN ('pending','applied','rejected','expired','stale')))""")
            if legacy:
                db.execute("INSERT INTO loads_new(ref,route,status,revision) SELECT ref,route,status,revision FROM loads")
                db.execute("INSERT INTO requests_new SELECT * FROM requests")
                db.execute("DROP TABLE requests")
                db.execute("DROP TABLE loads")
            db.execute("ALTER TABLE loads_new RENAME TO loads")
            db.execute("ALTER TABLE requests_new RENAME TO requests")
            db.execute("""CREATE TABLE IF NOT EXISTS events(
                seq INTEGER PRIMARY KEY, request_id TEXT REFERENCES requests(id),
                actor TEXT, event TEXT, at INTEGER)""")
            db.execute("CREATE INDEX IF NOT EXISTS timeline ON events(request_id, seq)")
            db.execute("CREATE INDEX expiry ON requests(state, expires)")
            if db.execute("PRAGMA foreign_key_check").fetchone():
                raise RuntimeError("Inconsistent register")
            db.execute("PRAGMA user_version=1")
            db.commit()

    def add_refund(self, ref, cents):
        if type(cents) is not int or not 0 < cents <= 999999999:
            raise ValueError("Use positive USD cents")
        with self.transaction() as (db, _):
            db.execute("""INSERT INTO loads(ref,route,status,kind,cents)
                VALUES(?,?,'open','refund',?)""", (ref, f"Refund · USD {cents/100:,.2f}", cents))

    def add_deployment(self, ref, artifact, production, passed):
        if type(production) is not bool or type(passed) is not bool or not artifact.strip():
            raise ValueError("Invalid deployment metadata")
        label = artifact + (" · production" if production else " · staging")
        with self.transaction() as (db, _):
            db.execute("""INSERT INTO loads(ref,route,status,kind,production,passed)
                VALUES(?,?,?,'deployment',?,?)""",
                (ref, label, "ready" if passed else "blocked", production, passed))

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
                raise Conflict("Record changed. Read it again.")
            try:
                source, _, _ = self.policy.rule(load, action)
            except ValueError as exc:
                raise Conflict(str(exc)) from exc
            if source != load["status"]:
                raise Conflict("Action incompatible with current status.")
            rid = uuid.uuid4().hex
            db.execute("INSERT INTO requests VALUES(?,?,?,?,?,?,?,?,'pending')",
                       (rid, idem, ref, revision, action, reason, now, now+1800))
            self.log(db, rid, "agent", "proposed", now)
            return self.one(db, "SELECT * FROM requests WHERE id=?", rid)

    def decide(self, rid, decision, role="reviewer"):
        if decision not in ("approve", "reject"):
            raise ValueError("Unknown decision")
        with self.transaction() as (db, now):
            req = self.one(db, "SELECT * FROM requests WHERE id=?", rid)
            if req["state"] != "pending":
                return req
            item = self.one(db, "SELECT * FROM loads WHERE ref=?", req["ref"])
            source, target, required = self.policy.rule(item, req["action"])
            if role not in (required, "supervisor"):
                raise PermissionError("Supervisor required")
            state = "rejected"
            if decision == "approve":
                changed = db.execute("""UPDATE loads SET status=?,revision=revision+1
                    WHERE ref=? AND revision=? AND status=?""",
                    (target, req["ref"], req["revision"], source)).rowcount
                state = "applied" if changed else "stale"
                if changed:
                    others = db.execute("""UPDATE requests SET state='stale'
                        WHERE ref=? AND state='pending' AND id<>? RETURNING id""",
                        (req["ref"], rid)).fetchall()
                    for other in others:
                        self.log(db, other["id"], "system", "stale", now)
            db.execute("UPDATE requests SET state=? WHERE id=?", (state, rid))
            actor = "dispatcher" if role == "reviewer" and item["kind"] == "shipment" else role
            self.log(db, rid, actor, state, now)
            return dict(req, state=state)

    def request(self, rid):
        with self.transaction() as (db, _):
            req = self.one(db, "SELECT * FROM requests WHERE id=?", rid)
            item = self.one(db, "SELECT * FROM loads WHERE ref=?", req["ref"])
            req["source"], req["target"], req["required"] = self.policy.rule(item, req["action"])
            req["events"] = [dict(r) for r in db.execute(
                "SELECT * FROM events WHERE request_id=? ORDER BY seq", (rid,))]
            return req

    def inbox(self):
        with self.transaction() as (db, now):
            rows = db.execute("""SELECT r.*,l.route,l.status FROM requests r
                JOIN loads l USING(ref) ORDER BY (state='pending') DESC, created DESC, r.rowid DESC""")
            return {"requests":[dict(row) for row in rows], "now":now}
