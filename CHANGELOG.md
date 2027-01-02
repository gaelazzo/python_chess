# Changelog

Tutte le modifiche degne di nota a **Hires Chess Trainer**.
Formato ispirato a [Keep a Changelog](https://keepachangelog.com/);
versionamento [semantico](https://semver.org/lang/it/).

## [Non rilasciato]

### Aggiunte
- **BrainMaster: iscrizione e accesso dello studente** (task 25478 di
  BrainMaster), nel desktop e nella pagina web, in Setup. *Register (free)*
  chiede email, nome, cognome, data e luogo di nascita e una password (almeno
  8 caratteri, scritta due volte), controlla i campi prima di mandarli e dice
  di aprire il link della mail di conferma; *Log in* con email e password
  riceve la chiave di questo computer o browser, che si tiene con l'email,
  mai la password; *Log out* la dimentica. Le lezioni senza accesso dicono
  che cosa fare. Prende il posto dell'iscrizione anonima automatica alla
  prima lezione, che BrainMaster non accetta più; il campo «BrainMaster
  student» di Setup non c'è più. La logica è una sola (`BrainMaster.py`), le
  voci del desktop sono in `brainmaster_account.py`.
- **Positions from a book: le pagine direttamente dallo scanner** (solo nel
  desktop su Windows; `scanner.py`). Il bottone *Scan pages*, accanto a *Open
  the book's folder*, apre le finestre di Windows per scegliere lo scanner
  (solo se ce n'è più d'uno) e per la scansione, con l'anteprima e le
  impostazioni (colore, risoluzione). Ogni pagina si salva in PNG nella
  cartella del libro (`scan_001.png`, `scan_002.png`, …, dopo quelle già
  presenti). Dopo ogni pagina il programma chiede se passare alla seguente
  (Y o Invio sì, N o Esc basta); poi *Read the pages* la legge come le foto.
  Usa la scansione di Windows (WIA) attraverso comtypes, che il programma
  porta già per la voce: niente programmi in più. Senza scanner, o fuori da
  Windows, il bottone non c'è. Nel web non c'è: un browser non arriva allo
  scanner.
- **Negli esercizi, col tasto destro la stessa schermata d'aiuto dell'analisi**
  (Solve positions, Study openings, Endgame training, BrainMaster lessons): i
  bottoni sopra la scacchiera con icona, tasto e che cosa fanno (in grigio
  quelli che adesso non valgono, con il momento in cui valgono, per esempio
  «after a correct answer»), poi i tasti senza bottone; si chiude lasciando il
  tasto destro. Prima era un riquadro giallo scuro con una lista di tasti. I
  tasti della velocità delle mosse sono scritti «< / >» invece di
  «< / Shift+<», e i bottoni hanno gli stessi nomi dell'analisi («Show / hide
  the opening book moves» invece di «Toggle opening book»).
- **Nell'analisi, l'aiuto su tutta la finestra e una riga che spiega le icone**
  (`help_screen.py`): H, l'icona ❓ o il tasto destro tenuto premuto aprono
  l'elenco di tutti i comandi a gruppi (muoversi nella partita, partita e file,
  modificare la partita, pannelli, studio), ognuno con la sua icona, il tasto e
  quello che fa, letti dai bottoni stessi (un bottone nuovo compare da solo, e
  un test controlla che nessuno manchi); in grigio quelli che mentre si gioca
  col computer non valgono. Prima era un riquadro di 28 righe senza gruppi,
  tagliato in fondo e senza i comandi più nuovi. H, Esc o un clic tornano alla
  scacchiera com'era. Sotto il motore una riga dice subito che cosa fa l'icona
  sotto il puntatore («S: Save game»), oppure come aprire l'aiuto. I nomi di
  alcune icone sono più chiari («Show / hide your statistics of this position»
  invece di «Toggle Personal Stats»), e l'icona dei buchi del repertorio (X),
  che mostrava la scritta «Gaps», ora è una bussola.
- **Menu più chiari** (`chessMain.py`, `menu_helpers.py`, `modes/improve.py`,
  `book_import.py`, `modes/study_advisor.py`): le voci sono parole e non nomi
  del codice (*Moves analysed per game* invece di movesToAnalyze, *BrainMaster
  address* invece di base_url, *Player* invece di player:); il file scelto sta
  sul suo bottone («Learning base: hires_openings», «Repertoire: …», «Course:
  none (click to choose)») invece di un bottone «Choose …» col nome sotto, che
  sembrava un altro bottone; ogni cursore dice il suo valore nel nome («Moves
  shown after the answer: 4»); i termini oscuri sono spiegati o cambiati
  (*Lead-in moves: Skip/Replay* → *Start: At the position / Replay the moves
  before it*; *Focus* → *Look for*, *Accuracy* → *Analysis*, con una riga che
  li spiega; *ECO (optional)* → *Only one opening (ECO code, optional)*); i
  titoli dei menu sono quelli dei bottoni che li aprono; Tools è diviso in
  gruppi (partite da internet, learning base, libri, BrainMaster) e dice che
  per le proprie partite basta *Improve from your games*; **Setup** è nel menu
  principale, a gruppi; i testi lunghi (Positions from a book, Update learning
  base) sono passi numerati o righe brevi, e i menu che non dicevano niente
  hanno una riga che spiega che cosa fanno.
- **Negli esercizi, i tasti accanto alla scacchiera**: nella colonna di destra
  un riquadro **Commands** elenca i tasti dell'esercizio con quello che fanno
  (H la soluzione, N la prossima, + altre mosse, E B M i pannelli, le copie,
  la velocità, Q il menu), senza dover tenere premuto il tasto destro per
  l'aiuto. Ogni elenco segue i tasti che l'esercizio gestisce davvero.
- **Negli esercizi, che cosa fare e a che punto sei** (`exercise_guide.py`,
  `panels/task_panel.py`): in Solve positions, Study openings, Endgames e
  BrainMaster lessons una striscia sotto la scacchiera dice, nella prima riga,
  che cosa fare («Your move with White: find the best move.», «play your
  repertoire move», «win the ending» / «hold the draw» secondo le tablebase),
  in verde dopo la mossa giusta con il modo di andare avanti (clic o N, + per
  altre mosse), in arancio dopo quella sbagliata (riprova, H mostra la
  soluzione; in BrainMaster la mossa giusta); nella seconda a che punto sei:
  posizione 4 di 25 o quante risposte giuste servono ancora a una da
  ripassare, quante restano da ripassare; la linea studiata e gli errori nella
  linea e nella sessione; il finale N di M e gli errori; la domanda N di M.
- **Le posizioni da un libro: le sezioni di un'apertura in una partita sola**
  (`book_import.py`, `opening_names.py`): nel menu si dice di che cosa è il
  libro (aperture, finali, partite), e il libro lo ricorda. In un libro di
  aperture una sezione che riparte da 1. e4 va nella partita dell'apertura
  che si sta leggendo (quella in cui si è fermata la pagina prima, o l'ultima
  cominciata), come variante, se è la stessa apertura: se passa dalla
  posizione dove quell'apertura comincia (la Spagnola da 3. Ab5, la
  Siciliana da 1... c5), o se ripete mosse che la partita ha già; una che
  esce prima (3. Ac4, l'Italiana) apre una partita nuova. Sulla prima mossa
  nuova di ogni sezione c'è la pagina («from page 60»). I finali e le
  partite di una raccolta restano una partita ciascuno. I nomi delle aperture
  sono quelli dell'elenco di Lichess (`opening_names.tsv`, 3.864 nomi, di
  pubblico dominio, CC0). Enciclopedia delle aperture, pagine 58-61: una
  partita sola.
- **Le posizioni da un libro: il programma impara le figurine del libro**
  (`book_text.py`, `book_import.py`): dove il lettore del testo perde una
  figurina («8. ☐e1») o la legge come un'altra lettera («Ee1»), la sua forma
  si ritaglia dalla foto. Dove le regole lasciano un solo pezzo possibile la
  forma si impara, e il libro la ricorda (`book_figurines.json` nella sua
  cartella, le ultime 40 di ogni pezzo); dove i pezzi possibili sono più
  d'uno, decidono le sette forme note più vicine, a voti. Una forma che non
  somiglia a nessun pezzo noto fra quelli possibili è quello che manca (la
  prima torre del libro), ma la mossa resta da controllare. Il «×» letto
  senza la figurina davanti («9. ×c3») si guarda come la «x». Nei libri con
  le lettere (Cf3, Nf3) le forme non si usano. Enciclopedia delle aperture,
  pagine 58-61: 8. Te1 invece di 8. Ce1, la linea principale arriva al
  diagramma 32 e prosegue a pagina 60; mosse da controllare da 96 a 60.
