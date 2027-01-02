# Saltzer

[MIT license](LICENSE) · [Contribute](CONTRIBUTING.md)

[![Verify](https://github.com/chikoobuilds13/saltzer/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/chikoobuilds13/saltzer/actions/workflows/test.yml) · [Run the demo](#try-the-review-desk) · [Connect an agent](#connect-an-mcp-client) · [Security boundaries](SECURITY.md)

## Use with your own team

Use Python 3.12 to try approval routing without installing the server. Copy [examples/policies.json](examples/policies.json) and adjust the limit in cents. At the sample limit, 50000 cents requires a reviewer and 50001 a supervisor. A failed deployment check blocks the action. Preview accepts a JSON file or stdin. It only describes required roles and transitions. It cannot check a real identity, authorize a request or modify the register. Install requirements.txt for the full service and tests.

```sh
git clone https://github.com/chikoobuilds13/saltzer.git
cd saltzer
python -m saltzer.preview examples/policies.json
```

**What should an AI agent be allowed to change on its own?**

A support agent can summarize a complaint in seconds. Approving an $840 refund requires a different kind of authority. The same question comes up when a dispatcher releases a truck or an engineer approves a production change.

I built Saltzer to make that boundary explicit. An agent using the Model Context Protocol (MCP) can read a record and propose a change. A human checks the evidence. At decision time, the server checks authority, expiry and whether the underlying record changed. The decision and register update share a SQLite transaction.

[Take the reviewer’s seat](https://aaditya-builds.pages.dev/#project-saltzer) · [See the Winton freight integration](https://github.com/chikoobuilds13/winton#optional-integrations)

A valid approval can still be a bad decision. Saltzer cannot tell whether an uploaded packing list belongs to the right truck. That judgment stays with the reviewer. In a pilot I would measure mistaken approvals, unnecessary escalations and time to resolution together.

Open [the animated walkthrough](examples/story.html) locally after cloning. The walkthrough is scripted. Run the server below to exercise the rules.

| Scenario | Register rule | Demo |
| --- | --- | --- |
| Shipment | Review holds and releases against current status | WT-2048 |
| Refund | Above $500 USD requires supervisor access | RF-812 · $840 |
| Deployment | Failed checks block submission. Production requires supervisor access | DP-42 · Checkout 2.8 |

Use the **Open** link for regular review and the separate **Supervisor** link for escalations. Approve one DP-42 request and check History for the stale competing request. Only the local register changes. Payment processing, CI integrations and carrier updates are outside this demo.

For persistent use, set a distinct random `SALTZER_SUPERVISOR` secret to enable elevated decisions and `SALTZER_LIMIT_CENTS` to adjust the USD threshold. Keep secrets separate from the agent. Back up existing registers before first startup for automatic schema migration. Trusted operators can seed records from Python using the same database while the service is stopped.

```python
from saltzer.store import Register
db = Register(".saltzer/register.db")
db.add_refund("RF-812", 84000)
db.add_deployment("DP-42", "Checkout 2.8", production=True, passed=True)
```

The check result is supplied by the operator. Use a new reference for each new artifact or check result. Policy is evaluated at decision time. This is a single-team prototype with role keys and no individual identity tracking.

[![Illustrated review desk showing shipment WT-2048, the proposed hold, the agent’s reason and the dispatcher’s choices](docs/dispatch.svg)](docs/dispatch.svg)

*Illustrated preview with sample shipments. For real Chromium captures, open a successful [Verify run](https://github.com/chikoobuilds13/saltzer/actions/workflows/test.yml) with the dispatch-screens artifact.*

### Follow one shipment

| Agent proposes | Dispatcher reviews | Saltzer records |
| --- | --- | --- |
| A seal number differs from the bill of lading. The agent requests a hold on WT-2048. | The reviewer checks the evidence and sees **Clear → Held** before deciding. | Approval updates the local register and history together. Conflicting requests become stale. |

Saltzer is a local reference implementation for a single dispatch team. It writes to a SQLite shipment register. All demo shipments are fictional. No carrier system, hosted model or paid API is needed.

## Play a dispatch shift

[Download the self-contained exercise](https://raw.githubusercontent.com/chikoobuilds13/saltzer/main/examples/saltzer.html) and open it in a browser. Inspect four fictional shipments, compare paperwork and predict what happens to competing or late approvals. Use **Retry request** and **Change reason** to compare an identical retry with a conflicting key.

Run `python -m examples.replay` from the repository root to regenerate the offline decisions from SQLite. The exercise uses scripted messages. It does not contact the MCP server or a live carrier.

## Try the review desk

Use Python 3.12 and an available local port 8765. From the repository root on macOS or Linux, run

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m saltzer --demo
```

Open the temporary link printed in your terminal. Select a shipment, verify its reason independently, then approve or reject it. Check **History** for the result. Refresh to pick up new proposals. The temporary link grants review access. Keep it private. Restarting demo mode creates fresh sample data and keys.

## Connect an MCP client

Start the desk first. Configure your MCP host to run the virtual environment's Python executable with arguments `-m saltzer.bridge`, using the repository root as its working directory. Supply only the demo agent key as `SALTZER_AGENT` in the bridge environment. For hosts without a working directory setting, set `PYTHONPATH` to the absolute repository root.

| Tool | Example arguments | Result |
|---|---|---|
| record | `{"ref":"RF-812"}` | Read any record before proposing refund or deploy |
| shipment | `{"ref":"WT-2051"}` | Current status, route and revision |
| propose_change | `{"ref":"WT-2051","revision":1,"action":"hold","reason":"Check the replacement seal","idem":"seal-2051-1"}` | A pending request with an ID |
| request_status | `{"request_id":"<id from proposal>"}` | Current state and event history |

Refresh the desk and decide the new request. Read its status and the shipment again. Only **applied** means the register changed. The example assumes a fresh demo. Always use the revision returned by the first call.

## How a decision commits

```mermaid
sequenceDiagram
    participant A as MCP client
    participant B as Saltzer bridge
    participant S as Approval service
    participant D as Dispatcher
    participant R as SQLite
    A->>B: Propose change with shipment revision
    B->>S: Agent key and typed proposal
    S->>R: Save pending request and event
    S-->>B: Request ID
    D->>S: Review ID and approve or reject
    S->>R: Check expiry and revision under write lock
    R-->>S: Commit status, decision and events together
    A->>B: Check request ID
    B->>S: Read outcome
    S-->>B: State and timeline
```

- A shipment can move from clear to held or from held to clear. The agent has no decision tool and its credential cannot call the decision endpoint.
- Use a fresh idempotency key per intent. Identical retries return the same request. A different payload under that key returns HTTP 409.
- Proposals expire after 30 minutes. The next register operation evaluates expiry under the same lock as the decision. A successful change invalidates competing proposals.
- Repeating a decision returns the existing final outcome. An event write failure rolls back the shipment update. These guarantees cover the local database only.

## Persistent local register

In a trusted terminal, generate independent secrets and create a shipment once. Store the keys securely if you want to reuse them across restarts.

```sh
umask 077
export SALTZER_AGENT="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
export SALTZER_REVIEWER="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
python -m saltzer --add WT-100 'Newark to Cleveland'
python -m saltzer
```

Open http://127.0.0.1:8765 and enter the reviewer key. Keep the reviewer terminal separate from your MCP host. The default database is `.saltzer/register.db`. Use the same `--db PATH` for initialization and serving if changing it.

## Verification

Stop the desk first. The integration test starts its own service, launches a real stdio MCP subprocess, discovers tools and verifies the resulting shipment state through the client.

```sh
python -m unittest discover -s tests -v
python -m pip install playwright
python -m playwright install chromium
python checks/browser.py
```

See [security boundaries](SECURITY.md) before connecting any agent. The design follows the [MCP guidance on human review](https://modelcontextprotocol.io/specification/2026-07-28/server/tools). The name honors Jerome Saltzer's work with Michael Schroeder on [computer protection](https://www.mit.edu/~Saltzer/publications/protection/).
