"""
Copyright (c) Microsoft Corporation. All rights reserved.
Licensed under the MIT License.
"""

class Config:
    """Agent Configuration"""

    def __init__(self, env):
        self.PORT = 3978
        # A2A agent the bot forwards the user's message to
        self.a2a_agent_url = env["A2A_AGENT_URL"]
        # Stream the answer to Teams/Copilot (true, default) or send it as a single message (false)
        self.enable_streaming = env.get("ENABLE_STREAMING", "true").lower() == "true"
