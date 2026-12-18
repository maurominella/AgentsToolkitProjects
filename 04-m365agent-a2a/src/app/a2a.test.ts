import assert from "node:assert/strict";
import { after, before, describe, test } from "node:test";
import { AzureCliCredential, getBearerTokenProvider } from "@azure/identity";
import { startTestAgent } from "../../a2a-test-agent/server";
import { askA2AAgent, createA2AClient } from "./a2a";

describe("A2A agent with static bearer token", () => {
  let agent: Awaited<ReturnType<typeof startTestAgent>>;

  before(async () => {
    agent = await startTestAgent({ port: 0, auth: { mode: "static", token: "test-token" }, chunkDelayMs: 1 });
  });
  after(() => agent.close());

  test("streams the reply in several chunks and reports progress", async () => {
    const client = await createA2AClient(agent.url, async () => "test-token");
    const chunks: string[] = [];
    const statuses: string[] = [];

    const reply = await askA2AAgent(client, {
      text: "ping",
      onStatus: (text) => {
        statuses.push(text);
      },
      onChunk: (chunk) => {
        chunks.push(chunk);
      },
    });

    assert.ok(chunks.length > 5, `expected many chunks, got ${chunks.length}`);
    assert.equal(chunks.join(""), reply.text);
    assert.match(reply.text, /^Hello static-token client! .*"ping"/);
    assert.deepEqual(statuses, ["The A2A test agent is preparing the answer..."]);
    assert.ok(reply.contextId);

    const followUp = await askA2AAgent(client, { text: "again", contextId: reply.contextId, onChunk: () => {} });
    assert.equal(followUp.contextId, reply.contextId);
  });

  test("returns the complete reply without streaming", async () => {
    const client = await createA2AClient(agent.url, async () => "test-token");
    const reply = await askA2AAgent(client, { text: "group chat" });
    assert.match(reply.text, /^Hello static-token client! .*"group chat".*one word at a time\.$/);
  });

  test("rejects a wrong token", async () => {
    const client = await createA2AClient(agent.url, async () => "wrong-token");
    await assert.rejects(askA2AAgent(client, { text: "ping", onChunk: () => {} }), /401.*Invalid bearer token/);
    await assert.rejects(askA2AAgent(client, { text: "ping" }), /401.*Invalid bearer token/);
  });
});

// Needs `az login` in the app registration's tenant; set A2A_ENTRA_TENANT_ID and A2A_ENTRA_APP_ID to run it.
const tenantId = process.env.A2A_ENTRA_TENANT_ID;
const appId = process.env.A2A_ENTRA_APP_ID;

describe("A2A agent with Entra ID token", { skip: !tenantId || !appId }, () => {
  let agent: Awaited<ReturnType<typeof startTestAgent>>;

  before(async () => {
    agent = await startTestAgent({ port: 0, auth: { mode: "entra", tenantId: tenantId!, appId: appId! }, chunkDelayMs: 1 });
  });
  after(() => agent.close());

  test("accepts the az login token and rejects a non-Entra token", async () => {
    const getToken = getBearerTokenProvider(new AzureCliCredential(), `api://${appId}/.default`);
    const client = await createA2AClient(agent.url, getToken);
    const reply = await askA2AAgent(client, { text: "ping", onChunk: () => {} });
    assert.match(reply.text, /^Hello (?!static-token client).+! .*"ping"/);

    const forged = await createA2AClient(agent.url, async () => "test-token");
    await assert.rejects(askA2AAgent(forged, { text: "ping" }), /401.*Invalid Entra ID token/);
  });
});
