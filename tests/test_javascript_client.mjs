// Mock-transport tests for the JavaScript example client. No network, no keys.
import assert from "node:assert/strict";
import test from "node:test";

import {
  BridgeError,
  McpBridgeClient,
  PaymentRequired,
  decodePaymentRequiredHeader,
  signPaymentFromEnv,
} from "../examples/javascript/mcp_bridge_client.mjs";

const CHALLENGE_V1 = {
  x402Version: 1,
  error: "payment required",
  accepts: [
    {
      scheme: "exact",
      network: "base",
      maxAmountRequired: "20000",
      resource: "https://example.invalid/agent/ledger/seal",
      payTo: "0x0000000000000000000000000000000000000000",
      asset: "0x0000000000000000000000000000000000000001",
    },
  ],
};
const CHALLENGE_V2 = {
  x402Version: 2,
  error: "payment required",
  accepts: [{ scheme: "exact", network: "eip155:8453", amount: "20000" }],
};
const V2_HEADER = Buffer.from(JSON.stringify(CHALLENGE_V2)).toString("base64");

async function mockTransport(url, payload, headers) {
  let result;
  if (payload.method === "initialize") {
    result = {
      protocolVersion: "2025-03-26",
      serverInfo: { name: "solva-agent-api-mcp-bridge", version: "1.0.0" },
      instructions: "Compatibility bridge only.",
    };
  } else if (payload.method === "tools/list") {
    result = {
      tools: [
        { name: "ledger_status", _meta: { solva: { paid: false } } },
        { name: "seal_record", _meta: { solva: { paid: true, price: "$0.02" } } },
      ],
    };
  } else if (payload.method === "tools/call" && payload.params.name === "ledger_status") {
    result = {
      content: [{ type: "text", text: "{}" }],
      structuredContent: { status: 200, result: { chain_valid: true } },
      isError: false,
    };
  } else if (payload.method === "tools/call" && payload.params.name === "seal_record") {
    result =
      Object.keys(headers).length > 0
        ? { structuredContent: { status: 200, result: { sealed: true } }, isError: false }
        : {
            // The live bridge answers an unpaid paid call with HTTP 200 and
            // a JSON-RPC result whose structuredContent.status is 402.
            content: [{ type: "text", text: "Payment required." }],
            structuredContent: {
              status: 402,
              result: CHALLENGE_V1,
              payment_required_header: V2_HEADER,
            },
            isError: true,
          };
  } else {
    throw new Error(`unexpected method ${payload.method}`);
  }
  return { status: 200, headers: {}, body: { jsonrpc: "2.0", id: payload.id, result } };
}

function makeClient() {
  return new McpBridgeClient({
    url: "https://example.invalid/mcp",
    transport: mockTransport,
  });
}

test("initialize", async () => {
  const result = await makeClient().initialize();
  assert.equal(result.protocolVersion, "2025-03-26");
  assert.equal(result.serverInfo.name, "solva-agent-api-mcp-bridge");
});

test("list tools", async () => {
  const tools = await makeClient().listTools();
  assert.deepEqual(tools.map((t) => t.name), ["ledger_status", "seal_record"]);
});

test("free tool call", async () => {
  const result = await makeClient().callTool("ledger_status", {});
  assert.equal(result.structuredContent.status, 200);
  assert.equal(result.structuredContent.result.chain_valid, true);
});

test("unpaid paid tool throws PaymentRequired with both challenges", async () => {
  await assert.rejects(
    () => makeClient().callTool("seal_record", { data: { example: "hello" } }),
    (error) => {
      assert.ok(error instanceof PaymentRequired);
      assert.deepEqual(error.challengeV1, CHALLENGE_V1);
      assert.deepEqual(error.challengeV2, CHALLENGE_V2);
      return true;
    },
  );
});

test("payment header is forwarded", async () => {
  const result = await makeClient().callTool(
    "seal_record",
    { data: { example: "hello" } },
    ["PAYMENT-SIGNATURE", "signed-by-callers-own-signer"],
  );
  assert.equal(result.structuredContent.status, 200);
});

test("JSON-RPC error throws BridgeError", async () => {
  const client = new McpBridgeClient({
    url: "https://example.invalid/mcp",
    transport: async (url, payload) => ({
      status: 200,
      headers: {},
      body: {
        jsonrpc: "2.0",
        id: payload.id,
        error: { code: -32601, message: "method not found" },
      },
    }),
  });
  await assert.rejects(() => client.listTools(), BridgeError);
});

test("decode bad header returns null", () => {
  assert.equal(decodePaymentRequiredHeader("not-base64-json!!"), null);
  assert.equal(decodePaymentRequiredHeader(null), null);
});

test("signer is not implemented", () => {
  assert.throws(() => signPaymentFromEnv(CHALLENGE_V1), /Bring your own x402 signer/);
});