- **Le posizioni da un libro: il grassetto e le varianti dei libri di
  aperture** (`book_text.py`, `book_import.py`): le mosse stampate in
  grassetto sono la linea principale (lo spessore dei tratti di ogni parola,
  confrontato con quello delle righe vicine della stessa colonna, perché il
  fuoco della foto cambia lungo la pagina); una riga di sole mosse che fa
  paragrafo da sé («5... Ad7», «8... Cge7 (32)») è un titolo della linea
  principale anche se la foto non mostra il grassetto. Un numero in grassetto
  continua dalla linea principale; dentro una parentesi, prima dalla linea
  della parentesi. Le posizioni della pagina prima si portano dietro come si
  seguono nella partita, quale è della linea principale e quali hanno già
  mosse dopo: una variante della pagina dopo («5... f5») torna alla linea
  principale, non all'ultima variante laterale letta. Dove la pagina ha le
  tabelline (Keres) la linea principale la danno loro: il grassetto del testo
  segna una variante importante. Fra due caratteri vicini, con i centri a meno
  di tre quarti dell'altezza della riga, non c'è posto per una figurina: «6.
  d4» non si legge più «6. Cd4». Enciclopedia delle aperture, pagine 58-61:
  la linea 4... d6 5. c3 Ad7 6. d4 g6 7. 0-0 Ag7 e le deviazioni 4... Cf6
  5. 0-0, 5. De2, 5. A:c6, 5... f5 al loro posto; Keres 55-57 con la
  tabellina di pagina 57 più fedele; libri di partite come prima.
- **Le posizioni da un libro: le tabelline dei libri di finali**
  (`book_text.py`): una riga di mosse rientrata rispetto al testo («1. Re2»,
  «1. ...   Rh5», «2. Rf2   Rh4»), che a Keres serve per la linea del libro,
  è la linea principale, e quello che il testo prova prima diventa una
  variante; una mossa da sola all'inizio di una riga della tabellina («g3»,
  se il «1. ...» davanti non si legge) continua dall'ultima mossa della
  tabellina. Il rientro si misura con l'altezza delle lettere, non della riga
  pendente. Keres pagine 57-63: 337 mosse invece di 309; 62 con la linea di
  Kopayev, 1. Re2, come principale, e 64 tutto fino a 9. Tg1; libri di
  partite, numeri di pagina e pagine in sequenza come prima.
- **Le posizioni da un libro: i diagrammi dei libri di finali**
  (`book_text.py`): la didascalia di un diagramma sta nelle sue prime due
  righe sotto (le lettere delle colonne non contano): «Dopo 2.... h5» quattro
  righe più giù, nel testo, faceva del diagramma di Keres 61 una posizione di
  partita, col tratto e il numero sbagliati; i diagrammi della pagina sono
  sempre fra le posizioni da cui un numero può partire, anche dopo le linee
  aperte delle pagine prima; un diagramma resta una partenza se a tornarci
  sono le sue stesse mosse («3. Re3, rientrando nella posizione di
  partenza»); ogni diagramma si prova anche col tratto all'altro colore («Se
  invece muove il Bianco è patta. 1. Rh1!»); su una pagina curva le righe si
  confrontano lungo la loro pendenza (quella della riga di testo più vicina,
  per una mossa corta), e «1. ... Rh5» resta una riga. Keres pagine 57-63:
  10 partite e 309 mosse invece di 6 e 201; 61 e 63 (coi due tratti) come nel
  libro, 62 con l'analisi di Kopayev; libri di partite, numeri di pagina e
  pagine in sequenza come prima.
- **Le posizioni da un libro: le foto di traverso** (`book_scan.py`,
  `book_text.py`, `book_import.py`): una foto del telefono si gira come il
  telefono era tenuto (l'orientamento scritto nella foto); una pagina
  fotografata di traverso, o capovolta, si raddrizza da sola: il lettore del
  testo legge il centro della pagina senza girare lui le righe, le righe più
  larghe che alte dicono dritta o capovolta da di traverso, e dei due versi
  rimasti vince quello con più righe lette con sicurezza. Il verso di ogni
  pagina si trova una volta e si ricorda nello stato del libro. Provato su 19
  foto (16 dritte, 3 doppie pagine di Keres di traverso): tutte giuste.
- **Le posizioni da un libro: la pagina curva e la pagina accanto**
  (`book_text.py`): un numero di pagina che tocca il bordo della foto non
  conta (il «[161]» di un altro libro sul tavolo faceva credere mancanti le
  pagine 56-160); i pezzi di riga della pagina accanto, tagliati dal bordo
  della foto, non si mescolano più al testo; due pezzi corti stanno sulla
  stessa riga solo se ognuno è il più vicino dell'altro («6. ... Rc4» e poi
  «7. Rd7!», non «6. ... 7. Rd7! Rc4»), e un pezzo sotto un altro non è sulla
  sua riga; «l..» davanti a una mossa è «1..»; un numero prova anche le
  posizioni raggiunte dalle mosse della pagina, oltre le prime sei linee
  aperte (le novanta lasciate dalla pagina prima tagliavano fuori la linea
  che si stava leggendo). Pagina 57 di Keres: il numero 57 va avanti fino a
  10. f8=C+ (175 mosse invece di 141), ma la linea principale è ancora
  intrecciata con le varianti dove la foto perde un numero («4. ...» davanti
  a «Tg1!»); libri di partite, numeri di pagina e pagine in sequenza come
  prima.
- **Le posizioni da un libro: le tabelline delle mosse e la notazione di
  Keres** (`book_text.py`): le mosse stampate in colonnina («2. Rb7    Rh5»)
  si leggono nell'ordine giusto anche su una pagina storta: le colonne si
  trovano dalle righe di testo, a metà dello spazio fra l'una e l'altra, e una
  mossa corta sta nella colonna che la contiene; i pezzi alla stessa altezza
  sono una riga sola, letta da sinistra (la mossa del Nero si unisce a quella
  del Bianco, non alla riga di testo sopra). Prima «1. ... Rg6» finiva in
  fondo alla colonna e «Rh5» prima di «2. Rb7». La presa coi due punti
  («T:b2») e la promozione in italiano («b1=C») si leggono; un «1» letto come
  lettera («Rai», «Tel») si riprova come 1 dove si aspetta una mossa. Una
  posizione dove la mossa subito dopo il numero non si può giocare non è il
  seguito di quel numero, anche se le mosse più avanti nel testo ci stanno
  («5. Re5!» coi Re che si toccherebbero). Pagine 55 e 56 di Keres lette in
  sequenza: la metà superiore del diagramma 56 continua sulla pagina dopo come
  nel libro (2. Rb7 Rh5 … 5. Re5! g4 6. Ta3+, con le varianti), la metà
  inferiore parte dalla pagina dopo (1. Rc3 b2 2. Tg2 Ra1 3. T:b2); le pagine
  dei libri di partite e i numeri di pagina come prima.
- **Le posizioni da un libro: due posizioni su una scacchiera, e i libri di
  finali** (`book_scan.py`, `book_text.py`, `book_import.py`): un diagramma
  diviso da una linea che attraversa la scacchiera (Keres mette così due
  finali su un diagramma) dà due posizioni, ognuna coi pezzi della sua metà,
  che si confermano una dopo l'altra. La linea si trova sulle case chiare,
  da bordo a bordo, dove i pezzi non arrivano: su foto e scansioni di sei
  libri la linea di Keres copre tutto, gli altri 93 diagrammi al massimo il 62%
  (una fila di pedoni). Senza linea bastano due Re per parte, separati. Le
  mosse partono anche da un diagramma senza didascalia («1. Ta5!» sotto il
  diagramma): il testo trova da solo la metà giusta, perché le mosse sono
  possibili solo lì; un diagramma che le mosse della partita raggiungono
  resta un diagramma della partita. Un diagramma che resta senza mosse
  sulla sua pagina (la metà inferiore, spiegata dopo) passa alla pagina
  seguente come punto di partenza, anche da una sessione all'altra. Nel
  testo in italiano R è il Re («1.
  Rb7?», anche se la Torre in a7 potrebbe andarci); «3....» con quattro
  puntini è una mossa del Nero; un numero che torna dopo una sottovariante
  («3. Tg7 oppure 3. Rc5 … 3.... Rf4») continua la linea rimasta aperta, non
  quella che ha già la sua mossa (una linea fra parentesi è chiusa). Sulla
  pagina di Keres la metà superiore esce come nel libro; sulle pagine dei
  libri di partite il risultato è identico a prima.
- **Le posizioni da un libro: il numero stampato sulla pagina**
  (`book_text.py`, `book_import.py`): le pagine si mettono in ordine col
  numero stampato in fondo (o in cima), non col nome del file: le foto del
  telefono («IMG_20261231_…») e una pagina rifatta più tardi vanno al loro
  posto. Una doppia pagina ha due numeri (84–85). Dove il numero non si vede
  resta l'ordine dei nomi. Una pagina mancante si vede: la partita non
  continua attraverso il buco, e il riepilogo dice quali pagine mancano. Una
  pagina fotografata due volte si legge una volta sola. Nelle partite le
  pagine hanno il loro numero: «Pages» nell'intestazione («41-43»), «continues
  on page 42» e «diagram 1 of page 41» nei commenti. Su tredici foto vere di
  cinque libri: il numero giusto in tutte le undici dove è stampato (anche
  «[76]», «84 —», «— 85»), e nessun numero nelle due che non lo mostrano,
  dove i numeri dei problemi (295, 304…) non vengono presi per pagine.
