

## Endpoint pointers (updated 2026-12-12)

- **Primary (AWS):** https://18-225-79-249.sslip.io
- MCP bridge: https://18-225-79-249.sslip.io/mcp
- Health: https://18-225-79-249.sslip.io/health
- **Backup (Render):** https://jesse-ai.onrender.com
- Backup MCP bridge: https://jesse-ai.onrender.com/mcp

Use the AWS primary endpoint first; fall back to the Render backup only if AWS is unreachable. Machine-readable pointers are in `endpoints.json`, and the MCP registry entry is `server.json` (v1.0.1).
# MCP Bridge Client Example

Example clients, in Python and JavaScript, for the SOLVA Agent API
industry-MCP compatibility bridge at `POST https://jesse-ai.onrender.com/mcp`.

**Naming, stated plainly:** CRSMCPAI stands for Context Reasoning System /
Module Context Protocol Artificial Intelligence. CRSMCPAI's own protocol is
the **Module Context Protocol**, and it is private. The endpoint these
examples call is a **compatibility bridge only** — it exists so clients
speaking the industry Model Context Protocol can reach a published set of
tools. Nothing in this repository is, exposes, or grants access to the
Module Context Protocol itself.

## What the examples show

Both clients do the same four things, with no dependencies and no API key
(no API key exists for the bridge; the payment is the credential for paid
tools):

1. `initialize` — the JSON-RPC handshake; returns the protocol version,
   server info, and the bridge's own instructions text.
2. `tools/list` — the published tool list. Each tool carries a
   `_meta.solva` block stating whether it is paid and, if so, its price.
3. `tools/call` on a free tool (`ledger_status`) — returns real data.
4. `tools/call` on a paid tool (`seal_record`) **without payment** — the
   bridge validates the call first, then returns an x402 payment challenge
   instead of a result. Nothing is charged. The clients surface this as a
   `PaymentRequired` exception/error carrying both challenge forms: the
   x402 v1 challenge in the response body and the x402 v2 challenge decoded
   from the response's `payment_required_header` field. The bridge speaks
   both x402 versions; a payer uses whichever their signer speaks and
   retries the same call with an `X-PAYMENT` (v1) or `PAYMENT-SIGNATURE`
   (v2) header.

Verified against the live bridge on 2026-12-11: 40 tools listed (7 free,
33 paid), the free call returned status 200, and the unpaid paid call
returned the dual-version challenge described above. See
`LIVE_PROOF.json` for that dated, redacted summary and
`tests/live_unpaid_proof.py` to re-run it. Tool counts and prices can
change; `tools/list` and the challenge are the source of truth, not this
README. Service discovery for the wider API is at
`https://jesse-ai.onrender.com/openapi.json`.

Plainly stated: as of 2026-12-11, zero payments have settled through the
paid services. The payment machinery is live and challenges are issued as
shown here, but no payer has completed a paid call yet.

## Run it

Python 3.9+, standard library only:

```sh
python3 examples/python/mcp_bridge_client.py initialize
python3 examples/python/mcp_bridge_client.py list
python3 examples/python/mcp_bridge_client.py free
python3 examples/python/mcp_bridge_client.py unpaid-paid
```

Node.js 18+ (for global `fetch`), no packages to install:

```sh
node examples/javascript/mcp_bridge_client.mjs initialize
node examples/javascript/mcp_bridge_client.mjs list
node examples/javascript/mcp_bridge_client.mjs free
node examples/javascript/mcp_bridge_client.mjs unpaid-paid
```

The bridge URL can be overridden with the `MCP_BRIDGE_URL` environment
variable. See `.env.example`.

## Paying for a tool (bring your own signer)

These examples deliberately ship **no signer, no key handling, and no
spending logic**, so they cannot spend anything. The env-only payer pattern
is stubbed as `sign_payment_from_env` (Python) / `signPaymentFromEnv`
(JavaScript): a real payer reads their wallet credential from an
environment variable such as `X402_PAYER_PRIVATE_KEY` at runtime, signs the
challenge with their own audited x402 library, and passes the resulting
header pair to `call_tool` / `callTool`. Never hard-code or commit a
credential, and never send one anywhere except as a signed payment header
to the bridge. See `SECURITY.md`.

## Tests

Mock-transport tests, no network and no keys:

```sh
python3 -m unittest discover -s tests -p 'test_*.py'
node --test tests/test_javascript_client.mjs
```

Opt-in live proof (spends nothing; asserts the unpaid challenge):

```sh
LIVE_BRIDGE_PROOF=1 python3 tests/live_unpaid_proof.py
```

## Honest limits

- This is an **example, not a production client**. It has no retries, no
  timeouts beyond a fixed Python transport timeout, no session management,
  no streaming, no pagination handling, and minimal error taxonomy. Do not
  build a product on it without doing that work yourself.
- The bridge is a **compatibility surface only**. CRSMCPAI's own Module
  Context Protocol is private and is not described, implemented, or
  licensed by this repository.
- No setup is claimed beyond what is proven above: the four calls, against
  the public bridge, on the date stated. Paid-call settlement is **not**
  demonstrated here, because the examples cannot pay and, as stated above,
  no payment has settled yet.
- Prices, tool names, and counts are read from the live bridge at runtime;
  anything printed in this README is a dated snapshot.

## License and scope

Apache-2.0; see `LICENSE` and `NOTICE`. The license covers only the files
in this repository. It grants no rights to CRSMCPAI, Jesse AI, the SOLVA
service, the Module Context Protocol, or any server-side system, and no
trademark rights: SOLVA is a reserved trademark of Jesse Armando Martinez
Junior. Copyright 2026 Jesse Armando Martinez Junior.
