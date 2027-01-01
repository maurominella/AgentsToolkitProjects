# Portare un agente web in Agent 365

Racconto passo passo di come prendo `07-maf-webagent`, un agente con la sua pagina web e **senza**
Teams né Copilot, e lo rendo visibile a chi deve governarlo.

> Documentazione verificata il 1° gennaio 2027. Agent 365 cambia in fretta: prima di rifare la demo
> ricontrollo i link.

## Stato di avanzamento

| Passo | Cosa succede | Stato |
|---|---|---|
| [0](#passo-0-capire-dove-voglio-arrivare) | Capisco cosa significa "integrare" e scelgo la strada | Fatto |
| [1](#passo-1-preparare-gli-strumenti) | Preparo gli strumenti sul mio PC | In corso |
| 2 | Registro l'agente: blueprint e identità in Entra | Da fare |
| 3 | Modifico il codice: una sola telemetria, due destinazioni | Da fare |
| 4 | Faccio una domanda e la ritrovo in admin center, Defender e Purview | Da fare |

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

La scelta S2S ha una conseguenza: per Agent 365 chi "chiama" l'agente non è la persona davanti alla
pagina, che è anonima, ma lo **sponsor**, cioè il responsabile dell'agente. Per vedere i singoli
utenti dovrei aggiungere il login.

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
  `GET /invoke-agent/query` e `mafwebagent`. È da verificare se crea problemi.

## Passo 1: preparare gli strumenti

### Cosa serve

| Requisito | Situazione |
|---|---|
| Licenza Microsoft 365 E7 o Agent 365 assegnata ad almeno un utente | OK |
| Ruolo Global Administrator (o qualcuno che approvi i permessi) | OK |
| Nel tenant: applicazione Entra "Agent 365 CLI", gestita da Microsoft | OK |
| Azure CLI con login attivo | OK |
| .NET 10 SDK | **Manca** (ho la 9) |
| Sul PC: programma a riga di comando `a365` | **Manca** |
| GitHub CLI `gh`, con il comando `gh skill` | **Manca** |
| Agent 365 Skills | **Mancano** |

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
progetto: `.env` era già ignorato da Git, e in `.gitignore` ho aggiunto i file generati da Agent 365.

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

**4. Le skill**, nel mio profilo (`--scope user`) per non aggiungerle al repo:

```bash
gh skill install microsoft/agent365-skills --all --agent github-copilot --scope user
```

Alla fine riavvio VS Code, così l'assistente le vede.

### Controllare

```bash
a365 setup requirements    # verifica i prerequisiti e, se serve, propone come sistemarli
```

Su WSL il login avviene con un **codice da inserire nel browser** (device code). Se il tenant lo
blocca compare l'errore `AADSTS530035`: in quel caso eseguo la CLI da Windows.
