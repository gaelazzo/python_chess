# Prova di Pyodide

Prova di fattibilità del sito web: il controller delle modalità (`BoardSession` + `GameState`) gira dentro il
browser con Pyodide, senza cambiare il codice del programma desktop.

## Come si lancia

Dalla radice del repository:

    python -m http.server 8765 --bind 127.0.0.1

poi nel browser `http://127.0.0.1:8765/web/prova/`. La pagina scrive i passi con i tempi, la posizione finale,
il PGN della partita di prova e la vista (`view_model`).

## Cosa c'è

- `index.html`: carica Pyodide 0.28.3 (Python 3.13) dal CDN, installa `chess`, copia nel disco virtuale i moduli
  `config.py`, `GameState.py`, `book.py` e `modes/` (`__init__`, `board_session`, `commands`), poi esegue
  `prova.py`.
- `prova.py`: importa `GameState`, apre una `BoardSession`, gioca mosse coi clic, crea una variante con glifo e
  commento, la promuove, prova l'avviso di trasposizione e misura 200 giri di mossa + vista + indietro + vista.
- usa `../wheels/chess-1.11.2-py3-none-any.whl`, lo stesso pacchetto della pagina: la stessa versione di `chess`
  del programma desktop. Su PyPI la 1.11.2 c'è solo come sorgente, che Pyodide non installa; il pacchetto è stato
  costruito con `pip wheel chess==1.11.2 --no-deps -w web/wheels`.

## La voce

La sintesi vocale dei commenti sta in `voce.py`, che solo il desktop importa: `GameState.py` non usa né `pyttsx3`
né thread e si carica nel browser così com'è. Nella versione web la voce non c'è.
