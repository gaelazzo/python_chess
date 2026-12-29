# Hires Chess Trainer nel browser

La versione web è una nuova interfaccia accanto a quella desktop, che resta com'è e completa. Le regole sono le
stesse: i moduli del desktop (`GameState`, `modes/board_session`, `analyzer`, `LearningBase`, le modalità in
`modes/`, `lichess_plans`, `repertoire_gaps`...) girano nel browser con Pyodide, così come sono. La pagina aggiunge
solo quello che nel browser va fatto in un altro modo: il disegno, il motore, la rete, i file.

## Le schermate

- **Analysis**: la scacchiera di analisi del desktop. Mosse e varianti cliccabili, commento e simbolo della mossa,
  promuovi o togli una variante, tronca; trasposizioni (Original, Twin, tasti J e N); blocco del verso (L); motore
  (E); libro delle aperture (B), le tue partite (Y), database Lichess (D), piani dei maestri con le frecce (G, poi
  1-9), idee per la struttura di pedoni (I), lacune del repertorio (X), il coach (C), salva come tattica (K); PGN da
  incollare, da file, da copiare o scaricare; partite di un file delle cartelle (O) e salvataggio in un file (S),
  poi automatico: la partita legata a un file vi si scrive a ogni modifica (*saved*, *saving…* accanto al nome; la
  casella **Save changes to the file automatically** lo spegne), anche dopo una riapertura della pagina, e mai sopra
  una partita diversa da quella aperta; **Tree view** mostra le mosse come albero del repertorio (le tue in grassetto,
  a ogni bivio le risposte dell'avversario, le linee di ogni ramo e dove finiscono, le tue mosse alternative, in
  rosso le lacune di X ancora senza risposta), con i clic e ↑ ↓ come nel testo;
  posizione da FEN o con l'editor grafico (U), come `position_setup.py`: tavolozza dei pezzi (clic destro o gomma
  per togliere), tratto, arrocchi, scacchiera vuota o iniziale, FEN da incollare; Invio applica, Esc annulla, e una
  posizione impossibile resta nell'editor col messaggio del desktop. Come sul desktop: → a un bivio fa scegliere la
  variante (↑ ↓, Invio; Esc annulla); ↑ ↓ portano alla mossa della riga sopra o sotto nel testo delle mosse; A
  annota con tutti i simboli del desktop, anche quelli della posizione (= ∞ ⩲ ± +− ⨀…); T il commento, V le mosse,
  P promuove, Canc tronca e Backspace toglie la variante, con la domanda prima; Shift+J cerca una posizione, Shift+X
  rifà la ricerca delle lacune; R partita nuova; nelle idee **View masters report** mostra tutto il rapporto dei
  maestri salvato da G; i testi dei pannelli e delle finestre si copiano (**Copy**).
- **Play**: partita contro il motore, colore, ELO o ELO MAX, libro di aperture che il motore segue; riprendi la
  mossa; il coach sulla mossa (C) e il salvataggio in un file della cartella `pgn` (S) durante la partita; Home, End,
  le frecce o un clic su una mossa fanno rivedere la partita, che intanto aspetta (End ci torna, **Play from here**
  toglie le mosse dopo e riprende da lì: sul desktop diventano una variante, qui la partita resta una riga sola, come
  per la mossa ritirata); la partita passa alla scacchiera di analisi.
- **Solve positions**: il ripasso di una base, con le regole di `modes/replay.py` (posizioni in gioco, risposte
  giuste di fila per uscire, posizioni imparate), filtro ECO, ordine, introduzione Skip o Replay, mosse da mostrare.
- **Study openings**: il repertorio contro il PGN, come `modes/openings.py`; gli errori nella base
  `openings_<file>`; Z o ← (o **Take back**) riportano alla mossa di prima, da rigiocare (la linea si conta una volta).
  Ogni partita con varianti è un repertorio: nella scelta ci sono anche i file della cartella `pgn` con varianti, e
  **Study as opening** (in Analysis, e nelle partite di un file accanto a quelle con varianti) apre la partita che si sta
  guardando, anche non salvata; gli errori vanno in `openings_<file>`, o `openings_analysis` se non viene da un file.
