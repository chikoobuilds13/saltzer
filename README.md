# Saltzer

**An MCP agent can request a shipment hold. Only a dispatcher can apply it.**

A seal number on a freight document differs from the pickup record. The agent proposes a hold on WT-2048. The dispatcher checks the evidence, sees the exact transition from clear to held and decides. A second approval against the old shipment revision becomes stale.

Saltzer is a local reference implementation for a single dispatch team. It writes to a SQLite shipment register. All demo shipments are fictional. No carrier system, hosted model or paid API is needed.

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
