"""Mock-transport tests for the Python example client. No network, no keys."""

import base64
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "examples" / "python")
)

from mcp_bridge_client import (  # noqa: E402
    BridgeError,
    McpBridgeClient,
    PaymentRequired,
    decode_payment_required_header,
    sign_payment_from_env,
)

CHALLENGE_V1 = {
    "x402Version": 1,
    "error": "payment required",
    "accepts": [
        {
            "scheme": "exact",
            "network": "base",
            "maxAmountRequired": "20000",
            "resource": "https://example.invalid/agent/ledger/seal",
            "payTo": "0x0000000000000000000000000000000000000000",
            "asset": "0x0000000000000000000000000000000000000001",
        }
    ],
}
CHALLENGE_V2 = {
    "x402Version": 2,
    "error": "payment required",
    "accepts": [{"scheme": "exact", "network": "eip155:8453", "amount": "20000"}],
}
V2_HEADER = base64.b64encode(json.dumps(CHALLENGE_V2).encode()).decode()


def mock_transport(url, payload, headers):
    method = payload["method"]
    if method == "initialize":
        result = {
            "protocolVersion": "2025-03-26",
            "serverInfo": {"name": "solva-agent-api-mcp-bridge", "version": "1.0.0"},
            "instructions": "Compatibility bridge only.",
        }
    elif method == "tools/list":
        result = {
            "tools": [
                {"name": "ledger_status", "_meta": {"solva": {"paid": False}}},
                {
                    "name": "seal_record",
                    "_meta": {"solva": {"paid": True, "price": "$0.02"}},
                },
            ]
        }
    elif method == "tools/call" and payload["params"]["name"] == "ledger_status":
        result = {
            "content": [{"type": "text", "text": "{}"}],
            "structuredContent": {"status": 200, "result": {"chain_valid": True}},
            "isError": False,
        }
    elif method == "tools/call" and payload["params"]["name"] == "seal_record":
        if headers:
            result = {
                "structuredContent": {"status": 200, "result": {"sealed": True}},
                "isError": False,
            }
        else:
            # The live bridge answers an unpaid paid call with HTTP 200 and
            # a JSON-RPC result whose structuredContent.status is 402.
            result = {
                "content": [{"type": "text", "text": "Payment required."}],
                "structuredContent": {
                    "status": 402,
                    "result": CHALLENGE_V1,
                    "payment_required_header": V2_HEADER,
                },
                "isError": True,
            }
    else:  # pragma: no cover - guards against client drift
        raise AssertionError(f"unexpected method {method}")
    return 200, {}, {"jsonrpc": "2.0", "id": payload["id"], "result": result}


class PythonClientTests(unittest.TestCase):
    def setUp(self):
        self.client = McpBridgeClient(
            url="https://example.invalid/mcp", transport=mock_transport
        )

    def test_initialize(self):
        result = self.client.initialize()
        self.assertEqual(result["protocolVersion"], "2025-03-26")
        self.assertEqual(result["serverInfo"]["name"], "solva-agent-api-mcp-bridge")

    def test_list_tools(self):
        tools = self.client.list_tools()
        self.assertEqual([t["name"] for t in tools], ["ledger_status", "seal_record"])

    def test_free_tool_call(self):
        result = self.client.call_tool("ledger_status", {})
        self.assertEqual(result["structuredContent"]["status"], 200)
        self.assertTrue(result["structuredContent"]["result"]["chain_valid"])

    def test_unpaid_paid_tool_raises_payment_required(self):
        with self.assertRaises(PaymentRequired) as caught:
            self.client.call_tool("seal_record", {"data": {"example": "hello"}})
        self.assertEqual(caught.exception.challenge_v1, CHALLENGE_V1)
        self.assertEqual(caught.exception.challenge_v2, CHALLENGE_V2)

    def test_payment_header_is_forwarded(self):
        result = self.client.call_tool(
            "seal_record",
            {"data": {"example": "hello"}},
            payment_header=("X-PAYMENT", "signed-by-callers-own-signer"),
        )
        self.assertEqual(result["structuredContent"]["status"], 200)

    def test_jsonrpc_error_raises_bridge_error(self):
        def error_transport(url, payload, headers):
            return 200, {}, {
                "jsonrpc": "2.0",
                "id": payload["id"],
                "error": {"code": -32601, "message": "method not found"},
            }

        client = McpBridgeClient(url="https://example.invalid/mcp",
                                 transport=error_transport)
        with self.assertRaises(BridgeError):
            client.list_tools()

    def test_decode_bad_header_returns_none(self):
        self.assertIsNone(decode_payment_required_header("not-base64-json!!"))
        self.assertIsNone(decode_payment_required_header(None))

    def test_signer_is_not_implemented(self):
        with self.assertRaises(NotImplementedError):
            sign_payment_from_env(CHALLENGE_V1)


if __name__ == "__main__":
    unittest.main()
