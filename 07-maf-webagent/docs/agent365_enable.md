# Portare un agente web in Agent 365

Racconto passo passo di come prendo `07-maf-webagent`, un agente con la sua pagina web e **senza**
Teams né Copilot, e lo rendo visibile a chi deve governarlo.

> Documentazione verificata il 1° gennaio 2027. Agent 365 cambia in fretta: prima di rifare la demo
> ricontrollo i link.

La stessa integrazione, fatta con le Agent 365 Skills, è confrontata in
[agent365_manuale_vs_skill.md](agent365_manuale_vs_skill.md).

## Stato di avanzamento

| Passo | Cosa succede | Stato |
|---|---|---|
| [0](#passo-0-capire-dove-voglio-arrivare) | Capisco cosa significa "integrare" e scelgo la strada | Fatto |
| [1](#passo-1-preparare-gli-strumenti) | Preparo gli strumenti sul mio PC | Fatto |
| [2](#passo-2-registrare-lagente) | Registro l'agente: blueprint e identità in Entra | Fatto |
| [3](#passo-3-modificare-il-codice) | Modifico il codice: una sola telemetria, due destinazioni | Fatto |
| [4](#passo-4-ritrovare-la-domanda-nei-portali) | Faccio una domanda e la ritrovo in admin center, Defender e Purview | Fatto (in Purview l'IBAN di prova non risulta rilevato) |
| 5 | Aggiungo il login con Entra alla pagina web, per sapere chi fa le domande | Fatto nello [scenario 3](../README.md#the-story-three-ways-to-agent-365), con la skill |

## Passo 0: capire dove voglio arrivare

### "Integrato" vuol dire tre cose diverse

Gli agenti da 01 a 06 sono nel registry di Agent 365 e li uso da Teams e da Copilot. Sono
"integrati"? Dipende da cosa intendo:

| Livello | Domanda a cui risponde | Agenti 01-06 | 07 oggi | 07 alla fine |
|---|---|---|---|---|
| **Registry** | Questo agente esiste? | Sì | No | Sì |
| **Identità** | Chi è, e chi ne è responsabile? | No | No | Sì |
| **Telemetria** | Che cosa sta facendo? | No | Solo in Application Insights | Anche in Agent 365 |

Teams e Copilot non compaiono nella tabella: sono **canali** da cui si usa un agente, non un
requisito di Agent 365. Il mio agente può tenersi la sua pagina web.

### Che cosa NON ottengo

Essere visibile non vuol dire essere bloccabile:

- **Identità:** l'agente chiama Azure OpenAI con `AzureCliCredential`, cioè con **il mio** utente. Se
  un amministratore disabilita l'identità dell'agente si ferma la telemetria, non l'agente. Per un
  controllo vero, anche le chiamate al modello dovrebbero usare l'identità dell'agente.
- **Purview:** vedo e controllo a posteriori le attività. Il blocco preventivo dei prompt (DLP) è una
  skill a parte che, per gli agenti Python, non supporta la modalità S2S che uso qui.

### Application Insights o Agent 365?

Non sono alternative: raccontano la stessa esecuzione a persone diverse.

| | Application Insights | Agent 365 |
|---|---|---|
| **Chi lo usa** | Sviluppatori e chi gestisce l'applicazione | Amministratori IT, sicurezza (SOC), compliance |
| **Domanda tipica** | Perché questa richiesta è lenta o fallisce? | Quali agenti ho, cosa fanno, sono rischiosi? |
| **Cosa vede** | Tutto: HTTP, log, eccezioni, span dell'agente | Solo gli span dell'agente: `invoke_agent`, `chat`, `execute_tool` |
| **Dove si guarda** | Portale Azure, query KQL | Microsoft 365 admin center, Defender, Purview |
| **Ambito** | Una risorsa Azure, scelta da chi sviluppa | Tutto il tenant |
| **Come si autentica l'app** | Connection string | Token dell'identità dell'agente |
| **Licenza** | Consumo Azure | Almeno un utente con Microsoft 365 E7 o Agent 365 **assegnata** |

L'ultima riga è insidiosa: senza una licenza assegnata la telemetria viene scartata, anche se il
servizio risponde `200 OK`.

**Messaggio chiave:** chi sviluppa usa Application Insights per far funzionare *l'agente*; chi governa
usa Agent 365 per tenere sotto controllo *gli agenti*.

### La strada giusta oggi

Tempo fa bastava dire a GitHub Copilot *"follow the steps at aka.ms/agent365enable"*. Quel file esiste
ancora, ma è superato, e non è l'unica cosa cambiata:

| Prima | Adesso |
|---|---|
| File di istruzioni `a365-setup-instructions.md` | [Agent 365 Skills](https://learn.microsoft.com/en-us/microsoft-agent-365/developer/agent-365-skills) |
| Agent 365 Observability SDK | [Microsoft OpenTelemetry Distro](https://learn.microsoft.com/en-us/microsoft-agent-365/developer/microsoft-opentelemetry) |
| CLI `a365` 2.x | CLI `a365` 3.x, che richiede .NET 10 |

L'idea è rimasta la stessa: dico all'assistente il risultato che voglio, e lui esegue i passi.

### Le mie scelte

Le skill fanno alcune domande. Queste sono le risposte per un agente web:

| Domanda | Risposta | Perché |
|---|---|---|
| Che tipo di agente è? | **Agente standard**, non *AI teammate* | Non gli servono una casella di posta o una presenza in Teams |
| Come si autentica? | **S2S**, con la propria identità | La pagina web non ha login: non c'è un utente per conto del quale agire (OBO) |
| Quali funzionalità? | **Register** e **Observability** | Work IQ richiede un utente, quindi con S2S non è disponibile |
| Qual è il messaging endpoint? | **Nessuno** | Serve a ricevere messaggi da Teams |

**S2S** (*service-to-service*) significa che un programma si autentica **come sé stesso**, senza un
utente. Con **OBO** (*on-behalf-of*) agisce invece per conto di un utente che ha fatto login.

Nel mio agente ci sono tre identità da non confondere:

| Chi | Come si autentica | Verso cosa |
|---|---|---|
| Chi apre la pagina web | Non si autentica: è anonimo | - |
| Chi ha fatto `az login` sul PC dove gira l'app | `AzureCliCredential` (user token) | Azure OpenAI |
| L'agente | S2S, con la sua identità (dal passo 2) | Agent 365, per la telemetria |

Nella demo in locale le prime due sono la stessa persona: io. Ma l'app non lo sa: se un collega apre la
pagina dal suo PC, le chiamate al modello partono comunque con il **mio** utente.

Per questo, come "chiamante", ad Agent 365 indico lo **sponsor**, cioè il responsabile dell'agente. Per
vedere chi fa davvero le domande dovrei aggiungere il login alla pagina.

### Perché partire da un agente già strumentato

Agent Framework produce già gli span che servono ad Agent 365: sono le barre `Invoke Agent`, `LLM` ed
`Execute Tool` della [timeline](../README.md#timeline-of-a-request-end-to-end-transaction). Non devo
quindi misurare niente di nuovo, ma **aggiungere una destinazione**:

```text
                                          ┌─► Application Insights   (tutto)
pagina web ─► agente ─► OpenTelemetry ────┤
                                          └─► Agent 365              (solo gli span dell'agente)
```

Nel codice, `configure_azure_monitor()` lascerà il posto a `use_microsoft_opentelemetry()`, che
gestisce entrambe. Punti da controllare al passo 3:

- **una sola configurazione:** non devo tenerle tutte e due, o rischio dati doppi;
- **ID dell'agente:** negli span deve esserci quello dell'identità creata in Entra, altrimenti Agent
  365 li rifiuta (`403`). Agent Framework ne mette uno suo, quindi va impostato;
- **`ENABLE_SENSITIVE_DATA`:** la nuova funzione ha un parametro proprio, `False` se non lo indico, che
  prevale sul valore nel file `.env`;
- **radice dell'esecuzione:** Agent 365 vuole `invoke_agent` in cima, mentre da noi sopra ci sono
  `POST /invoke-agent/query` e `mafwebagent`. Al passo 4 ho verificato che funziona lo stesso.

## Passo 1: preparare gli strumenti

### Cosa serve

| Requisito | Situazione |
|---|---|
| Licenza Microsoft 365 E7 o Agent 365 assegnata ad almeno un utente | OK |
| Ruolo Global Administrator (o qualcuno che approvi i permessi) | OK |
| Nel tenant: applicazione Entra "Agent 365 CLI", gestita da Microsoft | OK |
| Azure CLI con login attivo | OK |
| .NET 10 SDK | OK (10.0.405, accanto alla 9) |
| Sul PC: programma a riga di comando `a365` | OK (3.0.6) |
| GitHub CLI `gh`, con il comando `gh skill` | OK (2.108.0) |
| Agent 365 Skills | OK (8 skill) |
| PowerShell 7, usato dalla CLI per i permessi in Microsoft Graph | OK (7.6.11) |
| Da WSL: un modo per aprire il browser di Windows | OK (`wslview`) |

### Programma e applicazione: perché "Agent 365 CLI" compare due volte

Il **programma** `a365` è quello che lancio dal terminale. L'**applicazione** in Entra è l'identità con
cui il programma si presenta quando faccio login. È lo stesso schema di Azure CLI, che ho già usato per
ottenere uno user token per le mie API. Cambia la **risorsa** per cui si chiede il token, ed è per
questo che stavolta non devo abilitare nulla:

| | `az` verso una mia API | `a365` |
|---|---|---|
| **Applicazione client** (di Microsoft, stesso ID in tutti i tenant) | Microsoft Azure CLI `04b07795-8ddb-461a-bbee-02f9e1bf7b46` | Agent 365 CLI `f54280f4-395e-4ea8-9e48-bf2d4952aa14` |
| **Risorsa** | La **mia** API, esposta dalla mia app registration | Microsoft Graph e i servizi Agent 365, che sono **di Microsoft** |
| **Chi autorizza il client** | Io, in *Expose an API → Authorized client applications* | Microsoft, che ha già predisposto i permessi |
| **Cosa devo fare** | Aggiungere l'ID del client alla mia app | Solo login |
| **La trovo in *Enterprise applications*?** | Non sempre: funziona anche se non c'è | Sì, e `a365` lo verifica |

In entrambi i casi ottengo uno **user token**: il programma agisce per conto mio e può fare solo ciò che
posso fare io. L'applicazione "Agent 365 CLI" è gestita da Microsoft: non le aggiungo permessi né
redirect URI.

> **Da non confondere con l'identità dell'agente**, che creo al passo 2. "Agent 365 CLI" serve a *me*
> per configurare le cose. Il blueprint e l'identità dell'agente servono all'*agente* per inviare la
> telemetria, con un token **senza utente** (S2S).

### Mettere al sicuro i segreti

Lo faccio **per primo**. La registrazione crea una credenziale per l'agente e la scrive in file del
progetto, su Linux in chiaro. In `.gitignore`, oltre a `.env`, ci sono quindi `a365.config.json`,
`a365.generated.config.json`, `appsettings.json` e `.a365-workspace-detection.local.json`.

### Installare

**1. .NET 10**, accanto alla versione 9, che resta disponibile:

```bash
curl -sSL https://dot.net/v1/dotnet-install.sh | bash -s -- --channel 10.0 --install-dir "$DOTNET_ROOT"
dotnet --list-sdks
```

**2. La CLI di Agent 365:**

```bash
dotnet tool install --global Microsoft.Agents.A365.DevTools.Cli
echo 'export PATH="$PATH:$HOME/.dotnet/tools"' >> ~/.bashrc
source ~/.bashrc
a365 --version
```

**3. GitHub CLI**, dal repository ufficiale, perché la versione di Ubuntu 24.04 è troppo vecchia per
`gh skill`:

```bash
sudo mkdir -p -m 755 /etc/apt/keyrings
wget -nv -O- https://cli.github.com/packages/githubcli-archive-keyring.gpg \
  | sudo tee /etc/apt/keyrings/githubcli-archive-keyring.gpg > /dev/null
sudo chmod go+r /etc/apt/keyrings/githubcli-archive-keyring.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" \
  | sudo tee /etc/apt/sources.list.d/github-cli.list > /dev/null
sudo apt update && sudo apt install -y gh
gh auth login
```

**4. Le skill**, nel mio profilo per non aggiungerle al repo. Prima scarico il repository ufficiale, poi
le installo da lì:

```bash
git clone --depth 1 https://github.com/microsoft/agent365-skills.git ~/git_repos/agent365-skills
gh skill install ~/git_repos/agent365-skills --from-local --all --dir ~/.agents/skills
ls ~/.agents/skills
```

> La documentazione propone `gh skill add microsoft/agent365-skills`. Con il mio account si blocca con
> *"Resource protected by organization SAML enforcement"*, perché il token di `gh` non è autorizzato per
> l'organizzazione Microsoft. Con il clone il problema non si pone. Inoltre alcune skill usano il file
> `plugins/agent365/shared/agent-detection.md`, che l'installazione non copia ma che nel clone c'è.

Poi riavvio VS Code, così l'assistente le vede.

**5. PowerShell.** Il mio PC è ARM64 e il pacchetto `apt` c'è solo per Intel/AMD, quindi lo installo con
`dotnet`. Indico la versione perché la 7.6 è quella fatta per .NET 10:

```bash
dotnet tool install --global PowerShell --version 7.6.11
pwsh --version
```

**6. Il browser.** La CLI apre il browser per il login, ma in Ubuntu su WSL non ce n'è uno: senza questo
passaggio resta ferma su *"Opening browser for authentication..."*. `wslview` apre quello di Windows:

```bash
sudo apt install -y wslu
echo 'export BROWSER=wslview' >> ~/.bashrc
source ~/.bashrc
xdg-open https://entra.microsoft.com    # prova: deve aprirsi in Windows
```

### Controllare

```bash
cd ~/git_repos/AgentsToolkitProjects/07-maf-webagent
a365 setup requirements
```

Il comando esegue controlli e, se mancano, installa da solo i moduli PowerShell di Microsoft Graph. Chiede
il login **due volte**: prima nel browser, poi con un codice da inserire in
`https://login.microsoft.com/device`. In entrambi i casi uso l'utente del tenant, non quello aziendale.

Esito:

| Controllo | Risultato |
|---|---|
| PowerShell Modules | Pass |
| Azure Authentication | Pass |
| Client App Configuration (`f54280f4-...`, l'applicazione di Microsoft) | Pass |
| Frontier Preview Program | Avviso da ignorare: serve solo per gli *AI teammate* |

> Se il tenant blocca il login con codice compare `AADSTS530035`: in quel caso eseguo la CLI da Windows.

## Passo 2: registrare l'agente

```bash
a365 setup all --agent-name maf-webagent --authmode s2s --dry-run    # mostra cosa farebbe
a365 setup all --agent-name maf-webagent --authmode s2s
```

È lo stesso comando che lancerebbe la skill `make-a365-agent`. Non uso `--m365`, che serve a ricevere
messaggi da Teams, né `--aiteammate`.

| Oggetto creato | A cosa serve |
|---|---|
| **Blueprint** | Il modello dell'agente in Entra. Custodisce le credenziali |
| **Agent identity** | L'identità di questo agente. È l'ID da usare nella telemetria |
| **Agent registration** | Lo fa comparire nel registry e lo autorizza a inviare la telemetria |

Le impostazioni finiscono in `.env`, in aggiunta a quelle che c'erano già.

### Attenzione a

- **Il client secret viene stampato a schermo.** Se condivido l'output lo tolgo; se mi sfugge, ne genero
  uno nuovo nel blueprint e aggiorno `.env` e `a365.generated.config.json`.
- **Permessi più ampi del necessario.** Il consenso concede al blueprint permessi delegati su tutto il
  tenant, tra cui `Mail.ReadWrite`, `Mail.Send` e `Files.ReadWrite.All`. La simulazione non li elenca.
  Questo agente non li usa, quindi li ho revocati tutti. Resta solo il ruolo applicativo
  `AgentIdentity.CreateAsManager`, con cui il blueprint gestisce le sue identità.
- **Due ID simili in `.env`.** `AGENT365OBSERVABILITY__AGENTID` è l'identità dell'agente, mentre
  `AGENT_ID` è il **blueprint**: usarlo nella telemetria darebbe `403`.

### Come l'agente ottiene il token

```text
blueprint + secret ──► token intermedio (fmi_path = ID dell'agente) ──► token dell'agente per Agent 365
```

Il token finale è *app-only* e non contiene né ruoli né scope: l'autorizzazione deriva dalla
registrazione, non da un permesso.

## Passo 3: modificare il codice

### 3.1 Una sola configurazione

In `monitoring_appinsights.py`, `use_microsoft_opentelemetry()` prende il posto di
`configure_azure_monitor()`:

| | Prima | Adesso |
|---|---|---|
| **Pacchetto** | `azure-monitor-opentelemetry` | `microsoft-opentelemetry` |
| **Import** | `azure.monitor.opentelemetry` | `microsoft.opentelemetry` |
| **Destinazioni** | Application Insights | Application Insights, Agent 365, OTLP, console |

```python
use_microsoft_opentelemetry(
    enable_azure_monitor=True,   # destinazione 1: Application Insights
    enable_a365=True,            # destinazione 2: Agent 365
    enable_sensitive_data=os.environ.get("ENABLE_SENSITIVE_DATA", "false").lower() == "true",
)
```

- **Le destinazioni vanno chieste:** senza nessun `enable_...` la telemetria finisce solo sulla console.
- **`enable_sensitive_data` va indicato:** se manca vale `False` e la variabile in `.env` viene ignorata.
- **Per Agent 365 `enable_a365=True` non basta:** servono anche il token (3.2), gli ID negli span (3.3) e
  `ENABLE_A365_OBSERVABILITY_EXPORTER=true` in `.env`.

**Controllo:** apro la home page e in Application Insights trovo ancora la richiesta `GET /` con il suo
log, collegati come prima.

### 3.2 Il token

`a365_token.py` esegue la catena vista al passo 2. La funzione `get_token(agent_id, tenant_id)` va
passata alla configurazione:

```python
    a365_use_s2s_endpoint=True,      # l'agente si autentica come sé stesso
    a365_token_resolver=get_token,
```

- Il primo token si chiede con una POST diretta, perché MSAL per Python non gestisce bene `fmi_path`. Il
  secondo lo chiede `ClientAssertionCredential` di `azure-identity`, che lo conserva e lo rinnova da sé.
- Se qualcosa va storto la funzione scrive l'errore nel log e restituisce `None`: un problema di
  telemetria non deve fermare l'agente.

### 3.3 Gli ID negli span

Agent 365 scarta gli span che non dicono di quale agente e di quale tenant sono. In `main.py`:

- `Agent(id=AGENT_ID, ...)` usa l'ID dell'identità registrata, non uno generato da Agent Framework;
- `agent365_context(...)`, in `a365_context.py`, avvolge l'esecuzione e aggiunge agli span gli altri dati.

| Dato | Valore |
|---|---|
| Tenant, agente, blueprint | Da `.env` |
| Chiamante | Lo **sponsor**, dalle variabili `AGENT365OBSERVABILITY__SPONSOR*` che ho aggiunto in `.env` |
| IP del chiamante | Quello del browser |
| Conversazione | Un ID nuovo per ogni domanda, perché l'agente non ha memoria |
| Canale | `web` |

Due effetti da conoscere:

- **Il baggage viaggia negli header.** Questi dati passano per il *baggage* di OpenTelemetry, che di norma
  viene copiato in **ogni** chiamata HTTP in uscita: l'email dello sponsor arriverebbe anche al server MCP.
  Con `OTEL_PROPAGATORS=tracecontext`, impostato in `monitoring_appinsights.py`, non succede.
- **I messaggi dipendono da `ENABLE_SENSITIVE_DATA`.** Agent 365 considera obbligatori domanda e risposta
  negli span, ma Agent Framework li registra solo con `true`. Finiscono così anche in Application
  Insights.

**Controllo:** faccio una domanda. Agent 365 risponde `200` con `"rejectedSpans": 0`, e la stessa richiesta
è anche in Application Insights. Vengono inviati solo `invoke_agent`, `chat` ed `execute_tool`.

> Ogni uso di un tool genera due span `execute_tool`, uno di Agent Framework e uno del client MCP: in
> Defender risulta quindi doppio.

## Passo 4: ritrovare la domanda nei portali

Ho fatto **una** domanda, per cui l'agente ha usato il tool di MS Learn una volta. I dati non sono
immediati: in admin center e Defender li ho visti dopo alcuni minuti.

### Microsoft 365 admin center

In [Agents](https://admin.cloud.microsoft/#/agents/all) apro `maf-webagent Agent`, scheda **Activity**:
1 sessione e 1 utente attivo. L'utente è lo **sponsor**, quindi resta 1 chiunque usi la pagina.

### Defender

In [Advanced hunting](https://security.microsoft.com/v2/advanced-hunting):

```kusto
CloudAppEvents
| where Timestamp > ago(3h)
| where ActionType in ("InvokeAgent", "InferenceCall", "ExecuteToolBySDK")
| where RawEventData has "<ID dell'identità dell'agente>"
| project Timestamp, ActionType,
          Conversation = tostring(coalesce(RawEventData.ConversationId, RawEventData.CopilotEventData.ConversationId)),
          Tool = tostring(RawEventData.ToolName),
          RawEventData
| order by Timestamp asc
```

| In Defender | Righe | Nella timeline di Application Insights |
|---|---|---|
| `InvokeAgent` | 1 | `Invoke Agent` |
| `InferenceCall` | 2 | `LLM` |
| `ExecuteToolBySDK` | 2 | `Execute Tool`, registrato due volte |

L'ID di conversazione è lo stesso nei due posti: permette a chi lavora sulla sicurezza di passare allo
sviluppatore un caso preciso. Per farlo uso quello di `InvokeAgent` o `ExecuteToolBySDK`.

> **Non quello di `InferenceCall`.** Dalla seconda chiamata al modello in poi, Agent Framework lo
> sostituisce con l'ID della risposta di Azure OpenAI (`resp_...`): se filtro per conversazione, quelle
> righe non compaiono. Per fissarlo esiste solo una funzione interna della libreria, che preferisco non
> usare.

> Se la query resta su *Loading* o risponde *"An unexpected error occurred"*, è un problema temporaneo di
> Defender: dopo qualche minuto funziona.

### Purview

Defender risponde a *"c'è un attacco?"*, Purview a *"i dati sono trattati secondo le regole?"*.

**Audit** ([link](https://purview.microsoft.com/audit/auditsearch)) è il registro di ciò che è successo.
Cerco per intervallo di tempo, **in UTC**, e per *Record types* `AIInvokeAgent`, `AIExecuteTool` e
`AIInferenceCall`. La ricerca è un job che prosegue anche a pagina chiusa. I dati possono arrivare dopo
più di un'ora: se non trovo nulla, ripeto la ricerca più tardi.

Esito: 46 eventi, gli stessi che Application Insights registra per quelle 5 domande. La colonna *User* è
compilata solo per `InvokeAgent`: nelle altre righe indicherebbe l'account utente **dell'agente**, che
quello standard non ha.

**DSPM** (*Data Security Posture Management*) è la vista sui dati sensibili:

- **AI observability:** gli agenti attivi e quanti hanno avuto interazioni con dati sensibili;
- **Discover → Activity explorer → AI activities:** le singole interazioni e i dati sensibili rilevati.

**Prova con un dato sensibile.** Ho scritto in una domanda un IBAN di esempio, valido. Non un numero di
carta di prova: Purview li ignora apposta. Esito, circa due ore dopo:

| Cosa cercavo | Esito |
|---|---|
| Le interazioni | Ci sono tutte, 55 su 55 |
| L'IBAN riconosciuto come dato sensibile | **No**, la colonna *Sensitive info type* è vuota |
| Il testo di domanda e risposta | **Sì**, ma solo dopo essermi aggiunto al gruppo di ruoli *Data Security AI Content Viewers* |

Purview quindi riceve il contenuto senza nessuna *collection policy*, ma non lo ha classificato. Non so se
sia un ritardo o un limite per gli agenti standard: da ricontrollare il giorno dopo.

**Messaggio chiave:** in Purview nemmeno il Global Administrator legge le domande senza un ruolo apposito.
In Application Insights le legge chiunque possa leggere quella risorsa.

> **Da non confondere con *Data Security Investigations***, che serve a indagare su un incidente e chiede
> di attivare la fatturazione a consumo.
