# Agent 365: integrazione manuale e con la skill a confronto

Lo stesso agente portato in Agent 365 in tre modi:

| | Manuale | Skill, prova 1 | Skill, prova 2 |
|---|---|---|---|
| **Dove** | `main`, tag `07-step2-agent365-s2s_tag` | Branch `agent365_with_skills_branch` | Branch `agent365_entraauth_branch` |
| **Agente registrato** | `maf-webagent` | `maf-webagent2` | `maf-webagent-entra` |
| **Partenza** | Application Insights, pagina anonima | Application Insights, pagina anonima | Nessuna telemetria, **login con Entra** |
| **Modello dell'assistente** | - | Più vecchio, non annotato | **Claude Opus 5.6** |
| **Durata** | - | Circa 40 minuti | Meno di 15 |

Il racconto della versione manuale è in [agent365_enable.md](agent365_enable.md).

> Prove dell'1 e 2 gennaio 2027, con le Agent 365 Skills 1.1.0 (`1505a6d`) e GitHub Copilot in VS Code, su
> un solo agente (Python, Agent Framework, FastAPI). Tra le due prove della skill sono cambiati **insieme**
> modello e punto di partenza: non so con certezza quale abbia contato di più.

## In breve

**La skill funziona, anche con FastAPI che non cita, ma il risultato può variare molto.** Con la stessa
versione della skill, la prima volta la telemetria era incompleta e contava doppio; la seconda era corretta
quasi in tutto, e attribuita alla persona giusta.

**In entrambi i casi l'app rispondeva bene**: dall'esterno la differenza non si nota. Per questo serve
sempre la [lista di controllo](#lista-di-controllo).

## Cosa è uguale

- **La registrazione.** La skill lancia lo stesso comando, `a365 setup all`, e crea gli stessi oggetti.
- **I permessi troppo ampi**, concessi da quel comando: posta, chat e file di tutto il tenant. Vanno revocati
  sempre. Nella prova 2 la skill lo ha segnalato.
- **L'autenticazione S2S**, che non richiede utenti connessi.
- **I segreti**, che non finiscono in Git.

## Il codice

| | Manuale | Skill, prova 1 | Skill, prova 2 |
|---|---|---|---|
| **Righe Python aggiunte** | 130 | 364 | 298 |
| **Span doppi** | Solo i tool, 2 volte | Modello 2 volte, tool 3 | **Nessuno** |
| **ID dell'agente** | Corretto | Uno span con ID casuale, scartato | Corretto |
| **ID di conversazione e canale** | Presenti | Mancano | Presenti |
| **IP del chiamante** | Presente | Manca | Manca |
| **Chiamante** | Lo sponsor | Il blueprint, che non è una persona | **L'utente connesso**, trovato da sola |
| **Inviare telemetria senza il testo** | Sì, `ENABLE_SENSITIVE_DATA=false` | Sì | No: tutto o niente |
| **Verifica finale** | In tutti i portali | Nessuna, invio lasciato spento | Una domanda di prova, accettata |

## I portali

| | Manuale | Skill, prova 1 | Skill, prova 2 |
|---|---|---|---|
| **Activity, sessioni** | Tutte | Tutte | Tutte |
| **Activity, utenti** | 1, lo sponsor | 1 finto, il blueprint | **2 persone reali** |
| **Purview, eventi** | Tutti | Tutti, con i doppioni | Tutti |
| **Purview, testo nella riga con l'utente** | **Si legge** | *"Unable to display this prompt"* | Vuoto, `[]` |
| **Purview, testo nelle altre righe** | Non controllato | Non controllato | Si legge, in `InferenceCall` |
| **Purview, IBAN riconosciuto** | No, dopo 13 ore | No, dopo 9 ore | Non ancora, dopo 15 minuti |

- **Il testo nella riga con l'utente.** Negli span c'è sempre. Nella prova 2 parte come struttura JSON
  invece che come testo semplice: è la causa più probabile del campo vuoto, non verificata. Chi indaga deve
  quindi collegare due righe diverse, quella con il nome e quella con il testo.
- **I ritardi.** Nella prova 2 il secondo utente è comparso circa 10 minuti dopo il primo, anche se le due
  domande erano a un minuto di distanza.

## Cosa dire a un cliente

| Domanda | Risposta |
|---|---|
| La skill funziona con qualsiasi agente? | No: supporta alcuni linguaggi e framework. Con FastAPI si è adattata, ma non è un caso dichiarato |
| Servono utenti connessi? | Non per inviare la telemetria. Servono per sapere **chi** ha fatto la domanda |
| Basta lanciarla? | No: usare un modello recente, far rivedere il codice a uno sviluppatore e provare fino ai portali |
| Purview riconosce gli usi impropri? | Registra chi, quando e cosa. Il riconoscimento automatico non è dimostrato, e probabilmente richiede policy |
| È un lavoro per l'IT? | Integrare è da sviluppatori, una volta per agente. L'IT lavora dai portali |
| Serve sempre tutto questo? | No: per Copilot Studio, Agent Builder e Foundry Microsoft dichiara l'integrazione già inclusa |

**Da chiedere subito:** con quale piattaforma o linguaggio e framework sono costruiti gli agenti, dove
girano, come si autenticano verso il modello, se gli utenti fanno login, se il testo delle conversazioni può
essere inviato, cosa si intende per "uso improprio".

## Lista di controllo

Vale per qualsiasi integrazione, manuale o con la skill:

- [ ] L'invio è acceso e una domanda di prova non produce errori nei log.
- [ ] Gli span hanno l'ID dell'**identità** dell'agente, non del blueprint né uno casuale.
- [ ] Ogni chiamata al modello e a un tool compare una volta sola.
- [ ] Ci sono ID di conversazione, canale e IP.
- [ ] Con **due utenti diversi**, Activity mostra due utenti.
- [ ] L'agente compare in admin center, Defender e Purview, e il testo si legge.
- [ ] I permessi delegati non necessari sono stati revocati dal blueprint.
- [ ] Nessun segreto in Git, nessun dato personale negli header o negli URL.
- [ ] L'applicazione di partenza funziona ancora, compresa la telemetria che aveva già.
