// Tests of the web page in a real browser (headless Chrome), as a user uses it:
// files uploaded from the Files screen, moves played with clicks, keys pressed.
//
//   node web/test/prove.mjs            all the tests
//   node web/test/prove.mjs finali     only the tests whose name contains "finali"
//
// Needs Node 22 or later and Chrome (or CHROME=<path>). The page is served by a
// small static server started here, on a fresh browser profile: every run starts
// with empty browser storage. Endgames ask the Lichess tablebase service when
// the network is there, otherwise the engine judges: the test accepts both.
// Screenshots of failed tests go to web/test/esiti/.
import {createHash} from "node:crypto"
import http from "node:http"
import {readFile, rm} from "node:fs/promises"
import path from "node:path"
import {fileURLToPath} from "node:url"
import {apriChrome, pausa} from "./lib.mjs"

const QUI = path.dirname(fileURLToPath(import.meta.url))
const RADICE = path.resolve(QUI, "..", "..")
const DATI = path.join(QUI, "dati")
const ESITI = path.join(QUI, "esiti")
const PORTA = 8799
const URL_PAGINA = `http://127.0.0.1:${PORTA}/web/index.html`

// ------------------------------------------------------------------ static server
const TIPI = {".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css",
              ".wasm": "application/wasm", ".json": "application/json", ".py": "text/plain; charset=utf-8",
              ".whl": "application/octet-stream", ".txt": "text/plain"}
const server = http.createServer(async (req, res) => {
  const p = path.join(RADICE, decodeURIComponent(new URL(req.url, "http://x").pathname))
  if (!p.startsWith(RADICE)) { res.writeHead(403); res.end(); return }
  try {
    const dati = await readFile(p)
    res.writeHead(200, {"content-type": TIPI[path.extname(p)] || "application/octet-stream"})
    res.end(dati)
  } catch (e) { res.writeHead(404); res.end() }
})

// ------------------------------------------------------------------ the tests
const PROVE = []
const prova = (nome, fn) => PROVE.push({nome, fn})
function verifica(cond, testo) { if (!cond) throw new Error(testo) }

const messaggio = p => p.testo("#messaggio")
async function modo(p, m) { await p.clicSu(`#modi [data-modo="${m}"]`); await pausa(300) }
async function aspettaMessaggio(p, re, ms = 20000) {
  await p.aspetta(`/${re.source}/.test(document.querySelector("#messaggio").innerText)`, ms)
}

prova("avvio: every screen opens", async p => {
  for (const m of ["analisi", "gioco", "posizioni", "aperture", "finali", "catalogo", "lezioni", "migliora", "consiglio", "file", "impostazioni"]) {
    await modo(p, m)
    verifica(await p.valuta(`document.querySelector('.schermo[data-modo="${m}"]').classList.contains("attivo")`), m + " not shown")
  }
  verifica(await p.valuta(`document.querySelector("main").classList.contains("senza-board")`), "Setup shows the board")
})

prova("aperture: without repertoires the page says what one is", async p => {
  await modo(p, "aperture")
  verifica(!(await p.valuta(`document.querySelector("#o-benvenuto").hidden`)), "no first-visit panel without repertoires")
  verifica(await p.valuta(`document.querySelector("#o-file").disabled && document.querySelector("#o-via").disabled`),
           "Start is on without repertoires")
  verifica((await p.testo("#o-file")) === "no repertoires yet", "repertoires: " + await p.testo("#o-file"))
  await p.clicSu("#o-analisi")
  verifica(await p.valuta(`document.querySelector('.schermo[data-modo="analisi"]').classList.contains("attivo")`), "not sent to Analysis")
  await aspettaMessaggio(p, /Save into the folder openings/)
})

prova("analisi: a new visitor is told where things come from", async p => {
  await modo(p, "analisi")
  verifica(!(await p.valuta(`document.querySelector("#a-benvenuto").hidden`)), "no first-visit line on an empty browser")
  verifica(await p.valuta(`document.querySelector("#a-nomefile").disabled && document.querySelector("#b-elenco").disabled`),
           "an empty folder offers its games")
  verifica((await p.testo("#a-nomefile")) === "no files yet", "file list: " + await p.testo("#a-nomefile"))
  // the book: upload one right there
  await p.tasto("b", "KeyB")
  verifica((await p.testo("#a-info-corpo")).includes("Upload a book (.bin)"), "book: " + await p.testo("#a-info-corpo"))
  // Your games: no accounts yet, the button leads to Your accounts
  await p.tasto("y", "KeyY")
  verifica((await p.testo("#a-info-corpo button.primario")) === "Write your Chess.com or Lichess user",
           "your games: " + await p.testo("#a-info-corpo"))
  await p.clicSu("#a-info-corpo button.primario")
  verifica(await p.valuta(`document.querySelector('.schermo[data-modo="impostazioni"]').classList.contains("attivo") &&
                           document.activeElement.id === "acc-chesscom"`), "not sent to Your accounts")
  // a repertoire uploaded from the PGN panel, into the folder chosen
  await modo(p, "analisi")
  await p.scegli("#a-cartella", "openings")
  await p.clicSu("#b-carica-file")
  await p.carica("#carica-al-volo", path.join(DATI, "repertorio.pgn"))
  verifica(await p.valuta(`document.querySelector("#a-nomefile").value`) === "repertorio", "the uploaded file is not chosen")
  verifica((await p.testo("#a-pgn-messaggio")) === "Uploaded into openings: repertorio.pgn", "message: " + await p.testo("#a-pgn-messaggio"))
  verifica(await p.valuta(`document.querySelector("#a-benvenuto").hidden && !document.querySelector("#b-elenco").disabled`),
           "the first-visit line stays, or the games cannot be listed")
  await p.scegli("#a-cartella", "pgn")
})

prova("posizioni: without bases the page says where they come from", async p => {
  await modo(p, "posizioni")
  verifica(!(await p.valuta(`document.querySelector("#p-benvenuto").hidden`)), "no first-visit panel without bases")
  verifica(await p.valuta(`document.querySelector("#p-base").disabled && document.querySelector("#p-via").disabled`),
           "Start is on without bases")
  verifica((await p.testo("#p-base")) === "no learning bases yet", "base list: " + await p.testo("#p-base"))
  await p.clicSu('#p-benvenuto [data-vai="analisi"]')
  verifica(await p.valuta(`document.querySelector('.schermo[data-modo="analisi"]').classList.contains("attivo")`), "not sent to Analysis")
  await aspettaMessaggio(p, /press K to save its right move/)
})

prova("finali: without files the page offers the basic endgames", async p => {
  await modo(p, "finali")
  verifica(!(await p.valuta(`document.querySelector("#e-benvenuto").hidden`)), "no first-visit panel without endgames")
  verifica(await p.valuta(`document.querySelector("#e-file").disabled && document.querySelector("#e-via").disabled`),
           "Start is on without endgames")
  verifica((await p.testo("#e-file")) === "no endgames yet", "files: " + await p.testo("#e-file"))
  await p.clicSu("#e-analisi")
  verifica(await p.valuta(`document.querySelector('.schermo[data-modo="analisi"]').classList.contains("attivo")`), "not sent to Analysis")
  await aspettaMessaggio(p, /Press U to set up the position/)
})

prova("consiglio: without games the page offers to get them", async p => {
  await modo(p, "consiglio")
  verifica(!(await p.valuta(`document.querySelector("#c-benvenuto").hidden`)), "no first-visit panel without games")
  verifica(await p.valuta(`document.querySelector("#c-via").disabled && document.querySelector("#c-pgn").disabled`), "Analyse is on without games")
  verifica((await p.testo("#c-pgn")) === "no games yet", "games: " + await p.testo("#c-pgn"))
  const bottoni = await p.valuta(`[...document.querySelectorAll("#c-azioni button")].map(b => b.innerText).join("|")`)
  verifica(bottoni === "Write your Chess.com or Lichess user|Upload a PGN of your games…", "buttons: " + bottoni)
  await p.clicSu("#c-azioni button.primario")
  verifica(await p.valuta(`document.querySelector('.schermo[data-modo="impostazioni"]').classList.contains("attivo")`), "not sent to Your accounts")
  await modo(p, "analisi")
})

prova("file: upload the PGNs and create a base", async p => {
  await modo(p, "file")
  // nothing yet: the tools say so and are off; the settings are not among the files
  verifica(await p.valuta(`["t-pgn", "t-base", "t-aggiorna", "u-via"].every(id => document.getElementById(id).disabled)`), "tools on without files")
  verifica((await p.testo("#t-pgn")) === "no PGN files yet" && (await p.testo("#t-base")) === "no bases yet",
           "tools: " + await p.testo("#t-pgn") + " / " + await p.testo("#t-base"))
  verifica(!(await p.testo("#f-cartelle")).includes("config.json"), "the settings file is listed")
  await p.aspetta(`/^Your files take \\d+ B; this browser lets the site keep about [\\d.]+ [MG]B\\.$/.test(document.querySelector("#f-spazio").innerText)`)
  await p.carica("#carica-pgn", path.join(DATI, "miepartite.pgn"))
  await p.carica("#carica-openings", path.join(DATI, "repertorio.pgn"))
  await p.carica("#carica-endgames", path.join(DATI, "donna.pgn"))
  const testo = await p.testo("#f-cartelle")
  for (const f of ["miepartite.pgn", "repertorio.pgn", "donna.pgn"]) verifica(testo.includes(f), f + " not listed")
  await p.scrivi("#f-nome", "prova")
  await p.clicSu("#f-crea")
  await aspettaMessaggio(p, /^Base prova created: fill it with Update a base or Positions from a PGN file$/)
  verifica((await p.testo("#f-basi")).includes("first 16 moves, mistakes over 0.8 pawns, 0.5 s a move"),
           "the new base: " + await p.testo("#f-basi"))
  // a player who is not in the file: the names that are
  await p.scegli("#t-pgn", "miepartite")
  await p.scegli("#t-base", "prova")
  await p.scrivi("#t-player", "nobody")
  await p.clicSu("#t-aggiorna")
  await p.aspetta(`document.querySelector("#finestra").open`)
  verifica((await p.testo("#fi-corpo")) === "No games of 'nobody' in miepartite.pgn: the names that play most there are me, other",
           "update: " + await p.testo("#fi-corpo"))
  await p.clicSu("#fi-azioni button.primario")
  await p.clicSu("#f-basi tr:last-child button:last-child")          // Delete (confirm accepted)
  verifica(!(await p.testo("#f-basi")).includes("prova"), "the base was not deleted")
})

prova("analisi: moves, variation, comment, annotation", async p => {
  await modo(p, "analisi")
  await p.clicSu("#b-nuova")
  await p.mossa("e2", "e4")
  await p.mossa("e7", "e5")
  await p.tasto("ArrowLeft")
  await p.mossa("c7", "c5")
  verifica((await p.testo("#mosse")) === "1.e4 e5 (1...c5)", "move list: " + await p.testo("#mosse"))
  await p.scrivi("#commento", "Sicilian")
  await p.clicSu('#nag [data-nag="1"]')
  verifica((await p.testo("#mosse")).includes("c5! Sicilian"), "comment or annotation missing: " + await p.testo("#mosse"))
  await p.clicSu("#b-promuovi")
  verifica((await p.testo("#mosse")).startsWith("1.e4 c5!"), "variation not promoted")
  verifica((await p.valuta(`document.querySelector("#pgn-testo").value`)).includes("{ Sicilian }"), "PGN without the comment")
  // the board lock says what the board does
  for (let k = 0; k < 2; k++) {
    await p.tasto("l", "KeyL")
    const fissa = await p.valuta(`document.querySelector("#b-blocca").classList.contains("scelto")`)
    verifica((await p.testo("#b-blocca")) === (fissa ? "Board: fixed" : "Board: turns to the side to move"), "lock: " + await p.testo("#b-blocca"))
    verifica((await messaggio(p)) === (fissa ? "Board fixed: it stays as it is" : "Board turns to the side to move"), "lock message")
  }
})

prova("analisi: engine panel", async p => {
  await p.tasto("e", "KeyE")
  await p.aspetta(`/^[+-]/.test(document.querySelector("#m-eval").innerText)`, 30000)
  verifica((await p.testo("#m-righe")).split("d").length > 3, "no engine lines")
  await p.tasto("e", "KeyE")
  verifica(await p.valuta(`document.querySelector("#motore").hidden`), "the engine panel stays open")
})

