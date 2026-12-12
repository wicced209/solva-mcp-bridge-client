#!/usr/bin/env python3
"""Opt-in live proof against the public compatibility bridge. Spends nothing.

Runs initialize, tools/list, one free tool call, and one unpaid paid tool
call, and asserts the unpaid call returns an x402 payment challenge instead
of a result. No payment is signed and nothing is charged. The printed
summary redacts the pay-to address from the challenge.

Usage:  LIVE_BRIDGE_PROOF=1 python3 tests/live_unpaid_proof.py
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "examples" / "python")
)

from mcp_bridge_client import McpBridgeClient, PaymentRequired  # noqa: E402


def main() -> int:
    if os.environ.get("LIVE_BRIDGE_PROOF") != "1":
        print("Set LIVE_BRIDGE_PROOF=1 to run the live proof (spends nothing).")
        return 2

    client = McpBridgeClient()

    init = client.initialize()
    assert init.get("serverInfo", {}).get("name"), "initialize: no serverInfo"

    tools = client.list_tools()
    assert tools, "tools/list: empty"
    free = [t for t in tools if not (t.get("_meta") or {}).get("solva", {}).get("paid")]
    paid = [t for t in tools if (t.get("_meta") or {}).get("solva", {}).get("paid")]
    assert free and paid, "tools/list: expected both free and paid tools"

    free_result = client.call_tool("ledger_status", {})
    assert free_result.get("structuredContent", {}).get("status") == 200, (
        "free tool ledger_status did not return status 200"
    )

    try:
        client.call_tool("seal_record", {"data": {"example": "hello"}})
    except PaymentRequired as required:
        v1 = required.challenge_v1 or {}
        v2 = required.challenge_v2 or {}
        assert v1.get("x402Version") == 1 and v1.get("accepts"), "no v1 challenge"
        assert v2.get("x402Version") == 2 and v2.get("accepts"), "no v2 challenge"
        accepts = v1["accepts"][0]
        summary = {
            "bridge_url": client.url,
            "server_name": init["serverInfo"].get("name"),
            "protocol_version": init.get("protocolVersion"),
            "tools_total": len(tools),
            "tools_free": len(free),
            "tools_paid": len(paid),
            "free_tool": "ledger_status",
            "free_tool_status": 200,
            "unpaid_paid_tool": "seal_record",
            "unpaid_result": "payment_required",
            "charged": False,
            "challenge_v1_version": v1.get("x402Version"),
            "challenge_v2_version": v2.get("x402Version"),
            "challenge_network": accepts.get("network"),
            "challenge_amount_atomic": accepts.get("maxAmountRequired"),
            "challenge_pay_to": "redacted-in-summary; read it from the live challenge",
        }
        print(json.dumps(summary, indent=2))
        return 0

    print("FAIL: unpaid paid tool returned a result instead of a challenge.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
