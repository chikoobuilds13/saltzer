import concurrent.futures
import sqlite3
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from saltzer.api import create
from saltzer.store import Register, Conflict

AGENT = "a"*40
REVIEW = "b"*40
BODY = dict(ref="WT-1", reason="Check the seal", action="hold", idem="req1", revision=0)


def auth(key):
    return {"Authorization":"Bearer "+key}


class Cases(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.now = 1000
        self.db = Register(Path(tmp.name)/"test.db", lambda: self.now)
        self.db.add("WT-1","A to B")
        self.client = TestClient(create(self.db, AGENT, REVIEW), base_url="http://localhost")
        self.addCleanup(self.client.close)

    def propose(self, **changes):
        return self.db.propose(**(BODY | changes))["id"]

    def test_no_side_effect_before_approval(self):
        self.propose()
        self.assertEqual(self.db.shipment("WT-1")["status"],"clear")

    def test_hold_release(self):
        self.db.decide(self.propose(), "approve")
        self.assertEqual(self.db.shipment("WT-1")["status"],"held")
        self.db.decide(self.propose(action="release", revision=1, idem="second"),"approve")
        self.assertEqual(self.db.shipment("WT-1")["status"],"clear")
        self.assertEqual(self.db.shipment("WT-1")["revision"],2)

    def test_rejected_final(self):
        rid = self.propose()
        self.db.decide(rid,"reject")
        self.assertEqual(self.db.decide(rid,"approve")["state"],"rejected")
        self.assertEqual(self.db.shipment("WT-1")["revision"],0)

    def test_expiry_boundary(self):
        rid = self.propose()
        self.now += 1800
        self.assertEqual(self.db.decide(rid,"approve")["state"],"expired")
        self.assertEqual(self.db.shipment("WT-1")["revision"],0)

    def test_before_expiry(self):
        rid = self.propose()
        self.now += 1799
        self.assertEqual(self.db.decide(rid,"approve")["state"],"applied")

    def test_replay_after_apply(self):
        rid = self.propose()
        self.db.decide(rid,"approve")
        self.assertEqual(self.propose(),rid)
        self.assertEqual(len(self.db.request(rid)["events"]),2)

    def test_conflicting_reuse(self):
        self.propose()
        with self.assertRaises(Conflict):
            self.propose(reason="Other reason")

    def test_stale_sibling(self):
        a,b = self.propose(), self.propose(idem="another")
        self.db.decide(a,"approve")
        self.assertEqual(self.db.decide(b,"approve")["state"],"stale")

    def test_concurrent_apply(self):
        rid = self.propose()
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            list(pool.map(lambda _:self.db.decide(rid,"approve"), range(16)))
        self.assertEqual(self.db.shipment("WT-1")["revision"],1)
        self.assertEqual(len(self.db.request(rid)["events"]),2)

    def test_concurrent_submit(self):
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            ids = list(pool.map(lambda _:self.propose(), range(16)))
        self.assertEqual(len(set(ids)),1)

    def test_rollback_if_event_fails(self):
        rid = self.propose()
        with self.db.transaction() as (db,_):
            db.execute("CREATE TRIGGER fail BEFORE INSERT ON events BEGIN SELECT RAISE(ABORT,'full'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.decide(rid,"approve")
        self.assertEqual(self.db.shipment("WT-1")["revision"],0)
        self.assertEqual(self.db.request(rid)["state"],"pending")

    def test_restart(self):
        rid = self.propose()
        self.assertEqual(Register(self.db.path,lambda:self.now).request(rid)["state"],"pending")

    def test_equal_credentials(self):
        with self.assertRaises(ValueError):
            create(self.db, AGENT, AGENT)

    def test_short_credentials(self):
        with self.assertRaises(ValueError):
            create(self.db, AGENT, "short")

    def test_untrusted_host(self):
        self.assertEqual(self.client.get("/",headers={"host":"example.org"}).status_code,400)

    def test_desk(self):
        for path in ["/","/ui/style.css","/ui/desk.js"]:
            res = self.client.get(path)
            self.assertEqual(res.status_code,200)
            self.assertIn("frame-ancestors 'none'",res.headers["content-security-policy"])

    def test_agent_cannot_approve(self):
        rid = self.propose()
        res = self.client.post(f"/requests/{rid}/decision",headers=auth(AGENT),json={"decision":"approve"})
        self.assertEqual(res.status_code,403)
        self.assertEqual(self.db.request(rid)["state"],"pending")

    def test_review_cannot_submit(self):
        self.assertEqual(self.client.post("/requests",json=BODY,headers=auth(REVIEW)).status_code,403)

    def test_agent_cannot_list(self):
        self.assertEqual(self.client.get("/requests",headers=auth(AGENT)).status_code,403)

    def test_no_credentials(self):
        self.assertEqual(self.client.get("/loads/WT-1").status_code,403)

    def test_missing_request(self):
        self.assertEqual(self.client.get("/requests/unknown",headers=auth(REVIEW)).status_code,404)

    def test_decision_cannot_edit(self):
        rid = self.propose()
        res = self.client.post(f"/requests/{rid}/decision",headers=auth(REVIEW),
                               json={"decision":"approve","ref":"OTHER"})
        self.assertEqual(res.status_code,422)


def case(changes, expected):
    def run(self):
        response = self.client.post("/requests",headers=auth(AGENT),json=BODY | changes)
        self.assertEqual(response.status_code, expected)
    return run


for name, changes, code in [
    ("unknown_load",dict(ref="MISSING"),404),
    ("wrong_revision",dict(revision=1),409),
    ("wrong_status",dict(action="release"),409),
    ("unknown_action",dict(action="delete"),422),
    ("empty_reason",dict(reason="   "),422),
    ("oversized_reason",dict(reason="a"*401),422),
    ("bidi_control",dict(reason="verify\u202eabc"),422),
    ("empty_key",dict(idem=""),422),
    ("bad_key",dict(idem="x y"),422),
    ("bool_revision",dict(revision=True),422),
    ("huge_revision",dict(revision=10**100),422),
    ("agent_cannot_set_state",dict(state="applied"),422),
    ("valid",{},200),
]:
    setattr(Cases, "test_"+name, case(changes,code))
