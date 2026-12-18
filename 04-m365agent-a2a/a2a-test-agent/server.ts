// Local A2A test agent: streams its reply word by word and requires a bearer token,
// so the Teams agent can be verified end to end. It is not part of the deployed bot.
import { randomUUID, timingSafeEqual } from "node:crypto";
import { createServer } from "node:http";
import { AddressInfo } from "node:net";
import express, { NextFunction, Request, Response } from "express";
import { createRemoteJWKSet, jwtVerify } from "jose";
import { A2A_PROTOCOL_VERSION, AGENT_CARD_PATH, AgentCard, Role, TaskState } from "@a2a-js/sdk";
import {
  AgentEvent,
  AgentExecutor,
  DefaultRequestHandler,
  ExecutionEventBus,
  InMemoryTaskStore,
  RequestContext,
  UnauthenticatedUser,
  User,
} from "@a2a-js/sdk/server";
import { agentCardHandler, jsonRpcHandler } from "@a2a-js/sdk/server/express";

export type TestAgentAuth =
  | { mode: "static"; token: string }
  | { mode: "entra"; tenantId: string; appId: string };

export interface TestAgentOptions {
  port: number;
  auth: TestAgentAuth;
  // Delay between streamed words, in milliseconds
  chunkDelayMs?: number;
}

// Accepted Entra ID permissions: delegated scope (az login user) or app role (managed identity)
const DELEGATED_SCOPE = "A2A.Invoke.User";
const APP_ROLE = "A2A.Invoke";

class AuthenticatedUser implements User {
  constructor(readonly userName: string) {}
  get isAuthenticated(): boolean {
    return true;
  }
}

const authenticatedUsers = new WeakMap<Request, User>();

function createAuthMiddleware(auth: TestAgentAuth) {
  const jwks =
    auth.mode === "entra"
      ? createRemoteJWKSet(new URL(`https://login.microsoftonline.com/${auth.tenantId}/discovery/v2.0/keys`))
      : undefined;

  // Plain text: a JSON body with an "error" field would be read by A2A clients as a JSON-RPC error.
  const reject = (res: Response, status: number, error: string) => {
    res.status(status).set("WWW-Authenticate", `Bearer error="invalid_token"`).type("text/plain").send(error);
  };

  return async (req: Request, res: Response, next: NextFunction) => {
    const header = req.headers.authorization ?? "";
    const token = header.startsWith("Bearer ") ? header.slice(7) : "";
    if (!token) {
      return reject(res, 401, "Missing bearer token.");
    }

    if (auth.mode === "static") {
      const expected = Buffer.from(auth.token);
      const actual = Buffer.from(token);
      if (actual.length !== expected.length || !timingSafeEqual(actual, expected)) {
        return reject(res, 401, "Invalid bearer token.");
      }
      authenticatedUsers.set(req, new AuthenticatedUser("static-token client"));
      return next();
    }

    try {
      const { payload } = await jwtVerify(token, jwks!, {
        issuer: `https://login.microsoftonline.com/${auth.tenantId}/v2.0`,
        audience: auth.appId,
      });
      const scopes = typeof payload.scp === "string" ? payload.scp.split(" ") : [];
      const roles = Array.isArray(payload.roles) ? payload.roles : [];
      if (!scopes.includes(DELEGATED_SCOPE) && !roles.includes(APP_ROLE)) {
        return reject(res, 403, `Token lacks the ${DELEGATED_SCOPE} scope or the ${APP_ROLE} role.`);
      }
      const name = payload.name ?? payload.preferred_username ?? `app ${payload.azp ?? payload.appid}`;
      authenticatedUsers.set(req, new AuthenticatedUser(String(name)));
      next();
    } catch (error) {
      reject(res, 401, `Invalid Entra ID token: ${(error as Error).message}`);
    }
  };
}

class StreamingTestAgent implements AgentExecutor {
  private readonly canceled = new Set<string>();

  constructor(private readonly chunkDelayMs: number) {}

  cancelTask = async (taskId: string): Promise<void> => {
    this.canceled.add(taskId);
  };