- **Le posizioni da un libro: le partite che continuano nella pagina dopo**
  (`book_text.py`, `book_import.py`): le pagine si leggono in sequenza,
  nell'ordine dei nomi dei file. Le mosse che riprendono da dove la pagina
  prima si è fermata, o da una posizione delle sue partite, si aggiungono
  alla partita già salvata, riscritta al suo posto nel file, invece di
  restare un pezzo staccato; la prima porta il commento «continues on» con la
  pagina. Vale anche fra una sessione e l'altra. In una pagina con le
  figurine, una lettera davanti alla casa ora vale come figurina letta male
  («Df6» per il cavallo), non come la donna. Provato sulla pagina 41 tagliata
  in due colonne lette come due pagine: la seconda continua la partita della
  prima, e il risultato è identico a quello della pagina intera.
- **Le posizioni da un libro: le mosse lette dal testo** (`book_text.py`,
  `book_import.py`): il nuovo bottone «Read the moves» legge il testo delle
  pagine e ne fa partite, con le varianti, nel file PGN che ha il nome del
  libro; si aprono con «Load game» e si correggono nell'analisi. Il testo lo
  legge un lettore gratuito che gira sul PC (RapidOCR, facoltativo: senza, il
  bottone dice che manca). Le figurine dei pezzi che il lettore perde le
  ritrovano le regole e la foto (uno spazio con dell'inchiostro prima della
  casa è un pezzo); i numeri delle mosse dicono dove attacca una variante; le
  posizioni dei diagrammi scelgono dove il testo è incerto, e una didascalia
  «Posizione dopo 22 f5-f6» fa partire una partita cominciata in una pagina
  prima. Valgono i diagrammi già confermati con «Read the pages», le altre
  posizioni come lette. Le mosse incerte e i diagrammi che non coincidono del
  tutto restano scritti nei commenti. Su tre pagine fotografate di due libri:
  77 mosse su 82, 2 sbagliate; le 5 mancanti su una riga che il lettore salta
  dove la pagina si incurva.
- **Le posizioni da un libro: più disegni per pezzo** (`book_scan.py`): il
  profilo del libro tiene 12 disegni per ogni pezzo e colore di casa, non più
  8. Con 8 il disegno raro (il pezzo appena mosso, col contorno più spesso)
  veniva scartato dopo un paio di diagrammi, spinto fuori dai pedoni comuni.
  Con gli altri diagrammi dello stesso libro già imparati, 6 caselle
  sbagliate in meno nel primo libro, 5 in quello a colori, 2 nella fotocopia.
- **Le posizioni da un libro: provate su altri tre libri** (`book_scan.py`): una
  fotocopia con le case puntinate, un libro di partite e uno stampato a colori.
  La soglia fra casa vuota e occupata ora la impara ogni libro dai suoi
  diagrammi confermati: è quella che sbaglia meno caselle fra quelle già
  viste (nella fotocopia la grana fa sembrare piene a metà le case scure
  vuote). Sulla pagina intera la luce si uniforma su un tratto più corto, così
  un diagramma sotto il bordo dell'ombra della mano non si attacca al resto
  della foto. Su tredici foto vere di cinque libri (84 diagrammi): tutti
  trovati, e niente di più. Per un utente nuovo: 96 caselle da correggere sui
  39 diagrammi del primo libro (16 non segnate); 8 sui 9 dei finali; 101 sui
  27 della fotocopia (prima 262); 26 sui 3 del libro di partite; 70 sui 6 del
  libro a colori, 52 sulla foto dove la pagina si incurva.
- **Le posizioni da un libro: provate su foto vere col telefono** (`book_scan.py`).
  Le cornici si cercano anche con soglie più chiare, così si trovano anche
  dove la foto è sfocata. Sulla pagina che si incurva i quattro lati della
  cornice si seguono come curve, e la scacchiera si distende fra di essi; gli
  angoli sono dove i lati si incontrano, non una scritta stampata contro la
  cornice. Una casa è occupata da ciò che si scosta dal suo fondo (la carta o
  il grigio del tratteggio): si vedono anche i pezzi bianchi sfocati. La
  soglia fra vuota e occupata è quella misurata su 44 diagrammi di due libri;
  quella del libro vale solo se i suoi diagrammi la separano bene. Dove la
  pagina entra nella rilegatura o si arrotola, le colonne vicine escono più
  strette: i confini fra le case si cercano dove chiaro e scuro si
  incontrano, e ogni colonna e traversa si riporta a un ottavo. Su sette
  foto vere di due libri (48 diagrammi): tutti trovati; per un utente nuovo
  90 caselle da correggere sui 39 diagrammi del primo libro (19 sul primo
  diagramma, quando non conosce ancora i pezzi), 21 non segnate; 8 sui 9
  dell'altro, tutte segnate. Con le prime tre foto, prima di queste
  modifiche: 325 caselle su 18 diagrammi, 137 non segnate.
- **Le posizioni da un libro anche dalle foto col telefono** (`book_scan.py`):
  la luce della pagina viene uniformata; ogni cornice si trova come una figura
  a quattro angoli, anche ruotata o in prospettiva, e si raddrizza. Le case
  vuote si riconoscono anche col tratteggio sfocato. Sulla pagina incurvata
  ogni casa si prova anche spostata di qualche punto. L'ordine dei diagrammi
  segue l'inclinazione della pagina. Su quattro foto simulate della pagina del
  libro del 1995 (prospettiva, rotazione fino a 12 gradi, pagina incurvata,
  luce non uniforme, sfocatura): 0, 2, 0 e 0 caselle sbagliate su 576; sulla
  scansione sempre 0.
- **Le posizioni da un libro** (Tools → *Positions from a book*;
  `book_scan.py`, `book_import.py`). Si leggono i diagrammi delle pagine
  scansionate di un libro proprio: le cornici, le case scure tratteggiate, i
  pezzi riconosciuti coi modelli presi dai diagrammi già confermati di quel
  libro. Un pezzo visto su un solo colore di casa si ricostruisce anche
  sull'altro. Le caselle incerte sono segnate. Il tratto lo propone il motore,
  la mossa pure, oppure si gioca quella del libro. Le posizioni vanno nella
  learning base col nome del libro. Su una pagina di un libro del 1995, con i
  modelli degli altri otto diagrammi, 576 caselle giuste su 576. Dal terzo
  diagramma di un libro nuovo non c'è stato più niente da correggere.
- **Le partite dei giocatori forti dall'archivio di Lichess**
  (`tattiche/partite_lichess.py`): dall'archivio del mese, mentre si scarica,
  solo le partite fra giocatori sopra 2200 (persone, non i bot di Lichess) a
  cadenza rapida o lenta, finite normalmente o per il tempo: da lì il
  generatore prende le tattiche. Il generatore scrive ogni problema appena lo
  trova, così un'interruzione non perde niente.
- **La difficoltà dei problemi di tattica** (`tattiche/difficolta.py`): da
  quanto deve pensare il motore (la profondità da cui sceglie la mossa giusta e
  i nodi che gli servono) e dai fatti del problema, un punteggio come quelli di
  Lichess, tarato su 1000 loro problemi (correlazione di rango +0,74, errore
  medio circa 300 punti), e il livello del catalogo. Il generatore scrive ora
  per ogni problema i tipi di tattica, il punteggio e il livello.
- **Il tipo di tattica** (`tattiche/tipi.py`): dalla posizione e dalla soluzione,
  con regole fisse sulle mosse, i dieci tipi dei capitoli di tattica del «Corso
  di scacchi» (ultima traversa, inchiodatura e spiedo, scoperta, attacco doppio,
  forchetta di cavallo, diversione, sgombero, sovraccarico, attrazione,
  interferenza), più matto e sacrificio; delle mosse tranquille conta la
  minaccia, chiesta al motore. Due banchi di prova che restano sul computer: gli
  esercizi di un libro in LaTeX (`tattiche/libro.py`) e i problemi di Lichess
  (`tattiche/lichess.py`); `tattiche/misura.py` dice quanto ci azzecca (85% sui
  problemi di Lichess, 43% sugli esercizi del libro, più difficili).
- **Il generatore delle tattiche per tutti** (`tattiche/`): da un file di partite
  tira fuori le posizioni vere in cui una mossa sola vince, subito dopo lo
  sbaglio dell'avversario: solo la prima occasione di ogni partita, come
  nell'analisi delle proprie partite, dell'uno o dell'altro giocatore, colta o
  mancata, con la soluzione intera finché la mossa
  giusta resta l'unica. Scarta le posizioni con più mosse vincenti, le mosse
  obbligate e le semplici riprese. Scrive un JSON coi campi di un insieme di
  tattiche del catalogo e qualcosa in più (soluzione, sbaglio, probabilità di
  vincere prima e dopo, matto in N). L'analisi delle proprie partite resta
  com'è. Il tipo di tattica e la difficoltà verranno dopo.
- **Nella pagina, le mosse come albero del repertorio**: in Analysis **Tree
  view** mostra le mosse ramo per ramo, le tue in grassetto e a ogni bivio le
  risposte dell'avversario; ogni ramo dice quante linee ha, ogni linea dove
  finisce; le tue mosse alternative sono segnate (Study openings chiede solo la
  principale); le lacune trovate con X ancora senza risposta compaiono in rosso
  sulla mossa dopo cui mancano. Un clic su una mossa ci va, un ramo chiuso resta
  chiuso, ↑ ↓ passano da una riga all'altra; la scelta resta fra le visite.