- **In ogni schermata con la scacchiera**, come sul desktop: Shift+F copia la posizione (FEN), Shift+P la partita
  (PGN: negli esercizi quella della posizione o del repertorio); M mostra le mosse seguenti; B, fuori da Analysis,
  il libro delle aperture sotto la scacchiera; < e > rallentano e accelerano le mosse sulla scacchiera e le
  ripetizioni degli esercizi; ? (e H in Analysis e Play) mostra i tasti della schermata. Negli esercizi libro e mosse
  seguenti, come il motore, aspettano la risposta. Non ci sono: la scelta del motore (nel browser c'è solo quello
  della pagina), l'indirizzo di BrainMaster (lo fissa il sito), Watch e la voce.
- **Endgames**: i finali di un file, come `modes/endgames.py`. Il desktop legge le tablebase Syzygy dal disco, la
  pagina chiede al servizio delle tablebase di Lichess (fino a 7 pezzi): le risposte vanno in una tabella con
  l'interfaccia di quella di python-chess e il giudizio è la funzione del desktop. Senza risposta giudica il motore,
  con la regola del desktop.
- **Catalog**: il materiale comune del sito (il servizio in `catalogo/`, vedi `catalogo/LEGGIMI.md`), da
  `py/catalogo_sito.py`. Si sfoglia senza entrare (genere, livello, tema, ECO, parole); **Add** fa di un insieme
  quello che il programma usa già: le aperture un repertorio in `openings`, le tattiche una base per Solve positions,
  i finali un file in `endgames`, col titolo come nome e mai sopra un file o una base che c'è già
  (`data/catalog.json` ricorda che cosa è diventato, e la riga dice **Open**); **Report** manda una segnalazione,
  anche senza entrare. Chi è entrato con Lichess (Setup) propone un repertorio, un file di finali o una base: la
  pagina manda il token di Lichess al servizio, che chiede a Lichess chi è; il servizio tiene solo posizioni e mosse e
  la pagina dice che cosa ha tolto. Sotto, le proprie proposte con lo stato. Agli amministratori del catalogo (gli
  account Lichess della configurazione del servizio) la schermata mostra anche **Administration**: gli insiemi per
  stato, ognuno coi fatti per decidere (che cosa è stato tolto, posizioni senza partita, posizioni in pubblico
  dominio, lo stesso contenuto già rifiutato o tolto, che cosa ha già proposto l'autore), **Look** sul contenuto (il
  PGN si apre anche in Analysis), **Approve**, **Reject…** e **Remove…** col motivo, **Block the author…**; le
  segnalazioni da chiudere con l'esito; il blocco e lo sblocco di un account; il registro. L'indirizzo lo fissa il sito
  (`web/sito.json`, `"catalogo"`); finché è vuoto la schermata dice che il catalogo non c'è ancora.
- **BrainMaster**: le lezioni del servizio BrainMaster, come `modes/brainmaster.py` (vedi sotto), e la creazione di
  un corso da una base con lezioni, come Tools → Create Course for BrainMaster.
- **Improve** e **Study advisor**: le procedure del desktop (`modes/improve.py`, `modes/study_advisor.py`), con le
  stesse impostazioni e gli stessi nomi delle basi. I nomi delle aperture accanto ai codici ECO stanno in
  `web/dati/eco.json`, fatto da `web/dati/crea_eco.py` con l'elenco aperto delle aperture di Lichess
  (lichess-org/chess-openings, pubblico dominio, CC0): per ogni codice la riga più corta della famiglia più frequente.
- **Files & bases**: le basi (crea, ripristina le imparate, togli, allena), gli strumenti (aggiorna una base con un
  PGN, srotola un PGN, scarica le partite da Chess.com o Lichess), i file delle cartelle da caricare, scaricare,
  togliere. Le basi del desktop si portano con **Upload a base from the desktop** (`base_<nome>.json` e `<nome>.csv`
  della cartella `data`), e tornano al desktop col **Download** della base. La cartella `data` (impostazioni e basi)
  non è nell'elenco dei file: le basi hanno la loro tabella.
- **Setup**: i tuoi account e l'accesso a Lichess; poi i campi in gruppi: le tue partite e il libro, le regole di
  Solve positions, il token di amministratore di BrainMaster, e in **Advanced** il token di Lichess, quanti giorni
  tenere le risposte di Lichess e i piani dei maestri (le quote in percento). Ogni campo si salva appena cambia;
  un numero fuori dai suoi limiti si rifiuta («…: from 1 to 20») e torna il valore di prima (`archivio.LIMITI`).
  L'indirizzo di BrainMaster non c'è: lo fissa il sito.

