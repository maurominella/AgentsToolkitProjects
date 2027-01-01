# Git: come lavoro con branch e tag

Appunti su come faccio avanzare il progetto una milestone alla volta, potendo sempre tornare a un
punto precedente per fare delle prove.

**In una frase:** un tag è un segnalibro fisso, un branch è dove lavoro, e niente arriva su GitHub
senza `git push`.

> I nomi usati qui sono di esempio. In questo repo i nomi reali sono, per ora,
> `07-step0-baseline_tag`, `07-step1-appinsights_tag` e `dev-07-agent365_branch` (vedi il
> [README](../README.md#repeat-the-demo-git-workflow)).

## Far avanzare il progetto

**a)** Parto dal `main`.

**b)** Vado avanti a fare modifiche, e poi commit + push nel `main`.

**c)** Arrivo a un certo punto (es. prima milestone, con la baseline completa) che voglio considerare
un punto di partenza importante per fare test successivi riprendendo da lì. Invece di segnarmi il
numero del commit, creo un tag che chiamo `dev07-tag01-baseline`:

```bash
git tag -a dev07-tag01-baseline -m "Baseline"
git push origin dev07-tag01-baseline    # git push da solo NON invia i tag
```

**d)** Devo integrare App Insights senza compromettere la situazione a cui sono arrivato. Creo quindi
un nuovo branch basato sul tag appena creato, e vado avanti a lavorare su questo, facendo commit +
push quando serve. Questa fase non ha effetti sul `main`.

```bash
git switch -c dev07-branch01-appinsights dev07-tag01-baseline    # crea il branch e mi ci sposta
# ...modifiche e commit...
git push -u origin dev07-branch01-appinsights                    # la prima volta; poi basta git push
```

**e)** Quando sono soddisfatto della milestone 2, raggiunta con `dev07-branch01-appinsights`, faccio
queste cose:

1. "fondo" il branch nel `main`. Il merge **non** fa il push, e di solito non serve un altro commit:
   se nel frattempo il `main` non è cambiato, avanza semplicemente fino ai commit del branch;

   ```bash
   git switch main
   git merge dev07-branch01-appinsights
   ```

2. creo un nuovo tag allineato all'ultimo commit;

   ```bash
   git tag -a dev07-tag02-appinsights -m "App Insights"
   ```

3. faccio il push del `main` e del tag;

   ```bash
   git push origin main dev07-tag02-appinsights
   ```

4. elimino il branch in locale. Con `-d` Git lo elimina solo se il suo lavoro è già al sicuro, mentre
   `-D` forza l'eliminazione;

   ```bash
   git branch -d dev07-branch01-appinsights
   ```

5. elimino il branch anche in remoto.

   ```bash
   git push origin --delete dev07-branch01-appinsights
   ```

**f)** Proseguo ripetendo i passi **d)** ed **e)** per tutti gli avanzamenti del progetto.

## Tornare a un punto precedente

Se mi basta **guardare** i file, non serve nessun comando: su GitHub apro il menu a tendina dei
branch, scelgo la scheda **Tags** e seleziono il tag.

**g)** Se devo fare delle prove "a buttar via" riprendendo da un certo punto (es. dal tag
`dev07-tag01-baseline`), e non mi basta vederlo online, posso "staccarmi" da tutti i branch. Mi
ritrovo con i file di quel tag e posso fare test, ma non faccio mai commit o push. Alla fine torno al
`main`, perdendo tutte le modifiche fatte sopra al tag.

```bash
git switch --detach dev07-tag01-baseline    # non crea nessun branch
# ...prove, senza commit...
git switch --discard-changes main           # torna al main e scarta le modifiche
git clean -nd                               # mostra i file nuovi che verrebbero eliminati
git clean -fd                               # li elimina
```

> `--discard-changes` e `git clean -fd` cancellano in modo **definitivo**. I file ignorati da Git,
> come `.env`, non vengono toccati.

**h)** Se invece voglio che le modifiche possano essere memorizzate, creo un nuovo branch basato sul
tag. Su questo branch posso fare commit e push, che restano svincolati dagli altri branch.

```bash
git switch -c test-over-tag01-branch dev07-tag01-baseline    # senza --detach
```

**i)** Se poi voglio ripartire dalla milestone di Agent 365, creo un nuovo branch
`dev07-branch04-finalscenario` e proseguo come al punto **d)**. Parto dal **tag**, perché il branch di
quella milestone l'ho già eliminato al punto **e)**.

```bash
git switch -c dev07-branch04-finalscenario dev07-tag03-agent365
```

## Da ricordare

| Voglio... | Comando | Serve un branch? |
|---|---|---|
| guardare i file | scheda **Tags** su GitHub | No |
| fare prove da buttare | `git switch --detach <tag>` | No |
| fare prove da conservare, o un nuovo step | `git switch -c <branch> <tag>` | Sì |

- Quando cambio branch o tag possono cambiare anche i pacchetti Python: nella cartella del progetto
  lancio `uv sync`.
- Git non riporta indietro ciò che sta fuori dal repo: le risorse Azure, gli oggetti in Entra e il
  file `.env`.
