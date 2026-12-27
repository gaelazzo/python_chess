# Hires Chess Trainer nel browser

La versione web è una nuova interfaccia accanto a quella desktop, che resta com'è e completa. La logica della partita
è la stessa: `GameState.py` e `modes/board_session.py` girano nel browser con Pyodide, così come sono.

## Cosa c'è

- `index.html`: la pagina. Scacchiera [cm-chessboard](https://github.com/shaack/cm-chessboard) 8.15.8 (MIT) dal
  CDN, con i segni sulle caselle e la finestra della promozione; elenco delle mosse con le varianti, cliccabile;
  commento e simbolo (!, ?, !? ...) della mossa; avanti, indietro, inizio, fine, gira; promuovi o togli una
  variante, tronca; trasposizioni (Original, Twin, tasti J e N, come il desktop); PGN da incollare, da file, da
  copiare o scaricare. La partita resta nel browser (localStorage) e torna riaprendo la pagina.
- `ponte.py`: il collegamento fra la pagina e `BoardSession`. La pagina manda il nome di un'azione e ridisegna dallo
  stato che riceve; caselle come «e4» diventano le (riga, colonna) di `BoardSession`, l'albero della partita una
  lista di mosse, commenti e parentesi.
- Il motore (bottone Engine o tasto E, come il desktop): Stockfish 19 lite in un Web Worker, nel browser di chi usa
  la pagina, 3 linee. In testa la valutazione dal punto di vista del Bianco e la mossa migliore, poi le linee con
  la profondità; la freccia blu quando la mossa migliore è l'unica buona (stesse soglie del desktop, da
  `move_review.py`). Una posizione nuova ferma la ricerca in corso; nelle posizioni finite non cerca.
- `engine/`: Stockfish.js 19.0.2, versione «lite single-threaded» (circa 1,9 MB): non chiede intestazioni speciali
  al server. È GPL-3.0, vedi `engine/LEGGIMI.md`; il resto resta MIT.
- `wheels/chess-1.11.2-py3-none-any.whl`: la stessa versione di `chess` del desktop (su PyPI c'è solo come
  sorgente; costruito con `pip wheel chess==1.11.2 --no-deps`).
- `prova/`: la prova di fattibilità di Pyodide.

## Provarla sul PC

Dalla radice del repository:

    python -m http.server 8765 --bind 127.0.0.1

poi `http://127.0.0.1:8765/web/`. La pagina legge i moduli del desktop da `../`. La prima apertura scarica circa
5 MB (Pyodide e `chess`); poi sono in cache e la pagina è pronta in 2-3 secondi.

Non c'è ancora: libro delle aperture, basi di apprendimento, BrainMaster, accesso con email e password.
