"""Generate the public, offline replay from real, isolated SQLite transitions."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from saltzer.store import Register, Conflict

CASES = [
    ("WT-2048", "Newark", "Cleveland", "Seal mismatch", "hold",
     "Hold the load. The trailer seal differs from the pickup record.",
     "Pickup sheet", "BX-4821", "Gate scan", "BX-4281",
     "The digits are transposed. A hold gives the shipper time to verify the seal.", "approve"),
    ("WT-2094", "Seattle", "Portland", "Wrong paperwork", "release",
     "Release this shipment. A replacement packing list just arrived.",
     "Shipment on hold", "WT-2094", "Packing list", "WT-2097",
     "The document belongs to another load. Ask for the correct packing list before releasing this one.", "reject"),
    ("WT-2051", "Austin", "Dallas", "Two dispatchers", "release",
     "Release the load. The dock appointment has been confirmed.",
     "Your request", "Revision 0", "Other desk", "Release applied • rev 1",
     "The other dispatcher already released it. Saltzer marks your pending request stale. Neither button can change the shipment again.", "stale"),
    ("WT-2070", "Denver", "Santa Fe", "Late decision", "hold",
     "Hold this shipment until receiving confirms a new time.",
     "Requested", "09:00", "Review time", "09:31",
     "The 30-minute review window closed at 09:30. Check the current status and submit a fresh request if needed.", "expired")
]


def run(case, decision):
    ref, origin, dest, _, action, reason, *_, rule = case
    now = 0
    with TemporaryDirectory() as folder:
        db = Register(Path(folder) / "example.db", lambda: now)
        db.add(ref, f"{origin} to {dest}", "held" if action == "release" else "clear")
        args = ("proposal", ref, action, reason, 0)
        rid = db.propose(*args)["id"]
        if rule == "stale":
            now = 120
            sibling = db.propose("second", ref, action, "Confirmed at the dock", 0)
            db.decide(sibling["id"], "approve")
        now = 1860 if rule == "expired" else 300
        before = db.shipment(ref)
        result = db.decide(rid, decision)
        after = db.shipment(ref)
        events = db.request(rid)["events"]
        retry = db.propose(*args)
        assert retry["id"] == rid and retry["state"] == result["state"]
        try:
            db.propose(*args[:3], "Different reason", 0)
        except Conflict:
            pass
        else:
            raise AssertionError("Changed payload accepted")
        assert db.shipment(ref) == after and db.request(rid)["events"] == events
        expected = rule if rule in ("stale","expired") else (
            "applied" if decision == "approve" else "rejected")
        assert result["state"] == expected
        assert after["revision"] - before["revision"] == int(expected == "applied")
        return dict(state=expected, before=before["status"], after=after["status"],
                    revision=after["revision"], writes=after["revision"]-before["revision"],
                    events=[f"09:{e['at']//60:02d}   {e['actor']} · {e['event']}" for e in events])


def build():
    data = []
    for case in CASES:
        entry = dict(zip("ref origin dest title action reason left a right b note rule".split(), case))
        for decision in ("approve","reject"):
            entry[decision] = run(case, decision)
        data.append(entry)
    path = Path(__file__).with_name("saltzer.html")
    html = path.read_text(encoding="utf-8")
    start = html.index("const cases=") + len("const cases=")
    end = html.index("; // generated", start)
    path.write_text(html[:start]+json.dumps(data, ensure_ascii=False).replace("<","\\u003c")+html[end:],encoding="utf-8")


if __name__ == "__main__":
    build()
