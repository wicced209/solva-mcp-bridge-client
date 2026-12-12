#!/usr/bin/env python3
"""Example client for the SOLVA Agent API industry-MCP compatibility bridge.

CRSMCPAI (Context Reasoning System / Module Context Protocol Artificial
Intelligence) has its own protocol, the Module Context Protocol, which is
private. The endpoint used here, POST /mcp, is a compatibility bridge only:
it exists so clients speaking the industry Model Context Protocol can reach
a published set of tools. This file is an example, not a production client.

Standard library only. No API key exists for the bridge and none is sent.
Paid tools use x402: an unpaid call returns a payment challenge and is not
charged; a payer signs that challenge with their own wallet tooling and
retries with an X-PAYMENT (x402 v1) or PAYMENT-SIGNATURE (x402 v2) header.
Signing is deliberately out of scope here -- see ``sign_payment_from_env``.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any, Callable, Optional

DEFAULT_BRIDGE_URL = "https://jesse-ai.onrender.com/mcp"
PROTOCOL_VERSION = "2025-03-26"

# A transport takes (url, payload_dict, headers_dict) and returns
# (http_status, response_headers_dict, parsed_json_dict). Tests inject a
# mock transport; the default transport uses urllib.
Transport = Callable[[str, dict, dict], "tuple[int, dict, dict]"]


class BridgeError(RuntimeError):
    """The bridge returned a JSON-RPC error or an unusable response."""


class PaymentRequired(BridgeError):
    """A paid tool was called without payment. Nothing was charged.

    ``challenge_v1`` is the x402 v1 challenge object from the response body.
    ``challenge_v2`` is the decoded x402 v2 challenge, when the bridge
    supplied one in ``payment_required_header``. Both describe the same
    price; a payer uses whichever version their x402 signer speaks.
    """

    def __init__(self, challenge_v1: Optional[dict], challenge_v2: Optional[dict]):
        super().__init__(
            "Payment required: this is the x402 challenge for the tool. "
            "You have not been charged."
        )
        self.challenge_v1 = challenge_v1
        self.challenge_v2 = challenge_v2


def _urllib_transport(url: str, payload: dict, headers: dict) -> tuple[int, dict, dict]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, dict(response.headers), json.loads(response.read())
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", "replace")
        try:
            parsed = json.loads(body)
        except json.JSONDecodeError:
            parsed = {"error": {"message": body}}
        return error.code, dict(error.headers), parsed


def decode_payment_required_header(value: Optional[str]) -> Optional[dict]:
    """Decode the base64 x402 v2 challenge carried in the bridge response."""
    if not value:
        return None
    try:
        return json.loads(base64.b64decode(value).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None


class McpBridgeClient:
    """Minimal JSON-RPC client for the compatibility bridge (example only)."""

    def __init__(
        self,
        url: Optional[str] = None,
        transport: Optional[Transport] = None,
    ) -> None:
        # Configuration comes from the environment, never from source.
        self.url = url or os.environ.get("MCP_BRIDGE_URL") or DEFAULT_BRIDGE_URL
        self._transport = transport or _urllib_transport
        self._next_id = 0

    def _rpc(self, method: str, params: dict, headers: Optional[dict] = None) -> dict:
        self._next_id += 1
        payload = {
            "jsonrpc": "2.0",
            "id": self._next_id,
            "method": method,
            "params": params,
        }
        status, _response_headers, body = self._transport(
            self.url, payload, headers or {}
        )
        if not isinstance(body, dict):
            raise BridgeError(f"Bridge returned a non-JSON response (HTTP {status}).")
        if "error" in body:
            raise BridgeError(f"Bridge error (HTTP {status}): {body['error']}")
        if "result" not in body:
            raise BridgeError(f"Bridge response had no result (HTTP {status}): {body}")
        return body["result"]

    def initialize(self) -> dict:
        """Handshake: returns protocol version, server info, and instructions."""
        return self._rpc(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "mcp-bridge-client-example", "version": "0.1.0"},
            },
        )

    def list_tools(self) -> list:
        """Return the tool list exactly as the bridge publishes it."""
        return self._rpc("tools/list", {}).get("tools", [])

    def call_tool(
        self,
        name: str,
        arguments: Optional[dict] = None,
        payment_header: Optional[tuple[str, str]] = None,
    ) -> dict:
        """Call one tool.

        Free tools return their result dict. A paid tool called without a
        signed payment raises :class:`PaymentRequired` carrying the x402
        challenge; the call was validated first and nothing was charged.
        ``payment_header`` is an optional (header_name, value) pair produced
        by the caller's own x402 signer, e.g. ("X-PAYMENT", "...") for v1
        or ("PAYMENT-SIGNATURE", "...") for v2.
        """
        headers = dict([payment_header]) if payment_header else None
        result = self._rpc(
            "tools/call",
            {"name": name, "arguments": arguments or {}},
            headers=headers,
        )
        structured = result.get("structuredContent") or {}
        if structured.get("status") == 402:
            raise PaymentRequired(
                challenge_v1=structured.get("result"),
                challenge_v2=decode_payment_required_header(
                    structured.get("payment_required_header")
                ),
            )
        if result.get("isError"):
            raise BridgeError(f"Tool {name!r} returned an error: {result}")
        return result


def sign_payment_from_env(challenge: dict) -> tuple[str, str]:
    """Env-only payer pattern -- intentionally not implemented.

    A real payer reads their wallet credential from an environment variable
    (for example ``X402_PAYER_PRIVATE_KEY``) at runtime, signs the x402
    challenge with their own audited x402 library, and returns the header
    pair for :meth:`McpBridgeClient.call_tool`. Credentials must never be
    hard-coded, committed, pasted into issues, or sent anywhere except as a
    signed payment header to the bridge. This example ships no signer, no
    key handling, and no spending logic, so it cannot spend anything.
    """
    raise NotImplementedError(
        "Bring your own x402 signer; read any payer credential from the "
        "environment at runtime and never commit it."
    )


def _summarize_tool(tool: dict) -> dict:
    meta = (tool.get("_meta") or {}).get("solva") or {}
    return {
        "name": tool.get("name"),
        "paid": bool(meta.get("paid")),
        "price": meta.get("price"),
    }


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Example client for the industry-MCP compatibility bridge. "
            "CRSMCPAI's own Module Context Protocol is private; this bridge "
            "is a compatibility surface only."
        )
    )
    parser.add_argument(
        "action",
        choices=["initialize", "list", "free", "unpaid-paid"],
        help="initialize, list tools, call a free tool, or show an unpaid "
        "paid tool's x402 challenge (nothing is charged).",
    )
    args = parser.parse_args(argv)
    client = McpBridgeClient()

    if args.action == "initialize":
        print(json.dumps(client.initialize(), indent=2))
    elif args.action == "list":
        tools = client.list_tools()
        print(json.dumps({"count": len(tools),
                          "tools": [_summarize_tool(t) for t in tools]}, indent=2))
    elif args.action == "free":
        result = client.call_tool("ledger_status", {})
        print(json.dumps(result.get("structuredContent", result), indent=2))
    elif args.action == "unpaid-paid":
        try:
            client.call_tool("seal_record", {"data": {"example": "hello"}})
        except PaymentRequired as required:
            print(json.dumps({
                "payment_required": True,
                "charged": False,
                "challenge_v1": required.challenge_v1,
                "challenge_v2": required.challenge_v2,
            }, indent=2))
            return 0
        print("Unexpected: paid tool returned without a payment challenge.",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