- **Nella pagina, il salvataggio automatico in Analysis**: la partita legata a
  un file (aperta da lì o salvata una volta con S) si scrive nel file poco dopo
  ogni modifica, e prima di lasciare Analysis o la pagina; accanto al nome della
  partita si legge *saved*, *saving…* o *changes not saved*. Riaprendo la pagina
  la partita torna legata al suo file. Non si scrive mai sopra un'altra partita:
  se nel file quella partita non è più la stessa (file sostituito o tolto), la
  pagina non scrive e lo dice. La casella **Save changes to the file
  automatically** lo spegne. La partita nuova resta, come prima, nel browser.
- **Nella pagina, ogni partita con varianti si studia come apertura**: in
  Analysis **Study as opening** apre Study openings sulla partita che si sta
  guardando, anche non salvata (la linea principale è tua, le varianti sono le
  risposte dell'avversario; il colore si deduce come per i repertori); nelle
  partite di un file (O) quelle con varianti hanno il bottone **Study as
  opening**; nella scelta di Study openings, oltre ai repertori della cartella
  `openings`, ci sono i file della cartella `pgn` che hanno varianti. Il desktop
  resta com'è (`modes/openings.py` deduce il colore anche da un testo PGN,
  `detect_user_color_from_text`).
- **Nella pagina, i comandi del desktop che mancavano** (confronto voce per voce
  con il desktop): Shift+F e Shift+P copiano posizione e partita in ogni
  schermata con la scacchiera; B e M (libro e mosse seguenti) anche negli
  esercizi, nascosti finché si cerca la risposta; < e > per la velocità delle
  mosse; ? e H per i tasti della schermata; in Study openings si ritira la mossa
  (Z, ←, **Take back**); in Play il coach (C), il salvataggio in un file (S) e la
  partita da rivedere con Home, End, le frecce e i clic sulle mosse, con
  **Play from here**; in Analysis → a un bivio fa scegliere la variante, ↑ ↓
  per righe nelle mosse, A con tutti i 16 simboli (anche quelli della
  posizione), T, V, P, Canc e Backspace (con la domanda prima, come sul
  desktop), Shift+J, Shift+X, R; **View masters report** nelle idee; **Copy**
  nei testi dei pannelli e delle finestre.
- **Il servizio del catalogo (`catalogo/`)**: aperture, tattiche e finali
  comuni a tutti. Chiunque sfoglia, scarica e segnala; chi è entrato con
  Lichess propone un insieme, che il servizio pulisce (restano solo posizioni
  e mosse: via commenti, simboli, nomi, date) e che compare solo dopo
  l'approvazione di un amministratore. Limiti per insieme e per persona,
  segnali per l'amministratore (posizioni senza partita, posizioni in
  pubblico dominio, contenuto già rifiutato), registro di proposte e
  decisioni, blocco degli account. Flask e SQLite, separato da BrainMaster.
  Vedi `catalogo/LEGGIMI.md`.
- **Catalog nella pagina**: la schermata per sfogliare il catalogo del sito
  (genere, livello, tema, ECO, parole; i più presi o i più nuovi), aggiungere
  un insieme (le aperture diventano un repertorio in `openings`, le tattiche
  una base per Solve positions, i finali un file in `endgames`, mai sopra un
  file che c'è già) e segnalarlo; sotto, chi è entrato con Lichess propone un
  suo repertorio, file di finali o base, con la dichiarazione sull'origine, e
  vede le sue proposte con lo stato. L'indirizzo lo fissa il sito
  (`web/sito.json`, `"catalogo"`). Il catalogo si raggiunge anche dai pannelli
  di benvenuto di Solve positions, Study openings ed Endgames, e da Files &
  bases (**Propose one to the Catalog**).
- **Administration nel Catalog**, solo per gli amministratori del catalogo:
  gli insiemi per stato coi fatti per decidere, Look sul contenuto (e il PGN
  in Analysis), Approve, Reject e Remove col motivo, Block the author; le
  segnalazioni da chiudere con l'esito; blocco e sblocco di un account; il
  registro. Il servizio non conta come scaricamento lo sguardo
  dell'amministratore o dell'autore.
- **Versione web (`web/`)**: il programma nel browser, accanto al desktop che
  resta com'è, con le stesse regole (i moduli del desktop girano con Pyodide
  così come sono). Dieci schermate: **Analysis** (varianti, commenti e simboli,
  trasposizioni, motore, libro, le tue partite, database e piani dei maestri di
  Lichess con le frecce, idee per struttura, lacune del repertorio, coach, salva
  come tattica, partite dei file PGN, posizione da FEN o con l'editor grafico
  come `position_setup.py`: tavolozza, tratto, arrocchi, controlli del
  desktop), **Play** contro il
  motore (ELO, ELO MAX, libro di aperture), **Solve positions**, **Study
  openings**, **Endgames** (giudicati dal servizio delle tablebase di Lichess,
  fino a 7 pezzi, o dal motore), **BrainMaster** (le lezioni del servizio,
  come `modes/brainmaster.py`, e la creazione di un corso da una base con
  lezioni; il servizio deve ammettere la pagina in `cors_origins`), **Improve**, **Study advisor**, **Files &
  bases** (basi, aggiorna e srotola, scarica le partite da Chess.com e Lichess,
  carica e scarica i file) e **Setup**, con **Sign in with Lichess**:
  ognuno entra col proprio account e il token arriva da solo (il campo per
  incollarlo resta). Il motore è Stockfish 19 lite nel
  browser (GPL-3.0, `web/engine/`). Le cartelle `data`, `pgn`, `openings`,
  `endgames`, `books` restano nella memoria del browser; le basi del desktop si
  portano caricandone i file. Non ci sono Watch e la voce. Vedi
  `web/LEGGIMI.md`.
- **Web, Your accounts (Setup)**: il nome Chess.com e il nome Lichess si
  scrivono una volta sola; Download games, Improve, Study advisor e Your games
  li prendono da lì (i campi si riempiono quando sono vuoti). Con **Sign in
  with Lichess** il nome Lichess arriva da solo.
- **Web, Analysis chiara per chi arriva senza niente**: chi usa il sito non ha
  le cartelle del desktop e parte vuoto, quindi la pagina dice da dove viene
  ogni cosa. Finché il browser non ha niente dell'utente, in cima c'è una riga
  con **Download my games** e **Upload files**. **Your games** e **Repertoire
  gaps** senza partite offrono di scaricarle da Chess.com e Lichess con i nomi
  di Your accounts (in un file solo, `my_games.pgn`), o di caricare un PGN; la
  prima volta che si scaricano partite (anche da Files & bases o da Improve)
  diventano da sole le partite di Your games, se non ce ne sono già. **Book**
  senza libro offre di usare un libro già caricato o di caricarne uno (.bin).
  **Save as tactic** dice che un nome nuovo crea la base. Le tendine del
  riquadro PGN hanno le etichette **Folder** e **File**, con la cartella vuota
  dicono «no files yet» e **Games of the file** resta spento; **Upload…**
  carica nella cartella scelta; i messaggi dei file compaiono nel riquadro e
  non più sotto la scacchiera. **Lock** dice lo stato: «Board: fixed» o
  «Board: turns to the side to move».
- **Web, Play più chiaro.** **Take back** toglie davvero le mosse ritirate:
  la partita resta una sola linea, come contro il computer sui siti (prima
  restavano come variante e l'elenco diventava illeggibile), e non toglie la
  prima mossa del computer quando non c'è niente di tuo da ritirare. **Play** a
  partita in corso chiede conferma. Una riga dice di chi è il turno («Your
  move», «The computer is thinking…») e poi il risultato. **Resign** chiude la
  partita con la sconfitta (nel PGN `Result` e `Termination`). Il campo dei
  repertori si chiama **Engine repertoire** (non era il libro .bin) e, vuoto,
  dice da dove vengono; la casella «the engine also uses your opening book» è
  qui, attiva solo con un libro (è la stessa di Setup). Con **ELO MAX** il
  cursore si spegne.
- **Web, Solve positions più chiaro.** Senza basi un riquadro dice cos'è una
  base e da dove viene (il tasto K in Analysis, gli errori di Study openings,
  Improve, Files & bases), con un bottone per ciascuna strada; la tendina dice
  «no learning bases yet» e Start è spento. Una riga dice cosa fare («White to
  move: find the best move»); i conti in parole chiare («not seen yet», «to
  see again»). A fine sessione il riepilogo (giuste, sbagliate, imparate) e
  **Start again** al posto di «Done», che non faceva niente; Start che non
  trova posizioni dice perché (base vuota, nessuna con quell'ECO, tutte
  imparate) e chiude la sessione vecchia. Il filtro **ECO** prende l'inizio del
  codice («C2» trova C20-C29); **Order** ha «Most missed first». Due differenze
  dal desktop, che resta com'è: **Solution** conta come errore (una volta per
  giro: la posizione torna in ripasso, la base registra un tentativo sbagliato
  e la mossa giocata dopo non conta come giusta); il motore è spento mentre
  cerchi la mossa e torna dopo la risposta.
