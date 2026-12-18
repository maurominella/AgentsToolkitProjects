import { App } from "@microsoft/teams.apps";
import { LocalStorage } from "@microsoft/teams.common";
import { MessageActivityInput, TokenCredentials } from '@microsoft/teams.api';
import { ManagedIdentityCredential, AzureCliCredential, getBearerTokenProvider } from '@azure/identity';
import type { Client } from "@a2a-js/sdk/client";
import config from "../config";

// specifically for A2A invocation of a remote agent - START
import { TokenProvider, askA2AAgent, createA2AClient } from "./a2a";

// "entra": on Azure use the bot's User-Assigned MI (app token), locally the az login user (delegated token).
// "static": a shared bearer token, useful for a first smoke test.
function createA2ATokenProvider(): TokenProvider {
  if (config.a2aAuthMode === "entra") {
    if (!config.a2aAgentScope) {
      throw new Error("A2A_AGENT_SCOPE is required with A2A_AUTH_MODE=entra.");
    }
    const credential = process.env.RUNNING_ON_AZURE === '1'
      ? new ManagedIdentityCredential({ clientId: process.env.CLIENT_ID })
      : new AzureCliCredential();
    return getBearerTokenProvider(credential, config.a2aAgentScope);
  }
  if (config.a2aAuthMode === "static") {
    const token = config.a2aStaticToken;
    if (!token) {
      throw new Error("A2A_STATIC_TOKEN is required with A2A_AUTH_MODE=static.");
    }
    return async () => token;
  }
  throw new Error("A2A_AUTH_MODE must be 'entra' or 'static'.");
}

// The Agent Card is fetched on first use; a failed discovery is retried on the next message.
let a2aClient: Promise<Client> | undefined;
function getA2AClient(): Promise<Client> {
  a2aClient ??= (async () => {
    if (!config.a2aAgentUrl) {
      throw new Error("A2A_AGENT_URL is required.");
    }
    return createA2AClient(config.a2aAgentUrl, createA2ATokenProvider());
  })().catch((error) => {
    a2aClient = undefined;
    throw error;
  });
  return a2aClient;
}
// specifically for A2A invocation of a remote agent - END


// Stores the A2A contextId of each conversation, so the remote agent can keep its own history
const storage = new LocalStorage<string>();

const createTokenFactory = () => {
  return async (scope: string | string[], tenantId?: string): Promise<string> => {
    const managedIdentityCredential = new ManagedIdentityCredential({
        clientId: process.env.CLIENT_ID
      });
    const scopes = Array.isArray(scope) ? scope : [scope];
    const tokenResponse = await managedIdentityCredential.getToken(scopes, {
      tenantId: tenantId
    });
   
    return tokenResponse.token;
  };
};

// Configure authentication using TokenCredentials
const tokenCredentials: TokenCredentials = {
  clientId: process.env.CLIENT_ID || '',
  token: createTokenFactory()
};

const credentialOptions = config.MicrosoftAppType === "UserAssignedMsi" ? { ...tokenCredentials } : undefined;

// Create the app with storage
const app = new App({
  ...credentialOptions,
  storage,
  skipAuth: !process.env.CLIENT_ID,
});

// Handle incoming messages
app.on('message', async ({ send, stream, activity }) => {
  const conversationKey = `${activity.conversation.id}/${activity.from.id}`;

  // specifically for A2A invocation of a remote agent - START
  try {
    const client = await getA2AClient();
    const request = { text: activity.text.trim(), contextId: storage.get(conversationKey) };

    if (activity.conversation.isGroup) {
      // If the conversation is a group chat, we need to send the final response
      // back to the group chat
      const reply = await askA2AAgent(client, request);
      const responseActivity = new MessageActivityInput(reply.text || "The remote agent returned no text.")
        .addAiGenerated().addFeedback();
      await send(responseActivity);
      if (reply.contextId) storage.set(conversationKey, reply.contextId);
    } else {
      const reply = await askA2AAgent(client, {
        ...request,
        onStatus: (text) => {
          stream.update(text);
        },
        onChunk: (chunk) => {
          stream.emit(chunk);
        },
      });
      // We wrap the final response with an AI Generated indicator
      stream.emit(new MessageActivityInput().addAiGenerated().addFeedback());
      if (reply.contextId) storage.set(conversationKey, reply.contextId);
    }
  } catch (error) {
    console.error(error);
    await send("The agent encountered an error or bug.");
    await send("To continue to run this agent, please fix the agent source code.");
  }
  // specifically for A2A invocation of a remote agent - END
});

app.on('message.submit.feedback', async ({ activity }) => {
  //add custom feedback process logic here
  console.log("Your feedback is " + JSON.stringify(activity.value));
})

export default app;
