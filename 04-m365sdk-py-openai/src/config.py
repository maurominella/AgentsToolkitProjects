"""
Copyright (c) Microsoft Corporation. All rights reserved.
Licensed under the MIT License.
"""

class Config:
    """Agent Configuration"""

    def __init__(self, env):
        self.PORT = 3978
        self.azure_openai_api_key = env.get("AZURE_OPENAI_API_KEY", "") # used only with api_key
        # Stream the answer to Teams/Copilot (true, default) or send it as a single message (false)
        self.enable_streaming = env.get("ENABLE_STREAMING", "true").lower() == "true"
        self.azure_openai_deployment_name = env["AZURE_OPENAI_DEPLOYMENT_NAME"] # Azure OpenAI model deployment name
        self.azure_openai_endpoint = env["AZURE_OPENAI_ENDPOINT"] # Azure OpenAI endpoint

        # Azure OpenAI authentication: "api_key" (default) or "entra_id"
        self.azure_openai_auth_type = env.get("AZURE_OPENAI_AUTH_TYPE") or "api_key"
        if self.azure_openai_auth_type not in ("api_key", "entra_id"):
            raise ValueError(f"AZURE_OPENAI_AUTH_TYPE must be api_key or entra_id, not {self.azure_openai_auth_type!r}")

        # On Azure the bot's user-assigned managed identity is used; BOT_ID is its client ID
        self.running_on_azure = env.get("RUNNING_ON_AZURE") == "1"
        self.managed_identity_client_id = env.get("BOT_ID")
