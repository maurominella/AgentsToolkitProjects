const config = {
  MicrosoftAppId: process.env.CLIENT_ID,
  MicrosoftAppType: process.env.BOT_TYPE,
  MicrosoftAppTenantId: process.env.TENANT_ID,
  MicrosoftAppPassword: process.env.CLIENT_SECRET,
  // Base URL of the remote A2A agent; its Agent Card is read from /.well-known/agent-card.json
  a2aAgentUrl: process.env.A2A_AGENT_URL,
  // "entra" (Entra ID access token) or "static" (shared bearer token)
  a2aAuthMode: process.env.A2A_AUTH_MODE,
  // Entra ID scope of the remote agent's API, for example api://<app-id>/.default
  a2aAgentScope: process.env.A2A_AGENT_SCOPE,
  a2aStaticToken: process.env.A2A_STATIC_TOKEN,
};

export default config;
