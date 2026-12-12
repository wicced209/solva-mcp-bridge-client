#!/usr/bin/env node
/**
 * Example client for the SOLVA Agent API industry-MCP compatibility bridge.
 *
 * CRSMCPAI (Context Reasoning System / Module Context Protocol Artificial
 * Intelligence) has its own protocol, the Module Context Protocol, which is
 * private. The endpoint used here, POST /mcp, is a compatibility bridge
 * only: it exists so clients speaking the industry Model Context Protocol
 * can reach a published set of tools. This file is an example, not a
 * production client.
 *
 * No dependencies; uses the global fetch in Node.js 18+. No API key exists
 * for the bridge and none is sent. Paid tools use x402: an unpaid call
 * returns a payment challenge and is not charged; a payer signs that
 * challenge with their own wallet tooling and retries with an X-PAYMENT
 * (x402 v1) or PAYMENT-SIGNATURE (x402 v2) header. Signing is deliberately
 * out of scope here -- see signPaymentFromEnv.
 */

export const DEFAULT_BRIDGE_URL = "https://jesse-ai.onrender.com/mcp";
export const PROTOCOL_VERSION = "2025-03-26";

export class BridgeError extends Error {}

/** A paid tool was called without payment. Nothing was charged. */
export class PaymentRequired extends BridgeError {
  constructor(challengeV1, challengeV2) {
    super(
      "Payment required: this is the x402 challenge for the tool. " +
        "You have not been charged.",
    );
    this.challengeV1 = challengeV1 ?? null;
    this.challengeV2 = challengeV2 ?? null;
  }
}

/** Decode the base64 x402 v2 challenge carried in the bridge response. */
export function decodePaymentRequiredHeader(value) {
  if (!value) return null;
  try {
    return JSON.parse(Buffer.from(value, "base64").toString("utf-8"));
  } catch {
    return null;
  }
}

async function fetchTransport(url, payload, headers) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...headers },
    body: JSON.stringify(payload),
  });
  const text = await response.text();
  let body;
  try {
    body = JSON.parse(text);
  } catch {
    body = { error: { message: text } };
  }
  return { status: response.status, headers: response.headers, body };
}

export class McpBridgeClient {
  /**
   * @param {object} [options]
   * @param {string} [options.url] Bridge URL; defaults to the
   *   MCP_BRIDGE_URL environment variable, then the public bridge.
   * @param {Function} [options.transport] Injectable transport for tests:
   *   (url, payload, headers) => Promise<{status, headers, body}>.
   */
  constructor(options = {}) {
    // Configuration comes from the environment, never from source.
    this.url =
      options.url || process.env.MCP_BRIDGE_URL || DEFAULT_BRIDGE_URL;
    this.transport = options.transport || fetchTransport;
    this.nextId = 0;
  }

  async rpc(method, params, headers = {}) {
    this.nextId += 1;
    const payload = {
      jsonrpc: "2.0",
      id: this.nextId,
      method,
      params,
    };
    const { status, body } = await this.transport(this.url, payload, headers);
    if (!body || typeof body !== "object") {
      throw new BridgeError(
        `Bridge returned a non-JSON response (HTTP ${status}).`,
      );
    }
    if ("error" in body) {
      throw new BridgeError(
        `Bridge error (HTTP ${status}): ${JSON.stringify(body.error)}`,
      );
    }
    if (!("result" in body)) {
      throw new BridgeError(
        `Bridge response had no result (HTTP ${status}): ${JSON.stringify(body)}`,
      );
    }
    return body.result;
  }

  /** Handshake: returns protocol version, server info, and instructions. */
  async initialize() {
    return this.rpc("initialize", {
      protocolVersion: PROTOCOL_VERSION,
      capabilities: {},
      clientInfo: { name: "mcp-bridge-client-example", version: "0.1.0" },
    });
  }

  /** Return the tool list exactly as the bridge publishes it. */
  async listTools() {
    const result = await this.rpc("tools/list", {});
    return result.tools ?? [];
  }

  /**
   * Call one tool. Free tools return their result object. A paid tool
   * called without a signed payment throws PaymentRequired carrying the
   * x402 challenge; the call was validated first and nothing was charged.
   * `paymentHeader` is an optional [headerName, value] pair produced by
   * the caller's own x402 signer, e.g. ["X-PAYMENT", "..."] for v1 or
   * ["PAYMENT-SIGNATURE", "..."] for v2.
   */
  async callTool(name, args = {}, paymentHeader = null) {
    const headers = paymentHeader
      ? { [paymentHeader[0]]: paymentHeader[1] }
      : {};
    const result = await this.rpc(
      "tools/call",
      { name, arguments: args },
      headers,
    );
    const structured = result.structuredContent ?? {};
    if (structured.status === 402) {
      throw new PaymentRequired(
        structured.result ?? null,
        decodePaymentRequiredHeader(structured.payment_required_header),
      );
    }
    if (result.isError) {
      throw new BridgeError(
        `Tool ${JSON.stringify(name)} returned an error: ${JSON.stringify(result)}`,
      );
    }
    return result;
  }
}

/**
 * Env-only payer pattern -- intentionally not implemented.
 *
 * A real payer reads their wallet credential from an environment variable
 * (for example X402_PAYER_PRIVATE_KEY) at runtime, signs the x402
 * challenge with their own audited x402 library, and returns the header
 * pair for callTool. Credentials must never be hard-coded, committed,
 * pasted into issues, or sent anywhere except as a signed payment header
 * to the bridge. This example ships no signer, no key handling, and no
 * spending logic, so it cannot spend anything.
 */
export function signPaymentFromEnv(_challenge) {
  throw new Error(
    "Bring your own x402 signer; read any payer credential from the " +
      "environment at runtime and never commit it.",
  );
}

function summarizeTool(tool) {
  const meta = tool?._meta?.solva ?? {};
  return { name: tool?.name, paid: Boolean(meta.paid), price: meta.price ?? null };
}

async function main(argv) {
  const action = argv[2];
  const client = new McpBridgeClient();
  if (action === "initialize") {
    console.log(JSON.stringify(await client.initialize(), null, 2));
  } else if (action === "list") {
    const tools = await client.listTools();
    console.log(
      JSON.stringify({ count: tools.length, tools: tools.map(summarizeTool) }, null, 2),
    );
  } else if (action === "free") {
    const result = await client.callTool("ledger_status", {});
    console.log(JSON.stringify(result.structuredContent ?? result, null, 2));
  } else if (action === "unpaid-paid") {
    try {
      await client.callTool("seal_record", { data: { example: "hello" } });
    } catch (error) {
      if (error instanceof PaymentRequired) {
        console.log(
          JSON.stringify(
            {
              payment_required: true,
              charged: false,
              challenge_v1: error.challengeV1,
              challenge_v2: error.challengeV2,
            },
            null,
            2,
          ),
        );
        return;
      }
      throw error;
    }
    console.error("Unexpected: paid tool returned without a payment challenge.");
    process.exitCode = 1;
  } else {
    console.error(
      "Usage: node mcp_bridge_client.mjs <initialize|list|free|unpaid-paid>\n" +
        "Example client for the industry-MCP compatibility bridge. " +
        "CRSMCPAI's own Module Context Protocol is private; this bridge " +
        "is a compatibility surface only.",
    );
    process.exitCode = 2;
  }
}

if (import.meta.url === `file://${process.argv[1]}`) {
  main(process.argv).catch((error) => {
    console.error(error.message);
    process.exitCode = 1;
  });
}
