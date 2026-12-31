"""Only trusted register metadata determines authorization."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Policy:
    refund_limit_cents: int = 50000

    def __post_init__(self):
        if type(self.refund_limit_cents) is not int or self.refund_limit_cents < 0:
            raise ValueError("Invalid refund limit")

    def rule(self, item, action):
        kind = item["kind"]
        if kind == "shipment" and action in ("hold", "release"):
            return ("clear", "held", "reviewer") if action == "hold" else ("held", "clear", "reviewer")
        if kind == "refund" and action == "refund":
            elevated = item["cents"] > self.refund_limit_cents
            return "open", "authorized", "supervisor" if elevated else "reviewer"
        if kind == "deployment" and action == "deploy" and item["passed"] == 1:
            return "ready", "authorized", "supervisor" if item["production"] else "reviewer"
        raise ValueError("Incompatible action or failed checks")