- **Web, Study openings più chiaro.** Senza repertori un riquadro dice cos'è
  un repertorio (la linea principale sono le tue mosse, le varianti le risposte
  dell'avversario), con **Upload a repertoire**, che carica qui e lo sceglie, e
  **Build it in Analysis**; la tendina dice «no repertoires yet» e Start è
  spento. «You play: From the file» dice subito il colore letto dal file. Il
  riquadro mostra le mosse della linea, una riga dice cosa fare («White to
  move: play your repertoire move», «End of your line: the engine shows 2 more
  moves», «Line complete») e i conti della sessione (linee fatte, giuste al
  primo colpo, mosse sbagliate), con **Review my mistakes** che apre Solve
  positions sulla base `openings_<file>`. Lead-in diventa **Exercise**: «One
  move, somewhere in the line» o «The whole line, from move 1». Messaggi
  chiari: la prima mossa sbagliata dice che è salvata in `openings_<file>`,
  dopo 3 «Hint: the piece on e2»; «Line complete» al posto di «Ok». Il motore
  è spento finché la linea non è finita.
- **Web, Endgames più chiaro, e i finali di base.** Senza file un riquadro
  spiega cos'è un file di finali e offre **Add the basic endgames**: 15
  posizioni di scuola (`web/dati/basic_endgames.pgn`, ognuna verificata sulla
  tavola di Lichess: i matti con donna, torre, due alfieri, alfiere e
  cavallo; re e pedone, con e senza opposizione; pedone di torre e alfiere
  sbagliato; Lucena e Philidor; donna contro pedone in settima, anche la patta
  del pedone d'alfiere; donna contro torre; torre contro pedone, vinta e
  patta), copiate nel file `basics` della cartella endgames; poi **Upload a
  file** e **Set up a position in Analysis**. Una regola diversa dal desktop,
  che resta com'è: la mossa che tiene la vittoria ma non è la più veloce è
  accettata, con la nota «Wins, but Qc6 was faster» (prima «Wrong move: not
  optimal: DTZ 13->18»); sbagliata resta la mossa che butta via la vittoria o
  la patta, anche per la regola delle 50 mosse. I verdetti in parole semplici
  («it turns the win into a draw», «stalemate, a draw», «the engine's
  evaluation drops from +5.0 to +1.2»); il primo errore dice che è salvato in
  `endgames_<file>`. Il titolo è il nome della posizione («Queen against king
  (1 of 3)»), una riga dice turno e obiettivo («White to move: win», «Black to
  move: hold the draw») e a fine partita se è raggiunto («Won: goal reached»,
  «Drawn: the goal was to win»); senza rete «the tablebase cannot be reached:
  the engine judges». Le mosse giocate, i conti (posizioni, obiettivi
  raggiunti, mosse sbagliate), **Review my mistakes**; il motore è spento
  finché la partita non è finita.
- **Web, BrainMaster più chiaro, col servizio del sito.** Il BrainMaster del
  sito, pubblico e gratuito, si scrive in `web/sito.json`, ed è l'unico che
  la pagina usa: chi la apre non lo può cambiare. Finché manca, un riquadro
  dice cos'è BrainMaster e che sul sito non c'è ancora. L'intestazione senza codici interni
  («Course c · lesson L1 · New questions»: le descrizioni del servizio in
  parole semplici), una riga di stato («Black to move: find the best move»),
  i conti chiari («Question 2 of 3 · 1 right at the first try · 1 to
  repeat»). A fine lezione «Lesson over: 1 right at the first try out of 2.
  Answers saved on BrainMaster» e **Next lesson**. **Solution** compare solo
  per una domanda sbagliata prima (subito dopo l'errore la mossa giusta è già
  nel messaggio); il motore è spento mentre si risponde; **Exercise** diventa
  **Start a lesson**. **Create a course** si vede solo col token di
  amministratore in Setup. Una frase dice che i progressi restano su
  BrainMaster per questo browser.
- **Web, Improve più chiaro.** La nota dice cosa fa (scarica le partite, il
  motore cerca gli errori, si ripassano in Solve positions; la volta dopo solo
  le partite nuove). Nel web si parte da **You play: Both** (prima White: le
  partite col Nero restavano fuori senza dirlo) e da **Last 100**, con 50 e
  200 in più; Site segue i nomi scritti. Sotto Start quanto dura la prima
  volta («about 16 minutes»: misurato nella pagina su partite vere, circa 10
  secondi a partita con Quick e 18 con Balanced) e che la pagina deve restare
  aperta. L'avanzamento dice il tempo che manca («Tactics: game 12 of 100 ·
  about 8 minutes left», anche in Update learning base e Study advisor). I
  risultati in parole semplici: le partite nuove scaricate, quali sono
  diventate Your games, per ciascuna analisi le partite lette, gli errori
  nuovi, le posizioni da ripassare e **Practise**; la seconda volta «No new
  games since the last time: your bases are as before»; un nome sbagliato
  «Lichess: there is no user 'x'» senza altre righe. All'apertura le basi già
  fatte per quei nomi, con le posizioni da ripassare e **Practise**.
- **Web, Study advisor più chiaro.** Senza partite un riquadro dice che
  l'advisor legge le tue partite e offre **Download my games** (gli account di
  Setup; senza account porta a Your accounts) e **Upload a PGN**; Analyse è
  spento. Games parte dal file che è Your games; il campo è «Your names», già
  riempito dagli account; un nome che non c'è dice i nomi più presenti nel
  file. Accanto al codice il nome dell'apertura («B50 Sicilian Defense: Modern
  Variations»), da `web/dati/eco.json` (l'elenco aperto delle aperture di
  Lichess, pubblico dominio; lo rifà `web/dati/crea_eco.py`). In testa le
  aperture dove perdi punti, con il numero accanto alla barra; le altre in
  «27 openings where you score 50% or more», da aprire; «Win %» diventa
  «Score %». Se nelle prime 16 mosse non c'è un errore lo dice («the points
  were lost later. Improve looks for the mistakes in the whole game»), con
  **Improve**; un'apertura già analizzata mostra **Practise (3)**.
