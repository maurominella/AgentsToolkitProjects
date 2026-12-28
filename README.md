# AgentsToolkitProjects

This repository contains sample projects for exploring and testing the
capabilities exposed by the Microsoft 365 Agents SDK using the Microsoft 365
Agents Toolkit extension for Visual Studio Code.

Projects may use TypeScript, Python, or .NET.

## Agents

Folder names follow the pattern `NN-<sdk>-<language>-<what>`:

- `teams-ts`: Teams custom engine agents (bots) in TypeScript with the Teams SDK
  (`@microsoft/teams.*`), built from the Agents Toolkit templates. 01 and 02 stream answers in
  personal chats and send a single reply in group chats; 03 is a plain echo bot.
- `maf-py`: Python samples built with Microsoft Agent Framework (MAF).
- `m365sdk-py`: Python custom engine agents built with the Microsoft 365 Agents SDK
  (`microsoft-agents-*`).

Each folder has its own README, with how the agent works and how to run it.

| Folder | What it calls | How |
|---|---|---|
| [01-teams-ts-openai-sdk](01-teams-ts-openai-sdk) | Azure OpenAI deployment | Teams AI SDK (`ChatPrompt` + `OpenAIChatModel`) |
| [02-teams-ts-foundry](02-teams-ts-foundry) | Microsoft Foundry prompt agent | `openai` SDK, Responses API |
| [03-teams-ts-echo](03-teams-ts-echo) | Nothing (echo) | Teams SDK only, no LLM |
| [04-m365sdk-py-openai](04-m365sdk-py-openai) | Azure OpenAI deployment | M365 Agents SDK + `openai` SDK (`AsyncAzureOpenAI`) |
| [05-maf-py-a2a](05-maf-py-a2a) | MAF agent over A2A | MAF `A2AExecutor` server + `A2AAgent` client |
| [06-m365sdk-py-a2a](06-m365sdk-py-a2a) | A2A agent of 05-maf-py-a2a | M365 Agents SDK + MAF `A2AAgent` client |

## Guides

Read them in this order to take an agent from your machine to its users:

1. [Key concepts](docs/key-concepts.md): Bot Service, bot registration, IDs and tokens, and the
   difference between the `local` and `dev` environments.
2. [Debug in Teams](docs/debug-in-teams.md): what the Toolkit does in `local`, and how a Teams
   message reaches the agent.
3. [Provision, deploy and Launch Remote](docs/deploy-to-azure.md): how the agent runs on Azure
   (`dev`).
4. [Publishing](docs/publishing.md): how to make the agent available to other users, in Teams and in
   Microsoft 365 Copilot.

By topic:

- [SSO and OBO](docs/sso-obo.md): how the agent calls downstream services on behalf of the user.

Working with this repository:

- [Demo storytelling](docs/demo-storytelling.md) (in Italian): script for a 60-minute demo of the
  agents.
- [Git preparation](docs/git-setup.md): how the repository was created and what is committed.