Il programma è gratuito: non chiede mai niente a Claude né ad altri servizi a pagamento. Il coach (C) mette in parole
i dati del motore con le sue frasi (`move_review.verbalize_template`).

## BrainMaster

Il BrainMaster del sito, pubblico e gratuito, si scrive in `web/sito.json` (`"brainmaster": "https://.../api/"`): è
l'unico che la pagina usa, e chi la apre non lo può cambiare (un `base_url` in un `config.json` portato dal desktop non
conta). Finché è vuoto, la schermata dice che BrainMaster non c'è ancora sul sito.

Le chiamate sono quelle di `BrainMaster.py` del desktop (stessi indirizzi, stessi corpi, stesse intestazioni), fatte
col fetch del browser. Il servizio deve permettere la pagina: nel suo `data/config.json` la voce `cors_origins` con
l'origine della pagina (per esempio `["http://127.0.0.1:8765"]`; vedi `api.md` di BrainMaster). Senza, la pagina dice
che il servizio non si raggiunge.

Alla prima lezione il browser si registra (id e chiave in `config.json`, come il desktop); quando il servizio lo
suggerisce si sblocca la lezione seguente del corso; il servizio sceglie le domande. Ogni domanda si risolve giusta al
primo colpo, o giusta 3 volte dopo un errore: l'errore mostra la mossa giusta e la richiede subito, poi la domanda
torna in coda. Alla fine, o con **End lesson** (Q), le risposte date vanno al servizio; se non le prende restano da
mandare (**Send the answers**). Due differenze dal desktop: Next si preme dopo aver risposto, e una domanda lasciata
senza risposta non si manda come giusta. Se il sito cambia indirizzo, id e chiave del servizio vecchio si dimenticano
(`config.json` tiene in `base_url` il servizio a cui il browser è registrato). Le lezioni da sbloccare stanno in `lessons_<corso>.json`, che c'è solo dove il corso è stato creato:
altrove non si sblocca niente (il desktop lì si fermerebbe con un errore).

## Accesso a Lichess

Il database di Lichess (D) vuole un utente Lichess; i piani dei maestri e le lacune oggi rispondono anche senza, ma
se Lichess rifiuta succede la stessa cosa. In Setup c'è **Sign in with Lichess**: l'utente conferma su lichess.org e
torna alla pagina col suo token, che va nel campo del token come se l'avesse incollato. È l'accesso che Lichess
offre alle pagine web (OAuth 2 con PKCE): non serve un server né registrare l'applicazione, e non si chiede nessun
permesso sull'account. Il token resta nel browser e vale circa un anno; Setup dice con quale utente si è entrati, o che
il token non vale più. **Sign out** lo revoca anche su Lichess. Il campo del token resta, per chi ne ha già uno.
Quando Lichess rifiuta una richiesta, il pannello offre lo stesso bottone.

Tutto resta nel browser: le cartelle `data`, `pgn`, `openings`, `endgames`, `books` sono nella memoria del browser
(IndexedDB) e `config.json` è `data/config.json`, lo stesso file del desktop.

## Cosa c'è

