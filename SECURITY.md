# Security boundaries

Use on a trusted local machine with synthetic or non-sensitive data. Keep port 8765 on loopback. The HTTP service is an internal adapter. The MCP transport is stdio.

The service uses two role keys. An agent can read any known shipment and request ID, and submit proposals. The reviewer can list and decide requests. Roles identify credentials, not individual people. The bridge must never inherit the reviewer key. Granting an agent unrestricted shell access, browser control, database access or access to server output defeats this separation. Isolate untrusted agents in a separate OS account or sandbox with only the necessary connection and agent key.

The demo prints both secrets for local evaluation. The UI removes the fragment from the address bar and holds its key in memory. Lock the desk after review. Treat every agent reason as untrusted text. Independently verify the shipment and its evidence. The application does not validate the truth of a reason.

The history records proposals and final transitions. Database administrators can alter it. Invalid calls and rejected authentication attempts are not included. Storage is unencrypted. The local inbox reads the full history. Restrict filesystem permissions and keep databases and keys out of Git.

Before multi-user or internet deployment, add named identities with scoped access and rotation, TLS, tenant isolation, rate and payload limits, paginated queries, independent audit storage, monitoring, backups and an independent security review. For external carrier writes, add a transactional outbox, downstream idempotency and reconciliation. Do not use this release for live dispatch or safety decisions.
