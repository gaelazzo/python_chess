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
| `types` | i tipi di tattica e i fatti (`tipi.py`, più sotto) |
| `rating`, `level` | il punteggio stimato (da 400 a 3000, come quelli di Lichess) e il livello del catalogo: `beginner` sotto 1300, `intermediate` sotto 1800, `advanced` |

`fen`, `ok`, `moves` ed `eco` sono già i campi di un insieme di tattiche del catalogo; gli altri il catalogo per ora li
toglie (la soluzione intera ci entrerà quando la pagina la saprà far giocare).

## Da dove prendere le partite

Le partite del database mensile di Lichess sono di pubblico dominio: i problemi si possono pubblicare. Sulle partite
dei maestri andare cauti finché non è chiaro da quale raccolta vengono.

**Solo partite fra giocatori forti, sopra 2200**: sotto, gli sbagli sono spesso madornali e non fanno un problema che
valga qualcosa; il livello del problema lo dà poi la difficoltà stimata, non il punteggio dei giocatori. `partite_lichess.py`
le prende dall'archivio del mese mentre si scarica (decine di gigabyte: si ferma appena ne ha abbastanza): tutti e
due i giocatori persone (non i bot di Lichess) da 2200 in su, cadenza rapida o lenta (durata stimata base + 40 ×
incremento di almeno 480 secondi, come Lichess: nel blitz molti sbagli vengono dall'orologio), partita finita
normalmente o per il tempo.

Quante ce ne sono (conta su 575 000 partite di novembre 2026, bot esclusi): fra due giocatori sopra 2200, 610 rapide o
lente e 7503 blitz; sopra 2400, 40 e 1405; sopra 2600 nessuna rapida e 106 blitz; sopra 2800 una blitz. Sopra 2600
quasi tutte le partite sono fra bot. I punteggi di Lichess sono più alti di quelli FIDE.

    env\Scripts\python -m tattiche.partite_lichess -n 1500 -o tattiche\dati\forti.pgn
    env\Scripts\python -m tattiche.generatore tattiche\dati\forti.pgn -o tattiche\dati\problemi.json

La cartella `tattiche/dati/` resta sul computer (le partite hanno i nomi dei giocatori; nei problemi restano solo il
collegamento alla partita e i punteggi). Il generatore scrive ogni problema appena lo trova anche in
`<uscita>.parziale.jsonl`, uno per riga: un'interruzione non perde niente. Prova del 29/12/2026 su 200 partite di
novembre 2026 sopra 2000 (bot compresi, prima della correzione): 42 problemi (uno ogni 5 partite), 16 principiante, 20
intermedio, 6 avanzato; 13 con tre mosse o più.

## Il tipo di tattica

`tipi.py` dà il tipo di un problema dalla posizione e dalla soluzione, con regole fisse sulle mosse (python-chess,
niente linguaggio, niente servizi): ogni risposta si controlla a mano e con un test. Un problema può avere più tipi. I
tipi sono i capitoli di tattica del «Corso di scacchi» di Gaetano Lazzo, coi loro nomi:

| Tipo | Capitolo | La regola, in breve |
|---|---|---|
| `backrank` | L'ultima traversa | matto sull'ultima traversa del re murato dai suoi pezzi, o scacco lì che vince materiale |
| `pin_skewer` | L'inchiodatura e lo spiedo | il pezzo davanti vale meno di quello dietro e poi si prende (inchiodatura), o il contrario (spiedo); oppure si prende un pezzo inchiodato al re |
| `discovered` | L'attacco di scoperta | il pezzo che si sposta scopre un pezzo a lunga portata che attacca un bersaglio, o scacco doppio |
| `double_attack` | L'attacco doppio | il pezzo mosso (non un cavallo) attacca due bersagli, o uno e una minaccia di matto |
| `knight_fork` | La forchetta di cavallo | lo stesso, col cavallo |
| `deflection` | La diversione | il pezzo che difendeva una casa deve andarsene (prende l'esca o para lo scacco), e chi risolve va su quella casa |
| `clearance` | Lo sgombero | un pezzo lascia una casa con un tempo, e un altro ci va o ci passa (non se è una scoperta) |
| `overloading` | Il sovraccarico | un pezzo è l'unico difensore di due cose attaccate, e chi risolve ne prende una |
| `attraction` | L'attrazione | un pezzo, spesso il re, prende l'esca e viene attaccato là |
| `interference` | L'interferenza | un pezzo si mette fra un pezzo a lunga portata e ciò che difendeva, che poi si prende |

Un bersaglio è il re, un pezzo che vale più di chi attacca, o un pezzo indifeso da un cavallo in su; quasi ogni regola
chiede che il motivo renda: il bersaglio si prende, c'è matto, o la soluzione vince almeno due pedoni. Due fatti in
più: `mate` (la soluzione finisce col matto) e `sacrifice` (l'avversario prende più di quanto chi risolve aveva preso).

**La minaccia.** Di una mossa tranquilla (né presa né scacco) la tattica sta in quello che minaccia, che la soluzione
non mostra perché l'avversario lo evita: `minacce()` chiede al motore che cosa farebbe chi risolve se l'avversario
passasse, e anche i tipi di quella linea contano.

## Quanto ci azzecca

Due banchi di prova, che restano sul computer:

- `libro.py` legge gli esercizi di un libro in LaTeX (le soluzioni, una sezione per tipo): quelli del «Corso di
  scacchi», 163 su 165 (due hanno una mossa impossibile nelle soluzioni). Gli esercizi sono dell'autore, e si
  pubblicano solo se lo dice lui.
- `lichess.py` legge i primi N problemi di Lichess (pubblico dominio) con un tipo dei nostri, dai temi del loro
  etichettatore.

`misura.py` dice, per ogni tipo, quanti esercizi di quel tipo lo hanno avuto, e quante volte le regole lo danno a
ragione (`--threats` calcola le minacce col motore una volta e le tiene in un file):

    env\Scripts\python -m tattiche.libro "<cartella del libro>" -o banco_libro.json
    env\Scripts\python -m tattiche.lichess -n 5000 -o banco_lichess.json
    env\Scripts\python -m tattiche.misura banco_libro.json --threats minacce_libro.json

Al 29/12/2026: sui 5000 problemi di Lichess il tipo si trova l'85% delle volte (attrazione, ultima traversa e attacco
doppio quasi sempre, interferenza 32%); dato dalle regole è giusto dall'86% (ultima traversa) al 32% (sgombero), ma
Lichess non mette tutti i temi, quindi qui è una stima per difetto. Sugli esercizi del libro, più difficili (molte prime
mosse tranquille, soluzioni lunghe con mosse non forzate), il 43%: scoperta, forchetta e attrazione due volte su tre,
diversione, sovraccarico e interferenza meno di una su tre.

## La difficoltà

`difficolta.py` stima quanto è difficile un problema, prima di tutto da **quanto deve pensare il motore**: per ogni
mossa di chi risolve, la profondità da cui il motore la sceglie e non cambia più idea, e i nodi che gli sono serviti
(ricerca nuova, un filo solo, hash 64: la stessa posizione dà gli stessi numeri su ogni computer; tetto di 3 milioni
di nodi). Poi i fatti del problema: quante mosse, quante tranquille, se la prima è tranquilla, sacrificio, matto,
quanti pezzi. Il punteggio è una somma pesata di questi numeri, coi pesi tarati sui punteggi di 1000 problemi di
Lichess (`MODELLO`).

Al 29/12/2026, sulla metà dei problemi non usata per tarare: correlazione di rango +0,74 col punteggio di Lichess,
errore medio circa 300 punti. La profondità da sola arriva a +0,53, perché Stockfish trova subito il 71% dei
problemi; contano di più i nodi (+0,65). Il punteggio medio di Lichess sale con la profondità della prima mossa: 1317 a
profondità 1, circa 1700 a 3, circa 2000 da 8 in su.

    env\Scripts\python -m tattiche.difficolta banco_lichess.json -n 1000 --features fatiche.json

ricalcola (con un motore per processore, `--jobs`) e dice quanto ogni numero segue il punteggio, e i pesi.

## Che cosa manca

Le regole dei tipi e la stima della difficoltà dei problemi facili si possono ancora migliorare, misurando sui banchi.
Un problema che vince solo un pezzo lasciato in presa non ha nessun tipo dei capitoli.