- **Web, Files & bases più chiaro.** Una nota dice cos'è una base e chi ne
  fa; la colonna dell'analisi in parole semplici («first 16 moves, mistakes
  over 0.8 pawns, 0.5 s a move»), e così il modulo della base nuova (la
  soglia dell'errore in pedoni). Gli strumenti spiegati in una riga
  ciascuno; «as lesson» diventa «as a BrainMaster lesson»; il giocatore è già
  riempito dagli account. Update con un nome che non c'è nel file dice i nomi
  che ci sono (prima «already up to date»); Download senza utente porta a
  Your accounts e «Into file» mostra il nome vero (`<utente>_games.pgn`); un
  messaggio solo, e la riga in alto si pulisce. Senza file o senza basi le
  tendine lo dicono e i bottoni sono spenti. Your files: ogni cartella dice a
  cosa serve; le impostazioni e i file delle basi non sono più nell'elenco
  (non si cancellano per sbaglio); ogni base ha **Download** (i suoi file, per
  il desktop) e c'è **Upload a base from the desktop**; in cima lo spazio
  («Your files take 2.3 MB; this browser lets the site keep about 10 GB»).
  Cancellare Your games o il libro di Setup lo dice prima, e Setup torna su
  None.
- **Web, Setup più chiaro.** I campi in gruppi: **Your games and the book**,
  **Solve positions**, **BrainMaster** (solo il token di amministratore, per
  chi gestisce il BrainMaster del sito) e **Advanced**, chiuso (il token di
  Lichess, i giorni delle risposte di Lichess, i piani dei maestri), con
  etichette in parole semplici e una spiegazione al passaggio del mouse; le
  quote dei piani in percento. Niente più Save: ogni campo, e gli account, si
  salva appena cambia («Saved»); un numero fuori dai limiti si rifiuta
  («Right answers in a row to end the session: from 1 to 20») e torna quello
  di prima. Senza libri un rimando a Files & bases, senza partite **Download
  my games** e **Upload a PGN**. L'indirizzo di BrainMaster non c'è più: lo
  fissa il sito.
- **Test della versione web**: `tests/web/` (145 test, con la suite: un motore
  finto deterministico e la rete finta; l'analisi delle partite della pagina è
  confrontata con quella del desktop; il catalogo della pagina parla col
  servizio vero) e `web/test/prove.mjs` (31 test nella
  pagina vera, in Chrome senza finestra, l'accesso a Lichess con lichess.org
  finto, BrainMaster e il catalogo con un servizio finto, più 6 sulla rete vera di Lichess e
  Chess.com, che girano solo col token in `HIRES_LICHESS_TOKEN`, e 1 su un
  BrainMaster vero, solo con `HIRES_BRAINMASTER_URL` e
  `HIRES_BRAINMASTER_ADMIN`).
- **Migliora dalle tue partite ora prende anche da Lichess.** Campi separati
  **Utente Chess.com** e **Utente Lichess** (i nick di solito non coincidono) e
  selettore **Sito**: *Chess.com*, *Lichess* o *Entrambi*. Chi gioca solo su
  Lichess non deve più passare dai comandi manuali di Tools. Ogni account tiene
  basi proprie (`<nick>_tactics`, `<nick>_openings`), così non si mescolano e
  una base già costruita riprende da dove era arrivata; lasciando vuoto un nick
  quel sito viene semplicemente saltato.
- **Watch: segui una scacchiera dal vivo sullo schermo (tasto `W`)** in modalità
  analisi. Il programma legge con la computer vision una scacchiera mostrata
  **altrove** (browser, video, trainer di puzzle) e rigioca qui ogni mossa che
  vede: motore, libro, statistiche e varianti su una partita che stai solo
  guardando. `W` riusa il tema salvato (`profiles/watch_last.pkl`) partendo dalla
  posizione **corrente**, altrimenti calibra dalla posizione iniziale; `Shift+W`
  forza una calibrazione nuova; `W` di nuovo ferma (e salva quel che ha
  imparato). La finestra dell'app è esclusa dalla cattura, così il watch non
  rispecchia se stesso. Richiede `numpy` + `Pillow`.

### Modifiche
- **Endgame training: l'elenco dei finali sotto i comandi.** Nella colonna di
  destra, vuota sotto i tasti, l'elenco dei finali del file con com'è andato
  ognuno nella sessione: quello in corso in giallo, quelli finiti in verde con
  i loro errori, quelli saltati con N in grigio, gli altri in bianco.
- **Solve positions: le aperture per famiglia.** L'elenco del filtro Opening
  mostra le famiglie nell'ordine dei codici ECO col numero di posizioni
  («Caro-Kann Defense · B10-B18 (86)»; pochi codici per nome, «Modern Defense
  · A42, B06»), invece di un codice per riga: per la base «blunders» 43 voci
  invece di 143. Una famiglia di più codici apre i suoi codici: tutta la
  famiglia o uno solo. I codici senza una famiglia prevalente (A00, D00...)
  restano da soli.
- **Anche nell'Analysis board (e giocando col computer) il riquadro del motore
  spento dice «Engine off: E turns it on»**, o dove sceglierne uno se non c'è,
  invece di restare nero; spegnendo il motore con E la scritta torna.
- **Setup: «Student id» si chiama «BrainMaster student»**, con una riga che
  spiega che lo assegna BrainMaster la prima volta che si aprono le lezioni e
  che va cambiato solo con un nome che BrainMaster conosce già (con un altro la
  chiave non corrisponde più).
- **Negli esercizi i riquadri spenti dicono che cosa contengono.** Invece di
  zone nere senza spiegazione, il riquadro del motore spento dice «Engine off: E
  turns it on» (o dove sceglierne uno, se non c'è), quello del libro «Opening
  book moves: B shows them» e quello delle mosse della partita «Next moves of
  the game: M shows them», in grigio e solo negli esercizi che hanno quel
  tasto. Nei finali, che non hanno il libro, il riquadro dei comandi sale al
  suo posto in cima alla colonna.
- **Tools con parole più chiare.** «Unroll PGN file» si chiama «Positions from
  a PGN file» (bottone «Add the positions»), «Unroll PGN file as lesson» si
  chiama «PGN file as a BrainMaster lesson» (bottone «Add as a lesson») e sta
  sotto il titolo BrainMaster, «Reset learned positions» si chiama «Review
  learned positions again» (bottone «Bring them back», con una spiegazione più
  semplice), «Create Course for BrainMaster» si chiama «Create a BrainMaster
  course». I messaggi alla fine dicono che cosa è stato fatto («Positions of X
  added to 'base'») invece di «Unroll done»; se la lezione c'è già nella base,
  lo dice invece di dire «fatto» senza aggiungere niente. L'avviso «nessuna
  posizione di quell'apertura» di Solve dice di scegliere «Opening: all»: il
  campo da svuotare non c'è più.
- **Improve from your games: prima il sito, poi il suo utente.** Il campo
  «Site» viene per primo e sotto compare solo il nome utente di quel sito
  (tutti e due con «Both»), invece di due campi di cui uno veniva ignorato. Il
  menu si riapre sull'ultimo sito scelto; la prima volta su Lichess se del
  giocatore si conosce solo il nome Lichess.
- **Menu principale più chiaro**: una riga in cima spiega l'analisi e ricorda
  che alla scacchiera H mostra tutti i comandi; le voci sono a gruppi con un
  titolo («Play and train», «Your games», «Program») invece che separate da
  spazi. «Analysis / Human Play» si chiama «Analysis board», come nel sito;
  «Suggestion for study» si chiama «What to study next».
- **Negli esercizi H apre l'aiuto, S mostra la soluzione** (Solve positions,
  Study openings, Endgame training, BrainMaster lessons): H fa la stessa cosa
  ovunque, come nell'analisi. Sotto il riquadro del motore una riga dice che
  cosa fa l'icona sotto il puntatore; l'ultima riga dell'aiuto dice come
  tornare alla scacchiera, secondo come è stato aperto (H o tasto destro).
- **Menu di Solve positions: prima la base, poi l'apertura**, scelta da un
  elenco delle aperture della base col numero di posizioni di ognuna («B12
  Caro-Kann Defense (24)») invece di scrivere il codice ECO. Se la base
  cambia e non ha quell'apertura, il filtro torna su «all».
- **Il coach non chiede più niente a Claude**, né nel desktop né nel web: il
  programma è gratuito e non usa servizi a pagamento. Tolti `coach_llm.py`
  (dalla v1.4.0: con l'opzione `coach_use_llm`, spenta in partenza, e una
  chiave di Anthropic, le frasi del coach le scriveva Claude), la chiamata in
  `move_review.review_move` (e il suo parametro `lang`), nel web la chiamata
  ad Anthropic e i campi di Setup (l'opzione, la chiave, la lingua). Il coach
  (C) mette in parole i dati del motore con le sue frasi, come già faceva di
  serie.
- **La sintesi vocale dei commenti sta in `voce.py`**, che solo il desktop
  importa. Per chi usa il programma non cambia niente: legge gli stessi commenti
  negli stessi momenti, con la stessa voce e la stessa velocità. `GameState`
  non usa più `pyttsx3` né thread: quando si rigioca una mossa commentata avvisa
  `GameState.comment_listener`, a cui `voce.py` collega la lettura. Così la
  logica della partita si può usare anche fuori dal desktop (test, versione web).
- **Tools → Update learning base ora è incrementale**, come già facevano gli
  altri modi: la base ricorda, per ogni nome giocatore, la data dell'ultima
  partita analizzata e legge solo quelle successive. Prima rianalizzava da capo
  tutta la storia del PGN ad ogni lancio — su un file che unisce più anni e più
  account erano decine di migliaia di partite. Se non c'è niente di nuovo lo
  dice e si ferma **senza accendere il motore**; altrimenti annuncia quante
  partite analizzerà e da che data, prima di cominciare.
- **La barra N/M conta le partite da analizzare davvero**, non quelle contenute
  nel file. Un PGN che unisce Chess.com e Lichess contiene tutti i nick e tutta
  la storia: il vecchio conteggio faceva sembrare un aggiornamento di routine un
  lavoro da 35.000 partite, quando quasi tutte stavano per essere saltate.
- **Ruoli più chiari fra i due comandi**: *Migliora dalle tue partite* per le
  partite online (le scarica e ti porta alla pratica), *Update learning base*
  per ciò che quello non raggiunge — partite dal vivo, un PGN importato, le
  partite di un avversario, una base con parametri scelti a mano. Ora è scritto
  nell'introduzione del menu, che prima era l'unico comando pesante senza.
- **Watch, salti con scacchiera capovolta**: quando la scacchiera osservata
  cambia in modo discontinuo (review scorsa a mano, collegamento a partita
  iniziata, **serie di puzzle che passa alla posizione dopo**) il ri-aggancio ora
  **ridecide l'orientamento** invece di fidarsi di quello fissato all'avvio — i
  puzzle capovolgono la scacchiera quando cambia il lato da far muovere. Vince
  solo una posizione **legale** con una lettura migliore, così un errore di
  lettura non innesca la partita.
- **Pannelli di analisi accesi di default**: in analisi motore, libro, *PGN
  moves* e *Personal Stats* partono **ON** (ognuno si spegne con il suo tasto).
  *Play vs computer* resta come prima, con tutto spento.
- **Elenco partite da caricare più leggibile**: **20 partite per pagina** (erano
  10) e righe incolonnate (numero, Bianco, Nero, mosse, risultato) con font
  monospaziato allineato a sinistra, invece di frasi centrate.

### Correzioni
- **Quando un esercizio non può partire, il perché e che cosa fare**
  (`exercise_guide.py`, `game_loop_common.show_notice`): al posto di «No
  positions found» per 2 secondi, un riquadro che resta finché non si preme un
  tasto o si fa clic. Solve positions dice se la base è vuota (e come
  riempirla), se non ha posizioni dell'apertura scelta in Only one opening, o
  se sono tutte imparate (Tools > Reset learned positions); Study openings ed
  Endgame training se manca il file o non ha partite; BrainMaster lessons se
  manca il corso, se non ci sono domande adesso, se manca l'indirizzo o il
  servizio non risponde; e gli esercizi che vogliono il motore, se manca.
  Solve positions senza una base scelta si fermava con un errore, Study
  openings ed Endgame training senza file non facevano niente.
- **I messaggi che mandavano a «Tools > Setup > Choose engine»** (motore non
  configurato, database di riferimento, indirizzo di BrainMaster) ora dicono
  dove sono le voci dopo lo spostamento di Setup nel menu principale.
- **Solve positions, i dati della posizione.** Giocatori, apertura, data e
  l'errore fatto uscivano appiccicati a coppie («White:gaelazzo: Black:...»);
  ora una riga ciascuno, e l'errore si legge come mossa («Your mistake: Nf3»
  invece di «mistake was g1f3»). In BrainMaster «Lesson» e «Test» invece di
  id_lesson e id_test.
- **Il + delle altre mosse** (Solve positions, BrainMaster) funzionava solo
  col tastierino numerico: ora anche col tasto «+» e con Maiuscolo+«=».
- **Il pannello delle mosse non mostra i dati che la partita non ha**
  («White: ?», «Date: ????.??.??», «Result: *»).
- **Menu, la «q» scritta in un campo non chiude più il programma.** Nei menu il
  tasto «q» chiudeva il programma anche mentre si scriveva un nome (il
  giocatore, il libro, l'utente Chess.com o Lichess); ora chiude solo quando
  non si sta scrivendo in un campo.
- **Setup non mostra più il token di Lichess.** Il campo parte vuoto e dice
  «(saved)» se un token c'è; mentre si scrive si vedono gli asterischi, quello
  scritto sostituisce il token salvato, il campo lasciato vuoto lo tiene.
- **Le posizioni da un libro: un numero subito dopo il numero di una mossa**
  (`book_text.py`) è la mossa letta male, non un numero: «13. 04 Cg4» (la
  mossa del Bianco letta «04») dava una 4ª mossa g4 attaccata all'inizio
  della partita, e «2. 3 c6» (2. Cf3 Cc6) una 13ª mossa Cc6+. Ora si salta.
- **Web, Sign in with Lichess non perde quello che si è appena scritto.** La
  pagina copia i dati nella memoria del browser un momento dopo ogni modifica;
  se si andava su lichess.org prima di quel momento, l'ultima modifica (per
  esempio l'uscita da Lichess appena fatta) andava persa. Ora la copia si fa
  prima di lasciare la pagina.
- **BrainMaster lessons, quando il servizio non ha niente da proporre.** Uno
  studente senza ancora dati nel corso riceve dal servizio «No suggestion
  available» con l'errore 400, e il desktop diceva «Error accessing the
  BrainMaster service»; quando non c'è niente da ripassare il servizio propone
  l'azione 0 senza domande, e il desktop mostrava «No positions found» e poi
  mandava le risposte (nessuna) con l'azione 0, che il servizio rifiuta. Ora in
  tutti e due i casi dice «No test to practice right now for this course» e
  non manda niente. Lo sblocco di una lezione nuova, su un PC dove il corso non
  è stato creato (senza `lessons_<corso>.json`), si fermava con un errore: ora
  non sblocca niente e va avanti. Anche la versione web, per l'azione 0.
- **Scaricamento da Chess.com: un mese che non arriva non lascia più un buco.**
  Le partite si scaricano un mese alla volta; un mese a cui Chess.com non
  rispondeva (rallentamento, errore del server, rete assente) veniva saltato in
  silenzio, e lo scaricamento seguente, che riparte dall'ultimo mese già nel
  file, non lo chiedeva più. Ora lo scaricamento si ferma senza scrivere niente
  e dice «Chess.com did not answer for 2026-10: nothing saved, try again»
  (col mese mancante), nel
  desktop (Tools e Improve) e nel web. Test in `tests/test_chess_com_download.py`
  e `tests/web/test_web_rete.py`. Nel web anche **Stop** durante lo
  scaricamento da Chess.com non salva niente («Stopped: nothing saved»): i
  mesi recenti già presi avrebbero spostato in avanti il mese di partenza e i
  più vecchi non sarebbero più stati chiesti (`tests/web/test_web_lavori.py`).
- **Partite date per analizzate senza esserlo.** Le basi memorizzavano un
  *intervallo* di date `[prima, ultima]`: aggiungendo al PGN partite più vecchie
  di quelle già analizzate, la prima di esse allargava l'intervallo all'indietro
  e **tutto ciò che stava in mezzo veniva saltato per sempre**, pur non essendo
  mai stato visto. Ora la base conserva una sola data per giocatore — l'ultima
  analizzata — e legge quelle successive: niente intervallo, niente buchi. Le
  basi esistenti si convertono da sole al primo uso.
- **Ordine di lettura del PGN.** Il segnaposto avanzava partita per partita, per
  cui in un file non ordinato per data (è il caso di un PGN che unisce Chess.com
  e Lichess) la prima partita recente incontrata nascondeva tutte quelle più
  vecchie ma non ancora analizzate. Ora avanza una volta sola a fine analisi, e
  il risultato non dipende più dall'ordine in cui le partite compaiono nel file.
  Interrompendo con `ESC` il segnaposto non avanza: si riprende dalle stesse
  partite invece di perderle.
- **Cancel nel menu di caricamento**: non carica più una partita. Annullando, il
  programma ricadeva sull'ultima partita caricata/salvata e annunciava "Game
  selected"; il falso "caricato" azzerava anche la guardia sulle modifiche PGN
  non salvate.
- **Dati della partita caricata**: il dialogo di salvataggio propone ora
  White/Black/Event/Site/Result **della partita aperta**, non dell'ultima
  salvata — e soprattutto non ne sovrascrive più gli header nel PGN. **Date** e
  **Round** si conservano: analizzare una partita aggiungendo commenti o varianti
  non la ridata a oggi. Il setup di una posizione da zero azzera invece tutto
  (giocatori, risultato, data), perché è una partita nuova.
- **Pannello di aiuto (tasto destro)**: l'ultima riga e mezzo non usciva più dal
  riquadro colorato finendo sulla scacchiera; il testo è tagliato al riquadro,
  tiene conto della barra strumenti e il font si riduce insieme all'interlinea.

## [1.5.0] - 2026-06-27

### Aggiunte
- **Analisi dei buchi di repertorio (tasto `X`)** in modalità analisi: mentre
  editi un PGN-repertorio, `X` salta al prossimo "buco" — una risposta avversaria
  **forte** (giocata dai master sopra una soglia) che compare nelle tue partite
  (il *DB di riferimento*) ma a cui il repertorio **non ha una risposta**,
  trasposizioni escluse. La scacchiera si posiziona sul nodo da sistemare,
  `Shift+X` riscansiona dopo aver aggiunto linee, `Esc` chiude l'avviso.
- **"Opening book" in *Play vs computer***: opzionalmente il motore segue un tuo
  repertorio (cartella `openings/`), giocando una risposta prevista **a caso**
  (trasposizioni riconosciute) con una **deviazione occasionale** (~1 volta su 6);
  finite le mosse di libro prosegue **da motore** alla forza scelta. Alleni
  l'apertura dentro una partita vera.
- **Tasto `G`**: quando i dati masters sono troppo pochi per un piano chiaro,
  mostra comunque le **mosse dei master con la frequenza** (come il tasto `D`).
- **Interruzione con `ESC`** dell'analisi lunga nei wizard *Migliora dalle tue
  partite* e *Suggestion for study* (finisce la partita in corso, salva e si ferma).

### Modifiche
- **Avviso modifiche non salvate**: chiudendo la finestra o tornando al menu
  durante l'analisi con un PGN modificato, l'app chiede conferma prima di scartare.
- Manuale d'uso (README IT/EN) allineato alle funzioni attuali.

### Correzioni
- *Migliora dalle tue partite*: dopo un download **incrementale** ora analizza
  **solo le partite nuove** (prima rianalizzava l'intero file, gonfiando il
  contatore N/M e ripetendo lavoro già fatto).

## [1.4.0] - 2026-06-19

### Aggiunte
- **Toolbar a icone** in tutti i modi, con remap dei tasti e la valutazione del
  motore mostrata nel pannello CPU.
- **Piani d'apertura dai maestri (tasto `G`)**: dal database *masters* di Lichess
  estrae i piani tipici per lato (gruppi di mosse che ricorrono insieme), ciascuno
  con uno score e la risposta condizionata dell'avversario (W/D/L per risposta).
  I piani sono numerati: premendo **1–9** le mosse della variante compaiono come
  **frecce** sulla scacchiera (bianche per il Bianco, nere per il Nero), **0** le
  toglie. Cache su disco delle interrogazioni (istantanea dopo la prima volta) e
  parametri configurabili nel Setup. Il risultato precompila il dossier **idee**
  della struttura (tasto `I`).
- **Statistiche database Lichess (tasto `D`)**: query secca della distribuzione
  delle mosse (tutti i giocatori, non masters) con W/D/L per la posizione corrente.
- **Gestione trasposizioni in analisi**: avviso quando una mossa traspone in una
  posizione già presente; blocco dell'analisi duplicata (da una posizione duplicata
  non si aggiungono nuove mosse); bottone **Twins** / tasto **N** per ciclare tra i
  "gemelli"; **J** salta all'originale; **Shift+J** cerca una posizione per FEN.
- **Commenti mossa multi-riga (tasto `T`)**: editor su più righe (Invio = a capo,
  Ctrl+Invio = salva); gli a-capo sono preservati nel PGN.
- **INSTALL.md**: elenco di fonti di libri d'apertura Polyglot (`.bin`) gratuiti.

### Correzioni
- I libri d'apertura **commerciali** (ChessBase/Fritz) non vengono mai inclusi nel
  pacchetto distribuito: bonifica e blindatura del packaging.
- Le **icone della toolbar** ora sono incluse nel pacchetto PyInstaller
  (`images/icons/`): prima mancavano dal build.

[1.4.0]: https://github.com/gaelazzo/python_chess/releases/tag/v1.4.0

## [1.2.5] - 2026-06-12

### Aggiunte
- **Suggestion for study — niente doppi conteggi al riesame**: rianalizzando lo
  stesso PGN, le partite già analizzate vengono saltate (per ciascun giocatore si
  ricorda la finestra di date già esaminata, salvata nella base). Così i contatori
  degli errori non si gonfiano e le posizioni già "imparate" non riemergono.

### Modifiche
- **"PGN moves" mostra il prossimo bivio**: la prossima mossa principale e le
  eventuali varianti alternative *a quella mossa*, così navigando vedi in anticipo
  una diramazione (prima mostrava il proseguio della linea).
- **Font più leggibili** per il registro mosse, "PGN moves" e "Book moves".

### Correzioni
- **Analisi del motore che sforava**: durante l'allenamento le righe del motore
  non escono più dal riquadro CPU sui pannelli laterali.
- **Sfarfallio dei pannelli** "Book moves" / "Personal Stats" / "PGN moves" al
  passaggio del mouse sulla scacchiera.

[1.2.5]: https://github.com/gaelazzo/python_chess/releases/tag/v1.2.5

## [1.2.4] - 2026-06-10

### Aggiunte
- **Pannello "Personal Stats"** in Analisi (tasto **Y** o pulsante *Stats*):
  per la posizione corrente mostra quante volte è comparsa nel tuo database di
  riferimento, con percentuali Bianco/Patta/Nero e le continuazioni più giocate,
  in colonne allineate e leggibili.
- **"PGN moves" mostra il proseguio della linea**: le mosse successive in
  notazione SAN, non più solo la mossa immediatamente seguente.

### Modifiche
- **Nuovo layout dei pannelli laterali**: l'elenco "PGN moves" è ora sotto il
  registro delle mosse; lo spazio liberato ospita il pannello Personal Stats.
- **Registro mosse più ordinato**: una mossa per riga (notazione canonica) e
  scorrimento automatico, così le ultime mosse giocate restano sempre visibili.

### Correzioni
- **Apertura file PGN**: quando ricompare il nome dell'ultimo file scelto, ora è
  sempre effettivamente caricabile (memoria del file separata per ciascuna
  modalità: aperture, finali, carica/salva).
- **Righe "fantasma"**: i pannelli laterali non lasciano più testo residuo in
  fondo quando si naviga tra le mosse.

[1.2.4]: https://github.com/gaelazzo/python_chess/releases/tag/v1.2.4

## [1.2.3] - 2026-06-10

### Correzioni
- **Modi che richiedono il motore, senza motore configurato**: "Play vs
  computer", "Endgame training" e "Improve from your games" non vanno più in
  crash — mostrano un messaggio chiaro ("Configure an engine first…") e tornano
  al menu. Anche il tasto **E** (motore on/off) avvisa se manca il motore.
- **Messaggi sulla scacchiera tagliati**: i testi più larghi della scacchiera non
  vengono più troncati a sinistra (il font si adatta per stare nello spazio).

[1.2.3]: https://github.com/gaelazzo/python_chess/releases/tag/v1.2.3

## [1.2.2] - 2026-06-10

### Correzioni
- **Crash in "Play vs computer"** su un'installazione nuova: un'opzione di
  configurazione mancante (`engine_usebook`) faceva terminare il programma quando
  il motore muoveva. Risolto.
- **Avvio più robusto**: un'opzione assente in `config.json` non manda più in
  crash l'app — i campi non impostati vengono letti come vuoti, non danno errore.
- **Nessun libro d'apertura impostato**: l'avvio non mostra più un warning
  fuorviante quando non è configurato alcun libro.

[1.2.2]: https://github.com/gaelazzo/python_chess/releases/tag/v1.2.2

## [1.2.1] - 2026-06-09

### Correzioni
- **Avvio su Windows con registro font corrotto**: alcune macchine hanno una
  voce non valida nel registro dei font di sistema; pygame vi enumerava sopra e
  l'app **crashava alla prima `SysFont`** (`TypeError: ... not int`). Ora
  l'avvio è blindato: le voci non valide vengono ignorate e, in extremis, si
  ripiega sul font di default — l'app parte comunque.

[1.2.1]: https://github.com/gaelazzo/python_chess/releases/tag/v1.2.1

## [1.2.0] - 2026-06-08

### Aggiunte
- **Suggestion for study**: il campo nick accetta **più nickname** (separati da
  `,` o `;`) e il matching è **case-insensitive** ovunque — comodo se giochi con
  più account o con maiuscole/minuscole diverse.
- **Analisi / Human Play**: la scacchiera ora è **fissa di default** (niente giro
  automatico a ogni mossa); il tasto **A** riattiva il flip automatico.
- **Nome unico "Hires Chess Trainer"** in tutta l'app, **menu riordinato** e
  **firma dell'autore** sullo splash all'avvio.

### Correzioni
- **Backspace** in analisi cancella l'**intera variante** in cui ti trovi (non
  più la singola mossa); **Canc** tronca senza più il flash sul no-op.