- `index.html`, `css/pagina.css`: la pagina. Scacchiera [cm-chessboard](https://github.com/shaack/cm-chessboard)
  8.15.8 (MIT) dal CDN.
- `js/avvio.js`: avvia Pyodide, installa `chess`, monta le cartelle sulla memoria del browser, copia i moduli del
  desktop (da `../`) e quelli della pagina (`py/`).
- `js/motore.js`: Stockfish in due Web Worker, uno per il pannello di analisi (3 linee), uno per le ricerche che
  chiedono le modalità (la mossa del computer, il giudizio di una mossa, l'analisi delle tue partite), in coda.
- `js/pagina.js`: le schermate. Ogni regola è in Python: la pagina disegna quello che Python risponde.
- `py/`: il Python della pagina.
  - `pagina.py`: l'unica porta fra la pagina e Python (`chiama(modulo, azione, argomenti)`).
  - `finti.py`: moduli vuoti al posto di quelli che esistono solo sul desktop (pygame, la finestra, la voce), così i
    moduli delle modalità si importano e se ne usa la logica.
  - `tavola.py`: una `BoardSession` del desktop vista dalla pagina (caselle, mosse, l'albero come elenco).
  - `motore_web.py`: il motore della pagina con i valori di python-chess; `Registrato` risponde alle funzioni del
    desktop che vogliono un motore con le ricerche fatte prima.
  - `rete.py`: Lichess (explorer con la cache del desktop, tablebase, partite), Chess.com.
  - `archivio.py`: cartelle, basi, impostazioni.
  - `analisi.py`, `gioco.py`, `posizioni.py`, `aperture.py`, `finali.py`, `catalogo_sito.py` (Catalog),
    `lezioni.py` (BrainMaster), `lavori.py`: le schermate.
- `engine/`: Stockfish.js 19.0.2 «lite single-threaded» (circa 1,9 MB), GPL-3.0, vedi `engine/LEGGIMI.md`; il resto
  resta MIT.
- `wheels/chess-1.11.2-py3-none-any.whl`: la stessa versione di `chess` del desktop (su PyPI c'è solo come
  sorgente; costruito con `pip wheel chess==1.11.2 --no-deps`).
- `prova/`: la prova di fattibilità di Pyodide.
- `test/`: i test nel browser.

## Provarla sul PC

Dalla radice del repository:

    python -m http.server 8765 --bind 127.0.0.1

poi `http://127.0.0.1:8765/web/`. La prima apertura scarica circa 5 MB (Pyodide e `chess`); poi la pagina è pronta
in 3 secondi. Con `?modo=gioco` (o `posizioni`, `aperture`, `finali`...) si apre su quella schermata.

## I test

- **Python** (`tests/web/`, con gli altri test del progetto: `python -m pytest`): ogni modulo di `py/`, con un
  motore finto deterministico e la rete finta. L'analisi delle partite è confrontata con quella del desktop sulle
  stesse risposte del motore: stessa base, stessa data dell'ultima partita analizzata.
- **Browser** (`node web/test/prove.mjs`, Node 22 o più e Chrome; `CHROME=<percorso>` se non lo trova): la pagina
  vera in Chrome senza finestra, su una memoria del browser vuota. Carica i PGN di `test/dati` dalla schermata dei
  file e prova ogni schermata coi clic e i tasti, fino alla ricarica della pagina (impostazioni, basi e file
  restano). Con un argomento lancia solo i test che lo contengono nel nome (`node web/test/prove.mjs finali`). Le
  fotografie dei test falliti vanno in `test/esiti/`. L'accesso a Lichess si prova con lichess.org finto (il test
  risponde al posto suo): rifiuto e bottone nel pannello, accesso, utente in Setup, uscita con la revoca, rinuncia.
  BrainMaster si prova con un servizio finto: registrazione, domanda sbagliata e poi giusta 3 volte, risposte mandate.
  Il catalogo anche: senza indirizzo del sito, poi l'elenco, il filtro, un insieme di ogni genere aggiunto e aperto
  nella sua schermata, una segnalazione, la proposta con l'accesso a Lichess (senza e con la dichiarazione); e
  l'amministratore: i fatti, Look e Analysis, approva, rifiuta senza e con motivo, chiude una segnalazione, blocca e
  sblocca, il registro.
  Nei test Python (`tests/web/test_web_catalogo.py`) il catalogo della pagina parla invece col servizio vero.
- **BrainMaster vero** (`node web/test/prove.mjs brainmaster`): gira solo con `HIRES_BRAINMASTER_URL` (un BrainMaster
  avviato per le prove, col suo database e con `http://127.0.0.1:8799` in `cors_origins`) e `HIRES_BRAINMASTER_ADMIN`
  (il suo token di amministratore). Crea una base da `test/dati/lezione.pgn` srotolata come lezione, ne fa un corso,
  fa la lezione (la prima risposta sbagliata, poi tutte giuste) e controlla che le risposte siano state salvate.
- **Rete vera** (`node web/test/prove.mjs rete`): girano solo se `HIRES_LICHESS_TOKEN` ha un token Lichess. Provano
  il token in Setup, il database di Lichess, i piani dei maestri con le frecce, le lacune del repertorio e, con
  `HIRES_LICHESS_USER` e `HIRES_CHESSCOM_USER`, lo scaricamento delle partite. Il token sta solo nel profilo del
  browser dei test, che si cancella alla fine. Chrome si presenta come Chrome e non come «HeadlessChrome»: a quel
  nome Lichess risponde che l'utente non c'è e Chess.com rifiuta la richiesta.

Non c'è: la schermata Watch, la voce, l'accesso con email e password.
