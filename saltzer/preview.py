"""Preview routing offline. Never reads the register or grants approval."""
import json
import sys
from .policy import Policy


def preview(config):
    policy = Policy(config["refund_limit_cents"])
    rows = config["cases"]
    if not isinstance(rows, list) or not rows:
        raise ValueError("Provide a nonempty cases list")
    output = []
    for row in rows:
        kind = row["kind"]
        if kind == "refund" and (type(row["cents"]) is not int or row["cents"] <= 0):
            raise ValueError("Use positive integer cents")
        if kind == "deployment" and not all(
            type(row[k]) is bool for k in ("passed", "production")
        ):
            raise ValueError("Use booleans for deployment checks")
        try:
            start, end, role = policy.rule(row, row["action"])
            output.append(dict(action=row["action"], required_role=role,
                               required_state=start, proposed_state=end))
        except ValueError:
            output.append(dict(action=row["action"], blocked=True))
    return output


if __name__ == "__main__":
    try:
        if len(sys.argv) == 2:
            with open(sys.argv[1], encoding="utf-8") as source:
                data = json.load(source)
        else:
            data = json.load(sys.stdin)
        print(json.dumps(preview(data), indent=2))
    except (OSError, ValueError, TypeError, KeyError) as error:
        sys.exit(f"Preview failed. {error}")