- Prompt di conferma di **Canc/Backspace** accorciati: non sforano più lo schermo.

### Interno
- Refactor importante: **tutti i modi di gioco** ora poggiano su un unico **core
  headless `BoardSession`** (logica/stato separati dal rendering) con una policy
  per modalità e validazione *validate-before-apply*; undo/troncamento/cancella-
  variante condivisi. Comportamento di gioco invariato. Suite a **179 test** verdi.

[1.2.0]: https://github.com/gaelazzo/python_chess/releases/tag/v1.2.0

## [1.1.0] - 2026-06-07

### Aggiunte
- **Analisi → cancella variante / tronca**: **Backspace** elimina la variante
  corrente (mossa corrente + seguito), **Canc** tronca le mosse dopo la
  posizione corrente; entrambi con conferma.
- **Salvataggio**: dall'analisi puoi **creare un nuovo file PGN** (non solo
  aggiungere a uno esistente) — comodo per nuovi file di apertura.

### Correzioni
- **Valutazione del motore** (pannello live) ora dal **punto di vista del
  Bianco** (assoluta): la variante migliore ha il valore più alto col Bianco al
  tratto e il più basso col Nero — simmetrica.
- **Orientamento scacchiera in analisi**: il blocco (tasto A) viene ora
  rispettato anche dopo Notazione (V), Load (L) e Setup posizione (U).
