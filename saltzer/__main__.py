import argparse
import os
import re
import secrets
import tempfile
from pathlib import Path
import uvicorn
from .api import create
from .store import Register
from .policy import Policy


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="Isolated temporary register")
    parser.add_argument("--db", default=".saltzer/register.db")
    parser.add_argument("--add", nargs=2, metavar=("REF","ROUTE"))
    args = parser.parse_args()
    if args.demo:
        if args.add:
            parser.error("--add requires a persistent register")
        temp = tempfile.TemporaryDirectory()
        db = Register(Path(temp.name)/"demo.db")
        db.add_refund("RF-812", 84000)
        db.propose("refund", "RF-812", "refund", "Customer reports a duplicate charge.", 0)
        db.add_deployment("DP-42", "Checkout 2.8", True, True)
        for key in ("first", "second"):
            db.propose(key, "DP-42", "deploy", "Checkout checks passed. Verify the rollout window.", 0)
        supervisor = secrets.token_urlsafe(32)
        print("Supervisor http://127.0.0.1:8765/#"+supervisor)
        for ref, route, action, reason in [
            ("WT-2048","Newark → Cleveland","hold","Seal number differs from the bill of lading. Verify with the shipper."),
            ("WT-2051","Austin → Dallas","release","Receiving team confirmed the revised dock appointment."),
            ("WT-2070","Denver → Santa Fe","hold","The receiving warehouse has requested a new appointment."),
            ("WT-2094","Seattle → Portland","release","A replacement packing list has arrived."),
            ("WT-2103","Memphis → Nashville","hold","Pallet count differs from the pickup receipt.")]:
            db.add(ref, route, "clear" if action=="hold" else "held")
            req = db.propose(ref, ref, action, reason, 0)
            if ref in ("WT-2051","WT-2070"):
                db.decide(req["id"], "approve" if action=="release" else "reject")
        agent, reviewer = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        print("Temporary demo. Agent key for a separate MCP client:", agent)
        print("Open http://127.0.0.1:8765/#"+reviewer, flush=True)
    else:
        path = Path(args.db)
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        supervisor = os.getenv("SALTZER_SUPERVISOR")
        db = Register(path, policy=Policy(int(os.getenv("SALTZER_LIMIT_CENTS", "50000"))))
        if args.add:
            ref, route = args.add
            if not re.fullmatch("[A-Z0-9-]{1,32}", ref) or not route.strip():
                parser.error("Use an uppercase shipment ID and a route")
            db.add(ref, route)
            return
        agent, reviewer = os.environ["SALTZER_AGENT"], os.environ["SALTZER_REVIEWER"]
    uvicorn.run(create(db, agent, reviewer, supervisor), host="127.0.0.1", port=8765, access_log=False)


if __name__ == "__main__":
    main()
