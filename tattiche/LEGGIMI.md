# Le tattiche per tutti, dalle partite vere

Il generatore (`generatore.py`) prende un file di partite e ne tira fuori i problemi di tattica: posizioni vere in cui
una mossa sola vince, con la soluzione intera. Servono per il materiale comune del catalogo.

È un'altra cosa dall'analisi delle proprie partite (`analyzer.py`, Improve e le basi), che resta com'è: quella cerca
dove *tu* hai sbagliato, per non sbagliare di nuovo; questo cerca, nelle partite di chiunque, le posizioni che fanno
un buon problema per tutti.

## Che cosa è un problema

Una posizione di una partita vera, subito dopo una mossa che ha dato a chi muove un'occasione chiara (lo sbaglio
dell'avversario), dove:

- chi muove ora sta chiaramente meglio: almeno 70 su 100 di probabilità di vincere (circa due pedoni e un terzo), e
  la mossa dell'avversario gliene ha regalati almeno 20 punti;
- la mossa che vince è una sola: la seconda migliore resta indietro di almeno 20 punti, altrimenti chi risolve
  verrebbe punito per una mossa che vince anche lei;
- la soluzione continua finché la mossa di chi risolve è di nuovo l'unica buona, con in mezzo le risposte migliori
  dell'avversario, e finisce con una mossa di chi risolve (al massimo 8).

Di ogni partita conta solo la prima occasione, come nell'analisi delle proprie partite: dopo il primo sbaglio la
partita è decisa, e quello che viene dopo ha poco senso. Può essere dell'uno o dell'altro giocatore, e conta sia se in
partita è stata colta sia se è stata mancata. L'analisi della partita si ferma lì, che l'occasione diventi un problema
o no; va avanti solo se l'analisi più lunga non conferma l'occasione, perché allora non era uno sbaglio.

Non sono problemi: una prima mossa che è l'unica legale, una sola ripresa sulla casa dove l'avversario ha appena
preso, una posizione che l'analisi più lunga non conferma. Una mossa che dà matto subito è sempre giusta, anche
quando ci sono altri matti: lì l'unicità non si chiede.

La probabilità di vincere è quella di `move_review.py` (il modello di Lichess), così «chiaramente meglio» vuol dire la
stessa cosa in tutto il programma.

Il motore guarda ogni posizione della partita con 300 000 nodi, e le posizioni candidate, con la soluzione, con
2 000 000 e le due mosse migliori. Si contano i nodi e non il tempo, così lo stesso file dà gli stessi problemi su un
computer lento e su uno veloce.

## Come si usa

Il motore è quello di `config.json`, nella cartella `engines`, con le sue opzioni (Hash, Threads, tablebase):

    env\Scripts\python -m tattiche.generatore partite.pgn -o problemi.json

- `--games N`: solo le prime N partite;
- `--engine percorso`: un altro motore;
- `--scan-nodes`, `--check-nodes`: i nodi per ogni posizione e per le candidate.

Con 12 fili su un processore recente fa circa 3 secondi a partita (si ferma alla prima occasione): un migliaio di
partite in meno di un'ora.

## Che cosa scrive

Un JSON con `generator` (la versione), `engine`, `rules` (le soglie usate), `report` (partite, posizioni,
candidate, problemi, doppioni e le scartate per motivo) e `problems`, uno per posizione:

| Campo | Che cos'è |
|---|---|
| `fen` | la posizione, con chi risolve al tratto |
| `ok` | la prima mossa della soluzione (UCI) |
| `solution` | la soluzione intera (UCI): chi risolve, l'avversario, chi risolve... |
| `moves` | la partita fino alla posizione (UCI) |
| `mistake` | la mossa dell'avversario che ha dato l'occasione |
| `taken` | se in partita l'occasione è stata colta |
| `win_before`, `win_after` | la probabilità di vincere di chi risolve prima dello sbaglio e dopo |
| `mate` | N se la soluzione finisce col matto in N |
| `site`, `white_elo`, `black_elo`, `eco` | da dove viene la partita, se il file li dice |

`fen`, `ok`, `moves` ed `eco` sono già i campi di un insieme di tattiche del catalogo; gli altri il catalogo per ora li
toglie (la soluzione intera ci entrerà quando la pagina la saprà far giocare).

## Da dove prendere le partite

Le partite del database mensile di Lichess sono di pubblico dominio: i problemi si possono pubblicare. Sulle partite
dei maestri andare cauti finché non è chiaro da quale raccolta vengono.

## Che cosa manca

Il tipo di tattica e la difficoltà stimata, che verranno dopo, uno alla volta. I problemi di Lichess, che sono di
pubblico dominio e hanno già tipo e difficoltà, serviranno come banco di prova; il loro generatore no, per la sua
licenza.
