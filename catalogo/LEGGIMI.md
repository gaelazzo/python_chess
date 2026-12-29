# Il catalogo di Hires Chess

Il servizio del sito che tiene il materiale da studiare comune a tutti: aperture, tattiche e finali. Chiunque lo
sfoglia e prende un insieme senza entrare; chi è entrato con Lichess può proporne uno; un amministratore lo approva
prima che compaia. È separato da BrainMaster, che resta il servizio delle lezioni: se un insieme di tattiche merita un
corso, lo si crea in BrainMaster come oggi.

Il programma è gratuito e il servizio non chiama niente a pagamento: parla solo con Lichess, per sapere chi è entrato.

La pagina lo usa dalla schermata **Catalog** (`web/py/catalogo_sito.py`); il suo indirizzo lo fissa il sito, in
`web/sito.json` (`"catalogo": "https://..."`, senza `/api/`), e il servizio deve ammettere la pagina in
`cors_origins`.

## Chi è chi

- **Chi sfoglia**: nessun accesso. Vede gli insiemi approvati e li scarica; può segnalarne uno (una risposta
  sbagliata, un problema di diritti) anche senza entrare, perché chi ha i diritti su un materiale può non avere un
  account Lichess.
- **Chi propone**: è entrato con Lichess nella pagina (Setup). La pagina manda il suo token (`Authorization:
  Bearer ...`), il servizio chiede a Lichess di chi è (`GET /api/account`) e ricorda la risposta 10 minuti sotto
  un'impronta del token: il token non si salva da nessuna parte. Chi propone si vede le sue proposte con lo stato e
  il motivo di un rifiuto.
- **Gli amministratori**: gli account Lichess scritti in `amministratori` nella configurazione. Approvano, rifiutano,
  tolgono, chiudono le segnalazioni, bloccano un account.

## Diritti: che cosa si tiene e che cosa si controlla

Mosse e posizioni giocate sono fatti; commenti e analisi scritte sono dell'autore; studi e problemi composti sono del
compositore; una raccolta copiata in blocco da un prodotto commerciale è protetta come raccolta. Per questo:

- **La pulizia (`pulizia.py`) tiene solo posizioni e mosse.** Dalle partite toglie commenti, simboli, nomi dei
  giocatori, date, luogo, annotatore; restano `Event` (al più 80 caratteri: il nome della linea o della posizione),
  `Result`, `ECO`, `FEN`. Dalle posizioni di tattica toglie giocatori, data, la mossa giocata, le statistiche della
  base; restano `fen`, la mossa giusta `ok`, la partita fino alla posizione `moves`, `eco`. Il rapporto dice quanto
  ha tolto.
- **Accetta solo testo di partite (aperture e finali) e posizioni (tattiche)**, mai i libri di aperture: la loro
  origine non si può verificare.
- **Limiti**: posizioni o mosse per insieme, proposte in attesa per persona, proposte in 30 giorni per persona, così
  nessuno può travasare una banca dati intera.
- **Segnali per l'amministratore, non verdetti**: quante posizioni sono senza la partita da cui vengono (potrebbero
  essere studi d'autore), quante sono nelle raccolte in pubblico dominio (tabella `noti`), se lo stesso contenuto era
  già stato rifiutato o tolto, che cosa ha già proposto la stessa persona.
- **Le persone**: chi propone scrive da dove viene il materiale e dichiara che è suo o libero e che si può
  condividere; un amministratore approva; chiunque segnala; un insieme si toglie subito. Ogni proposta e ogni
  decisione restano nel registro, con chi e quando. Chi ha già scaricato un insieme poi tolto ne tiene la copia nel
  proprio browser.

Lo stesso contenuto (stessa impronta dopo la pulizia) non si propone due volte mentre è in attesa o nel catalogo.

## Le chiamate

Tutte rispondono JSON; un errore è `{"error": "<frase per l'utente>"}` col suo stato.

| Chiamata | Chi | Che cosa |
| --- | --- | --- |
| `GET /api/info` | tutti | generi, livelli, tipi di segnalazione, limiti |
| `GET /api/sets?genre=&level=&theme=&eco=&q=&order=popular\|new` | tutti | gli insiemi approvati, senza contenuto |
| `GET /api/sets/<id>` | tutti | un insieme approvato (l'autore e gli amministratori lo vedono in ogni stato, col rapporto) |
| `GET /api/sets/<id>/content` | tutti | il contenuto (`format`: `pgn` o `positions`); conta uno scaricamento, ma non quando guarda un amministratore o l'autore |
| `POST /api/sets/<id>/report` | tutti | `{type: mistake\|rights\|other, text, contact?}` |
| `GET /api/me` | entrato | utente, amministratore, bloccato, le sue proposte con lo stato |
| `POST /api/proposals` | entrato | `{genre, title, description, level, themes[], eco[], origin, declaration: true, content}`; `content` è il PGN, o per le tattiche l'elenco delle posizioni |
| `GET /api/admin/sets?state=pending` | amministratore | gli insiemi di uno stato, con i segnali |
| `POST /api/admin/sets/<id>/approve`, `/reject`, `/remove` | amministratore | `{reason}`, obbligatorio per rifiutare e togliere |
| `GET /api/admin/reports?state=open\|closed\|all` | amministratore | le segnalazioni |
| `POST /api/admin/reports/<id>/close` | amministratore | `{outcome}` |
| `POST /api/admin/users/<account>/block`, `/unblock` | amministratore | `{reason}` per bloccare |
| `GET /api/admin/log` | amministratore | il registro |

Generi: `openings` (partite dalla posizione iniziale, con le varianti), `tactics` (posizioni con la mossa giusta),
`endgames` (posizioni con `FEN`, con le mosse della soluzione se ci sono). Livelli: `beginner`, `intermediate`,
`advanced`.

## Configurazione

`catalogo/dati/config.json` (la cartella `dati` non va nel repository), sul modello di `config.esempio.json`:

- `database`: il file SQLite, relativo alla cartella della configurazione;
- `amministratori`: gli account Lichess;
- `cors_origins`: le pagine che possono chiamare il servizio (schema, host e porta), per esempio quella del sito;
- `host`, `porta`; `proxy`: quanti proxy ci sono davanti (per leggere l'indirizzo vero di chi chiama), 0 se nessuno;
- `limiti`: byte di una proposta, elementi per genere (mosse per le aperture, posizioni per tattiche e finali),
  proposte in attesa, proposte in 30 giorni, e i limiti delle richieste per indirizzo (tutte, proposte,
  segnalazioni).

## Avviarlo

Dalla radice del repository, con le librerie di `catalogo/requirements.txt`:

    python -m catalogo.avvia catalogo/dati/config.json

Serve con waitress su `http://<host>:<porta>/api/`. Su internet va dietro un server con HTTPS (e `proxy` a 1).

## I test

`tests/catalogo/` (con gli altri: `python -m pytest`): la pulizia, e il servizio con Lichess finto: sfogliare,
proporre, i controlli dei campi, l'accesso, lo stesso insieme due volte, i limiti di una persona e delle richieste,
le decisioni, le segnalazioni, il blocco, le posizioni in pubblico dominio, le chiamate dalla pagina; e la domanda a
Lichess (ricordata, mai il token).