- **Caricamento partite**: l'elenco interno rispetta la cartella scelta
  (openings/, endgames/), non più solo pgn/.
- Tutto il codice (UI, messaggi, commenti, docstring) tradotto in inglese.

[1.1.0]: https://github.com/gaelazzo/python_chess/releases/tag/v1.1.0

## [1.0.0] - 2026-06-06

Prima release pubblica.

### Modalità principali
- **Improve from your games** — wizard che scarica le tue partite da
  Chess.com, trova gli errori (tattica/aperture) con il motore e li trasforma
  in *learning base* allenabili. Idempotente: rilanciandolo aggiunge solo i
  nuovi errori.
- **Solve positions** — ripasso a **ripetizione spaziata** delle posizioni in
  cui hai sbagliato.
- **Study openings** — allenamento del repertorio d'apertura da PGN ad albero
  di varianti (cartella `openings/`), con auto-rilevamento del colore.
- **Train endgames** — studi di finale giudicati dalle **Syzygy tablebase**
  (≤ 7 pezzi) con fallback Stockfish (cartella `endgames/`).
- **Analysis / Human Play** — analisi con varianti, annotazioni e commenti,
  pannello di notazione, statistiche di posizione contro un PGN di riferimento.
- **Play vs computer** e **Human play**.
- **Suggestion for study** — ranking degli ECO per urgenza di studio.

### Altro
- Import partite da **Chess.com** e **lichess** (download incrementale,
  append-only, dedup per URL).
- Sintesi vocale (TTS) delle mosse; splash screen all'avvio.
- Auto-tracking degli errori in ogni modalità di allenamento.

### Requisiti
- Motore **UCI (Stockfish)** da scaricare a parte; opzionali libro Polyglot e
  Syzygy tablebase. Vedi [INSTALL.md](INSTALL.md).
- Windows-first.

[1.0.0]: https://github.com/gaelazzo/python_chess/releases/tag/v1.0.0
