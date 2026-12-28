# Agenti pro-code per Microsoft 365: lo storytelling della demo

> Traccia per una demo di circa **60 minuti**, da tenere sul secondo schermo.
> Ogni capitolo ha: l'**aggancio** narrativo, i **passi** da fare dal vivo, gli **snippet** da
> prendere dal repo, cosa **far vedere** e il **messaggio chiave**, più il **ponte** verso la demo
> successiva.

## Scaletta

| # | Demo | SDK / linguaggio | Tempo |
|---|---|---|---|
| — | Introduzione | — | 5′ |
| 01 | [Il primo agente: LLM, sicurezza integrata, streaming](#01--il-primo-agente-teams-llm-sicurezza-integrata-streaming) | Teams SDK · TypeScript | 12′ |
| 02 | [Cambiare cervello: un agente Foundry](#02--cambiare-cervello-un-agente-foundry) | Teams SDK · TypeScript | 7′ |
| 03 | [Lo scheletro: l'echo](#03--lo-scheletro-lecho) | Teams SDK · TypeScript | 4′ |
| 04 | [Cambio di SDK: M365 Agents SDK in Python](#04--cambio-di-sdk-m365-agents-sdk-in-python) | M365 Agents SDK · Python | 12′ |
| 05 | [Intermezzo: due agenti che si parlano con A2A](#05--intermezzo-due-agenti-che-si-parlano-con-a2a) | Microsoft Agent Framework · Python | 7′ |
| 06 | [Il gran finale: Teams parla con un agente A2A](#06--il-gran-finale-teams-parla-con-un-agente-a2a) | M365 Agents SDK + MAF · Python | 10′ |
| — | Chiusura | — | 3′ |

---

## Introduzione (5′)

> Oggi vediamo come realizzare **agenti pro-code**: così vengono comunemente chiamati gli agenti
> che, a differenza degli **agenti dichiarativi**, eseguono **codice che abbiamo scritto noi** e che
> ospitiamo in **un nostro ambiente di esecuzione**. In questa prima parte quell'ambiente sarà il
> nostro PC di sviluppo.
>
> Useremo i due framework di riferimento per questo tipo di soluzioni:
>
> 1. **Teams SDK**, pensato per applicazioni altamente interattive e ricche di interfaccia,
>    Adaptive Card comprese;
> 2. **Microsoft 365 Agents SDK**, il successore del Bot Framework, adatto a creare agenti che si
>    integrano con tutti i canali dei bot: Teams, Outlook, Direct Line, WhatsApp…
>
> Come vedremo, i due SDK sono molto simili e in parte intercambiabili. Entrambi sono supportati
> dall'estensione per VS Code e Visual Studio **Microsoft 365 Agents Toolkit**, che vale anche per
> le app Teams, gli agenti dichiarativi, gli hosted agent e molto altro.
>
> Ma ora bando alle chiacchiere: buttiamoci nel vivo delle demo, che realizzerò da zero qui con voi.

**La metafora da usare per tutta la sessione.** Un agente pro-code è fatto di tre strati, e ogni demo
ne cambia **uno solo**:

```
   Canale  ──▶  SDK (Teams SDK / M365 Agents SDK)  ──▶  Cervello (LLM, agente Foundry, agente A2A, …)
  Teams, Copilot,    riceve il messaggio, gestisce         genera la risposta
  Playground         sessione, streaming, autenticazione
```

> 💡 Ripetilo a ogni passaggio: *"cosa abbiamo cambiato questa volta? Il cervello, l'SDK o il
> canale?"*. Rende la sequenza facile da seguire anche per chi si perde un pezzo.

---

## 01 · Il primo agente Teams: LLM, sicurezza integrata, streaming

**Teams SDK · TypeScript · 12′ · cartella [01-teams-ts-openai-sdk](../01-teams-ts-openai-sdk)**

### Aggancio
> *"Quanto ci vuole per avere un agente in Teams che risponde con GPT? Contate con me."*

### Passi dal vivo

1. **Creazione** — Agents Toolkit → *Create a New Agent/App* → *Teams Agent* → **General Teams
   Agent** → TypeScript → Azure OpenAI. Il wizard chiede **chiave, endpoint e nome del deployment**
   e li salva in `env/.env.playground.user` (i file `.user` non vanno su git).
2. **F5 → Microsoft 365 Agents Playground** — si fa una domanda e l'agente risponde.
   *Primo applauso: zero righe di codice scritte.*
3. **Tour del codice** in `src/app/app.ts`: `new App(...)`, `app.on('message', ...)`,
   `ChatPrompt` + `OpenAIChatModel`. Il comportamento dell'agente sta tutto lì.
4. **Sicurezza integrata** — via la chiave, dentro Entra ID:
   - in locale `AzureCliCredential` (l'utente di `az login`);
   - su Azure la **managed identity** del bot (`RUNNING_ON_AZURE=1`, `CLIENT_ID`).
   Al modello si passa `azureADTokenProvider` invece di `apiKey`. F5 e riprova.
5. **Streaming** — è **già nel template**: lo si mostra, non lo si scrive. Nelle chat personali
   `prompt.send(..., { onChunk })` → `stream.emit(chunk)`; nelle chat di gruppo una sola risposta
   (`isGroup`), perché lì lo streaming non è supportato. Fai notare l'etichetta **"Generato da IA"**
   (`addAiGenerated()`) e il **feedback** (`addFeedback()`).

### Snippet (secondo schermo)
- Credenziale e token provider: [01 app.ts](../01-teams-ts-openai-sdk/src/app/app.ts), blocco
  `specifically for Azure OpenAI integration … START/END`.
- Modello con Entra ID: stesso file, `new OpenAIChatModel({ ..., azureADTokenProvider, apiVersion })`.
- Streaming e chat di gruppo: stesso file, `if (activity.conversation.isGroup) … else … onChunk`.

### Messaggio chiave
> Il Toolkit genera tutto il contorno (manifest, registrazione del bot, tunnel, Playground):
> **noi scriviamo solo il comportamento**. E la sicurezza giusta è *senza chiavi*: Entra ID in
> locale e managed identity su Azure, con lo stesso codice.

### Ponte
> *"Il nostro agente oggi 'pensa' con un modello nudo. E se volessimo un cervello più evoluto, con
> istruzioni, strumenti e conoscenza gestiti altrove?"*

---

## 02 · Cambiare cervello: un agente Foundry

**Teams SDK · TypeScript · 7′ · cartella [02-teams-ts-foundry](../02-teams-ts-foundry)**

### Aggancio
> *"Stesso agente Teams, stesso SDK. Cambiamo solo il cervello: al posto del modello chiamiamo un
> agente costruito in Microsoft Foundry."*

### Passi dal vivo
1. Parti dal progetto del 01: l'SDK, il canale e lo streaming restano.
2. Sostituisci `ChatPrompt` con il client `openai` sulla **Responses API** dell'agente Foundry
   (`FOUNDRY_AGENT_ENDPOINT`, `FOUNDRY_API_VERSION`). Le istruzioni e il modello **vivono
   nell'agente Foundry**: il bot invia solo la conversazione.
3. Streaming: si leggono gli eventi `response.output_text.delta` e si passano a `stream.emit`.
4. Identità: token per `https://ai.azure.com/.default`, con l'ordine
   `ClientSecretCredential` (app registrata, per i test locali) → managed identity → `az login`.
   Ruolo richiesto: **Azure AI User** sul progetto Foundry.

### Snippet
- Credenziale e client Foundry: [02 app.ts](../02-teams-ts-foundry/src/app/app.ts),
  `createFoundryCredential()` e `new AzureOpenAI({ baseURL, apiVersion, azureADTokenProvider })`.
- Streaming dalla Responses API: stesso file, `for await (const event of events)`.

### Messaggio chiave
> Lo strato SDK non cambia: **cambia solo il cervello**. Il bot è un "involucro" per Teams e
> Copilot attorno a qualunque intelligenza.

### Ponte
> *"Ma allora, che cosa resta di un agente se gli togliamo del tutto il cervello?"*

---

## 03 · Lo scheletro: l'echo

**Teams SDK · TypeScript · 4′ · cartella [03-teams-ts-echo](../03-teams-ts-echo)**

### Aggancio
> *"Facciamo un esperimento: togliamo l'intelligenza e guardiamo lo scheletro."*

### Passi dal vivo
1. Parti da un General Teams Agent e **togli**: `ChatPrompt`, istruzioni, variabili e
   parametri di Azure OpenAI (env, `m365agents*.yml`, bicep).
2. Il gestore dei messaggi diventa una riga:
   ```ts
   app.on('message', async ({ send, activity }) => {
     await send(`Echo: ${activity.text}`);
   });
   ```
3. F5 → Playground: `ciao` → `Echo: ciao`.

### Snippet
- [03 app.ts](../03-teams-ts-echo/src/app/app.ts): l'intero file.
- ⚠️ In `m365agents.playground.yml` non lasciare `envs:` vuoto (YAML lo legge come `null` e il
  Toolkit rifiuta il file): qui c'è `PORT: 3979`.

### Messaggio chiave
> Questo è il **minimo comune denominatore** di ogni agente pro-code: ricevere un'attività,
> rispondere con un'attività. Tutto il resto (LLM, Foundry, A2A) è *cosa mettiamo in mezzo*.

### Ponte
> *"Finora Teams SDK e TypeScript. Ma molti di voi scrivono Python, e vogliono raggiungere anche
> canali diversi da Teams. Cambiamo SDK."*

---

## 04 · Cambio di SDK: M365 Agents SDK in Python

**M365 Agents SDK · Python · 12′ · cartella [04-m365sdk-py-openai](../04-m365sdk-py-openai)**

### Aggancio
> *"Stesso problema del 01, altro SDK e altro linguaggio. Vediamo quanto si somigliano, e dove
> invece l'SDK ci regala qualcosa in più."*

### Passi dal vivo
1. **Creazione** — Agents Toolkit → **Basic Custom Engine Agent** → Python → Azure OpenAI
   (chiave, endpoint, deployment). F5 → Playground: funziona, ma **senza streaming** e **con la
   chiave**.
2. **Tour del codice** in `src/agent.py`: `AgentApplication`, `@agent_app.activity(ActivityTypes.message)`,
   `context.send_activity(...)`. Confronto a voce con `app.on('message')` del 01.
3. **Sicurezza integrata** — una variabile, due mondi:
   `AZURE_OPENAI_AUTH_TYPE=api_key | entra_id` in `env/.env.<ambiente>`. Con `entra_id`:
   `AzureCliCredential` in locale, managed identity del bot su Azure (`RUNNING_ON_AZURE`, `BOT_ID`).
   La chiave resta nel `.user` ma viene ignorata.
4. **Streaming** — `ENABLE_STREAMING=true | false`, due funzioni affiancate:
   | | `reply_single_message()` | `reply_streaming()` |
   |---|---|---|
   | OpenAI | `create(...)` | `create(..., stream=True)` |
   | Lettura | `choices[0].message.content` | `async for chunk` → `delta.content` |
   | Invio | `send_activity(answer)` | `queue_text_chunk()` + `end_stream()` |
   Il "lavoro sporco" lo fa `context.streaming_response` dell'SDK: protocollo Teams, un
   aggiornamento al secondo, ripiego automatico su un solo messaggio dove lo streaming non c'è.

### Snippet
- Autenticazione: [04 agent.py](../04-m365sdk-py-openai/src/agent.py), blocco
  `Azure OpenAI authentication, selected by AZURE_OPENAI_AUTH_TYPE`.
- Streaming: stesso file, `reply_single_message()` e `reply_streaming()`.
- Switch: [env/.env.playground](../04-m365sdk-py-openai/env/.env.playground) e
  [m365agents.playground.yml](../04-m365sdk-py-openai/m365agents.playground.yml).

### Trappole da raccontare (fanno sempre colpo)
- Non lasciare vuoto `SECRET_AZURE_OPENAI_API_KEY`: il Toolkit lo considera una variabile OpenAI
  "speciale", chiede di inserirla e il deploy fallisce con `select option is empty`. Per questo
  la modalità si sceglie con una variabile esplicita.
- Client **asincrono** (`AsyncAzureOpenAI`): con quello sincrono il server aiohttp si blocca durante
  tutta la risposta del modello.

### Messaggio chiave
> Due SDK, stessa forma mentale. Con l'M365 Agents SDK lo streaming è un **oggetto del contesto**:
> gli passiamo i pezzi, lui parla con il canale.

### Ponte
> *"Fin qui il cervello era sempre un modello o un agente Foundry. E se fosse un altro agente,
> scritto da un altro team, con un'altra tecnologia, magari su un altro cloud? Serve una lingua
> comune tra agenti."*

---

## 05 · Intermezzo: due agenti che si parlano con A2A

**Microsoft Agent Framework · Python · 7′ · cartella [05-maf-py-a2a](../05-maf-py-a2a)**

> ℹ️ Questa demo è **già pronta**: non riguarda l'integrazione con Microsoft 365, ma prepara il
> finale. Va **avviata prima della sessione** (server sulla porta 9999).

### Aggancio
> *"Agent2Agent è il protocollo aperto con cui agenti diversi si scoprono e si parlano. Vediamo
> un server e un client A2A in poche righe, con Microsoft Agent Framework."*

### Cosa far vedere
1. **Agent Card**: `http://localhost:9999/.well-known/agent-card.json` nel browser. È il
   "biglietto da visita" dell'agente: nome, skill, `capabilities.streaming`, requisiti di
   sicurezza. È **pubblica**.
2. **Server** ([a2a-maf-server.py](../05-maf-py-a2a/a2a-maf-server.py)): un `Agent` MAF con il tool
   `quote`, esposto con `A2AExecutor(agent, stream=True)`. Due righe per lo streaming:
   `AgentCapabilities(streaming=True)` e `stream=True` sull'executor.
3. **Protezione Entra ID** ([entra_auth.py](../05-maf-py-a2a/entra_auth.py)): middleware che verifica
   firma, issuer, audience e scope `a2a_access`. Mostra con `curl` la chiamata senza token → **401**.
4. **Client** ([a2a-maf-client.py](../05-maf-py-a2a/a2a-maf-client.py)): legge la card, ricava da lì
   lo scope richiesto, chiede il token a `az login` e stampa lo streaming separato da `|`:
   `Quote| for|:| sector|…`

### Trappole da raccontare
- `A2AAgent(url=...)` **non** scarica la Agent Card: usa una card minima con `streaming=false` e
  non fa mai streaming. Va costruito dalla card vera (`A2ACardResolver`).
- Con `OpenAIChatClient` (Responses API) il server duplica il testo: l'evento finale
  `output_text.done` arriva al client come `append`. Con `OpenAIChatCompletionClient` no.
- `AzureCliCredential` vuole `api://<app>/.default`, non lo scope specifico: il token contiene
  comunque `scp=a2a_access`.

### Messaggio chiave
> A2A non sostituisce i modelli né la Responses API: **collega agenti**. La Agent Card dice al
> client *come* parlare con l'agente: streaming sì o no, quale token serve.

### Ponte
> *"Abbiamo un agente A2A protetto che fa streaming. Ora portiamolo in Teams."*

---

## 06 · Il gran finale: Teams parla con un agente A2A

**M365 Agents SDK + MAF · Python · 10′ · cartella [06-m365sdk-py-a2a](../06-m365sdk-py-a2a)**

### Aggancio
> *"Prendiamo il bot del 04 e gli trapiantiamo un nuovo cervello: l'agente A2A del 05."*

```
Teams ──▶ bot 06 (M365 Agents SDK) ──A2A + token Entra──▶ server 05 (MAF) ──▶ Azure OpenAI
```

### Passi dal vivo
1. Copia del 04: via tutto Azure OpenAI (chiave, `AZURE_OPENAI_AUTH_TYPE`, `openai`), dentro
   `A2A_AGENT_URL` e `agent-framework-a2a`.
2. Il client A2A del 05, quasi identico, dentro il bot: `get_a2a_agent()` scarica la card, ricava
   lo scope, crea `A2AAgent` con un `httpx.AsyncClient` che aggiunge il token.
3. Lo streaming del 04 resta com'è: si sostituisce solo la sorgente dei pezzi.
   `async for update in a2a_agent.run(question, stream=True)` → `queue_text_chunk(update.text)`.
4. F5 → Playground: domanda → la risposta arriva **dall'agente A2A**, in streaming.

### Snippet
- [06 agent.py](../06-m365sdk-py-a2a/src/agent.py): `BearerTokenAuth`, `get_a2a_agent()`,
  `reply_streaming()`.

### Domanda da porre al pubblico
> *"Chi vede il server A2A come chiamante?"* — In locale **me**, l'utente di `az login`, non
> l'utente di Teams. Su Azure due strade: l'identità del bot (managed identity, token app-only con
> `roles`) oppure on-behalf-of per far arrivare l'utente vero (`scp` + `upn`). È il ponte naturale
> verso la seconda parte.

### Messaggio chiave
> Tre strati, tre tecnologie, un solo flusso: **canale** (Teams), **SDK** (M365 Agents SDK),
> **cervello** (un agente A2A scritto con un altro framework). Ognuno si cambia senza toccare gli
> altri.

---

## Chiusura (3′)

> Riassumendo, abbiamo:
> - creato agenti pro-code con il **Teams SDK** e con l'**M365 Agents SDK**, in TypeScript e in Python;
> - cambiato il cervello tre volte: un **modello**, un **agente Foundry**, un **agente A2A**;
> - tolto le chiavi con **Entra ID** e la **managed identity**;
> - reso le risposte fluide con lo **streaming**, lasciando all'SDK il dialogo con il canale.
>
> Il tutto girava sul mio PC. Nella prossima parte lo portiamo su Azure con il provisioning del
> Toolkit e affrontiamo l'identità dell'utente end-to-end.

---

## Checklist prima di salire sul palco

- [ ] `az login` sul tenant giusto; il tuo utente ha **Cognitive Services OpenAI User** (01, 04,
      server 05) e **Azure AI User** sul progetto Foundry (02).
- [ ] Server A2A avviato: `cd 05-maf-py-a2a && uv run python a2a-maf-server.py`, con
      `A2A_AUTH_TYPE=entra_id` nel `.env`.
- [ ] Prova a secco di ogni progetto con F5 → Playground (`npm install` già fatto nei progetti TS;
      `uv sync --frozen` nei progetti Python).
- [ ] Porte: i bot 04 e 06 usano entrambi la **3978**, quindi chiudi il 04 prima di avviare il 06.
- [ ] Sul secondo schermo: questo file e il repo su GitHub.
- [ ] **Mai sullo schermo**: file `.env` / `.env.*.user` e token completi. Per mostrare un token,
      mostra solo i claim (`aud`, `iss`, `scp`, `appid`, `exp`).