  async execute(context: RequestContext, eventBus: ExecutionEventBus): Promise<void> {
    const { taskId, contextId, userMessage } = context;
    const textPart = (value: string) => ({
      content: { $case: "text" as const, value },
      metadata: undefined,
      filename: "",
      mediaType: "text/plain",
    });
    const status = (state: TaskState, message?: string) =>
      AgentEvent.statusUpdate({
        taskId,
        contextId,
        status: {
          state,
          timestamp: new Date().toISOString(),
          message: message
            ? {
                role: Role.ROLE_AGENT,
                messageId: randomUUID(),
                parts: [textPart(message)],
                taskId,
                contextId,
                extensions: [],
                metadata: {},
                referenceTaskIds: [],
              }
            : undefined,
        },
        metadata: {},
      });

    try {
      eventBus.publish(
        AgentEvent.task(
          context.task ?? {
            id: taskId,
            contextId,
            status: { state: TaskState.TASK_STATE_SUBMITTED, timestamp: new Date().toISOString(), message: undefined },
            artifacts: [],
            history: [userMessage],
            metadata: {},
          }
        )
      );
      eventBus.publish(status(TaskState.TASK_STATE_WORKING, "The A2A test agent is preparing the answer..."));

      const query = userMessage.parts
        .map((part) => (part.content?.$case === "text" ? part.content.value : ""))
        .join("")
        .trim();
      const caller = context.context.user?.userName ?? "unknown caller";
      const words = `Hello ${caller}! I am the A2A test agent and I received: "${query}". This reply is streamed one word at a time.`.split(" ");
      const artifactId = randomUUID();

      for (let i = 0; i < words.length; i++) {
        await new Promise((resolve) => setTimeout(resolve, this.chunkDelayMs));
        if (this.canceled.has(taskId)) {
          eventBus.publish(status(TaskState.TASK_STATE_CANCELED));
          return;
        }
        eventBus.publish(
          AgentEvent.artifactUpdate({
            taskId,
            contextId,
            artifact: {
              artifactId,
              name: "answer",
              description: "",
              parts: [textPart(i === 0 ? words[i] : ` ${words[i]}`)],
              metadata: undefined,
              extensions: [],
            },
            append: i > 0,
            lastChunk: i === words.length - 1,
            metadata: undefined,
          })
        );
      }
      eventBus.publish(status(TaskState.TASK_STATE_COMPLETED));
    } finally {
      this.canceled.delete(taskId);
    }
  }
}

function buildAgentCard(url: string, auth: TestAgentAuth): AgentCard {
  return {
    name: "A2A Test Agent",
    description: "Local test agent that streams its reply and requires a bearer token.",
    supportedInterfaces: [
      { url: `${url}/a2a`, protocolBinding: "JSONRPC", tenant: "", protocolVersion: A2A_PROTOCOL_VERSION },
    ],
    provider: undefined,
    version: "1.0.0",
    capabilities: { streaming: true, pushNotifications: false, extensions: [], extendedAgentCard: false },
    securitySchemes: {
      Bearer: {
        scheme: {
          $case: "httpAuthSecurityScheme",
          value: {
            description:
              auth.mode === "entra"
                ? `Entra ID access token for api://${auth.appId} with the ${DELEGATED_SCOPE} scope or the ${APP_ROLE} role`
                : "Shared static bearer token",
            scheme: "bearer",
            bearerFormat: auth.mode === "entra" ? "JWT" : "",
          },
        },
      },
    },
    securityRequirements: [{ schemes: { Bearer: { list: [] } } }],
    defaultInputModes: ["text/plain"],
    defaultOutputModes: ["text/plain"],
    skills: [
      {
        id: "echo",
        name: "Streaming echo",
        description: "Echoes the user's message with the authenticated caller's name.",
        tags: ["test"],
        examples: ["hello"],
        inputModes: ["text/plain"],
        outputModes: ["text/plain"],
        securityRequirements: [],
      },
    ],
    documentationUrl: "",
    signatures: [],
  };
}

export async function startTestAgent(options: TestAgentOptions): Promise<{ url: string; close: () => Promise<void> }> {
  const server = createServer();
  await new Promise<void>((resolve) => server.listen(options.port, "127.0.0.1", resolve));
  const url = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;

  const requestHandler = new DefaultRequestHandler(
    buildAgentCard(url, options.auth),
    new InMemoryTaskStore(),
    new StreamingTestAgent(options.chunkDelayMs ?? 150)
  );
  const app = express();
  // The Agent Card is public, as required for discovery; only the A2A endpoint is protected.
  app.use(`/${AGENT_CARD_PATH}`, agentCardHandler({ agentCardProvider: requestHandler }));
  app.use(
    "/a2a",
    createAuthMiddleware(options.auth),
    jsonRpcHandler({
      requestHandler,
      userBuilder: async (req) => authenticatedUsers.get(req) ?? new UnauthenticatedUser(),
    })
  );
  server.on("request", app);

  return {
    url,
    close: () => new Promise<void>((resolve, reject) => server.close((error) => (error ? reject(error) : resolve()))),
  };
}

function authFromEnv(): TestAgentAuth {
  const mode = process.env.A2A_AUTH_MODE;
  if (mode === "static" && process.env.A2A_STATIC_TOKEN) {
    return { mode, token: process.env.A2A_STATIC_TOKEN };
  }
  if (mode === "entra" && process.env.A2A_ENTRA_TENANT_ID && process.env.A2A_ENTRA_APP_ID) {
    return { mode, tenantId: process.env.A2A_ENTRA_TENANT_ID, appId: process.env.A2A_ENTRA_APP_ID };
  }
  throw new Error(
    "Set A2A_AUTH_MODE=static with A2A_STATIC_TOKEN, or A2A_AUTH_MODE=entra with A2A_ENTRA_TENANT_ID and A2A_ENTRA_APP_ID."
  );
}

if (require.main === module) {
  const auth = authFromEnv();
  const port = Number(new URL(process.env.A2A_AGENT_URL ?? "http://127.0.0.1:41241").port || 41241);
  startTestAgent({ port, auth })
    .then(({ url }) => {
      console.log(`A2A test agent (${auth.mode} auth) listening on ${url}`);
      console.log(`Agent Card: ${url}/${AGENT_CARD_PATH}`);
    })
    .catch((error) => {
      console.error(error);
      process.exit(1);
    });
}
