import { randomUUID } from "node:crypto";
import { Part, Role, SendMessageRequest, TaskState, TaskStatus } from "@a2a-js/sdk";
import {
  Client,
  ClientFactory,
  ClientFactoryOptions,
  JsonRpcTransportFactory,
  RestTransportFactory,
  createAuthenticatingFetchWithRetry,
} from "@a2a-js/sdk/client";

export type TokenProvider = () => Promise<string>;

export interface A2AReplyOptions {
  text: string;
  contextId?: string;
  // Called with the agent's progress messages (A2A "working" status updates).
  onStatus?: (text: string) => void | Promise<void>;
  // When set, the reply is requested as a stream and each text chunk is passed here.
  onChunk?: (text: string) => void | Promise<void>;
}

export interface A2AReply {
  text: string;
  contextId?: string;
}

// Discovers the remote agent from its Agent Card and adds the bearer token to every A2A call.
export async function createA2AClient(agentUrl: string, getToken: TokenProvider): Promise<Client> {
  const fetchImpl = createAuthenticatingFetchWithRetry(fetch, {
    headers: async () => ({ Authorization: `Bearer ${await getToken()}` }),
    shouldRetryWithHeaders: async () => undefined,
  });
  // legacyCompat lets the same client talk to agents that still implement A2A v0.3.
  const factory = new ClientFactory(
    ClientFactoryOptions.createFrom(ClientFactoryOptions.default, {
      transports: [
        new JsonRpcTransportFactory({ fetchImpl, legacyCompat: { enabled: true } }),
        new RestTransportFactory({ fetchImpl, legacyCompat: { enabled: true } }),
      ],
    })
  );
  return factory.createFromUrl(agentUrl);
}

function textOf(parts: Part[] | undefined): string {
  return (parts ?? []).map((part) => (part.content?.$case === "text" ? part.content.value : "")).join("");
}

function checkStatus(status: TaskStatus | undefined): void {
  switch (status?.state) {
    case TaskState.TASK_STATE_FAILED:
    case TaskState.TASK_STATE_REJECTED:
    case TaskState.TASK_STATE_CANCELED:
      throw new Error(
        `A2A task ended with state ${TaskState[status.state]}: ${textOf(status.message?.parts) || "no details"}`
      );
  }
}

function isInterrupted(status: TaskStatus | undefined): boolean {
  return (
    status?.state === TaskState.TASK_STATE_INPUT_REQUIRED ||
    status?.state === TaskState.TASK_STATE_AUTH_REQUIRED
  );
}

function buildRequest(text: string, contextId: string | undefined): SendMessageRequest {
  return {
    tenant: "",
    metadata: {},
    message: {
      messageId: randomUUID(),
      role: Role.ROLE_USER,
      parts: [{ content: { $case: "text", value: text }, metadata: undefined, filename: "", mediaType: "text/plain" }],
      taskId: "",
      contextId: contextId ?? "",
      extensions: [],
      metadata: {},
      referenceTaskIds: [],
    },
    configuration: undefined,
  };
}

export async function askA2AAgent(client: Client, options: A2AReplyOptions): Promise<A2AReply> {
  const request = buildRequest(options.text, options.contextId);

  if (!options.onChunk) {
    const result = await client.sendMessage(request);
    if ("messageId" in result) {
      return { text: textOf(result.parts), contextId: result.contextId || options.contextId };
    }
    checkStatus(result.status);
    // Artifacts carry the result; an interrupted task asks the user something in its status message.
    const text = isInterrupted(result.status)
      ? textOf(result.status?.message?.parts)
      : result.artifacts.map((artifact) => textOf(artifact.parts)).join("");
    return { text, contextId: result.contextId || options.contextId };
  }

  let text = "";
  let contextId = options.contextId;
  const emit = async (chunk: string) => {
    if (chunk) {
      text += chunk;
      await options.onChunk!(chunk);
    }
  };

  for await (const event of client.sendMessageStream(request)) {
    const payload = event.payload;
    switch (payload?.$case) {
      case "task":
        contextId = payload.value.contextId || contextId;
        checkStatus(payload.value.status);
        break;
      case "message":
        contextId = payload.value.contextId || contextId;
        await emit(textOf(payload.value.parts));
        break;
      case "statusUpdate": {
        const status = payload.value.status;
        checkStatus(status);
        const statusText = textOf(status?.message?.parts);
        if (isInterrupted(status)) {
          await emit(statusText);
        } else if (statusText && options.onStatus) {
          await options.onStatus(statusText);
        }
        break;
      }
      case "artifactUpdate":
        await emit(textOf(payload.value.artifact?.parts));
        break;
    }
  }
  return { text, contextId };
}
