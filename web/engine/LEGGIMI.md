# Il motore della pagina web

`stockfish-19-lite-single.js` e `stockfish-19-lite-single.wasm` sono Stockfish 19 compilato in WebAssembly da
Stockfish.js 19.0.2, versione «lite single-threaded», senza modifiche:

- sorgente: https://github.com/nmrugg/stockfish.js/tree/v19.0.2 (Stockfish: https://github.com/official-stockfish/Stockfish)
- licenza: GNU GPL versione 3, testo in `Copying.txt`.

La pagina lo usa come programma a parte, in un Web Worker, e gli parla col protocollo UCI; il resto del repository
resta sotto la sua licenza MIT. Chi distribuisce la pagina distribuisce anche questi due file: con loro vanno la
licenza e il collegamento al sorgente, che la pagina mostra sotto i tasti.

La versione «lite» (rete neurale piccola, circa 1,9 MB) e a un solo thread funziona su qualunque server: le versioni
a più thread vogliono le intestazioni COOP e COEP.