prova("analisi: open a game of a file and save it as a tactic", async p => {
  await p.scegli("#a-cartella", "pgn")
  await p.scegli("#a-nomefile", "miepartite")
  await p.clicSu("#b-elenco")
  await p.clicSu("#a-partite tr:nth-child(3)")                       // the second game: Scholar's mate
  verifica((await p.testo("#giocatori")).includes("game 2 of miepartite.pgn"), "game not opened")
  await p.tasto("End")
  await p.tasto("k", "KeyK")
  await p.scrivi("#fi-corpo input", "tattiche")
  await p.clicSu("#fi-azioni button")                                // Save
  await aspettaMessaggio(p, /Saved in tattiche: Qxf7#/)
})

prova("analisi: save into a file, set up a position", async p => {
  await p.clicSu("#b-nuova")
  await p.mossa("d2", "d4")
  await p.clicSu("#b-salva")
  await p.scrivi("#s-file", "studio")
  await p.scrivi('#a-salva [data-h="White"]', "Me")
  await p.clicSu("#b-salva-ok")
  verifica(/Saved as game #1 of studio.pgn/.test(await p.testo("#a-pgn-messaggio")), "save: " + await p.testo("#a-pgn-messaggio"))
  await p.scrivi("#a-fen", "4k3/8/8/8/8/8/8/R3K3 w Q - 0 1")
  await p.clicSu("#b-posiziona")
  verifica(await p.pezzo("a1") === "wr" && await p.pezzo("e2") === null, "position not set up")
  await p.scrivi("#a-fen", "8/8/8/8/8/8/8/K7 w - - 0 1")
  await p.clicSu("#b-posiziona")
  verifica((await messaggio(p)).length > 0, "a position without kings was accepted")
})

prova("analisi: graphic editor", async p => {
  await p.tasto("u", "KeyU")
  verifica(!(await p.valuta(`document.querySelector("#editor").hidden`)), "the editor did not open")
  await p.clicSu("#ed-vuota")
  verifica(await p.pezzo("e1") === null, "the board was not cleared")
  await p.clicSu('#ed-pezzi [data-pezzo="wk"]'); await p.casella("g1")
  await p.clicSu('#ed-pezzi [data-pezzo="bk"]'); await p.casella("g8")
  await p.clicSu('#ed-pezzi [data-pezzo="wp"]'); await p.casella("a8")
  await p.clicSu("#ed-applica")
  verifica((await p.testo("#ed-errore")).includes("1st or 8th rank"), "a pawn on the 8th rank was accepted")
  await p.clicSu('#ed-pezzi [data-pezzo="gomma"]'); await p.casella("a8")
  await p.clicSu('#ed-pezzi [data-pezzo="wr"]'); await p.casella("a1")
  await p.clicSu("#ed-tratto")
  verifica((await p.testo("#ed-tratto")) === "Black to move", "side to move not changed")
  await p.tasto("Enter")
  verifica(await p.valuta(`document.querySelector("#editor").hidden`), "the editor stays open")
  verifica((await p.valuta(`document.querySelector("#pgn-testo").value`)).includes('[FEN "6k1/8/8/8/8/8/8/R5K1 b - - 0 1"]'),
           "position not applied")
  await p.mossa("g8", "f7")
  verifica((await p.testo("#mosse")) === "1...Kf7", "no move after the editor: " + await p.testo("#mosse"))
})

prova("posizioni: wrong, the solution, right until solved, start again", async p => {
  await modo(p, "posizioni")
  verifica(await p.valuta(`document.querySelector("#p-benvenuto").hidden`), "the first-visit panel stays with a base")
  await p.scegli("#p-base", "tattiche")
  await p.scegli("#p-mosse", "0")
  await p.scrivi("#p-eco", "B9")
  await p.clicSu("#p-via")
  await aspettaMessaggio(p, /^No positions with ECO B9 in tattiche$/)
  await p.scrivi("#p-eco", "c2")                                     // the start of C20
  await p.clicSu("#p-via")
  verifica(await p.pezzo("h5") === "wq", "the position is not the one saved")
  verifica((await p.testo("#p-stato")) === "White to move: find the best move", "status: " + await p.testo("#p-stato"))
  verifica(await p.valuta(`document.querySelector("#b-motore").disabled`), "the engine can be turned on while solving")
  await p.mossa("h5", "h7")
  await aspettaMessaggio(p, /Not the right move: try again/)
  await p.aspetta(`!!document.querySelector('#board [data-piece="wq"][data-square="h5"]')`, 5000)   // taken back
  // the solution: a miss, and the move played after it does not count
  await p.clicSu("#p-soluzione")
  await aspettaMessaggio(p, /^Solution: Qxf7#\. Play it/)
  verifica((await p.testo("#p-stato")) === "White to move: play the solution", "status: " + await p.testo("#p-stato"))
  await p.mossa("h5", "f7")
  await aspettaMessaggio(p, /^Right, but after the solution/)
  verifica((await p.testo("#p-conti")).includes("0 right, 1 wrong"), "counts: " + await p.testo("#p-conti"))
  verifica(!(await p.valuta(`document.querySelector("#b-motore").disabled`)), "the engine stays off after the answer")
  // right 3 times in a row: solved for the session, then the summary
  for (let k = 1; k <= 3; k++) {
    await p.clicSu("#p-prossima")
    await p.aspetta(`document.querySelector("#p-stato").innerText.endsWith("find the best move")`)
    await p.mossa("h5", "f7")
    await aspettaMessaggio(p, k < 3 ? /^Right$/ : /^Right: position solved for this session$/)
  }
  await p.clicSu("#p-prossima")
  await aspettaMessaggio(p, /^Session complete: every position has been reviewed\. 3 right, 1 wrong\.$/)
  verifica((await p.testo("#p-prossima")) === "Start again" && (await p.testo("#p-intestazione")) === "", "the end of the session")
  await p.clicSu("#p-prossima")
  await p.aspetta(`document.querySelector("#p-stato").innerText === "White to move: find the best move"`)
  verifica((await p.testo("#p-conti")).includes("0 right, 0 wrong"), "not a new session: " + await p.testo("#p-conti"))
  // Start that finds nothing closes the session
  await p.scrivi("#p-eco", "B9")
  await p.clicSu("#p-via")
  await aspettaMessaggio(p, /^No positions with ECO B9/)
  verifica(await p.valuta(`document.querySelector("#p-sessione").hidden && !document.querySelector("#b-motore").disabled`),
           "the old session stays")
  await p.scrivi("#p-eco", "")
})

prova("aperture: the repertoire answers, a wrong move is saved, the line is complete", async p => {
  await modo(p, "aperture")
  verifica(await p.valuta(`document.querySelector("#o-benvenuto").hidden`), "the first-visit panel stays with a repertoire")
  verifica((await p.testo("#o-colore")).startsWith("From the file (White)"), "colour: " + await p.testo("#o-colore"))
  // Upload a repertoire, right here: it is chosen
  await p.valuta(`document.querySelector("#o-benvenuto").hidden = false`)
  await p.clicSu("#o-carica")
  await p.carica("#carica-al-volo", path.join(DATI, "repertorio.pgn"))
  await aspettaMessaggio(p, /^Uploaded into openings: repertorio\.pgn$/)
  verifica(await p.valuta(`document.querySelector("#o-file").value`) === "repertorio", "the uploaded repertoire is not chosen")
  await p.scegli("#o-intro", "replay")
  await p.scegli("#o-mosse", "0")
  await p.clicSu("#o-via")
  verifica((await p.testo("#o-stato")) === "White to move: play your repertoire move", "status: " + await p.testo("#o-stato"))
  verifica(await p.valuta(`document.querySelector("#b-motore").disabled`), "the engine can be turned on during the line")
  await p.mossa("d2", "d4")
  await aspettaMessaggio(p, /^Not the right move: saved in openings_repertorio, to review in Solve positions$/)
  verifica(await p.pezzo("d2") === "wp", "a wrong move was played")
  await p.mossa("e2", "e4")
  await p.aspetta(`["e5","c5","e6"].some(q => document.querySelector('#board [data-piece="bp"][data-square="' + q + '"]'))`, 5000)
  verifica(/^1\.e4 (e5|c5|e6)$/.test(await p.testo("#o-linea")), "line: " + await p.testo("#o-linea"))
  // the rest of the line, whichever answer the computer chose
  for (let k = 0; k < 3 && !(await p.testo("#o-stato")).startsWith("Line complete"); k++) {
    if (await p.pezzo("c6") === "bn") await p.mossa("f1", "b5")
    else if (await p.pezzo("e6") === "bp") await p.mossa("d2", "d4")
    else await p.mossa("g1", "f3")
    await pausa(300)
  }
  await p.aspetta(`document.querySelector("#o-stato").innerText.startsWith("Line complete")`, 5000)
  verifica((await p.testo("#o-conti")) === "1 line done · 0 right at the first try · 1 wrong move", "counts: " + await p.testo("#o-conti"))
  verifica(!(await p.valuta(`document.querySelector("#b-motore").disabled`)), "the engine stays off after the line")
  // the mistakes, reviewed in Solve positions
  await p.clicSu("#o-ripassa")
  verifica(await p.valuta(`document.querySelector('.schermo[data-modo="posizioni"]').classList.contains("attivo")`), "not in Solve positions")
  verifica(await p.valuta(`document.querySelector("#p-base").value`) === "openings_repertorio", "base: " + await p.valuta(`document.querySelector("#p-base").value`))
  await p.aspetta(`document.querySelector("#p-stato").innerText === "White to move: find the best move"`)
})

prova("finali: hint, a wrong move, the hinted move", async p => {
  await modo(p, "finali")
  await p.scegli("#e-file", "donna")
  await p.clicSu("#e-via")
  await p.aspetta(`document.querySelector("#e-info").innerText.length > 0`)
  verifica((await p.testo("#e-titolo")).startsWith("Queen against king (1 of 1)"), "title: " + await p.testo("#e-titolo"))
  verifica(/^White to move: (win|play the best moves)$/.test(await p.testo("#e-stato")), "status: " + await p.testo("#e-stato"))
  verifica(await p.valuta(`document.querySelector("#b-motore").disabled`), "the engine can be turned on while playing")
  await p.mossa("h1", "e4")                                          // Qe4+?? Kxe4
  await aspettaMessaggio(p, /^Wrong move: .*\. Saved in endgames_donna, to review in Solve positions$/, 30000)
  verifica(await p.pezzo("h1") === "wq", "the wrong move was played")
  verifica((await p.testo("#e-conti")).endsWith("1 wrong move") && !(await p.valuta(`document.querySelector("#e-ripassa").hidden`)),
           "counts: " + await p.testo("#e-conti"))
  await p.clicSu("#e-suggerimento")
  await aspettaMessaggio(p, /Hint: /, 30000)
  const san = (await messaggio(p)).replace("Hint: ", "")
  const a = san.match(/[a-h][1-8]/g).pop()
  const da = san.startsWith("K") ? "e1" : "h1"
  await p.mossa(da, a)
  await p.aspetta(`document.querySelector("#e-suggerimento").disabled === false`, 30000)   // the opponent replied
  verifica(await p.pezzo(a) !== null, "the hinted move was not played")
  verifica(/^1\.\S+ \S+$/.test(await p.testo("#e-linea")), "moves: " + await p.testo("#e-linea"))
})

prova("finali: the basic endgames, added from the first-visit panel", async p => {
  await modo(p, "finali")
  verifica(await p.valuta(`document.querySelector("#e-benvenuto").hidden`), "the first-visit panel stays with a file")
  await p.valuta(`document.querySelector("#e-benvenuto").hidden = false`)
  await p.clicSu("#e-base")
  await aspettaMessaggio(p, /^The basic endgames are in the file basics: Start$/)
  verifica(await p.valuta(`document.querySelector("#e-file").value`) === "basics", "basics is not chosen")
  await p.clicSu("#e-via")
  await p.aspetta(`/ of 15\\) · you play /.test(document.querySelector("#e-titolo").innerText)`, 30000)
  verifica(/ to move: (win|hold the draw|play the best moves)$/.test(await p.testo("#e-stato")), "status: " + await p.testo("#e-stato"))
})

prova("gioco: the engine answers, take back, resign", async p => {
  await modo(p, "gioco")
  verifica((await p.testo("#g-apertura")).startsWith("None (engine only)"), "repertoires: " + await p.testo("#g-apertura"))
  verifica(await p.valuta(`document.querySelector("#g-libro").disabled`), "the book option is on without a book")
  await p.clicSu("#g-max")
  verifica(await p.valuta(`document.querySelector("#g-elo").disabled`) && (await p.testo("#g-elo-v")) === "MAX", "ELO MAX keeps the slider")
  await p.clicSu("#g-max")
  await p.scegli("#g-colore", "w")
  await p.clicSu("#g-via")
  verifica((await p.testo("#g-stato")) === "Your move", "status: " + await p.testo("#g-stato"))
  await p.mossa("e2", "e4")
  await p.aspetta(`document.querySelectorAll("#g-mosse .m").length === 2`, 15000)
  await p.aspetta(`document.querySelector("#g-stato").innerText === "Your move"`)
  // take back: the moves are gone, another move makes one line
  await p.clicSu("#g-indietro")
  verifica(await p.pezzo("e2") === "wp", "take back did not work")
  verifica((await p.testo("#g-mosse")) === "", "moves after take back: " + await p.testo("#g-mosse"))
  await p.mossa("d2", "d4")
  await p.aspetta(`document.querySelectorAll("#g-mosse .m").length === 2`, 15000)
  verifica((await p.testo("#g-mosse")).startsWith("1.d4 ") && !(await p.testo("#g-mosse")).includes("e4"), "moves: " + await p.testo("#g-mosse"))
  // resign: the game is over, the computer wins
  await p.clicSu("#g-abbandona")                                     // confirm accepted
  verifica((await p.testo("#g-stato")) === "You resigned: the computer wins", "after resigning: " + await p.testo("#g-stato"))
  verifica(await p.valuta(`document.querySelector("#g-abbandona").disabled && document.querySelector("#g-indietro").disabled`), "buttons after resigning")
  await p.clicSu("#g-analizza")
  verifica(await p.valuta(`document.querySelector('.schermo[data-modo="analisi"]').classList.contains("attivo")`), "not on the analysis board")
})

// ------------------------------------------------------------------ what the desktop had (29/12/2026)
// the clipboard of the page, read back by the tests
const copiato = p => p.valuta(`window.copiato`)
async function senzaAppunti(p) {
  await p.valuta(`navigator.clipboard.writeText = t => { window.copiato = t; return Promise.resolve() }; window.copiato = null`)
}

prova("desktop: the keys of Analysis (variation picker, annotation, copy, delete, help, speed)", async p => {
  await modo(p, "analisi")
  await senzaAppunti(p)
  await p.clicSu("#b-nuova")
  await p.mossa("e2", "e4")
  await p.mossa("e7", "e5")
  await p.tasto("ArrowLeft")
  await p.mossa("c7", "c5")
  await p.tasto("Home")
  await p.tasto("ArrowRight")                                       // 1.e4: one move, no choice
  verifica((await p.testo("#mosse .m.cur")) === "e4", "Right did not follow the line")
  await p.tasto("ArrowRight")                                       // a branch: choose
  verifica((await p.testo("#seguenti")).startsWith("Choose the move"), "no choice at the branch: " + await p.testo("#seguenti"))
  await p.tasto("ArrowDown")
  verifica((await p.testo("#seguenti .scelto")) === "c5", "the choice did not move: " + await p.testo("#seguenti .scelto"))
  await p.tasto("Enter")
  verifica((await p.testo("#mosse .m.cur")) === "c5", "the variation was not chosen")
  await p.tasto("ArrowLeft")
  await p.tasto("ArrowRight")
  await p.tasto("Escape")                                           // cancelled: still after 1.e4
  verifica((await p.testo("#mosse .m.cur")) === "e4" && !(await p.testo("#seguenti")).startsWith("Choose"), "Esc did not cancel")
  // Shift+F, Shift+P
  await p.tasto("F", "KeyF", true)
  verifica((await copiato(p)) === "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1", "FEN copied: " + await copiato(p))
  await p.tasto("P", "KeyP", true)
  verifica((await copiato(p)).includes("1. e4 e5 ( 1... c5 )"), "PGN copied: " + await copiato(p))
  // A: every symbol, also the position ones
  verifica(await p.valuta(`document.querySelectorAll("#nag button").length`) === 16, "the symbols under the moves are not 16")
  await p.tasto("a", "KeyA")
  verifica(await p.valuta(`document.querySelectorAll("#nag-scelta button").length`) === 17, "the annotation choice")
  await p.valuta(`[...document.querySelectorAll("#nag-scelta button")].find(b => b.innerText.startsWith("±")).click()`)
  verifica((await p.testo("#mosse")).startsWith("1.e4±"), "± not set: " + await p.testo("#mosse"))
  // M: the next moves, also a single one
  await p.tasto("m", "KeyM")
  verifica((await p.testo("#seguenti")).startsWith("Continuations: e5 c5"), "next moves: " + await p.testo("#seguenti"))
  await p.tasto("End")
  verifica((await p.testo("#seguenti")) === "Next moves: none, end of the line", "at the end: " + await p.testo("#seguenti"))
  await p.tasto("m", "KeyM")
  // < and >: the animation slower and faster
  await p.tasto("<", "IntlBackslash")
  verifica((await messaggio(p)) === "Move animation slower (216 ms)", "slower: " + await messaggio(p))
  await p.tasto(">", "IntlBackslash", true)
  verifica((await messaggio(p)) === "Move animation normal (180 ms)", "back to normal: " + await messaggio(p))
  // Del and Backspace ask first (the test accepts)
  await p.tasto("Home")
  await p.tasto("ArrowRight")
  await p.tasto("Backspace")                                        // not in a variation: nothing
  verifica((await p.testo("#mosse")).includes("c5"), "Backspace outside a variation deleted")
  await p.clicSu("#mosse .var .m")
  await p.tasto("Backspace")
  verifica(!(await p.testo("#mosse")).includes("c5"), "Backspace did not delete the variation: " + await p.testo("#mosse"))
  await p.tasto("Home")
  await p.tasto("Delete")
  verifica((await p.testo("#mosse")) === "No moves yet: move a piece on the board.", "Del did not truncate")
  // the keys of the screen, and the copy of a text window
  await p.tasto("?", "Slash", true)
  verifica((await p.testo("#fi-titolo")) === "Keys: Analysis" && (await p.testo("#fi-corpo")).includes("Shift+F"), "help")
  await p.clicSu("#fi-azioni .primario")
  await p.tasto("h", "KeyH")
  verifica(await p.valuta(`document.querySelector("#finestra").open`), "H does not show the keys")
  await p.clicSu("#fi-azioni .primario")
  await modo(p, "consiglio")
  await p.tasto("?", "Slash", true)
  await p.clicSu("#fi-copia")
  verifica((await copiato(p)).startsWith("This screen has no keys"), "the text window does not copy")
  await p.clicSu("#fi-azioni .primario")
})

prova("desktop: Play, look back at the game, play from there, coach, save", async p => {
  await modo(p, "gioco")
  await p.scegli("#g-colore", "w")
  await p.clicSu("#g-via")
  await p.mossa("e2", "e4")
  await p.aspetta(`document.querySelectorAll("#g-mosse .m").length === 2 && document.querySelector("#g-stato").innerText === "Your move"`, 15000)
  await p.mossa("d2", "d4")
  await p.aspetta(`document.querySelectorAll("#g-mosse .m").length === 4 && document.querySelector("#g-stato").innerText === "Your move"`, 15000)
  await p.tasto("Home")
  verifica((await p.testo("#g-stato")) === "Looking back at the game" && await p.pezzo("e2") === "wp", "Home: " + await p.testo("#g-stato"))
  verifica(!(await p.valuta(`document.querySelector("#g-indietro-vista").hidden`)), "no way back to the game")
  await p.mossa("e2", "e3")
  verifica(await p.pezzo("e3") === null, "a move was played while looking back")
  await p.tasto("ArrowRight")
  verifica(await p.pezzo("e4") === "wp" && await p.pezzo("d4") === null, "Right while looking back")
  await p.tasto("End")
  verifica((await p.testo("#g-stato")) === "Your move" && await p.pezzo("d4") === "wp", "End did not go back to the game")
  // a click on 1.e4, then Play from here: the computer answers again
  await p.clicSu("#g-mosse .m")
  await p.clicSu("#g-da-qui")                                       // confirm accepted
  await p.aspetta(`document.querySelectorAll("#g-mosse .m").length === 2 && document.querySelector("#g-stato").innerText === "Your move"`, 15000)
  // the coach on the last move, and the game saved into a file
  await p.clicSu("#g-coach")
  await p.aspetta(`document.querySelector("#finestra").open && document.querySelector("#fi-titolo").innerText.startsWith("Coach - ")`, 60000)
  await p.clicSu("#fi-azioni .primario")
  await p.tasto("s", "KeyS")
  await p.scrivi("#g-salva-nome", "vs_computer")
  await p.clicSu("#fi-azioni button")                               // Save
  await aspettaMessaggio(p, /^Saved as game #1 of vs_computer\.pgn$/)
  await p.clicSu("#g-abbandona")
})

prova("desktop: Study openings take back, book and next moves in the drills, copy the PGN", async p => {
  await modo(p, "aperture")
  await senzaAppunti(p)
  await p.scegli("#o-file", "repertorio")
  await p.scegli("#o-intro", "replay")
  await p.scegli("#o-mosse", "0")
  await p.clicSu("#o-via")
  await p.mossa("e2", "e4")
  await p.aspetta(`["e5","c5","e6"].some(q => document.querySelector('#board [data-piece="bp"][data-square="' + q + '"]'))`, 5000)
  // B and M while the line asks your move: they wait for the answer, as the engine
  await p.tasto("b", "KeyB")
  verifica((await p.testo("#libro-giro")) === "Book: it comes back after your answer", "book: " + await p.testo("#libro-giro"))
  await p.tasto("m", "KeyM")
  verifica((await p.testo("#seguenti")) === "Next moves: they come back after your answer", "next moves: " + await p.testo("#seguenti"))
  await p.tasto("P", "KeyP", true)
  verifica((await copiato(p)).includes("1. e4"), "PGN of the repertoire: " + await copiato(p))
  await p.tasto("z", "KeyZ")
  verifica(await p.pezzo("e2") === "wp" && (await p.testo("#o-stato")) === "White to move: play your repertoire move", "Z did not take back")
  await p.mossa("e2", "e4")
  await p.aspetta(`["e5","c5","e6"].some(q => document.querySelector('#board [data-piece="bp"][data-square="' + q + '"]'))`, 5000)
  await p.clicSu("#o-indietro")
  verifica(await p.pezzo("e2") === "wp", "Take back did not take back")
  await p.tasto("b", "KeyB")
  await p.tasto("m", "KeyM")
  verifica(await p.valuta(`document.querySelector("#libro-giro").hidden`) && (await p.testo("#seguenti")) === "", "B and M stay on")
  // Solve positions: Shift+F and Shift+P
  await modo(p, "posizioni")
  await p.scegli("#p-base", "tattiche")
  await p.scrivi("#p-eco", "")
  await p.clicSu("#p-via")
  await p.tasto("F", "KeyF", true)
  verifica(/^r1bqkb1r\/pppp1ppp\/2n2n2\/4p2Q\//.test(await copiato(p)), "FEN of the position: " + await copiato(p))
  await p.tasto("P", "KeyP", true)
  verifica((await copiato(p)).includes("Nf6"), "PGN of the position: " + await copiato(p))
})

prova("studia: a game with variations is an opening to study (Analysis, the games of a file, Study openings)", async p => {
  const inAperture = `document.querySelector('.schermo[data-modo="aperture"]').classList.contains("attivo")`
  await modo(p, "aperture")
  await p.scegli("#o-colore", "")
  await p.scegli("#o-intro", "replay")
  await p.scegli("#o-mosse", "0")
  // Analysis: the game being looked at, not saved
  await modo(p, "analisi")
  await p.clicSu("#b-nuova")
  verifica(await p.valuta(`document.querySelector("#b-studia").disabled`), "Study as opening without moves")
  await p.mossa("e2", "e4")
  await p.mossa("e7", "e5")
  await p.tasto("ArrowLeft")
  await p.mossa("c7", "c5")
  await p.clicSu("#b-studia")
  await p.aspetta(inAperture)
  verifica((await p.testo("#o-titolo")) === "analysis (the game of Analysis) · you play White", "title: " + await p.testo("#o-titolo"))
  await aspettaMessaggio(p, /^You play White: the main line is yours, the variations are the opponent's answers$/)
  verifica((await p.testo("#o-stato")) === "White to move: play your repertoire move", "status: " + await p.testo("#o-stato"))
  await p.mossa("e2", "e4")
  await p.aspetta(`document.querySelector("#o-stato").innerText.startsWith("Line complete")`, 5000)
  verifica(/^1\.e4 (e5|c5)$/.test(await p.testo("#o-linea")), "line: " + await p.testo("#o-linea"))
  // saved into the folder pgn: the list of the games of the file marks it, and studies it from there
  await modo(p, "analisi")
  await p.scegli("#a-cartella", "pgn")
  await p.clicSu("#b-salva")
  await p.scrivi("#s-file", "aperta")
  await p.clicSu("#b-salva-ok")
  verifica(/Saved as game #1 of aperta.pgn/.test(await p.testo("#a-pgn-messaggio")), "save: " + await p.testo("#a-pgn-messaggio"))
  await p.scegli("#a-nomefile", "aperta")
  await p.clicSu("#b-elenco")
  verifica((await p.testo("#a-partite tr:nth-child(2) button.studia")) === "Study as opening", "no Study as opening in the list")
  await p.clicSu("#a-partite tr:nth-child(2) button.studia")
  await p.aspetta(inAperture)
  verifica((await p.testo("#o-titolo")).startsWith("aperta (the game of Analysis)"), "title: " + await p.testo("#o-titolo"))
  // Study openings: the files of the folder pgn with variations are in the list, the others are not
  await modo(p, "analisi")
  await modo(p, "aperture")
  const scelte = await p.valuta(`[...document.querySelectorAll('#o-file optgroup[label="Games with variations (folder pgn)"] option')].map(o => o.value)`)
  verifica(scelte.includes("pgn/aperta") && !scelte.includes("pgn/studio"), "games with variations: " + scelte)
  await p.scegli("#o-file", "pgn/aperta")
  verifica((await p.testo("#o-colore")).startsWith("From the file (White)"), "colour: " + await p.testo("#o-colore"))
  await p.clicSu("#o-via")
  verifica((await p.testo("#o-titolo")) === "aperta (folder pgn) · you play White", "title: " + await p.testo("#o-titolo"))
  await p.scegli("#o-file", "repertorio")
})

prova("salvataggio: a game of a file is written at every change, also after a reload", async p => {
  const legame = () => p.testo("#a-legame")
  const apriAperta = async () => {
    await p.scegli("#a-cartella", "pgn")
    await p.scegli("#a-nomefile", "aperta")
    await p.clicSu("#b-elenco")
    await p.clicSu("#a-partite tr:nth-child(2) td:first-child")
  }
  await modo(p, "analisi")
  verifica(await p.valuta(`document.querySelector("#a-auto").checked`), "Save changes automatically is off at first")
  await apriAperta()
  verifica((await legame()) === "· game 1 of aperta.pgn · saved", "link: " + await legame())
  await p.tasto("End")
  await p.mossa("g1", "f3")
  await p.aspetta(`document.querySelector("#a-legame").innerText.endsWith("· saved")`, 5000)
  // written in the file: a new game, then the game of the file again
  await p.clicSu("#b-nuova")
  verifica(await p.valuta(`!document.querySelector("#a-legame")`), "a new game is linked to the file")
  await apriAperta()
  verifica((await p.testo("#mosse")).includes("2.Nf3"), "the move was not written: " + await p.testo("#mosse"))
  // a change, then the page is reopened: the game is linked to its file again, and the change is written
  await p.tasto("End")
  await p.mossa("b8", "c6")
  await pausa(1500)                                                  // written, and copied to the browser storage
  await p.apri(URL_PAGINA)
  await modo(p, "analisi")
  verifica((await legame()) === "· game 1 of aperta.pgn · saved", "link after the reload: " + await legame())
  verifica((await p.testo("#mosse")).includes("2.Nf3 Nc6"), "the move is lost: " + await p.testo("#mosse"))
  // off: the change waits, and the page says so
  await p.clicSu("#a-auto")
  await p.tasto("End")
  await p.mossa("f1", "b5")
  await pausa(1200)
  verifica((await legame()) === "· game 1 of aperta.pgn · changes not saved", "off: " + await legame())
  await p.clicSu("#a-auto")
  await p.aspetta(`document.querySelector("#a-legame").innerText.endsWith("· saved")`, 5000)
  await p.clicSu("#b-nuova")
})

prova("albero: the moves as a repertoire tree, a click goes there, a closed branch stays closed", async p => {
  const clicMossa = async testo => {
    await p.valuta(`[...document.querySelectorAll("#albero .m")].find(m => m.innerText === ${JSON.stringify(testo)}).click()`)
    await pausa(400)
  }
  await modo(p, "analisi")
  await p.scrivi("#pgn-testo", '[Event "r"]\n\n1. e4 (1. d4 d5) 1... e5 (1... c5 2. Nf3) 2. Nf3 Nc6 (2... d6 3. d4) 3. Bb5 *\n')
  await p.clicSu("#b-carica")
  await p.clicSu("#b-vista")
  verifica(await p.valuta(`document.querySelector("#mosse").hidden && !document.querySelector("#albero").hidden`), "the tree is not shown")
  verifica((await p.testo("#b-vista")) === "Text view", "button: " + await p.testo("#b-vista"))
  const testa = await p.testo("#albero-testa")
  verifica(testa === "You play White (from the variations) · 4 lines · 1 other move of yours, never asked in Study openings · " +
                     "Repertoire gaps (X) marks here the strong answers you have no reply to", "head: " + testa)
  const righe = await p.valuta(`[...document.querySelectorAll("#albero li")].map(l => l.querySelector("summary") ? l.querySelector("summary").innerText : l.innerText).join(" | ")`)
  verifica(righe === "1.e4 3 lines | 1...e5 2.Nf3 2 lines | 2...Nc6 3.Bb5 ends after 3.Bb5 | 2...d6 3.d4 ends after 3.d4 | " +
                     "1...c5 2.Nf3 ends after 2.Nf3 | other move of yours: 1.d4 d5 ends after 1...d5", "tree: " + righe)
  await clicMossa("3.Bb5")
  verifica(await p.pezzo("b5") === "wb" && (await p.testo("#albero .m.cur")) === "3.Bb5", "the click did not go to 3.Bb5")
  // a branch closed by hand stays closed when the tree is drawn again
  await clicMossa("1.d4")
  await p.valuta(`document.querySelector("#albero > ul > li:first-child > details").open = false`)
  await pausa(200)
  await p.tasto("ArrowRight")
  verifica(await p.valuta(`!document.querySelector("#albero > ul > li:first-child > details").open`), "the closed branch opened again")
  verifica((await p.testo("#albero .m.cur")) === "d5", "Right did not go on: " + await p.testo("#albero .m.cur"))
  await p.clicSu("#b-vista")
  verifica(await p.valuta(`!document.querySelector("#mosse").hidden && document.querySelector("#albero").hidden`), "back to the text")
})

prova("consiglio: results by opening, then practice", async p => {
  await modo(p, "consiglio")
  await p.scrivi("#c-user", "me")
  await p.scegli("#c-pgn", "miepartite")
  verifica(await p.valuta(`document.querySelector("#c-benvenuto").hidden`), "first-visit panel with games")
  // a name that is not in the file: the names that are
  await p.scrivi("#c-user", "nobody")
  await p.clicSu("#c-via")
  await p.aspetta(`document.querySelector("#c-esito").innerText.includes("No games of 'nobody'")`)
  verifica((await p.testo("#c-esito")) === "No games of 'nobody' in miepartite.pgn: the names that play most there are me, other",
           "wrong name: " + await p.testo("#c-esito"))
  // me scores 50% in C20 (a win and a loss): the opening is among the others, with its name
  await p.scrivi("#c-user", "me")
  await p.clicSu("#c-via")
  await p.aspetta(`document.querySelectorAll("#c-esito tr").length === 2`)
  const esito = await p.testo("#c-esito")
  verifica(esito.startsWith("2 games of me in 1 opening. You score 50% or more in every opening.")
           && esito.includes("1 opening where you score 50% or more"), "advisor: " + esito)
  await p.clicSu("#c-altre summary")
  verifica(/^C20\s+King's Pawn Game\s+2\s+1\/0\/1\s+50%/.test(await p.testo("#c-altre tr:nth-child(2)")),
           "C20 row: " + await p.testo("#c-altre tr:nth-child(2)"))
  await p.clicSu("#c-altre tr:nth-child(2)")
  await p.aspetta(`document.querySelector('.schermo[data-modo="posizioni"]').classList.contains("attivo")`, 60000)
  verifica((await p.testo("#p-conti")).includes("me_C20"), "not training me_C20: " + await p.testo("#p-conti"))
  // back: the row says how many positions are to practise
  await modo(p, "consiglio")
  verifica(/^Practise \(\d+\)$/.test(await p.testo("#c-altre tr:nth-child(2) button")), "button: " + await p.testo("#c-altre tr:nth-child(2) button"))
})

prova("impostazioni and storage survive a reload", async p => {
  await modo(p, "impostazioni")
  const gruppi = await p.valuta(`[...document.querySelectorAll("#imp-campi h3, #imp-campi summary")].map(e => e.innerText).join("|")`)
  verifica(gruppi === "Your games and the book|Solve positions|BrainMaster|Advanced", "groups: " + gruppi)
  verifica(!(await p.valuta(`document.querySelector("#imp-avanzate").open`)), "Advanced open at first")
  // each field is saved as it changes; out of its limits it is refused and the old value comes back
  await p.scrivi('#imp-campi [data-k="correctsToSolve"]', "4")
  await aspettaMessaggio(p, /^Saved$/)
  await p.scrivi('#imp-campi [data-k="correctsToSolve"]', "0")
  await aspettaMessaggio(p, /^Right answers in a row to end the session: from 1 to 20$/)
  verifica(await p.valuta(`document.querySelector('#imp-campi [data-k="correctsToSolve"]').value`) === "4", "the refused value stays")
  // a share is written as a percent
  verifica(await p.valuta(`document.querySelector('#imp-campi [data-k="plan_min_share"]').value`) === "12", "plan_min_share not in %")
  await p.scrivi('#imp-campi [data-k="plan_min_share"]', "250")
  await aspettaMessaggio(p, /: from 1% to 100%$/)
  verifica(await p.valuta(`document.querySelector('#imp-campi [data-k="plan_min_share"]').value`) === "12", "the refused share stays")
  await pausa(1500)                                                  // the copy to the browser storage
  await p.apri(URL_PAGINA)
  await modo(p, "impostazioni")
  verifica(await p.valuta(`document.querySelector('#imp-campi [data-k="correctsToSolve"]').value`) === "4", "setting lost")
  await modo(p, "file")
  const basi = await p.testo("#f-basi")
  verifica(basi.includes("tattiche") && basi.includes("me_C20"), "bases lost: " + basi)
  verifica((await p.testo("#f-cartelle")).includes("studio.pgn"), "saved PGN lost")
  await modo(p, "analisi")
})

// ------------------------------------------------------------------ Sign in with Lichess
// lichess.org answered by the test: no account, no real token, nothing revoked.
prova("lichess: refused, sign in, the token in Setup, sign out, cancel", async p => {
  const visto = {}
  const auth = req => Object.entries(req.headers).find(([k]) => k.toLowerCase() === "authorization")?.[1]
  await p.intercetta("https://*lichess*", req => {
    const u = new URL(req.url)
    if (req.method === "OPTIONS") return {status: 204}
    if (u.host === "explorer.lichess.ovh") return {status: 401, body: ""}
    if (u.host !== "lichess.org") return null
    if (u.pathname === "/oauth") {
      visto.oauth = Object.fromEntries(u.searchParams)
      const esito = visto.nega ? "error=access_denied" : "code=codice-finto"
      return {status: 302, headers: {Location: `${visto.oauth.redirect_uri}?${esito}&state=${visto.oauth.state}`}}
    }
    if (u.pathname === "/api/token" && req.method === "POST") {
      visto.token = Object.fromEntries(new URLSearchParams(req.postData))
      return {body: {token_type: "Bearer", access_token: "lio_finto", expires_in: 31536000}}
    }
    if (u.pathname === "/api/token" && req.method === "DELETE") { visto.revoca = auth(req); return {status: 204} }
    if (u.pathname === "/api/account") { visto.account = auth(req); return {body: {id: "tester", username: "Tester"}} }
    return null
  })
  try {
    // without a token Lichess refuses: the Lichess database offers to sign in
    await modo(p, "analisi")
    await p.clicSu("#b-nuova")
    await p.mossa("e2", "e4")
    await p.tasto("d", "KeyD")
    await p.aspetta(`document.querySelector("#a-info-titolo").innerText === "Lichess database" && document.querySelector("#lavoro").hidden`)
    verifica(/Sign in with Lichess/.test(await p.testo("#a-info-corpo")) && await p.valuta(`!!document.querySelector("#a-accedi")`),
             "no sign-in offered: " + await p.testo("#a-info-corpo"))
    // Setup: not signed in; sign in
    await modo(p, "impostazioni")
    verifica(/^Not signed in/.test(await p.testo("#lichess-stato")), "status: " + await p.testo("#lichess-stato"))
    p.log.length = 0
    await p.clicSu("#lichess-entra")
    await p.pronta()
    const o = visto.oauth || {}
    verifica(o.client_id === "hires-chess-trainer" && o.response_type === "code" && o.code_challenge_method === "S256" &&
             o.redirect_uri === URL_PAGINA && o.state, "authorize: " + JSON.stringify(o))
    const tk = visto.token || {}
    verifica(tk.code === "codice-finto" && tk.grant_type === "authorization_code" && tk.redirect_uri === URL_PAGINA &&
             tk.client_id === "hires-chess-trainer", "token request: " + JSON.stringify({...tk, code_verifier: undefined}))
    verifica(createHash("sha256").update(tk.code_verifier).digest("base64url") === o.code_challenge,
             "the verifier does not match the challenge")
    await aspettaMessaggio(p, /Signed in to Lichess as Tester/)
    verifica(await p.valuta("location.search") === "", "the code stays in the address: " + await p.valuta("location.search"))
    verifica(await p.valuta(`document.querySelector('.schermo[data-modo="impostazioni"]').classList.contains("attivo")`), "not back on Setup")
    await p.aspetta(`document.querySelector("#lichess-stato").innerText === "Signed in to Lichess as Tester"`)
    verifica(visto.account === "Bearer lio_finto", "account asked with " + visto.account)
    verifica(await p.valuta(`document.querySelector('#imp-campi [data-k="lichess_token"]').value`) === "lio_finto", "token not in Setup")
    verifica(await p.valuta(`document.querySelector("#acc-lichess").value`) === "Tester", "the Lichess user is not in Your accounts")
    verifica(await p.valuta(`document.querySelector("#lichess-entra").hidden && !document.querySelector("#lichess-esci").hidden`), "buttons")
    // sign out: revoked on Lichess, gone from Setup
    await p.clicSu("#lichess-esci")
    await aspettaMessaggio(p, /Signed out of Lichess/)
    verifica(visto.revoca === "Bearer lio_finto", "token not revoked: " + visto.revoca)
    verifica(await p.valuta(`document.querySelector('#imp-campi [data-k="lichess_token"]').value`) === "", "token still in Setup")
    verifica(/^Not signed in/.test(await p.testo("#lichess-stato")), "status after sign out: " + await p.testo("#lichess-stato"))
    // the user says no on lichess.org
    visto.nega = true
    delete visto.token
    p.log.length = 0
    await p.clicSu("#lichess-entra")
    await p.pronta()
    await aspettaMessaggio(p, /Lichess sign-in cancelled/)
    verifica(!visto.token, "a token was asked after a refusal")
    verifica(await p.valuta(`document.querySelector('#imp-campi [data-k="lichess_token"]').value`) === "", "token after a refusal")
  } finally {
    await p.intercetta(null)
  }
  await modo(p, "analisi")
})

// ------------------------------------------------------------------ Your accounts
// Written once in Setup; Improve, Download games and Your games take them from
// there. Chess.com and Lichess are answered by the test.
prova("account: written once, used by Improve, Download and Your games", async p => {
  await modo(p, "impostazioni")
  await p.scrivi("#acc-chesscom", "hirestest")                       // saved as it changes
  await aspettaMessaggio(p, /Accounts saved/)
  await modo(p, "migliora")
  const improve = await p.valuta(`[document.querySelector("#i-chesscom").value, document.querySelector("#i-lichess").value].join("|")`)
  verifica(improve === "hirestest|Tester", "Improve without the accounts: " + improve)
  await modo(p, "file")
  await p.scegli("#d-sito", "chesscom")
  verifica(await p.valuta(`document.querySelector("#d-user").value`) === "hirestest", "Download without the Chess.com user")
  await p.scegli("#d-sito", "lichess")
  verifica(await p.valuta(`document.querySelector("#d-user").value`) === "Tester", "Download without the Lichess user")
  await p.scegli("#d-sito", "chesscom")
  // Your games: the download of both accounts becomes Your games
  const partite = await readFile(path.join(DATI, "miepartite.pgn"), "utf-8")
  const visto = {}
  await p.intercetta("*", req => {
    const u = new URL(req.url)
    if (req.method === "OPTIONS") return {status: 204}
    if (u.host === "api.chess.com") { visto.chesscom = u.pathname; return {body: {archives: []}} }
    if (u.host === "lichess.org" && u.pathname === "/api/games/user/Tester") { visto.lichess = true; return {body: partite} }
    return null
  })
  try {
    await modo(p, "analisi")
    await p.tasto("y", "KeyY")
    const bottone = await p.testo("#a-info-corpo button.primario")
    verifica(bottone === "Download my games (Chess.com hirestest, Lichess Tester)", "your games: " + bottone)
    await p.clicSu("#a-info-corpo button.primario")
    await p.aspetta(`document.querySelector("#finestra").open`, 60000)
    const esito = await p.testo("#fi-corpo")
    verifica(/Lichess: \d+ new games of Tester/.test(esito) && esito.includes("my_games.pgn is now Your games"), "download: " + esito)
    verifica(visto.chesscom === "/pub/player/hirestest/games/archives" && visto.lichess, "sites asked: " + JSON.stringify(visto))
    await p.clicSu("#fi-azioni button.primario")
    await p.aspetta(`document.querySelector("#a-info-titolo").innerText === "Your games (my_games.pgn)"`)
  } finally {
    await p.intercetta(null)
  }
})

// ------------------------------------------------------------------ Improve
// The games of Tester answered by the test; the accounts of Setup are those of
// the test before.
prova("improve: the estimate, what it read, the bases for who comes back", async p => {
  const partite = (await readFile(path.join(DATI, "miepartite.pgn"), "utf-8")).replaceAll('"me"', '"Tester"')
  await p.intercetta("https://lichess.org/*", req => req.method === "OPTIONS" ? {status: 204} : {body: partite})
  try {
    await modo(p, "migliora")
    // the site from the names written, both colours, the last 100 games, with the time it takes
    const campi = await p.valuta(`["i-sito", "i-colore", "i-quante"].map(id => document.getElementById(id).value).join("|")`)
    verifica(campi === "both||100", "Improve starts from: " + campi)
    let stima = await p.testo("#i-stima")
    verifica(stima.startsWith("The first time it takes about 34 minutes"), "estimate: " + stima)
    await p.scegli("#i-sito", "lichess")
    await p.scegli("#i-sforzo", "quick")
    stima = await p.testo("#i-stima")
    verifica(stima.startsWith("The first time it takes about 16 minutes"), "estimate with Quick: " + stima)
    await p.clicSu("#i-via")
    await p.aspetta(`document.querySelector("#i-esito").innerText.includes("Analysis complete")`, 120000)
    const esito = await p.testo("#i-esito")
    verifica(esito.includes("Lichess: 2 new games of Tester")
             && /Tactics: 2 games analysed, \d+ new mistakes? · \d+ positions? to practise/.test(esito), "result: " + esito)
    // again: nothing new, and it says so
    await p.clicSu("#i-via")
    await p.aspetta(`document.querySelector("#i-esito").innerText.includes("No new games since the last time")`, 60000)
    verifica((await p.testo("#i-esito")).includes("Lichess: no new games of Tester"), "second run: " + await p.testo("#i-esito"))
    // who comes back sees the bases made, and practises them
    await p.valuta(`document.querySelector("#i-esito").innerHTML = ""`)
    await modo(p, "analisi")
    await modo(p, "migliora")
    const basi = await p.testo("#i-basi")
    verifica(/^Your bases\s+Tactics: \d+ positions? to practise · games up to 2026-11-05/.test(basi), "bases: " + basi)
    await p.clicSu("#i-basi button.primario")
    await p.aspetta(`document.querySelector("#p-stato").innerText.includes("to move")`)
  } finally {
    await p.intercetta(null)
  }
  await modo(p, "analisi")
})

// ------------------------------------------------------------------ catalog
// A catalog answered by the test, with the answers of catalogo/servizio.py:
// browse, add a set of each kind, report one, propose one signed in with Lichess.
prova("catalogo: browse, add, report, propose against a fake service", async p => {
  const K = "http://catalogo.finto/"
  const insieme = (id, genre, title, elements, extra = {}) => ({id, genre, title, description: `About ${title}`,
    level: "beginner", themes: [], eco: [], author: "Anna", origin: "Her own analysis", created: "2027-01-02T10:00:00Z",
    approved: "2027-01-03T10:00:00Z", elements, format: genre === "tactics" ? "positions" : "pgn", downloads: 0, ...extra})
  const insiemi = [insieme(1, "openings", "Italian Game", 5, {eco: ["C50"], themes: ["development"]}),
                   insieme(2, "tactics", "Back rank", 1, {level: "intermediate"}),
                   insieme(3, "endgames", "Lucena", 1)]
  const contenuti = {
    1: '[Event "Italian"]\n[Site "?"]\n[Date "????.??.??"]\n[Round "?"]\n[White "?"]\n[Black "?"]\n[Result "*"]\n\n1. e4 e5 2. Nf3 Nc6 3. Bc4 *\n',
    2: [{fen: "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1", ok: "a1a8", moves: ""}],
    3: '[Event "Lucena"]\n[Site "?"]\n[Date "????.??.??"]\n[Round "?"]\n[White "?"]\n[Black "?"]\n[Result "1-0"]\n[SetUp "1"]\n[FEN "1K1k4/1P6/8/8/8/8/r7/2R5 w - - 0 1"]\n\n1-0\n'}
  const visto = {segnalazioni: [], proposte: [], ricerche: [], accessi: []}
  const testata = (req, nome) => Object.entries(req.headers).find(([k]) => k.toLowerCase() === nome)?.[1]
  const sito = {brainmaster: "", catalogo: ""}
  await p.intercetta("*", req => {
    const u = new URL(req.url)
    if (u.pathname === "/web/sito.json") return {body: sito}
    if (u.host === "lichess.org" && u.pathname === "/api/account") return {body: {id: "tester", username: "Tester"}}
    if (u.host !== "catalogo.finto") return null
    if (req.method === "OPTIONS") return {status: 204, headers: {"Access-Control-Allow-Headers": "Content-Type, Authorization"}}
    const via = u.pathname.replace("/api/", "")
    const chi = testata(req, "authorization")
    if (via === "sets") {
      visto.ricerche.push(u.search)
      const g = u.searchParams.get("genre")
      return {body: {sets: insiemi.filter(s => !g || s.genre === g)}}
    }
    let m = via.match(/^sets\/(\d+)\/content$/)
    if (m) {
      const s = insiemi.find(x => x.id === Number(m[1]))
      s.downloads++
      return {body: {id: s.id, genre: s.genre, title: s.title, format: s.format, content: contenuti[s.id]}}
    }
    m = via.match(/^sets\/(\d+)\/report$/)
    if (m) { visto.segnalazioni.push({id: Number(m[1]), ...JSON.parse(req.postData), chi}); return {status: 201, body: {id: 1}} }
    if (via === "me") {
      visto.accessi.push(chi)
      if (chi !== "Bearer lio_finto") return {status: 401, body: {error: "Your Lichess sign-in is no longer valid: sign in again in Setup"}}
      return {body: {user: "Tester", admin: false, blocked: false, reason: null,
                     proposals: visto.proposte.map((x, k) => ({id: 10 + k, title: x.title, genre: x.genre,
                                                               created: "2027-01-05T09:00:00Z", state: "pending", reason: null}))}}
    }
    if (via === "proposals") {
      visto.proposte.push({...JSON.parse(req.postData), chi})
      return {status: 201, body: {id: 10, state: "pending", report: {elements: 5, comments_removed: 0, symbols_removed: 0,
                                                                       headers_removed: 0, fields_removed: 0, duplicates_removed: 0,
                                                                       without_game: 0, public: {}}}}
    }
    return {status: 404, body: {error: "There is no such address in the catalog"}}
  })
  try {
    // the site without a catalog: the screen says so, nothing to browse
    await p.apri(URL_PAGINA)
    await modo(p, "catalogo")
    verifica(!(await p.valuta(`document.querySelector("#k-benvenuto").hidden`)) &&
             await p.valuta(`document.querySelector("#k-sfoglia").hidden && document.querySelector("#k-proponi").hidden`),
             "a catalog shown without the site's address")
    verifica((await p.testo("#k-benvenuto")).startsWith("The catalog is not available on this site yet."), "panel: " + await p.testo("#k-benvenuto"))
    // the site with its catalog
    sito.catalogo = K
    await p.apri(URL_PAGINA)
    await modo(p, "catalogo")
    await p.scegli("#k-genere", "")
    await p.aspetta(`document.querySelectorAll("#k-tabella tr[data-id]").length === 3 && !/^Asking/.test(document.querySelector("#k-stato").innerText)`, 10000)
    verifica((await p.testo("#k-stato")) === "3 sets", "count: " + await p.testo("#k-stato"))
    const riga1 = await p.testo('#k-tabella tr[data-id="1"]')
    verifica(/Italian Game/.test(riga1) && /Themes: development · ECO C50 · Origin: Her own analysis/.test(riga1) &&
             /5 moves/.test(riga1) && /Anna/.test(riga1), "row: " + riga1)
    // the filter goes to the service
    await p.scegli("#k-genere", "endgames")
    await p.aspetta(`document.querySelectorAll("#k-tabella tr[data-id]").length === 1 && !/^Asking/.test(document.querySelector("#k-stato").innerText)`, 10000)
    verifica(visto.ricerche.at(-1).includes("genre=endgames"), "search: " + visto.ricerche.at(-1))
    await p.scegli("#k-genere", "")
    await p.aspetta(`document.querySelectorAll("#k-tabella tr[data-id]").length === 3 && !/^Asking/.test(document.querySelector("#k-stato").innerText)`, 10000)
    // an opening set: a repertoire, opened in Study openings
    await p.clicSu('#k-tabella tr[data-id="1"] button.primario')
    await p.aspetta(`document.querySelector("#finestra").open`, 10000)
    verifica((await p.testo("#fi-corpo")) === "Added: Italian Game in openings. Open it in Study openings.", "added: " + await p.testo("#fi-corpo"))
    await p.clicSu("#fi-azioni button")                  // Open in Study openings
    await pausa(300)
    verifica(await p.valuta(`document.querySelector('.schermo[data-modo="aperture"]').classList.contains("attivo")`), "not in Study openings")
    verifica(await p.valuta(`document.querySelector("#o-file").value`) === "Italian Game", "repertoire: " + await p.valuta(`document.querySelector("#o-file").value`))
    // back in the catalog the set is ours: Open instead of Add
    await modo(p, "catalogo")
    await p.aspetta(`document.querySelectorAll("#k-tabella tr[data-id]").length === 3 && !/^Asking/.test(document.querySelector("#k-stato").innerText)`, 10000)
    verifica((await p.testo('#k-tabella tr[data-id="1"] button')) === "Open", "no Open for a set already added")
    // a tactics set: a learning base for Solve positions
    await p.clicSu('#k-tabella tr[data-id="2"] button.primario')
    await p.aspetta(`document.querySelector("#finestra").open`, 10000)
    verifica((await p.testo("#fi-corpo")) === "Added: the learning base Back rank, 1 position. Open it in Solve positions.",
             "added: " + await p.testo("#fi-corpo"))
    await p.clicSu("#fi-azioni button")
    await pausa(300)
    verifica(await p.valuta(`document.querySelector("#p-base").value`) === "Back rank", "base: " + await p.valuta(`document.querySelector("#p-base").value`))
    // an endgame set
    await modo(p, "catalogo")
    verifica(await p.valuta(`document.querySelector('.schermo[data-modo="catalogo"]').classList.contains("attivo")`),
             "not in the catalog")
    await p.scegli("#k-genere", "endgames")
    await p.aspetta(`document.querySelectorAll("#k-tabella tr[data-id]").length === 1 && !/^Asking/.test(document.querySelector("#k-stato").innerText)`, 10000)
    await p.clicSu('#k-tabella tr[data-id="3"] button.primario')
    await p.aspetta(`document.querySelector("#finestra").open`, 10000)
    await p.clicSu("#fi-azioni button")
    await pausa(300)
    verifica(await p.valuta(`document.querySelector("#e-file").value`) === "Lucena", "endgames: " + await p.valuta(`document.querySelector("#e-file").value`))
    // a report, without signing in
    await modo(p, "catalogo")
    await p.scegli("#k-genere", "")
    await p.aspetta(`document.querySelectorAll("#k-tabella tr[data-id]").length === 3 && !/^Asking/.test(document.querySelector("#k-stato").innerText)`, 10000)
    await p.clicSu('#k-tabella tr[data-id="2"] button.segnala')
    await p.aspetta(`document.querySelector("#finestra").open`, 5000)
    await p.scegli("#k-s-tipo", "rights")
    await p.scrivi("#k-s-testo", "Copied from a book")
    await p.clicSu("#fi-azioni button")                  // Send
    await aspettaMessaggio(p, /^Thank you: the report goes to the administrators/)
    const s = visto.segnalazioni[0] || {}
    verifica(s.id === 2 && s.type === "rights" && s.text === "Copied from a book" && !s.chi, "report: " + JSON.stringify(s))
    // proposing: first the Lichess sign-in
    verifica((await p.testo("#k-chi")).startsWith("Sign in with Lichess to propose a set") &&
             await p.valuta(`document.querySelector("#k-modulo").hidden && !document.querySelector("#k-entra").hidden`),
             "proposing offered without signing in: " + await p.testo("#k-chi"))
    await modo(p, "impostazioni")
    await p.valuta(`document.querySelector("#imp-avanzate").open = true`)
    await p.scrivi('#imp-campi [data-k="lichess_token"]', "lio_finto")
    await modo(p, "file")
    await p.clicSu("#f-proponi")
    await p.aspetta(`document.querySelector('.schermo[data-modo="catalogo"]').classList.contains("attivo") && /as Tester/.test(document.querySelector("#k-chi").innerText)`, 10000)
    verifica(await p.valuta(`!document.querySelector("#k-modulo").hidden && document.querySelector("#k-entra").hidden`), "no form once signed in")
    verifica((await p.testo("#k-mie")) === "None yet.", "proposals: " + await p.testo("#k-mie"))
    await p.scegli("#k-p-genere", "openings")
    verifica(await p.valuta(`[...document.querySelector("#k-p-sorgente").options].some(o => o.value === "Italian Game")`),
             "the repertoire added is not offered")
    await p.scegli("#k-p-sorgente", "Italian Game")
    verifica(await p.valuta(`document.querySelector("#k-p-titolo").value`) === "Italian Game", "the title is not offered")
    await p.scrivi("#k-p-titolo", "My Italian")
    await p.scrivi("#k-p-temi", "development, center")
    await p.scrivi("#k-p-eco", "C50 C54")
    await p.scrivi("#k-p-origine", "My own analysis")
    await p.clicSu("#k-p-invia")                        // without the declaration
    await aspettaMessaggio(p, /^Tick the declaration/, 5000)
    verifica(!visto.proposte.length, "proposed without the declaration")
    await p.valuta(`document.querySelector("#k-p-dichiaro").checked = true`)
    await p.clicSu("#k-p-invia")
    await p.aspetta(`document.querySelector("#finestra").open`, 10000)
    verifica((await p.testo("#fi-corpo")).startsWith("Proposed: an administrator looks at it before it appears in the catalog. Nothing to remove."),
             "proposed: " + await p.testo("#fi-corpo"))
    await p.clicSu("#fi-azioni button")
    const x = visto.proposte[0] || {}
    verifica(x.chi === "Bearer lio_finto" && x.genre === "openings" && x.title === "My Italian" && x.level === "beginner" &&
             JSON.stringify(x.themes) === '["development","center"]' && JSON.stringify(x.eco) === '["C50","C54"]' &&
             x.origin === "My own analysis" && x.declaration === true && /1\. e4 e5 2\. Nf3 Nc6 3\. Bc4/.test(x.content),
             "proposal: " + JSON.stringify(x))
    await p.aspetta(`/My Italian/.test(document.querySelector("#k-mie").innerText)`, 10000)
    verifica(/waiting for an administrator/.test(await p.testo("#k-mie")), "proposals: " + await p.testo("#k-mie"))
    verifica(!(await p.valuta(`document.querySelector("#k-p-dichiaro").checked`)) && !(await p.valuta(`document.querySelector("#k-p-origine").value`)),
             "the form is not cleared after proposing")
  } finally {
    await p.intercetta(null)
  }
  await modo(p, "impostazioni")
  await p.scrivi('#imp-campi [data-k="lichess_token"]', "")
  await p.apri(URL_PAGINA)                     // back to the site's sito.json
  await modo(p, "analisi")
})

prova("catalogo: the administrator looks, approves, rejects, closes a report, blocks", async p => {
  const K = "http://catalogo.finto/"
  const visto = {decisioni: [], chiusure: [], blocchi: []}
  const insieme = (id, title, state, extra = {}) => ({id, genre: "openings", title, description: "", level: "beginner",
    themes: [], eco: [], author: "Anna", author_id: "anna", origin: "Her own analysis", created: "2027-01-02T10:00:00Z",
    elements: 5, format: "pgn", downloads: 0, state, decided: null, reason: null, author_blocked: false,
    author_history: {pending: 2}, report: {elements: 5, comments_removed: 1, symbols_removed: 0, headers_removed: 2,
    fields_removed: 0, duplicates_removed: 0, without_game: 0, public: {}, same_content_before: {rejected: 1}}, ...extra})
  const insiemi = [insieme(1, "Italian Game", "pending"), insieme(2, "Scotch", "pending")]
  const segnalazioni = [{id: 7, set: 3, set_title: "Back rank", set_state: "approved", type: "rights", text: "From my book",
                         contact: "me@example.org", author: null, created: "2027-01-04T10:00:00Z", state: "open",
                         outcome: null, closed: null, reports_on_set: 1}]
  await p.intercetta("*", req => {
    const u = new URL(req.url)
    if (u.pathname === "/web/sito.json") return {body: {brainmaster: "", catalogo: K}}
    if (u.host === "lichess.org" && u.pathname === "/api/account") return {body: {id: "gaelazzo", username: "GaeLazzo"}}
    if (u.host !== "catalogo.finto") return null
    if (req.method === "OPTIONS") return {status: 204}
    const via = u.pathname.replace("/api/", "")
    if (via === "sets") return {body: {sets: []}}
    if (via === "me") return {body: {user: "GaeLazzo", admin: true, blocked: false, reason: null, proposals: []}}
    if (via === "admin/sets") return {body: {sets: insiemi.filter(s => s.state === u.searchParams.get("state"))}}
    if (via === "sets/1/content") return {body: {id: 1, genre: "openings", title: "Italian Game", format: "pgn",
                                                 content: '[Event "Italian"]\n\n1. e4 e5 2. Nf3 Nc6 3. Bc4 *\n'}}
    let m = via.match(/^admin\/sets\/(\d+)\/(approve|reject|remove)$/)
    if (m) {
      const corpo = JSON.parse(req.postData || "{}")
      visto.decisioni.push([Number(m[1]), m[2], corpo.reason])
      if (m[2] === "reject" && (corpo.reason || "").length < 3) return {status: 400, body: {error: "Reason: at least 3 characters"}}
      const s = insiemi.find(x => x.id === Number(m[1]))
      s.state = {approve: "approved", reject: "rejected", remove: "removed"}[m[2]]
      s.reason = corpo.reason || null
      return {body: s}
    }
    if (via === "admin/reports") return {body: {reports: segnalazioni.filter(x => u.searchParams.get("state") === "all" || x.state === u.searchParams.get("state"))}}
    m = via.match(/^admin\/reports\/(\d+)\/close$/)
    if (m) { const x = segnalazioni[0]; x.state = "closed"; x.outcome = JSON.parse(req.postData).outcome; visto.chiusure.push(x.outcome); return {body: {id: 7, state: "closed"}} }
    m = via.match(/^admin\/users\/([^/]+)\/(block|unblock)$/)
    if (m) { visto.blocchi.push([m[1], m[2], JSON.parse(req.postData || "{}").reason]); return {body: {user: m[1], blocked: m[2] === "block"}} }
    if (via === "admin/log") return {body: {log: [{id: 1, quando: "2027-01-05T09:00:00Z", chi: "gaelazzo", azione: "approve", insieme: 1, nota: ""}]}}
    return {status: 404, body: {error: "There is no such address in the catalog"}}
  })
  try {
    await p.apri(URL_PAGINA)
    await modo(p, "impostazioni")
    await p.scrivi('#imp-campi [data-k="lichess_token"]', "lio_finto")
    await modo(p, "catalogo")
    await p.aspetta(`!document.querySelector("#k-amministra").hidden && document.querySelectorAll("#k-a-tabella tr[data-id]").length === 2`, 10000)
    verifica(/administrator of the catalog/.test(await p.testo("#k-chi")), "who: " + await p.testo("#k-chi"))
    const riga = await p.testo('#k-a-tabella tr[data-id="1"]')
    verifica(/Removed: 1 comment, 2 headers/.test(riga) && /The same content was rejected 1 time before/.test(riga) &&
             /Anna: 2 waiting/.test(riga) && /Origin, as declared: Her own analysis/.test(riga), "facts: " + riga)
    // look, then open it in Analysis
    await p.clicSu('#k-a-tabella tr[data-id="1"] button.guarda')
    await p.aspetta(`document.querySelector("#finestra").open`, 10000)
    verifica((await p.testo("#fi-corpo")).startsWith('[Event "Italian"]'), "content: " + await p.testo("#fi-corpo"))
    await p.clicSu("#fi-azioni button")                  // Open in Analysis
    await pausa(300)
    verifica(await p.valuta(`document.querySelector('.schermo[data-modo="analisi"]').classList.contains("attivo")`), "not in Analysis")
    // approve the first; reject the second, first without a reason
    await modo(p, "catalogo")
    await p.aspetta(`document.querySelectorAll("#k-a-tabella tr[data-id]").length === 2`, 10000)
    await p.clicSu('#k-a-tabella tr[data-id="1"] button.approva')
    await aspettaMessaggio(p, /^Italian Game approved: it is in the catalog$/)
    await p.aspetta(`document.querySelectorAll("#k-a-tabella tr[data-id]").length === 1`, 10000)
    await p.clicSu('#k-a-tabella tr[data-id="2"] button.rifiuta')
    await p.aspetta(`document.querySelector("#finestra").open`, 5000)
    await p.clicSu("#fi-azioni button")                  // Reject, without a reason
    await aspettaMessaggio(p, /^Reason: at least 3 characters$/)
    await p.clicSu('#k-a-tabella tr[data-id="2"] button.rifiuta')
    await p.aspetta(`document.querySelector("#finestra").open`, 5000)
    await p.scrivi("#k-a-testo", "Only one line")
    await p.clicSu("#fi-azioni button")
    await aspettaMessaggio(p, /^Scotch rejected$/)
    await p.aspetta(`document.querySelector("#k-a-insiemi").innerText === "No set waiting."`, 10000)
    verifica(JSON.stringify(visto.decisioni) === '[[1,"approve",""],[2,"reject",""],[2,"reject","Only one line"]]',
             "decisions: " + JSON.stringify(visto.decisioni))
    // the rejected ones, with the reason
    await p.scegli("#k-a-stato", "rejected")
    await p.aspetta(`/Reason: Only one line/.test(document.querySelector("#k-a-insiemi").innerText)`, 10000)
    // a report: closed with its outcome
    verifica(/rights: From my book/.test(await p.testo("#k-a-segnalazioni")) &&
             /from someone not signed in · contact: me@example.org/.test(await p.testo("#k-a-segnalazioni")),
             "report: " + await p.testo("#k-a-segnalazioni"))
    await p.clicSu('#k-a-segn-tabella tr[data-id="7"] button.chiudi')
    await p.aspetta(`document.querySelector("#finestra").open`, 5000)
    await p.scrivi("#k-a-testo", "Asked the author")
    await p.clicSu("#fi-azioni button")
    await aspettaMessaggio(p, /^Report closed$/)
    await p.aspetta(`document.querySelector("#k-a-segnalazioni").innerText === "No reports."`, 10000)
    verifica(visto.chiusure[0] === "Asked the author", "outcome: " + visto.chiusure)
    // an account blocked and unblocked
    await p.scrivi("#k-a-account", "Anna")
    await p.scrivi("#k-a-motivo", "Copied twice")
    await p.clicSu("#k-a-blocca")
    await aspettaMessaggio(p, /^anna blocked: it cannot propose sets$/)
    await p.clicSu("#k-a-sblocca")
    await aspettaMessaggio(p, /^anna can propose sets again$/)
    verifica(JSON.stringify(visto.blocchi) === '[["anna","block","Copied twice"],["anna","unblock",""]]', "blocks: " + JSON.stringify(visto.blocchi))
    // the log
    await p.valuta(`document.querySelector("#k-a-registro").open = true`)
    await p.aspetta(`/gaelazzo\\s+approve\\s+set 1/.test(document.querySelector("#k-a-righe").innerText)`, 10000)
  } finally {
    await p.intercetta(null)
  }
  await modo(p, "impostazioni")
  await p.scrivi('#imp-campi [data-k="lichess_token"]', "")
  await p.apri(URL_PAGINA)
  await modo(p, "analisi")
})

// ------------------------------------------------------------------ BrainMaster
// A BrainMaster answered by the test (as the service with cors_origins: the
// preflight allows the student headers), so the screen is tried without a service.
prova("brainmaster: a lesson against a fake service", async p => {
  const BM = "http://bm.finto/api/"
  const visto = {risposte: null, chiamate: []}
  const domanda = {id_question: "111", id_test: "c-1", id_lesson: "cL1", id_type: 1, explanation: "no",
                   question: "e2e4 e7e5 g1f3", rightAnswer: "b8c6"}
  const testata = (req, nome) => Object.entries(req.headers).find(([k]) => k.toLowerCase() === nome)?.[1]
  await p.intercetta("*", req => {
    const u = new URL(req.url)
    if (u.pathname === "/web/sito.json") return {body: {brainmaster: BM}}      // the site's BrainMaster
    if (u.host !== "bm.finto") return null
    if (req.method === "OPTIONS") return {status: 204, headers: {"Access-Control-Allow-Headers": "Content-Type, X-Student-Id, X-Api-Key, X-Admin-Token"}}
    const via = u.pathname.replace("/api/", "")
    visto.chiamate.push(via)
    if (via === "list_courses") return {body: ["c", "d"]}
    if (via === "register") { visto.iscrizione = JSON.parse(req.postData); return {body: {registered: true, mail_sent: true}} }
    if (via === "login") { visto.accesso = JSON.parse(req.postData); return {body: {id_student: "usr_finto", api_key: "chiave-finta"}} }
    if (via === "suggest_new_lesson") return {body: {result: false}}
    if (via === "suggest_action") {
      visto.studente = testata(req, "x-student-id")
      return {body: {action: 1, description: "Tests available still never asked", questions: [domanda]}}
    }
    if (via === "give_answers") { visto.risposte = JSON.parse(req.postData); return {body: {message: "Operation successful"}} }
    return {status: 404, body: {error: "not here"}}
  })
  try {
    // the page started with the site's sito.json, still without an address: it says what BrainMaster is,
    // and the address is not the user's to write
    await modo(p, "impostazioni")
    verifica(!(await p.valuta(`!!document.querySelector('#imp-campi [data-k="base_url"]')`)), "the address can be written in Setup")
    await modo(p, "lezioni")
    verifica(!(await p.valuta(`document.querySelector("#l-benvenuto").hidden`)) && await p.valuta(`document.querySelector("#l-via").disabled`),
             "no first-visit panel without a service")
    verifica((await p.testo("#l-benvenuto")).startsWith("BrainMaster is not available on this site yet.")
             && !(await p.valuta(`!!document.querySelector("#l-benvenuto button")`)), "panel: " + await p.testo("#l-benvenuto"))
    verifica(await p.valuta(`document.querySelector("#l-amministra").hidden`), "Create a course shown without the admin token")
    // the site with its BrainMaster: the page reads sito.json when it starts
    await p.apri(URL_PAGINA)
    await modo(p, "lezioni")
    await p.aspetta(`/^BrainMaster: 2 courses/.test(document.querySelector("#l-servizio").innerText)`, 10000)
    verifica(await p.valuta(`document.querySelector("#l-benvenuto").hidden`), "first-visit panel with the site's BrainMaster")
    verifica(/Log in first: Setup, BrainMaster/.test(await p.testo("#l-servizio")), "courses: " + await p.testo("#l-servizio"))
    // Register and Log in, in Setup (BrainMaster task 25478)
    await modo(p, "impostazioni")
    verifica(!(await p.valuta(`document.querySelector("#bm-account").hidden`)), "no BrainMaster panel in Setup")
    verifica((await p.testo("#bm-stato")).startsWith("Not logged in"), "state: " + await p.testo("#bm-stato"))
    await p.clicSu("#bm-apri-iscrizione")
    for (const [sel, v] of [["#bm-i-email", "mario@example.org"], ["#bm-i-nome", "Mario"], ["#bm-i-cognome", "Rossi"],
                            ["#bm-i-nascita", "2001-04-05"], ["#bm-i-luogo", "Novara"], ["#bm-i-password", "password lunga"],
                            ["#bm-i-ripetuta", "password lunga"]]) await p.scrivi(sel, v)
    await p.clicSu("#bm-iscriviti")
    await p.aspetta(`document.querySelector("#finestra").open`, 10000)
    verifica(/sent a mail to mario@example\.org/.test(await p.testo("#fi-corpo")), "registered: " + await p.testo("#fi-corpo"))
    await p.valuta(`document.querySelector("#finestra").close()`)
    verifica(visto.iscrizione?.birth_date === "2001-04-05" && visto.iscrizione?.password === "password lunga",
             "registration sent: " + JSON.stringify(visto.iscrizione))
    verifica((await p.valuta(`document.querySelector("#bm-email").value`)) === "mario@example.org", "the email of the login")
    await p.scrivi("#bm-password", "password lunga")
    await p.clicSu("#bm-login")
    await p.aspetta(`document.querySelector("#bm-stato").innerText === "Logged in as mario@example.org"`, 10000)
    verifica(await p.valuta(`document.querySelector("#bm-entra").hidden && !document.querySelector("#bm-uscita").hidden`),
             "the entries after the login")
    await modo(p, "lezioni")
    await p.aspetta(`/logged in as mario@example.org/.test(document.querySelector("#l-servizio").innerText)`, 10000)
    await p.scegli("#l-corso", "c")
    await p.scegli("#l-mosse", "0")
    await p.clicSu("#l-via")
    await p.aspetta(`!document.querySelector("#l-sessione").hidden && document.querySelector("#lavoro").hidden`, 10000)
    verifica(visto.studente === "usr_finto", "suggest_action without the student: " + visto.studente)
    verifica(await p.pezzo("f3") === "wn" && await p.pezzo("b8") === "bn", "not the question's position")
    verifica(await p.valuta(`document.querySelector("#l-soluzione").hidden`), "solution offered on a new question")
    verifica((await p.testo("#l-stato")) === "Black to move: find the best move", "status: " + await p.testo("#l-stato"))
    verifica((await p.testo("#l-intestazione")) === "Course c · lesson L1 · New questions", "header: " + await p.testo("#l-intestazione"))
    verifica((await p.testo("#l-conti")) === "Question 1 of 1 · 0 right at the first try · 0 to repeat", "counts: " + await p.testo("#l-conti"))
    verifica(await p.valuta(`document.querySelector("#b-motore").disabled`), "the engine can be turned on while answering")
    // wrong: the right move is shown, the move is taken back, the question asked again
    await p.mossa("a7", "a6")
    await aspettaMessaggio(p, /Not the right move: the right one is Nc6/)
    await p.aspetta(`!!document.querySelector('#board [data-piece="bp"][data-square="a7"]')`, 8000)
    // right 3 times: at once, then twice more after Next
    for (let k = 0; k < 3; k++) {
      if (k) { await p.clicSu("#l-prossima"); await p.aspetta(`document.querySelector("#lavoro").hidden && !!document.querySelector('#board [data-piece="bn"][data-square="b8"]')`, 8000) }
      await p.mossa("b8", "c6")
      await aspettaMessaggio(p, k < 2 ? /^Right/ : /^Position solved/)
    }
    await p.clicSu("#l-prossima")
    await aspettaMessaggio(p, /^Lesson over: 0 right at the first try out of 1\. Answers saved on BrainMaster$/, 10000)
    verifica((await p.testo("#l-prossima")) === "Next lesson" && !(await p.valuta(`document.querySelector("#l-prossima").disabled`)),
             "no Next lesson at the end")
    const r = visto.risposte || {}
    verifica(r.id_course === "c" && r.id_student === "usr_finto" && r.action === 1 && r.answers?.length === 1 &&
             r.answers[0].id_question === "111" && r.answers[0].result === 0, "answers sent: " + JSON.stringify(r))
    verifica(await p.valuta(`document.querySelector("#l-invia").hidden`), "the answers look not sent")
    verifica(visto.chiamate.filter(c => c === "register").length === 1 &&
             visto.chiamate.filter(c => c === "login").length === 1, "calls: " + visto.chiamate)
  } finally {
    await p.intercetta(null)
  }
  await p.apri(URL_PAGINA)                     // back to the site's sito.json
  await modo(p, "analisi")
})

// The real service, only with HIRES_BRAINMASTER_URL (a BrainMaster started for
// the tests, with this page in cors_origins and its own database),
// HIRES_BRAINMASTER_ADMIN (its admin token, to create the course) and
// HIRES_BRAINMASTER_EMAIL / HIRES_BRAINMASTER_PASSWORD (a student of that
// service with the email already confirmed: the lessons want the login).
const BM_URL = process.env.HIRES_BRAINMASTER_URL || ""
const BM_ADMIN = process.env.HIRES_BRAINMASTER_ADMIN || ""
const BM_EMAIL = process.env.HIRES_BRAINMASTER_EMAIL || ""
const BM_PASSWORD = process.env.HIRES_BRAINMASTER_PASSWORD || ""
if (BM_URL && BM_ADMIN && BM_EMAIL && BM_PASSWORD) prova("brainmaster: create a course and take a lesson on the real service", async p => {
  // a base with a lesson: the White moves of 1.e4 e5 2.Nf3 Nc6 3.Bc4
  await modo(p, "file")
  await p.carica("#carica-pgn", path.join(DATI, "lezione.pgn"))
  await p.scrivi("#f-nome", "webprova")
  await p.clicSu("#f-crea")
  await p.scegli("#u-pgn", "lezione")
  await p.scegli("#u-base", "webprova")
  await p.scegli("#u-colore", "1")
  await p.valuta(`document.querySelector("#u-lezione").checked = true`)
  await p.clicSu("#u-via")
  await p.aspetta(`document.querySelector("#finestra").open`, 30000)
  await p.clicSu("#fi-azioni button")
  await modo(p, "impostazioni")
  await p.scrivi('#imp-campi [data-k="admin_token"]', BM_ADMIN)
  // the site's BrainMaster is the real one: sito.json answered by the test
  await p.intercetta("*", req => new URL(req.url).pathname === "/web/sito.json" ? {body: {brainmaster: BM_URL}} : null)
  await p.apri(URL_PAGINA)
  // the course
  await modo(p, "lezioni")
  await p.scegli("#l-base", "webprova")
  await p.clicSu("#l-crea")
  await p.aspetta(`document.querySelector("#finestra").open`, 60000)
  const creato = await p.testo("#fi-corpo")
  await p.clicSu("#fi-azioni button")
  verifica(/^Base webprova added to BrainMaster: (1 lessons and 3 questions|0 lessons and 0 questions, 4 already there)$/.test(creato),
           "course: " + creato)
  await p.aspetta(`[...document.querySelectorAll("#l-corso option")].some(o => o.value === "webprova")`, 10000)
  // the login of the student, then the lesson: the first question wrong once, then every question right
  await modo(p, "impostazioni")
  await p.scrivi("#bm-email", BM_EMAIL)
  await p.scrivi("#bm-password", BM_PASSWORD)
  await p.clicSu("#bm-login")
  await p.aspetta(`/^Logged in as /.test(document.querySelector("#bm-stato").innerText)`, 20000)
  await modo(p, "lezioni")
  await p.aspetta(`/logged in as /.test(document.querySelector("#l-servizio").innerText) &&
                   [...document.querySelectorAll("#l-corso option")].some(o => o.value === "webprova")`, 20000)
  await p.scegli("#l-corso", "webprova")
  await p.scegli("#l-mosse", "0")
  await p.clicSu("#l-via")
  await p.aspetta(`document.querySelector("#lavoro").hidden && (document.querySelector("#finestra").open || !document.querySelector("#l-sessione").hidden)`, 60000)
  verifica(!(await p.valuta(`document.querySelector("#finestra").open`)), "no lesson: " + await p.testo("#fi-corpo"))
  verifica(/new lesson unlocked: lezione/.test(await p.testo("#l-conti")), "no lesson unlocked: " + await p.testo("#l-conti"))
  const giusta = async () => await p.pezzo("e2") === "wp" ? ["e2", "e4"] : await p.pezzo("g1") === "wn" ? ["g1", "f3"] : ["f1", "c4"]
  await p.mossa("a2", "a3")
  await aspettaMessaggio(p, /Not the right move/)
  await p.aspetta(`!!document.querySelector('#board [data-piece="wp"][data-square="a2"]')`, 8000)
  for (let k = 0; k < 20; k++) {
    const [da, a] = await giusta()
    await p.mossa(da, a)
    await aspettaMessaggio(p, /^(Right|Position solved)/)
    await p.clicSu("#l-prossima")
    await p.aspetta(`document.querySelector("#lavoro").hidden`, 30000)
    if (/^Lesson over/.test(await messaggio(p))) break
  }
  const fine = await messaggio(p)
  verifica(/^Lesson over: \d+ right at the first try out of \d+\. Answers saved on BrainMaster$/.test(fine), "end: " + fine)
  verifica(await p.valuta(`document.querySelector("#l-invia").hidden`), "the answers were not saved: " + fine)
  await modo(p, "analisi")
})

// ------------------------------------------------------------------ with the network
// Only with HIRES_LICHESS_TOKEN (the masters explorer wants a token): the token
// goes into Setup of the test profile, which is deleted at the end of the run.
const TOKEN = process.env.HIRES_LICHESS_TOKEN || ""
const UTENTE_LICHESS = process.env.HIRES_LICHESS_USER || ""
const UTENTE_CHESSCOM = process.env.HIRES_CHESSCOM_USER || ""

if (TOKEN) {
  prova("rete: Lichess token and your games in Setup", async p => {
    await modo(p, "impostazioni")
    await p.scrivi('#imp-campi [data-k="lichess_token"]', TOKEN)
    await p.scegli('#imp-campi [data-k="reference_db"]', "/app/pgn/miepartite.pgn")
    // the token is checked with Lichess: the status shows its user
    await p.aspetta(`/^Signed in to Lichess as \\S/.test(document.querySelector("#lichess-stato").innerText)`, 20000)
    await modo(p, "analisi")
  })

  prova("rete: Lichess database (D)", async p => {
    await p.clicSu("#b-nuova")
    await p.mossa("e2", "e4")
    await p.tasto("d", "KeyD")
    await p.aspetta(`!document.querySelector("#a-info").hidden && document.querySelector("#a-info-titolo").innerText === "Lichess database"`, 30000)
    verifica(/c5|e5/.test(await p.testo("#a-info-corpo")), "no moves from the Lichess database: " + await p.testo("#a-info-corpo"))
  })

  prova("rete: masters plans (G) and their arrows", async p => {
    await p.mossa("c7", "c5")
    await p.mossa("g1", "f3")
    await p.tasto("g", "KeyG")
    await p.aspetta(`document.querySelector("#a-info-titolo").innerText === "Masters plans" && document.querySelector("#lavoro").hidden`, 180000)
    const testo = await p.testo("#a-info-corpo")
    verifica(!/failed|token/i.test(testo), "plans: " + testo.slice(0, 200))
    const piani = await p.valuta(`[...document.querySelectorAll("#a-info-corpo button")].filter(b => /^Plan \\d/.test(b.innerText)).length`)
    verifica(piani > 0, "no plans: " + testo.slice(0, 200))
    await p.tasto("1", "Digit1")
    verifica(await p.valuta(`document.querySelectorAll("#board .arrow, #board [class*=arrow]").length`) > 0, "no arrows for plan 1")
  })

  prova("rete: repertoire gaps (X)", async p => {
    await modo(p, "analisi")
    await p.scegli("#a-cartella", "openings")
    await p.scegli("#a-nomefile", "repertorio")
    await p.clicSu("#b-elenco")
    await p.clicSu("#a-partite tr:nth-child(2)")
    await p.tasto("x", "KeyX")
    await p.aspetta(`document.querySelector("#a-info-titolo").innerText === "Repertoire gaps" && document.querySelector("#lavoro").hidden`, 120000)
    const t = await p.testo("#a-info-corpo")
    verifica(/^Gap \d|No strong gaps/.test(t), "gaps: " + t)
  })

  if (UTENTE_LICHESS) prova("rete: download games from Lichess", async p => {
    await modo(p, "file")
    await p.scegli("#d-sito", "lichess")
    await p.scrivi("#d-user", UTENTE_LICHESS)
    await p.scrivi("#d-file", "lichess_prova.pgn")
    await p.scrivi("#d-quante", "5")
    await p.clicSu("#d-via")
    await p.aspetta(`document.querySelector("#finestra").open`, 60000)
    const t = await p.testo("#fi-corpo")
    await p.clicSu("#fi-azioni button")
    verifica(/^5 new games added/.test(t), "download: " + t)
  })

  if (UTENTE_CHESSCOM) prova("rete: download games from Chess.com", async p => {
    await modo(p, "file")
    await p.scegli("#d-sito", "chesscom")
    await p.scrivi("#d-user", UTENTE_CHESSCOM)
    await p.scrivi("#d-file", "chesscom_prova.pgn")
    await p.scrivi("#d-quante", "3")
    await p.clicSu("#d-via")
    await p.aspetta(`document.querySelector("#finestra").open`, 120000)
    const t = await p.testo("#fi-corpo")
    await p.clicSu("#fi-azioni button")
    verifica(/^3 new games added/.test(t), "download: " + t)
  })
}

// ------------------------------------------------------------------ run
const filtro = process.argv[2] || ""
await rm(ESITI, {recursive: true, force: true})
await new Promise(ok => server.listen(PORTA, "127.0.0.1", ok))
const p = await apriChrome(ESITI)
let falliti = 0
try {
  const ms = await p.apri(URL_PAGINA)
  console.log(`page ready in ${(ms / 1000).toFixed(1)} s`)
  for (const t of PROVE) {
    if (filtro && !t.nome.includes(filtro) && !t.nome.startsWith("file")) continue
    const t0 = Date.now()
    try {
      await t.fn(p)
      const errori = p.log.filter(l => l.startsWith("ECCEZIONE"))
      if (errori.length) throw new Error(errori.join("\n"))
      console.log(`ok    ${t.nome} (${((Date.now() - t0) / 1000).toFixed(1)} s)`)
    } catch (e) {
      falliti++
      console.log(`FAIL  ${t.nome}\n      ${e.message}`)
      await p.foto(t.nome.replace(/[^a-z0-9]+/gi, "_")).catch(() => {})
      p.log.length = 0
    }
  }
} finally {
  p.chiudi()
  server.close()
  // the browser profile holds what the tests wrote (and the token, if given)
  await pausa(1000)
  await rm(path.join(ESITI, "profilo"), {recursive: true, force: true, maxRetries: 5, retryDelay: 500}).catch(() => {})
}
console.log(falliti ? `${falliti} failed` : "all passed")
process.exit(falliti ? 1 : 0)
