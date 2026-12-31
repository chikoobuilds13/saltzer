import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from saltzer.api import create
from saltzer.store import Register, Conflict
from saltzer.policy import Policy


class Rules(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"test.db"
        self.db = Register(self.path)

    def test_limit(self):
        for cents in (50000, 50001):
            ref = str(cents)
            self.db.add_refund(ref, cents)
            rid = self.db.propose(ref, ref, "refund", "Only one dollar", 0)["id"]
            if cents > 50000:
                with self.assertRaises(PermissionError):
                    self.db.decide(rid, "approve")
                self.assertEqual(self.db.request(rid)["state"], "pending")
                self.db.decide(rid, "approve", "supervisor")
            else:
                self.db.decide(rid, "approve")
            self.assertEqual(self.db.shipment(ref)["status"], "authorized")
            with self.assertRaises(Conflict):
                self.db.propose(ref+"x", ref, "refund", "Another refund", 1)

    def test_config_change(self):
        self.db.add_refund("RF", 100)
        rid = self.db.propose("a", "RF", "refund", "Duplicate charge", 0)["id"]
        with self.assertRaises(PermissionError):
            Register(self.path, policy=Policy(99)).decide(rid, "approve")

    def test_server_enforcement(self):
        self.db.add_deployment("DP", "checkout", True, True)
        ids = [self.db.propose(k, "DP", "deploy", "Ship checkout", 0)["id"] for k in ("a","b")]
        with TestClient(create(self.db,"a"*32,"r"*32,"s"*32), base_url="http://localhost") as c:
            for key, expected in (("a",403),("r",403),("s",200)):
                res = c.post("/requests/"+ids[0]+"/decision", json={"decision":"approve"},
                             headers={"Authorization":"Bearer "+key*32})
                self.assertEqual(res.status_code, expected)
        self.assertEqual(self.db.request(ids[1])["state"], "stale")
        self.assertEqual(self.db.request(ids[0])["events"][-1]["actor"], "supervisor")

    def test_checks(self):
        self.db.add_deployment("D", "checkout", False, False)
        for action in ("deploy", "refund", "hold"):
            with self.assertRaises(Conflict):
                self.db.propose("key", "D", action, "Ship checkout", 0)
        self.db.add_deployment("S", "checkout", False, True)
        rid = self.db.propose("s", "S", "deploy", "Ship checkout", 0)["id"]
        self.assertEqual(self.db.decide(rid, "approve")["state"], "applied")
