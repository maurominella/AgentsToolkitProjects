# Agent 365: integrazione manuale e con la skill a confronto

Stesso agente, stesso punto di partenza (`07-step1-appinsights_tag`), due strade per portarlo in
Agent 365:

| | Manuale | Con la skill |
|---|---|---|
| **Dove** | `main`, tag `07-step2-agent365-s2s_tag` | Branch `agent365_with_skills_branch` |
| **Agente registrato** | `maf-webagent` | `maf-webagent2` |
| **Racconto** | [agent365_enable.md](agent365_enable.md) | Questo documento |

> Prova del 1-2 gennaio 2027, con le Agent 365 Skills 1.1.0 (`1505a6d`) e GitHub Copilot in VS Code. È
> **una sola esecuzione**, su un solo agente (Python, Agent Framework, FastAPI): con un'altra versione
> della skill o un altro modello il risultato può cambiare.

## In breve

**La skill ha fatto da sola la registrazione e gran parte del codice, adattandosi anche a FastAPI, che non
cita. Ma la telemetria che produce è incompleta e conta doppio, e dall'esterno non si nota: l'agente
risponde bene e non compaiono errori all'utente.**

Le due strade si completano: la skill fa risparmiare lavoro, la versione manuale insegna cosa controllare.

## Cosa è uguale

- **La registrazione.** La skill lancia lo stesso comando, `a365 setup all`, e crea gli stessi oggetti:
  blueprint, identità, registrazione.
- **I permessi troppo ampi.** Li concede quel comando, quindi sono da revocare in entrambi i casi.
- **L'autenticazione S2S**, con la stessa catena di token e lo stesso endpoint.
- **Application Insights**, che continua a ricevere i dati con una sola configurazione.
- **I segreti**, che non finiscono in Git.

## Cosa cambia

Il confronto sugli span riguarda una domanda per ciascuna versione.

| | Manuale | Con la skill |
|---|---|---|
| **Righe Python aggiunte** | 130 | 364 |
| **Span dell'agente** | Solo quelli di Agent Framework | Aggiunge i propri a quelli di Agent Framework |
| **2 chiamate al modello diventano** | 2 span | **4** |
| **Ogni uso di un tool diventa** | 2 span | **3** |
| **`invoke_agent`** | 1 | **2**, di cui uno con ID casuale, scartato prima dell'invio |
| **ID di conversazione** | Uno per domanda | **Manca** |
| **Chiamante** | Lo sponsor, una persona | **Il blueprint**: le variabili dello sponsor restano da compilare |
| **Canale e IP** | Presenti | **Mancano** |
| **Dati negli header HTTP in uscita** | Solo `traceparent` | Anche ID di tenant e agente, inviati pure al server MCP |
| **Domanda nell'URL registrato** | No, usa `POST` | Sì, resta la `GET` di partenza |
| **Managed identity** | Da aggiungere | **Già prevista** |
| **Verifica finale** | Fatta, in tutti i portali | Non fatta: lascia l'invio spento (`ENABLE_A365_OBSERVABILITY_EXPORTER=false`) |

Microsoft indica come obbligatori ID di conversazione, canale e IP. Senza il primo, l'esecuzione non
dovrebbe comparire in *Activity* né nelle viste di Defender dedicate agli agenti.

Il codice aggiunto dalla skill porta il commento *"best-effort instrumentation (verify against official
sample)"*: la necessità di una verifica è dichiarata.

## Cosa si vede nei portali

| | Manuale | Con la skill |
|---|---|---|
| **Admin center, Activity** | Sì | *Da verificare* |
| **Defender** | Sì, tutti gli eventi | *Da verificare*: attesi 11 eventi per la domanda dell'1:22 |
| **Purview** | Sì, con il testo di domande e risposte | *Da verificare* |

Per entrambe, l'invio è riuscito per gli span con l'ID corretto: nella versione manuale lo conferma la
risposta di Agent 365, in quella con la skill l'assenza di errori nei log.

In Purview un IBAN di prova **non è stato riconosciuto** come dato sensibile, nella versione manuale.
*Da ricontrollare.*

## Com'è andata con la skill

1. Ha rilevato correttamente linguaggio, framework e assenza di Teams, chiedendo conferma.
2. Ha installato anche il modulo Az PowerShell, lento da scaricare, che nella versione manuale non è servito.
3. La prima registrazione è stata annullata: il consenso nel browser ha un limite di 3 minuti. Rilanciata,
   ha riusato ciò che esisteva già.
4. Ha scritto il codice usando il ciclo di vita di FastAPI al posto di quello di `aiohttp` dei suoi esempi.

## Cosa dire a un cliente

| Domanda | Risposta |
|---|---|
| La skill funziona con qualsiasi agente? | No: supporta alcuni linguaggi e framework. Con FastAPI si è adattata, ma non è un caso dichiarato |
| Servono utenti connessi? | Non per la telemetria |
| Basta lanciarla? | No: il risultato va rivisto da uno sviluppatore e provato fino ai portali |
| Purview riconosce gli usi impropri? | Registra domande e risposte. Il riconoscimento non è dimostrato, e probabilmente richiede policy |

**Da chiedere subito:** linguaggio e framework, dove gira l'agente, come si autentica verso il modello, se
gli utenti fanno login, cosa si intende per "uso improprio".

## Lista di controllo

Vale per qualsiasi integrazione, manuale o con la skill:

- [ ] L'invio è acceso e una domanda di prova non produce errori nei log.
- [ ] Gli span hanno l'ID dell'**identità** dell'agente, non del blueprint né uno casuale.
- [ ] Ogni chiamata al modello compare una volta sola.
- [ ] Ci sono ID di conversazione, canale, IP e un chiamante reale.
- [ ] L'agente compare in admin center, Defender e Purview.
- [ ] I permessi delegati non necessari sono stati revocati dal blueprint.
- [ ] Nessun segreto in Git, nessun dato personale negli header o negli URL.
- [ ] L'applicazione di partenza funziona ancora, compresa la telemetria che aveva già.
