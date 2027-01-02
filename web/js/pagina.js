// The page: one board shared by the modes, one screen per mode on the right.
// Every rule lives in Python (web/py, on top of the desktop modules); this file
// draws what Python answers and sends it the user's clicks.
import {Chessboard, COLOR, INPUT_EVENT_TYPE, FEN, BORDER_TYPE}
  from "https://cdn.jsdelivr.net/npm/cm-chessboard@8.15.8/src/Chessboard.js"
import {Markers, MARKER_TYPE}
  from "https://cdn.jsdelivr.net/npm/cm-chessboard@8.15.8/src/extensions/markers/Markers.js"
import {PromotionDialog, PROMOTION_DIALOG_RESULT_TYPE}
  from "https://cdn.jsdelivr.net/npm/cm-chessboard@8.15.8/src/extensions/promotion-dialog/PromotionDialog.js"
import {Arrows, ARROW_TYPE}
  from "https://cdn.jsdelivr.net/npm/cm-chessboard@8.15.8/src/extensions/arrows/Arrows.js"
import {avvia, chiama, chiamaSubito, leggiFile, scriviFile, archivio, CARTELLE} from "./avvio.js"
import {pannello, analizza, accendi} from "./motore.js"

const $ = id => document.getElementById(id)
const MEMORIA = "hireschess.partita"
const LEGAME = "hireschess.legame"      // the file the game of Analysis is linked to
const PREFERENZE = "hireschess.preferenze"
const pausa = ms => new Promise(ok => setTimeout(ok, ms))

const board = new Chessboard($("board"), {
  position: FEN.start,
  assetsUrl: "https://cdn.jsdelivr.net/npm/cm-chessboard@8.15.8/assets/",
  style: {borderType: BORDER_TYPE.frame, animationDuration: 180},
  extensions: [{class: Markers}, {class: PromotionDialog}, {class: Arrows}]
})

// the modes with a board, and the names of their move actions
const SU_BOARD = {
  analisi: {bersagli: "inizia", mossa: "gioca"},
  gioco: {bersagli: "bersagli", mossa: "mossa"},
  posizioni: {bersagli: "bersagli", mossa: "mossa"},
  aperture: {bersagli: "bersagli", mossa: "mossa"},
  finali: {bersagli: "bersagli", mossa: "mossa"},
  lezioni: {bersagli: "bersagli", mossa: "mossa"},
}

let pronta = false
let modo = "analisi"
let stato = null              // last state of the board, from Python
let occupato = false          // an async step of a mode is running: the board waits
let frecceMotore = true

// ------------------------------------------------------------------ helpers
function el(tag, attributi = {}, ...figli) {
  const e = document.createElement(tag)
  for (const [k, v] of Object.entries(attributi)) {
    if (k === "class") e.className = v
    else if (k.startsWith("on")) e[k] = v
    else if (v !== undefined && v !== null && v !== false) e.setAttribute(k, v === true ? "" : v)
  }
  for (const f of figli.flat(Infinity)) if (f !== null && f !== undefined) e.append(f)
  return e
}

function opzioni(select, valori, scelto, vuota) {
  const prima = scelto ?? select.value
  select.innerHTML = ""
  if (vuota) select.append(el("option", {value: ""}, vuota))
  for (const v of valori) {
    const [valore, testo] = Array.isArray(v) ? v : [v, v]
    select.append(el("option", {value: valore}, testo))
  }
  if ([...select.options].some(o => o.value === prima)) select.value = prima
}

function avviso(testo, tipo = "pieno") {
  $("messaggio").textContent = testo || ""
  $("messaggio").className = testo ? tipo : ""
}

// the clipboard, with a word on the page that it happened (the desktop flashes it on the board)
async function copia(testo, detto) {
  try { await navigator.clipboard.writeText(testo) }
  catch (e) {
    const t = el("textarea", {style: "position:fixed;opacity:0"}, testo)
    document.body.append(t); t.select(); document.execCommand("copy"); t.remove()
  }
  if (detto) avviso(detto, "giusto")
}

function finestra(titolo, corpo, azioni = []) {
  $("fi-titolo").textContent = titolo
  const c = $("fi-corpo")
  c.innerHTML = ""
  c.append(typeof corpo === "string" ? el("pre", {class: "testo"}, corpo) : corpo)
  const a = $("fi-azioni")
  a.innerHTML = ""
  for (const [testo, fn] of azioni) a.append(el("button", {onclick: async () => { $("finestra").close(); await fn() }}, testo))
  // a text (coach, reports, messages) can be copied, as the desktop's popups copy theirs
  if (typeof corpo === "string") {
    const b = el("button", {id: "fi-copia", onclick: async () => { await copia(corpo); b.textContent = "Copied" }}, "Copy")
    a.append(b)
  }
  a.append(el("button", {class: "primario", onclick: () => $("finestra").close()}, "Close"))
  $("finestra").showModal()
}

function preferenze() {
  try { return JSON.parse(localStorage.getItem(PREFERENZE) || "{}") } catch (e) { return {} }
}
function ricorda(chiave, valore) {
  const p = preferenze(); p[chiave] = valore
  try { localStorage.setItem(PREFERENZE, JSON.stringify(p)) } catch (e) {}
}
// form fields keep their last value between visits
function ricordaCampi(...ids) {
  const p = preferenze()
  for (const id of ids) {
    const e = $(id)
    if (p[id] !== undefined) { if (e.type === "checkbox") e.checked = p[id]; else e.value = p[id] }
    e.addEventListener("change", () => ricorda(id, e.type === "checkbox" ? e.checked : e.value))
  }
}

// ------------------------------------------------------------------ your accounts, your files
// The user names written once in Setup > Your accounts
function account() {
  const v = chiamaSubito("archivio", "impostazioni")
  return {chesscom: (v.chesscom_user || "").trim(), lichess: (v.lichess_user || "").trim()}
}
// a field the user is sent to: brought into view and lit for a moment
function evidenzia(e) {
  e.scrollIntoView({block: "center"})
  e.classList.add("evidenziato")
  if (e.focus) e.focus()
  setTimeout(() => e.classList.remove("evidenziato"), 2500)
}
function vaiAgliAccount() {
  scegliModo("impostazioni")
  evidenzia($(account().chesscom ? "acc-lichess" : "acc-chesscom"))
  avviso("Write your Chess.com or Lichess user name, then Save")
}
// files chosen on the computer, copied into a folder of the browser; dopo(names)
function caricaIn(cartella, accept, dopo) {
  $("carica-al-volo")?.remove()           // one left by a cancelled choice
  const ingresso = el("input", {type: "file", id: "carica-al-volo", accept, multiple: true, hidden: true})
  ingresso.onchange = async () => {
    const nomi = []
    for (const f of ingresso.files) { scriviFile(cartella, f.name, new Uint8Array(await f.arrayBuffer())); nomi.push(f.name) }
    ingresso.remove()
    if (cartella === "data") chiamaSubito("archivio", "ricarica_basi")
    archivio.salva()
    if (nomi.length && dopo) dopo(nomi)
  }
  document.body.append(ingresso)
  ingresso.click()
}
// The games of the accounts from Chess.com and Lichess: they become Your games
async function scaricaMiePartite() {
  const a = account()
  if (!a.chesscom && !a.lichess) { vaiAgliAccount(); return null }
  const r = await lavoro("Downloading your games…", () => chiama("lavori", "scarica_mie"))
  if (!r) return null
  if (!r.ok) { finestra("Your games", r.messaggio); return r }
  const x = await lavoro("Indexing your games…", () => chiama("analisi", "indicizza"))
  finestra("Your games", r.messaggio + (x && x.ok ? "\n" + x.messaggio : ""))
  aggiornaBenvenuto()
  return r
}
// What to do when Your games are not there yet: download them, or upload a PGN.
// poi() runs once they are there.
function azioniPartite(poi) {
  const a = account()
  const chi = [a.chesscom && `Chess.com ${a.chesscom}`, a.lichess && `Lichess ${a.lichess}`].filter(Boolean).join(", ")
  return el("div", {class: "riga"},
    chi ? el("button", {class: "primario", onclick: async () => { if ((await scaricaMiePartite())?.ok) poi() }}, `Download my games (${chi})`)
        : el("button", {class: "primario", onclick: vaiAgliAccount}, "Write your Chess.com or Lichess user"),
    el("button", {title: "A PGN with your games, from your computer", onclick: () => caricaIn("pgn", ".pgn", async nomi => {
      chiamaSubito("archivio", "usa_come_partite", nomi[0])
      await lavoro("Indexing your games…", () => chiama("analisi", "indicizza"))
      aggiornaBenvenuto()
      poi()
    })}, "Upload a PGN of your games…"))
}

// ------------------------------------------------------------------ long jobs
let fermato = false
globalThis.pagina = {
  progresso(testo) { $("lavoro-testo").textContent = testo },
  fermato() { return fermato },
}
$("lavoro-ferma").onclick = () => { fermato = true; $("lavoro-testo").textContent = "Stopping after this step…" }

async function lavoro(testo, fn) {
  fermato = false
  $("lavoro-testo").textContent = testo
  $("lavoro").hidden = false
  try { return await fn() }
  catch (e) { finestra("Something went wrong", e.message); return null }
  finally { $("lavoro").hidden = true; archivio.salva() }
}

// ------------------------------------------------------------------ the board
function disegnaBoard(s) {
  stato = s
  if (!s || !s.fen) return
  board.setPosition(s.fen, true)
  const verso = s.nero_sotto ? COLOR.black : COLOR.white
  if (board.getOrientation() !== verso) board.setOrientation(verso)
  board.removeMarkers(MARKER_TYPE.square)
  board.removeMarkers(MARKER_TYPE.circleDanger)
  board.removeMarkers(MARKER_TYPE.frame)
  if (s.ultima) s.ultima.forEach(q => board.addMarker(MARKER_TYPE.square, q))
  if (s.scacco) board.addMarker(MARKER_TYPE.circleDanger, s.scacco)
  // on the analysis board the end of the game first; in the drills the mode's verdict
  const msg = (modo === "analisi" ? s.esito || s.messaggio : s.messaggio || s.risultato || s.esito) || ""
  let tipo = "pieno"
  if (/^(Right|Position solved|Ok|Win|You win|Line complete|Won|Drawn: goal reached|Wins, but)/.test(msg)) tipo = "giusto"
  else if (/^(Not the right|Wrong move|Defeat|The computer wins|Lost|Drawn: the goal)/.test(msg)) tipo = "sbagliato"
  avviso(msg, tipo)
  analizza(s.fen, s.esito)
  if (!pannello.acceso) board.removeArrows()
}

function disegna(s) {
  if (!s) return
  if (s.attiva === false) { stato = null; return }
  disegnaBoard(s)
  const f = DISEGNA[modo]
  if (f) f(s)
  disegnaSeguenti(s)
  disegnaLibroGiro()
}

// The next moves of the game (M, the desktop's moves panel: the next main move and
// the variations that branch here). In Analysis the branches are always there, to
// click; with M on, also a single next move, and in the other screens too. Hidden
// while the user looks for the answer, as the engine.
let mostraSeguenti = false
let sceltaVariante = null        // Right at a branch: the variation being chosen (index), as the desktop's picker
function disegnaSeguenti(s) {
  const seg = $("seguenti")
  seg.innerHTML = ""
  $("b-prossime").classList.toggle("scelto", mostraSeguenti)
  if (!s || !s.seguenti || !SU_BOARD[modo]) return
  const nascosta = $("b-motore").disabled
  if (mostraSeguenti && nascosta) { seg.append(el("span", {class: "nota"}, "Next moves: they come back after your answer")); return }
  const quante = mostraSeguenti && !nascosta ? 1 : (modo === "analisi" ? 2 : Infinity)
  if (s.seguenti.length < quante) { if (mostraSeguenti && !nascosta) seg.append(el("span", {class: "nota"}, "Next moves: none, end of the line")); return }
  if (sceltaVariante !== null && sceltaVariante >= s.seguenti.length) sceltaVariante = null
  seg.append(el("span", {class: "nota"}, sceltaVariante !== null ? "Choose the move (↑ ↓, Enter; Esc cancels):"
                                                                 : modo === "analisi" ? "Continuations:" : "Next moves:"))
  s.seguenti.forEach(m => seg.append(modo === "analisi" || modo === "gioco"
    ? el("button", {title: m.i === 0 ? "main line" : null, class: sceltaVariante === m.i ? "scelto" : null,
                    onclick: () => { sceltaVariante = null; modo === "analisi" ? azione("seguente", m.i) : tasto("avanti") }}, m.san)
    : el("span", {class: "mossa-seguente"}, m.san + (m.i === 0 ? "" : " (variation)"))))
}
function attivaSeguenti() {
  mostraSeguenti = !mostraSeguenti
  ricorda("seguenti", mostraSeguenti)
  disegnaSeguenti(stato)
}

// The opening book under the board in the other screens (B; Analysis has its own,
// with the other study tools). Hidden while the user looks for the answer.
let libroGiro = false
function disegnaLibroGiro() {
  const box = $("libro-giro")
  $("b-libro-giro").classList.toggle("scelto", libroGiro)
  box.hidden = !(libroGiro && modo !== "analisi" && SU_BOARD[modo] && stato)
  if (box.hidden) return
  box.innerHTML = ""
  if ($("b-motore").disabled) { box.append(el("span", {class: "nota"}, "Book: it comes back after your answer")); return }
  const r = chiamaSubito("analisi", "libro", stato.fen)
  if (r.mosse === null) { box.append(el("span", {class: "nota"}, "No opening book chosen yet: Book in Analysis lets you choose or upload one.")); return }
  if (!r.mosse.length) { box.append(el("span", {class: "nota"}, `Book ${r.libro}: out of book`)); return }
  box.append(el("b", {}, `Book ${r.libro}: `), r.mosse.slice(0, 10).map(m => el("span", {class: "mossa-seguente"}, `${m.san} ${m.quota}%`)))
}
function attivaLibroGiro() {
  libroGiro = !libroGiro
  disegnaLibroGiro()
}

// Shift+F and Shift+P: the position and the game to the clipboard, in every screen with the board
function copiaFen() { if (stato) copia(stato.fen, "Position (FEN) copied to the clipboard") }
function copiaPgn() {
  if (!stato) return
  const testo = modo === "analisi" ? stato.pgn : chiamaSubito(modo, "pgn")
  if (testo) copia(testo, "Game (PGN) copied to the clipboard")
}

// < and >: the moves on the board slower or faster (the desktop's animation factor);
// the replays of the drills follow the same pace
let ritmo = 1
function velocita(fattore) {
  ritmo = Math.min(4, Math.max(0.25, ritmo * fattore))
  board.props.style.animationDuration = Math.round(180 * ritmo)
  ricorda("ritmo", ritmo)
  avviso(`Move animation ${ritmo === 1 ? "normal" : ritmo > 1 ? "slower" : "faster"} (${Math.round(180 * ritmo)} ms)`, "")
}
const attesa = ms => pausa(ms * ritmo)

let dopo = null   // state after a move made on the board, drawn when the input finishes

function suMossa(event) {
  if (!pronta || !stato || occupato || editando || !SU_BOARD[modo]) return false
  const nomi = SU_BOARD[modo]
  switch (event.type) {
    case INPUT_EVENT_TYPE.moveInputStarted: {
      const bersagli = chiamaSubito(modo, nomi.bersagli, event.squareFrom)
      board.removeMarkers(MARKER_TYPE.dot)
      if (!Array.isArray(bersagli)) return false
      bersagli.forEach(q => board.addMarker(MARKER_TYPE.dot, q))
      return bersagli.length > 0
    }
    case INPUT_EVENT_TYPE.validateMoveInput: {
      board.removeMarkers(MARKER_TYPE.dot)
      const da = event.squareFrom, a = event.squareTo
      if (chiamaSubito(modo, "promozione", da, a)) {
        const colore = stato.tratto === "w" ? COLOR.white : COLOR.black
        board.showPromotionDialog(a, colore, r => {
          if (r.type === PROMOTION_DIALOG_RESULT_TYPE.pieceSelected) muovi(da, a, r.piece.charAt(1))
          else disegna(stato)
        })
        return false
      }
      const r = chiamaSubito(modo, nomi.mossa, da, a)
      if (r.promessa) {             // an async judge (endgames): the board waits for it
        muovi(da, a, null, r.promessa)
        return false
      }
      dopo = r
      return r.ok
    }
    case INPUT_EVENT_TYPE.moveInputCanceled:
      board.removeMarkers(MARKER_TYPE.dot)
      return
    case INPUT_EVENT_TYPE.moveInputFinished:
      if (dopo) { const r = dopo; dopo = null; disegna(r.stato); dopoMossa(r) }
      return
  }
}

// a move with a promotion or an async judge: no board animation, the state is drawn
async function muovi(da, a, pezzo, promessa) {
  occupato = true
  try {
    let r
    if (promessa) {
      try { r = JSON.parse(await promessa) } finally { promessa.destroy && promessa.destroy() }
      if (r.errore) throw new Error(r.errore)
    } else {
      r = await chiama(modo, SU_BOARD[modo].mossa, da, a, pezzo)
    }
    disegna(r.stato)
    occupato = false
    await dopoMossa(r)
  } catch (e) {
    avviso(e.message)
  } finally {
    occupato = false
  }
}

async function dopoMossa(r) {
  const f = DOPO[modo]
  if (f && r) {
    occupato = true
    try { await f(r) } catch (e) { avviso(e.message) } finally { occupato = false }
  }
}

// a sync action of the current mode, then redraw
function azione(nome, ...argomenti) {
  if (!pronta) return
  const r = chiamaSubito(modo, nome, ...argomenti)
  if (r && r.stato) disegna(r.stato)
  return r
}

// ------------------------------------------------------------------ engine panel
function accendiMotore() {
  if (!stato) return
  accendi(!pannello.acceso, stato.fen, stato.esito)
  $("b-motore").classList.toggle("scelto", pannello.acceso)
  $("motore").hidden = !pannello.acceso
  if (!pannello.acceso) board.removeArrows()
}

// while the user looks for the move the engine would give it away: off until the answer
function motoreSpento(si) {
  if (si && pannello.acceso) accendiMotore()
  $("b-motore").disabled = si
  $("b-motore").title = si ? "The engine comes back after your answer" : "Engine on/off (E)"
}

function disegnaMotore() {
  if (!pannello.acceso || !pannello.cambiate || !pronta || !pannello.fen) return
  pannello.cambiate = false
  const a = chiamaSubito("analisi", "linee_motore", pannello.fen, [...pannello.linee.values()])
  $("m-eval").textContent = a.eval
  $("m-migliore").textContent = a.migliore
  $("m-nome").textContent = pannello.nome
  const box = $("m-righe")
  box.innerHTML = ""
  a.righe.forEach(r => box.append(el("div", {}, el("span", {class: "ev"}, r.eval),
                                                el("span", {class: "dp"}, "d" + r.depth),
                                                el("span", {class: "pv"}, r.san))))
  $("m-stato").textContent = pannello.info
  if (frecceMotore) {
    board.removeArrows()
    if (a.unica) board.addArrow(ARROW_TYPE.info, a.unica[0], a.unica[1])
  }
}
setInterval(disegnaMotore, 250)

// ------------------------------------------------------------------ modes
function scegliModo(nuovo) {
  if (!pronta) return
  if (editando) chiudiEditor()
  if (attesaSalvataggio) salvaAuto()          // the change waiting to be written, before leaving Analysis
  modo = nuovo
  document.querySelectorAll("#modi button").forEach(b => b.classList.toggle("scelto", b.dataset.modo === modo))
  document.querySelectorAll(".schermo").forEach(s => s.classList.toggle("attivo", s.dataset.modo === modo))
  $("main").classList.toggle("senza-board", !SU_BOARD[modo])
  // the arrows move along the game in Analysis and Play (there the game waits while you look back)
  $("navigazione").querySelectorAll("[data-tasto]").forEach(b => b.hidden = modo !== "analisi" && modo !== "gioco" && b.dataset.tasto !== "gira")
  $("b-libro-giro").hidden = modo === "analisi"
  $("seguenti").innerHTML = ""
  sceltaVariante = null
  avviso("")
  motoreSpento(false)
  frecceMotore = true
  board.removeArrows()
  const apri = APRI[modo]
  if (apri) apri()
  if (SU_BOARD[modo]) {
    const r = chiamaSubito(modo, "stato")
    if (r.stato && r.stato.attiva !== false) disegna(r.stato)
    else { stato = null; board.setPosition(FEN.start, false); board.removeMarkers() }
  }
  ricorda("modo", modo)
}
document.querySelectorAll("#modi button").forEach(b => b.onclick = () => scegliModo(b.dataset.modo))
document.querySelector("main").id = "main"

const DISEGNA = {}
const DOPO = {}
const APRI = {}

// ================================================================== analysis
function disegnaMosse(token) {
  const box = $("mosse")
  box.innerHTML = ""
  if (!token.length) { box.append(el("span", {class: "vuoto"}, "No moves yet: move a piece on the board.")); return }
  const pila = [box]
  let corrente = null
  for (const t of token) {
    const qui = pila[pila.length - 1]
    if (t.t === "(") {
      const v = el("span", {class: "var"}, " (")
      qui.append(v); pila.push(v)
    } else if (t.t === ")") {
      if (qui.lastChild && qui.lastChild.nodeType === 3 && qui.lastChild.data === " ") qui.lastChild.remove()
      qui.append(") "); pila.pop()
    } else if (t.t === "c") {
      qui.append(el("span", {class: "c"}, t.text))
    } else {
      if (t.num) qui.append(el("span", {class: "num"}, t.num))
      const m = el("span", {class: "m" + (t.cur ? " cur" : ""), onclick: () => azione("vai", t.id)}, t.san + t.nag)
      qui.append(m, " ")
      if (t.cur) corrente = m
    }
  }
  if (corrente) corrente.scrollIntoView({block: "nearest"})
}

// Tree view: the moves as a repertoire tree (analisi.albero). A closed branch stays closed (by its moves from
// the start) until the current move is inside it
let vistaAlbero = false
const rami_chiusi = new Set()
function disegnaAlbero() {
  const box = $("albero")
  box.innerHTML = ""
  const a = chiamaSubito("analisi", "albero")
  if (!a.rami.length) { box.append(el("span", {class: "vuoto"}, "No moves yet: move a piece on the board.")); return }
  const testa = [a.colore ? `You play ${a.colore === "w" ? "White" : "Black"} (from the variations)`
                          : "The variations do not say your side: White", plurale(a.linee, "line")]
  if (a.alternative) testa.push(`${plurale(a.alternative, "other move")} of yours, never asked in Study openings`)
  testa.push(!a.cercate ? "Repertoire gaps (X) marks here the strong answers you have no reply to"
             : a.lacune ? `${plurale(a.lacune, "strong answer")} with no reply (in red)` : "no gaps left")
  box.append(el("div", {class: "nota", id: "albero-testa"}, testa.join(" · ")))
  let corrente = null
  const conCorrente = r => r.mosse.some(m => m.cur) || (r.figli || []).some(conCorrente)
  const ramo = r => {
    const riga = [r.alternativa ? [el("span", {class: "altra", title: "Study openings asks only the main move"}, "other move of yours:"), " "] : null]
    for (const m of r.mosse) {
      const x = el("span", {class: "m" + (m.tua ? " tua" : "") + (m.cur ? " cur" : ""),
                            onclick: ev => { ev.preventDefault(); ev.stopPropagation(); azione("vai", m.id) }}, m.testo)
      if (m.cur) corrente = x
      riga.push(x, " ")
      if (m.lacune) riga.push(el("span", {class: "lacuna", title: "Strong answers in your games with no reply of yours (X)"},
        "missing: " + m.lacune.map(l => `${l.san} (masters ${l.maestri}%, ${plurale(l.partite, "game")} of yours)`).join(", ")))
    }
    riga.push(el("span", {class: "fine"}, r.fine || plurale(r.linee, "line")))
    if (!r.figli) return el("li", {}, riga)
    const d = el("details", {open: !rami_chiusi.has(r.chiave) || conCorrente(r)}, el("summary", {}, riga),
                 el("ul", {}, r.figli.map(ramo)))
    d.addEventListener("toggle", () => d.open ? rami_chiusi.delete(r.chiave) : rami_chiusi.add(r.chiave))
    return el("li", {}, d)
  }
  box.append(el("ul", {}, a.rami.map(ramo)))
  if (corrente) corrente.scrollIntoView({block: "nearest"})
}
$("b-vista").onclick = () => {
  vistaAlbero = !vistaAlbero
  ricorda("albero", vistaAlbero)
  if (stato && modo === "analisi") disegna(stato)
}

DISEGNA.analisi = s => {
  const g = s.giocatori
  const nomi = (g.White && g.White !== "?" ? g.White : "White") + " – " + (g.Black && g.Black !== "?" ? g.Black : "Black")
  $("giocatori").innerHTML = ""
  $("giocatori").append(nomi)
  if (g.Result && g.Result !== "*") $("giocatori").append(el("small", {}, "  " + g.Result))
  if (s.caricata) {
    const auto = $("a-auto").checked
    const come = s.caricata.modificata ? (auto ? " · saving…" : " · changes not saved") : (auto ? " · saved" : "")
    $("giocatori").append(el("small", {id: "a-legame"}, `  · game ${s.caricata.indice + 1} of ${s.caricata.file}.pgn${come}`))
  }
  programmaSalvataggio(s)
  try { localStorage.setItem(LEGAME, JSON.stringify(s.caricata || null)) } catch (e) {}
  disegnaMosse(s.token)
  $("mosse").hidden = vistaAlbero
  $("albero").hidden = !vistaAlbero
  $("b-vista").textContent = vistaAlbero ? "Text view" : "Tree view"
  if (vistaAlbero) disegnaAlbero()
  $("b-promuovi").disabled = !s.in_variante
  $("b-togli-linea").disabled = !s.in_variante
  $("b-togli").disabled = s.radice
  $("b-originale").disabled = $("b-gemella").disabled = s.gemelle === 0
  $("b-studia").disabled = !s.token.length
  $("b-blocca").textContent = s.bloccata ? "Board: fixed" : "Board: turns to the side to move"
  $("b-blocca").classList.toggle("scelto", !!s.bloccata)
  const ta = $("commento")
  if (document.activeElement !== ta) ta.value = s.commento
  ta.disabled = s.radice
  $("commento-nota").textContent = s.radice ? "Play or select a move to annotate it." : ""
  document.querySelectorAll("#nag button").forEach(b => {
    b.disabled = s.radice
    b.classList.toggle("scelto", Number(b.dataset.nag) === s.nag)
  })
  if (document.activeElement !== $("pgn-testo")) $("pgn-testo").value = s.pgn
  try { localStorage.setItem(MEMORIA, s.pgn) } catch (e) { /* private mode: nothing kept */ }
  if (infoAperta && infoAperta !== "lacune" && infoAperta !== "piani") aggiornaInfo()
}

// Save changes automatically: a game linked to a file (opened from it, or saved once) is written there a
// moment after a change, and before leaving Analysis or the page; a game of no file stays in the browser (MEMORIA)
let attesaSalvataggio = null
function programmaSalvataggio(s) {
  if (s && s.caricata && s.caricata.modificata && $("a-auto").checked && !attesaSalvataggio)
    attesaSalvataggio = setTimeout(salvaAuto, 800)
}
function salvaAuto() {
  clearTimeout(attesaSalvataggio)
  attesaSalvataggio = null
  if (!pronta || !$("a-auto").checked) return
  const r = chiamaSubito("analisi", "salva_auto")
  if (modo === "analisi") disegna(r.stato)
  else try { localStorage.setItem(LEGAME, JSON.stringify(r.stato.caricata || null)) } catch (e) {}
  // the game in the file is no longer the one opened: nothing written, and the page says so
  if (!r.ok && r.messaggio) avviso(r.messaggio)
}
$("a-auto").addEventListener("change", () => { if (stato && modo === "analisi") disegna(stato) })
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden" && attesaSalvataggio) { salvaAuto(); archivio.subito() }
})

// what cannot be undone asks first, as on the desktop (Del, Backspace)
const CONFERMA = {tronca: "Delete the moves after this position?",
                  togli_variante: "Delete this move and the moves after it?",
                  togli_linea: "Delete this variation?"}
function azioneConfermata(nome) {
  if (CONFERMA[nome] && !confirm(CONFERMA[nome])) return
  azione(nome)
}
document.querySelectorAll("button[data-a]").forEach(b => b.onclick = () => azioneConfermata(b.dataset.a))
$("b-studia").onclick = () => studiaComeApertura()
document.querySelectorAll("button[data-tasto]").forEach(b => b.onclick = () => tasto(b.dataset.tasto))

// In Play the arrows only look at the game: back is a view (the key Left takes back)
const VISTA_GIOCO = {inizio: "inizio", indietro: "guarda_indietro", avanti: "avanti", fine: "fine"}
function tasto(nome) {
  if (!pronta || !stato || !SU_BOARD[modo]) return
  if (nome === "gira" || modo === "analisi") return azione(nome)
  if (modo === "gioco" && VISTA_GIOCO[nome]) {
    const r = azione(VISTA_GIOCO[nome])
    if (r && r.stato) riprendiPartita(r.stato)
  }
}

$("commento").addEventListener("input", e => {
  if (!pronta) return
  const r = chiamaSubito("analisi", "commento", e.target.value)
  stato = r.stato
  if (document.activeElement !== $("pgn-testo")) $("pgn-testo").value = r.stato.pgn
  try { localStorage.setItem(MEMORIA, r.stato.pgn) } catch (e) {}
  programmaSalvataggio(r.stato)
})
$("commento").addEventListener("blur", () => pronta && modo === "analisi" && azione("stato"))

$("b-carica").onclick = () => azione("carica_pgn", $("pgn-testo").value)
$("b-file").onclick = () => $("file").click()
$("file").onchange = async e => {
  const f = e.target.files[0]
  if (!f || !pronta) return
  const testo = await f.text()
  $("pgn-testo").value = testo
  azione("carica_pgn", testo)
  e.target.value = ""
}
$("b-copia").onclick = async () => {
  try { await navigator.clipboard.writeText(stato.pgn) }
  catch (e) { $("pgn-testo").select(); document.execCommand("copy") }
  $("b-copia").textContent = "Copied"
  setTimeout(() => $("b-copia").textContent = "Copy", 1200)
}
function scaricaTesto(nome, testo) {
  const a = el("a", {href: URL.createObjectURL(new Blob([testo], {type: "application/x-chess-pgn"})), download: nome})
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
$("b-scarica").onclick = () => scaricaTesto("game.pgn", stato.pgn + "\n")
$("b-nuova").onclick = () => {
  if (stato && stato.token.length && !confirm("Start a new game? The current one is replaced.")) return
  azione("nuova")
}
// ---- the graphic editor of a position (U)
let editando = false
let armato = "wp"
const GLIFI = {wk: "♔", wq: "♕", wr: "♖", wb: "♗", wn: "♘", wp: "♙", bk: "♚", bq: "♛", br: "♜", bb: "♝", bn: "♞", bp: "♟"}

function disegnaEditor(e) {
  board.setPosition(e.fen, false)
  board.removeMarkers()
  board.removeArrows()
  $("ed-tratto").textContent = e.tratto === "w" ? "White to move" : "Black to move"
  document.querySelectorAll("[data-arrocco]").forEach(c => c.checked = e.arrocchi.includes(c.dataset.arrocco))
  if (document.activeElement !== $("ed-fen")) $("ed-fen").value = e.fen
  $("ed-errore").textContent = e.errore || ""
}
function ed(nome, ...argomenti) { disegnaEditor(chiamaSubito("analisi", nome, ...argomenti)) }

function apriEditor() {
  if (!pronta || modo !== "analisi" || editando) return
  editando = true
  if (pannello.acceso) accendiMotore()
  $("editor").hidden = false
  $("a-albero").hidden = true
  $("navigazione").hidden = $("seguenti").hidden = true
  avviso("")
  ed("editor_apri")
  $("editor").scrollIntoView({block: "nearest"})
}
function chiudiEditor() {
  editando = false
  $("editor").hidden = true
  $("a-albero").hidden = false
  $("navigazione").hidden = $("seguenti").hidden = false
  disegna(chiamaSubito("analisi", "stato").stato)
}
function applicaEditor() {
  const r = chiamaSubito("analisi", "editor_applica")
  if (!r.ok) {
    if (r.editor) disegnaEditor(r.editor); else $("ed-errore").textContent = r.messaggio
    return
  }
  chiudiEditor()
  disegna(r.stato)
}

;(() => {
  const box = $("ed-pezzi")
  const aggiungi = (chiave, testo, titolo) => box.append(el("button", {"data-pezzo": chiave, title: titolo,
    class: chiave === armato ? "armato" : null,
    onclick: () => { armato = chiave; box.querySelectorAll("button").forEach(b => b.classList.toggle("armato", b.dataset.pezzo === chiave)) }},
    el("span", {style: "font-size:30px;line-height:1"}, testo)))
  for (const c of "wb") {
    for (const p of "kqrbnp") aggiungi(c + p, GLIFI[c + p], (c === "w" ? "White " : "Black ") + {k: "king", q: "queen", r: "rook", b: "bishop", n: "knight", p: "pawn"}[p])
    box.append(el("span", {class: "stacco"}))
  }
  aggiungi("gomma", "⌫", "Eraser")
})()

// clicks on the board while editing: the board's own move input never sees them
function casellaDi(e) {
  const q = e.target.closest && e.target.closest("[data-square]")
  return q ? q.dataset.square : null
}
$("board").addEventListener("pointerdown", e => {
  if (!editando) return
  e.stopPropagation()
  e.preventDefault()
  const q = casellaDi(e)
  if (!q) return
  ed("editor_metti", q, e.button === 2 || armato === "gomma" ? null : armato)
}, true)
$("board").addEventListener("contextmenu", e => { if (editando) e.preventDefault() })

$("b-editor").onclick = apriEditor
$("ed-tratto").onclick = () => ed("editor_tratto")
$("ed-vuota").onclick = () => ed("editor_vuota")
$("ed-iniziale").onclick = () => ed("editor_iniziale")
$("ed-incolla").onclick = async () => {
  let testo = ""
  try { testo = await navigator.clipboard.readText() } catch (e) { testo = prompt("Paste the FEN") || "" }
  if (!testo.trim()) { $("ed-errore").textContent = "empty clipboard"; return }
  ed("editor_fen", testo)
}
$("ed-fen").addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); ed("editor_fen", e.target.value) } })
document.querySelectorAll("[data-arrocco]").forEach(c => c.onchange = () =>
  ed("editor_arrocchi", [...document.querySelectorAll("[data-arrocco]")].filter(x => x.checked).map(x => x.dataset.arrocco).join("")))
$("ed-applica").onclick = applicaEditor
$("ed-annulla").onclick = chiudiEditor

$("b-posiziona").onclick = () => {
  const r = chiamaSubito("analisi", "posiziona", $("a-fen").value.trim())
  if (r.ok) disegna(r.stato); else avviso(r.messaggio)
}
$("b-trova").onclick = () => azione("trova_fen", $("a-fen").value.trim())

// ---- PGN files of a folder (O) and save (S)
// the messages of the PGN files, next to their buttons
const avvisoPgn = testo => { $("a-pgn-messaggio").textContent = testo || "" }
function aggiornaNomiFile() {
  const nomi = chiamaSubito("archivio", "nomi_pgn", $("a-cartella").value)
  opzioni($("a-nomefile"), nomi, null, nomi.length ? null : "no files yet")
  $("a-nomefile").disabled = !nomi.length
  $("b-elenco").disabled = !nomi.length
  $("b-elenco").title = nomi.length ? "The games of the file (O)" : "No file in this folder yet: Upload… puts one here"
  $("s-file-nomi").innerHTML = ""
  nomi.forEach(n => $("s-file-nomi").append(el("option", {value: n})))
}
$("a-cartella").onchange = () => { aggiornaNomiFile(); $("a-partite").hidden = true; avvisoPgn("") }
$("b-carica-file").onclick = () => caricaIn($("a-cartella").value, ".pgn,text/plain", nomi => {
  aggiornaNomiFile()
  const primo = nomi[0].replace(/\.pgn$/i, "")
  if ([...$("a-nomefile").options].some(o => o.value === primo)) $("a-nomefile").value = primo
  avvisoPgn(`Uploaded into ${$("a-cartella").value}: ${nomi.join(", ")}`)
  aggiornaBenvenuto()
})

let paginaPartite = 0
function elencoPartite(da = 0) {
  const nome = $("a-nomefile").value
  if (!nome) { avvisoPgn("No file in this folder yet: Upload… puts one here"); return }
  avvisoPgn("")
  const r = chiamaSubito("analisi", "partite", $("a-cartella").value, nome, da, 20)
  paginaPartite = da
  const box = $("a-partite")
  box.innerHTML = ""
  box.hidden = false
  const tab = el("table", {}, el("tr", {}, el("th", {class: "n"}, "#"), el("th", {}, "White"), el("th", {}, "Black"),
                                     el("th", {}, "Result"), el("th", {}, "Date"), el("th", {class: "n"}, "Moves"),
                                     el("th", {}, "")))
  const apri = p => {
    const x = chiamaSubito("analisi", "apri", $("a-cartella").value, nome, p.i)
    if (x.ok) { disegna(x.stato); box.hidden = true }
    return x.ok
  }
  // a game with variations can be studied as an opening, right from the list
  r.partite.forEach(p => tab.append(el("tr", {class: "cliccabile", onclick: () => apri(p)},
      el("td", {class: "n"}, p.i + 1), el("td", {}, p.white), el("td", {}, p.black), el("td", {}, p.result),
      el("td", {}, p.date), el("td", {class: "n"}, p.mosse),
      el("td", {}, p.varianti ? el("button", {class: "studia", title: "This game has variations: study it in Study openings",
                                             onclick: ev => { ev.stopPropagation(); if (apri(p)) studiaComeApertura() }},
                                    "Study as opening") : ""))))
  box.append(tab)
  const nav = el("div", {class: "riga"},
    el("button", {disabled: da === 0, onclick: () => elencoPartite(Math.max(0, da - 20))}, "Previous"),
    el("span", {class: "nota"}, `${r.totale ? da + 1 : 0}–${Math.min(da + 20, r.totale)} of ${r.totale}`),
    el("button", {disabled: da + 20 >= r.totale, onclick: () => elencoPartite(da + 20)}, "Next"),
    el("button", {onclick: () => box.hidden = true}, "Close"))
  box.append(nav)
}
$("b-elenco").onclick = () => elencoPartite(0)

$("b-salva").onclick = () => {
  const box = $("a-salva")
  if (!box.hidden) { box.hidden = true; return }
  const h = chiamaSubito("analisi", "intestazioni")
  document.querySelectorAll("#a-salva [data-h]").forEach(i => i.value = h[i.dataset.h] || (i.tagName === "SELECT" ? "*" : ""))
  $("s-file").value = (stato.caricata && stato.caricata.cartella === $("a-cartella").value) ? stato.caricata.file : ($("a-nomefile").value || "")
  $("s-nuova").checked = false
  box.hidden = false
}
$("b-salva-ok").onclick = () => {
  const valori = {}
  document.querySelectorAll("#a-salva [data-h]").forEach(i => valori[i.dataset.h] = i.value.trim())
  const r = chiamaSubito("analisi", "salva_pgn", $("a-cartella").value, $("s-file").value, valori, !$("s-nuova").checked)
  if (r.ok) { disegna(r.stato); $("a-salva").hidden = true; aggiornaNomiFile(); $("a-nomefile").value = r.stato.caricata.file; aggiornaBenvenuto() }
  avvisoPgn(r.messaggio)
}

// ---- study tools: book, your games, Lichess, plans, ideas, gaps, coach, tactic
let infoAperta = null
function info(titolo, ...corpo) {
  $("a-info").hidden = false
  $("a-info-titolo").textContent = titolo
  const c = $("a-info-corpo")
  c.innerHTML = ""
  c.append(...corpo)
  // the text of a report (Lichess database, masters plans, gaps) copies, as the desktop's popups
  const testo = [...c.querySelectorAll("pre.testo, p:not(.nota), table")].map(x => x.innerText).join("\n\n").trim()
  if (testo) c.append(el("div", {class: "riga"}, el("button", {id: "a-info-copia", title: "Copy this text to the clipboard",
    onclick: () => copia(testo, "Copied to the clipboard")}, "Copy")))
}
function chiudiInfo() { infoAperta = null; $("a-info").hidden = true; frecceMotore = true }
// when Lichess refused the request: the way to sign in, right there
const bottoneAccedi = r => r.accedi
  ? el("div", {class: "riga"}, el("button", {class: "primario", id: "a-accedi", onclick: () => accediLichess()}, "Sign in with Lichess"))
  : ""

function aggiornaInfo() {
  if (infoAperta === "libro") {
    const r = chiamaSubito("analisi", "libro")
    if (r.mosse === null) {
      // no book open: use one already uploaded, or upload one, right here
      const usa = nome => { chiamaSubito("archivio", "imposta", {book: nome}); aggiornaInfo() }
      const scelta = r.libri.length ? el("select", {}, ...r.libri.map(n => el("option", {value: n}, n))) : null
      return info("Opening book",
        el("p", {class: "nota"}, r.libri.length ? "No book chosen yet: use one of your books, or upload another."
                                                : "No opening book yet: upload a Polyglot book (.bin) from your computer."),
        el("div", {class: "riga"}, scelta,
           scelta ? el("button", {class: "primario", onclick: () => usa(scelta.value)}, "Use this book") : null,
           el("button", {class: scelta ? null : "primario", onclick: () => caricaIn("books", ".bin", nomi => { usa(nomi[0]); aggiornaBenvenuto() })},
              "Upload a book (.bin)…")))
    }
    if (!r.mosse.length) return info(`Book: ${r.libro}`, el("p", {class: "nota"}, "Out of book."))
    const tab = el("table", {}, el("tr", {}, el("th", {}, "Move"), el("th", {class: "n"}, "Weight"), el("th", {class: "n"}, "Share")))
    r.mosse.forEach(m => tab.append(el("tr", {}, el("td", {}, m.san), el("td", {class: "n"}, m.peso), el("td", {class: "n"}, m.quota + "%"))))
    info(`Book: ${r.libro}`, tab)
  } else if (infoAperta === "statistiche") {
    const r = chiamaSubito("analisi", "statistiche")
    if (!r.pronte) return info("Your games", el("p", {class: "nota"}, r.righe.join(" — ")),
                               r.manca === "partite" ? azioniPartite(() => { infoAperta = "statistiche"; aggiornaInfo() })
                                                     : el("button", {onclick: () => strumento("indicizza")}, "Index your games now"))
    const pct = (x, n) => n ? Math.round(100 * x / n) + "%" : "–"
    const tab = el("table", {}, el("tr", {}, el("th", {}, "Move"), el("th", {class: "n"}, "Games"), el("th", {class: "n"}, "White wins"),
                                       el("th", {class: "n"}, "Draws"), el("th", {class: "n"}, "Black wins")))
    r.mosse.forEach(m => tab.append(el("tr", {}, el("td", {}, m.san), el("td", {class: "n"}, m.n), el("td", {class: "n"}, pct(m.w, m.n)),
                                         el("td", {class: "n"}, pct(m.d, m.n)), el("td", {class: "n"}, pct(m.l, m.n)))))
    info(`Your games (${r.db})`, el("p", {}, `${r.totale} games reach this position: White ${pct(r.w, r.totale)}, draws ${pct(r.d, r.totale)}, Black ${pct(r.l, r.totale)}`),
         r.mosse.length ? tab : el("p", {class: "nota"}, "No continuation in your games."))
  } else if (infoAperta === "idee") {
    const r = chiamaSubito("analisi", "idee")
    const pw = el("input", {value: r.plans_white, style: "flex:1"}), pb = el("input", {value: r.plans_black, style: "flex:1"})
    info(`Ideas: ${r.struttura}`,
         r.maestri ? el("p", {class: "nota"}, r.maestri) : "",
         el("div", {class: "campi"}, el("label", {class: "lungo"}, "White plans", pw), el("label", {class: "lungo"}, "Black plans", pb)),
         el("p", {class: "nota"}, "Separate the plans with /"),
         el("div", {class: "riga"}, el("button", {class: "primario", onclick: () => {
           chiamaSubito("analisi", "salva_idee", pw.value, pb.value); avviso("Ideas saved for this structure"); aggiornaInfo()
         }}, "Save ideas"),
           // the whole report of the masters saved by G, as the desktop's "View masters report"
           r.notes ? el("button", {id: "a-rapporto", onclick: () => finestra("Masters report", r.notes)}, "View masters report") : null),
         r.righe && r.righe.length ? el("pre", {class: "testo"}, r.righe.join("\n")) : "")
  }
}

async function strumento(nome) {
  if (!pronta || modo !== "analisi") return
  if (infoAperta === nome && ["libro", "statistiche", "idee"].includes(nome)) { chiudiInfo(); return }
  if (["libro", "statistiche", "idee"].includes(nome)) { infoAperta = nome; aggiornaInfo(); return }
  if (nome === "indicizza") {
    const r = await lavoro("Indexing your games…", () => chiama("analisi", "indicizza"))
    if (r) { avviso(r.messaggio); infoAperta = "statistiche"; aggiornaInfo() }
    return
  }
  if (nome === "db_lichess") {
    const r = await lavoro("Asking the Lichess database…", () => chiama("analisi", "db_lichess"))
    if (r) { infoAperta = nome; info("Lichess database", el("pre", {class: "testo"}, r.testo), bottoneAccedi(r)) }
    return
  }
  if (nome === "piani") {
    const r = await lavoro("Asking the Lichess masters…", () => chiama("analisi", "piani"))
    if (!r) return
    infoAperta = nome
    const bottoni = []
    for (let i = 1; i <= r.piani; i++) bottoni.push(el("button", {onclick: () => frecce(i)}, `Plan ${i}`))
    if (r.piani) bottoni.push(el("button", {onclick: () => frecce(0)}, "No arrows"))
    if (r.da_aggiornare) bottoni.push(el("button", {onclick: () => { chiamaSubito("analisi", "aggiorna_idee_da_maestri"); avviso("Your ideas were updated from the masters") }}, "Update my ideas from masters"))
    info("Masters plans", el("pre", {class: "testo"}, r.testo + (r.salvato ? "\n\n(saved to your ideas for this structure)" : "")),
         el("div", {class: "riga"}, ...bottoni), bottoneAccedi(r))
    return
  }
  if (nome === "lacune") {
    const r = await lavoro("Looking for gaps in this repertoire…", () => chiama("analisi", "lacune", infoAperta !== "lacune"))
    if (!r) return
    if (r.manca === "partite") {
      infoAperta = null
      info("Repertoire gaps", el("p", {class: "nota"}, r.messaggio), azioniPartite(() => strumento("lacune")))
      return
    }
    infoAperta = "lacune"
    if (r.stato) disegna(r.stato)
    info("Repertoire gaps", el("p", {}, r.messaggio),
         el("div", {class: "riga"}, el("button", {onclick: () => strumento("lacune")}, "Next gap (X)"),
            el("button", {onclick: async () => { infoAperta = null; await strumento("lacune") }}, "Search again")),
         bottoneAccedi(r))
    return
  }
  if (nome === "coach") {
    const r = await lavoro("The coach is looking at the move…", () => chiama("analisi", "coach"))
    if (r) finestra(r.titolo, r.testo)
    return
  }
  if (nome === "tattica") {
    const a = chiamaSubito("analisi", "tattica_anteprima")
    if (!a) { avviso("Save as tactic: first play, or go to, the right move of the position"); return }
    const basi = chiamaSubito("archivio", "basi").map(b => b.nome)
    const sel = el("input", {list: "tattica-basi", value: preferenze().tattica || (basi.length ? "" : "tactics")})
    const lista = el("datalist", {id: "tattica-basi"}, ...basi.map(b => el("option", {value: b})))
    finestra("Save as tactic", el("div", {},
      el("p", {}, `The position before ${a.san}, with ${a.san} as the right move, goes into a learning base.`),
      el("div", {class: "campi"}, el("label", {}, "Base", sel), lista),
      el("p", {class: "nota"}, basi.length ? "Choose one of your bases, or write a new name to create it."
                                           : "You have no learning base yet: this name creates it. Solve positions then trains you on it.")),
      [["Save", () => { ricorda("tattica", sel.value); const r = chiamaSubito("analisi", "tattica", sel.value); avviso(r.messaggio); aggiornaBenvenuto() }]])
  }
}
document.querySelectorAll("button[data-strumento]").forEach(b => b.onclick = () => strumento(b.dataset.strumento))

function frecce(n) {
  board.removeArrows()
  frecceMotore = n === 0
  for (const [da, a, bianco] of chiamaSubito("analisi", "frecce_piano", n))
    board.addArrow(bianco ? ARROW_TYPE.success : ARROW_TYPE.danger, da, a)
}

// first visit: while the browser holds nothing of the user's, the way to get it
function aggiornaBenvenuto() { $("a-benvenuto").hidden = !chiamaSubito("archivio", "vuoto") }
$("a-benvenuto-partite").onclick = () => scaricaMiePartite()
$("a-benvenuto-file").onclick = () => scegliModo("file")
APRI.analisi = () => { aggiornaNomiFile(); aggiornaBenvenuto() }

// ================================================================== play
// ELO MAX: full strength, the slider does not count
function forzaElo() {
  $("g-elo").disabled = $("g-max").checked
  $("g-elo-v").textContent = $("g-max").checked ? "MAX" : $("g-elo").value
}
$("g-elo").oninput = forzaElo
$("g-max").addEventListener("change", forzaElo)
APRI.gioco = () => {
  const repertori = chiamaSubito("archivio", "nomi_pgn", "openings")
  opzioni($("g-apertura"), repertori, null, repertori.length ? "None (engine only)" : "None: no repertoires yet")
  $("g-apertura-nota").textContent = repertori.length ? ""
    : "Repertoires are PGN files of your openings: upload them in Analysis (Folder: openings) or in Files & bases."
  // the opening book (.bin): only when one is open
  const imp = chiamaSubito("archivio", "impostazioni")
  const libro = chiamaSubito("analisi", "libro").mosse !== null
  $("g-libro").disabled = !libro
  $("g-libro").checked = libro && !!imp.engine_usebook
  $("g-libro-testo").textContent = libro ? `the engine also uses your opening book (${imp.book})`
                                         : "the engine also uses your opening book (none yet: Book in Analysis)"
  forzaElo()
}
$("g-libro").onchange = () => chiamaSubito("archivio", "imposta", {engine_usebook: $("g-libro").checked})

function statoPartita(s, pensa = false) {
  const box = $("g-stato")
  if (s.risultato) { box.textContent = s.risultato; box.className = "fine" }
  else if (pensa || !s.umano) { box.textContent = "The computer is thinking…"; box.className = "" }
  else { box.textContent = "Your move"; box.className = "turno" }
}
DISEGNA.gioco = s => {
  $("g-partita").hidden = false
  const forza = s.elo ? `ELO ${s.elo}` : "ELO MAX"
  $("g-titolo").textContent = `You play ${s.colore === "w" ? "White" : "Black"} · ${forza}` + (s.apertura ? ` · repertoire ${s.apertura}` : "")
  statoPartita(s)
  if (!s.alla_fine) { $("g-stato").textContent = "Looking back at the game"; $("g-stato").className = "" }
  $("g-indietro").disabled = s.abbandonata || !s.mosse_tue
  $("g-abbandona").disabled = s.finita
  $("g-coach").disabled = s.radice
  $("g-indietro-vista").hidden = s.alla_fine
  // the moves played: one line (a take back removes what it takes back); a click looks at that position
  const box = $("g-mosse")
  box.innerHTML = ""
  let dentro = 0
  for (const t of s.token) {
    if (t.t === "(") dentro++
    else if (t.t === ")") dentro--
    else if (t.t === "m" && !dentro) {
      if (t.num) box.append(el("span", {class: "num"}, t.num))
      box.append(el("span", {class: "m" + (t.cur ? " cur" : ""), onclick: () => {
        const r = azione("vai", t.id); if (r && r.stato) riprendiPartita(r.stato) }}, t.san), " ")
    }
  }
}
// back at the end of the game with the computer to move (it was left waiting while you looked back)
function riprendiPartita(s) {
  if (modo === "gioco" && s.alla_fine && !s.umano && !s.finita && !occupato) dopoMossa({ok: true, stato: s})
}
DOPO.gioco = async r => {
  if (!r.ok) return
  statoPartita(r.stato, !r.stato.finita)
  await pausa(150)
  const x = await chiama("gioco", "risposta")
  disegna(x.stato)
}
$("g-via").onclick = async () => {
  if (chiamaSubito("gioco", "in_corso") && !confirm("Start a new game? The current one is lost.")) return
  const r = chiamaSubito("gioco", "inizia", $("g-colore").value, Number($("g-elo").value), $("g-max").checked, $("g-apertura").value || null)
  disegna(r.stato)
  await dopoMossa({ok: true, stato: r.stato})
}
$("g-indietro").onclick = () => azione("indietro")
$("g-fine").onclick = () => tasto("fine")
$("g-da-qui").onclick = () => {
  if (!confirm("Play from this position? The moves after it are dropped.")) return
  const r = azione("da_qui")
  if (r && r.stato) riprendiPartita(r.stato)
}
$("g-coach").onclick = async () => {
  if (!stato || modo !== "gioco") return
  const r = await lavoro("The coach is looking at the move…", () => chiama("gioco", "coach"))
  if (r) finestra(r.titolo, r.testo)
}
$("g-salva").onclick = () => {
  if (!stato || modo !== "gioco") return
  const nomi = chiamaSubito("archivio", "nomi_pgn", "pgn")
  const nome = el("input", {id: "g-salva-nome", list: "g-salva-nomi", value: preferenze().partite_salvate || "my_games_vs_computer"})
  finestra("Save the game", el("div", {},
    el("p", {}, "The game, as it is now, is added to a file of the folder pgn."),
    el("div", {class: "campi"}, el("label", {}, "File", nome)),
    el("datalist", {id: "g-salva-nomi"}, ...nomi.map(n => el("option", {value: n})))),
    [["Save", () => {
      ricorda("partite_salvate", nome.value)
      const r = chiamaSubito("gioco", "salva", nome.value)
      avviso(r.messaggio, r.ok ? "giusto" : "pieno")
    }]])
}
$("g-abbandona").onclick = () => {
  if (confirm("Resign this game? The computer wins.")) azione("abbandona")
}
$("g-analizza").onclick = () => {
  const testo = chiamaSubito("gioco", "pgn")
  scegliModo("analisi")
  azione("carica_pgn", testo)
}

// ================================================================== solve positions
function basiDaRipassare() {
  const basi = chiamaSubito("archivio", "basi")
  opzioni($("p-base"), basi.map(b => [b.nome, `${b.nome} (${b.da_ripassare} to review)`]), null,
          basi.length ? null : "no learning bases yet")
  $("p-base").disabled = $("p-via").disabled = !basi.length
  $("p-benvenuto").hidden = basi.length > 0
}
APRI.posizioni = () => {
  basiDaRipassare()
  sessioneVisibile()
  const imp = chiamaSubito("archivio", "impostazioni")
  $("p-volte").textContent = imp.correctsToSolve
}
// the ways to a learning base, from the first-visit panel
const VERSO_LE_BASI = {analisi: "Go to a position, then press K to save its right move into a learning base",
                       aperture: "Your mistakes here go into the base openings_<file>",
                       migliora: "Improve downloads your games and builds bases from your mistakes",
                       file: "Create a base, then fill it from your games with Update learning base",
                       catalogo: "Choose Tactics, then Add a set: it becomes a learning base"}
document.querySelectorAll("#p-benvenuto [data-vai]").forEach(b => b.onclick = () => {
  if (b.dataset.vai === "catalogo") $("k-genere").value = "tactics"
  scegliModo(b.dataset.vai)
  avviso(VERSO_LE_BASI[b.dataset.vai], "")
})
// what to do now; the verdict is the message under the board
function statoPosizione(s) {
  const [testo, classe] = {
    introduzione: ["The game is replayed up to the position…", ""],
    risolvi: [`${s.tocca} to move: ${s.svelata ? "play the solution" : "find the best move"}`, "turno"],
    continua: ["Next (N) when you are ready", ""],
    fine: ["Session complete: Start again for a new one with the same choices", "fine"],
  }[s.fase] || ["", ""]
  $("p-stato").textContent = testo
  $("p-stato").className = classe
}
DISEGNA.posizioni = s => {
  $("p-sessione").hidden = false
  const fine = s.fase === "fine"
  $("p-intestazione").textContent = fine ? "" : s.intestazione
  statoPosizione(s)
  $("p-conti").textContent = fine ? "" :
    `${s.base}: ${s.restanti} not seen yet · ${s.in_ripasso} to see again · ${s.risolte} right, ${s.sbagliate} wrong`
  $("p-soluzione").disabled = s.fase !== "risolvi" || s.svelata
  $("p-altre").disabled = s.fase !== "continua"
  $("p-prossima").disabled = s.fase === "risolvi" || s.fase === "introduzione"
  $("p-prossima").textContent = fine ? "Start again" : "Next"
  $("p-prossima").title = fine ? "A new session with the same choices" : "Next position (N)"
  motoreSpento(s.fase === "risolvi" || s.fase === "introduzione")
  if (fine) basiDaRipassare()
}
async function introduzione(s) {
  while (s && s.fase === "introduzione") {
    await attesa(600)
    if (modo !== "posizioni") return
    s = chiamaSubito("posizioni", "passo_introduzione").stato
    disegna(s)
  }
}
async function continuazione() {
  while (modo === "posizioni") {
    const r = await chiama("posizioni", "continua")
    disegna(r.stato)
    if (!r.altre) break
    await attesa(500)
  }
}
DOPO.posizioni = async r => {
  if (r.esito === "giusta") { await pausa(400); await continuazione() }
  else if (r.esito === "sbagliata") { await pausa(1000); disegna(chiamaSubito("posizioni", "ritira").stato) }
}
// the session panel only with a session (Start that finds nothing closes the old one)
function sessioneVisibile() {
  const attiva = chiamaSubito("posizioni", "stato").stato.attiva !== false
  $("p-sessione").hidden = !attiva
  if (!attiva) { stato = null; motoreSpento(false) }
  return attiva
}
async function nuovaPosizione(r) {
  if (!r.ok) { avviso(r.messaggio); sessioneVisibile(); return }
  disegna(r.stato)
  occupato = true
  try { await introduzione(r.stato) } finally { occupato = false }
}
$("p-via").onclick = () => nuovaPosizione(chiamaSubito("posizioni", "inizia", $("p-base").value, $("p-eco").value,
                                                       $("p-ordine").value, $("p-intro").value, Number($("p-mosse").value)))
$("p-prossima").onclick = () => {
  if (stato && stato.fase === "fine") $("p-via").onclick()
  else if (stato) nuovaPosizione(chiamaSubito("posizioni", "prossima"))
}
$("p-soluzione").onclick = () => azione("soluzione")
$("p-altre").onclick = async () => {
  azione("altre_mosse")
  occupato = true
  try { await continuazione() } finally { occupato = false }
}

// ================================================================== the site's services
// BrainMaster and the catalog are the site's (web/sito.json): the user does not choose them
async function serviziDelSito() {
  try {
    const r = await fetch("sito.json", {cache: "no-cache"})
    if (!r.ok) return
    const sito = await r.json()
    chiamaSubito("lezioni", "predefinito", sito.brainmaster || "")
    chiamaSubito("catalogo_sito", "predefinito", sito.catalogo || "")
  } catch (e) { /* no site file: no BrainMaster, no catalog */ }
}

// ================================================================== catalog
// The sets shared by everyone (web/py/catalogo_sito.py, the service in catalogo/).
const GENERE = {openings: "Openings", tactics: "Tactics", endgames: "Endgames"}
const LIVELLO = {beginner: "Beginner", intermediate: "Intermediate", advanced: "Advanced"}
const ELEMENTI = {openings: ["move", "moves"], tactics: ["position", "positions"], endgames: ["position", "positions"]}
const SCHERMATA = {aperture: "Study openings", posizioni: "Solve positions", finali: "Endgames"}
const STATO_PROPOSTA = {pending: "waiting for an administrator", approved: "in the catalog", rejected: "rejected",
                        removed: "removed from the catalog"}
const conta = (n, uno, tanti) => `${n} ${n === 1 ? uno : tanti}`

// a set taken from the catalog, opened in its screen
function apriPreso(schermata, nome) {
  scegliModo(schermata)
  if (schermata === "aperture") repertori(nome)
  else if (schermata === "finali") fileDiFinali(nome)
  else if (schermata === "posizioni") $("p-base").value = nome
}

function filtriCatalogo() {
  return {genere: $("k-genere").value, livello: $("k-livello").value, tema: $("k-tema").value.trim(),
          eco: $("k-eco").value.trim(), testo: $("k-testo").value.trim(), ordine: $("k-ordine").value}
}

let ricercaCatalogo = 0         // only the last search is drawn
async function cercaNelCatalogo() {
  const sv = chiamaSubito("catalogo_sito", "servizio")
  $("k-benvenuto").hidden = !!sv.indirizzo
  $("k-sfoglia").hidden = $("k-proponi").hidden = !sv.indirizzo
  if (!sv.indirizzo) return
  const f = filtriCatalogo()
  const n = ++ricercaCatalogo
  $("k-stato").textContent = "Asking the catalog…"
  const r = await chiama("catalogo_sito", "elenco", f.genere, f.livello, f.tema, f.eco, f.testo, f.ordine)
  if (n !== ricercaCatalogo) return
  const box = $("k-elenco")
  box.innerHTML = ""
  if (!r.ok) { $("k-stato").textContent = r.messaggio; return }
  const filtrato = f.genere || f.livello || f.tema || f.eco || f.testo
  $("k-stato").textContent = r.insiemi.length ? conta(r.insiemi.length, "set", "sets")
    : filtrato ? "No set matches the search: change it, or choose Everything"
    : "The catalog is still empty: propose the first set, below"
  if (!r.insiemi.length) return
  box.append(el("table", {id: "k-tabella"},
    el("tr", {}, el("th", {}, "Set"), el("th", {}, "What"), el("th", {}, "Level"), el("th", {class: "n"}, "Size"),
       el("th", {}, "Author"), el("th", {class: "n", title: "How many times it was added"}, "Taken"), el("th", {}, "")),
    r.insiemi.map(s => el("tr", {"data-id": s.id},
      el("td", {}, el("b", {}, s.title),
         s.description ? el("div", {class: "nota"}, s.description) : null,
         el("div", {class: "nota"}, [s.themes.length ? `Themes: ${s.themes.join(", ")}` : "",
                                     s.eco.length ? `ECO ${s.eco.join(", ")}` : "",
                                     `Origin: ${s.origin}`].filter(Boolean).join(" · "))),
      el("td", {}, GENERE[s.genre]), el("td", {}, LIVELLO[s.level]),
      el("td", {class: "n"}, conta(s.elements, ...ELEMENTI[s.genre])),
      el("td", {}, s.author), el("td", {class: "n"}, String(s.downloads)),
      el("td", {}, el("div", {class: "riga"},
        s.preso ? el("button", {title: `In this browser it is ${s.preso}`, onclick: () => apriPreso(s.schermata, s.preso)},
                     "Open")
                : el("button", {class: "primario", onclick: () => aggiungiDalCatalogo(s)}, "Add"),
        el("button", {class: "segnala", title: "A wrong answer, or material that should not be here",
                      onclick: () => segnalaInsieme(s)},
           "Report")))))))
}

async function aggiungiDalCatalogo(s) {
  const r = await lavoro(`Adding ${s.title}…`, () => chiama("catalogo_sito", "aggiungi", s.id))
  if (!r) return
  if (!r.ok) { finestra("Catalog", r.messaggio); return }
  finestra("Catalog", r.messaggio, [[`Open in ${SCHERMATA[r.schermata]}`, () => apriPreso(r.schermata, r.nome)]])
  cercaNelCatalogo()
}

function segnalaInsieme(s) {
  const tipo = el("select", {id: "k-s-tipo"},
    el("option", {value: "mistake"}, "A wrong answer or a mistake"),
    el("option", {value: "rights"}, "It is copied: a problem of rights"),
    el("option", {value: "other"}, "Something else"))
  const testo = el("textarea", {id: "k-s-testo", rows: 4, maxlength: 2000,
                                placeholder: "What is wrong: the position, the move, or where it was copied from"})
  const contatto = el("input", {id: "k-s-contatto", maxlength: 200, placeholder: "optional: an e-mail, to be answered"})
  finestra(`Report: ${s.title}`, el("div", {},
    el("div", {class: "campi"}, el("label", {}, "What ", tipo)), testo,
    el("div", {class: "campi"}, el("label", {class: "lungo"}, "Contact ", contatto))),
    [["Send", async () => {
      const r = await chiama("catalogo_sito", "segnala", s.id, tipo.value, testo.value.trim(), contatto.value.trim())
      avviso(r.messaggio, r.ok ? "giusto" : "pieno")
    }]])
}

function sorgentiProposta() {
  const g = $("k-p-genere").value
  const nomi = chiamaSubito("catalogo_sito", "sorgenti", g)
  opzioni($("k-p-sorgente"), nomi, null, nomi.length ? null
          : {openings: "no repertoires yet", tactics: "no learning bases yet", endgames: "no endgame files yet"}[g])
  $("k-p-sorgente").disabled = !nomi.length
  if (!$("k-p-titolo").value.trim()) $("k-p-titolo").value = $("k-p-sorgente").value
}

async function mieProposte() {
  const r = await chiama("catalogo_sito", "mie")
  const chi = $("k-chi"), modulo = $("k-modulo"), elenco = $("k-mie")
  elenco.innerHTML = ""
  $("k-entra").hidden = r.entrato && r.ok
  if (!r.entrato) {
    $("k-amministra").hidden = true
    chi.textContent = "Sign in with Lichess to propose a set: your Lichess name is shown as its author."
    modulo.hidden = true
    elenco.textContent = "Sign in to see them."
    return
  }
  $("k-amministra").hidden = !(r.ok && r.admin)
  if (!r.ok) { chi.textContent = r.messaggio; modulo.hidden = true; return }
  if (r.admin) { amministra(); segnalazioniAdmin() }
  chi.textContent = `Signed in with Lichess as ${r.utente}` + (r.admin ? " · administrator of the catalog" : "")
  modulo.hidden = !!r.bloccato
  if (r.bloccato) chi.textContent += ` · your account cannot propose sets${r.motivo ? ": " + r.motivo : ""}`
  if (!r.proposte.length) { elenco.textContent = "None yet."; return }
  elenco.append(el("table", {id: "k-mie-tabella"},
    el("tr", {}, el("th", {}, "Set"), el("th", {}, "What"), el("th", {}, "Proposed"), el("th", {}, "State")),
    r.proposte.map(p => el("tr", {"data-id": p.id},
      el("td", {}, p.title), el("td", {}, GENERE[p.genre]), el("td", {}, p.created.slice(0, 10)),
      el("td", {class: p.state === "approved" ? "esito-ok" : p.state === "pending" ? "" : "esito-ko"},
         STATO_PROPOSTA[p.state] + (p.reason ? `: ${p.reason}` : ""))))))
}

// ---- administrators: decide the proposals, the reports, the accounts
const TIPO_SEGNALAZIONE = {mistake: "a mistake", rights: "rights", other: "other"}
const NESSUNO = {pending: "No set waiting.", approved: "No set in the catalog.", rejected: "No set rejected.",
                 removed: "No set removed."}

// a short text asked in the dialog (a reason, an outcome), then fn(text)
function chiediTesto(titolo, etichetta, azione, fn, segnaposto = "") {
  const campo = el("input", {id: "k-a-testo", maxlength: 500, placeholder: segnaposto})
  finestra(titolo, el("div", {class: "campi"}, el("label", {class: "lungo"}, etichetta + " ", campo)),
           [[azione, () => fn(campo.value.trim())]])
  campo.focus()
}

async function amministra() {
  const stato_ = $("k-a-stato").value
  const r = await chiama("catalogo_sito", "insiemi_da_decidere", stato_)
  const box = $("k-a-insiemi")
  box.innerHTML = ""
  if (!r.ok) { box.textContent = r.messaggio; return }
  if (!r.sets.length) { box.textContent = NESSUNO[stato_]; return }
  box.append(el("table", {id: "k-a-tabella"},
    el("tr", {}, el("th", {}, "Set"), el("th", {}, "Author"), el("th", {}, "")),
    r.sets.map(s => el("tr", {"data-id": s.id},
      el("td", {}, el("b", {}, s.title), ` · ${GENERE[s.genre]} · ${LIVELLO[s.level]} · ${conta(s.elements, ...ELEMENTI[s.genre])}`,
         s.description ? el("div", {class: "nota"}, s.description) : null,
         el("div", {class: "nota"}, `Origin, as declared: ${s.origin}`),
         el("ul", {class: "segnali nota"}, s.segnali.map(x => el("li", {}, x))),
         s.reason ? el("div", {class: "nota"}, `Reason: ${s.reason}`) : null),
      el("td", {}, s.author, el("div", {class: "nota"}, `proposed ${s.created.slice(0, 10)}`)),
      el("td", {}, el("div", {class: "riga"},
        el("button", {class: "guarda", onclick: () => guardaInsieme(s.id, s.title, s.format)}, "Look"),
        s.state === "pending" ? [
          el("button", {class: "primario approva", onclick: () => decidiInsieme(s.id, "approve", "")}, "Approve"),
          el("button", {class: "rifiuta", onclick: () => chiediTesto(`Reject: ${s.title}`, "Reason", "Reject",
            m => decidiInsieme(s.id, "reject", m), "said to the author")}, "Reject…"),
          el("button", {class: "blocca", title: "The author cannot propose any more", onclick: () => chiediTesto(
            `Block ${s.author}`, "Reason", "Block", m => bloccaAccount(s.author_id, m, true),
            "said to the account when it tries to propose")}, "Block the author…")] : null,
        s.state === "approved" ? el("button", {class: "togli", onclick: () => chiediTesto(`Remove: ${s.title}`, "Reason",
          "Remove", m => decidiInsieme(s.id, "remove", m), "said to the author")}, "Remove…") : null))))))
}

async function guardaInsieme(id, titolo, formato) {
  const r = await chiama("catalogo_sito", "contenuto", id)
  if (!r.ok) { finestra(titolo, r.messaggio); return }
  finestra(titolo, r.testo, formato === "pgn" ? [["Open in Analysis", () => {
    chiamaSubito("analisi", "carica_pgn", r.content)
    scegliModo("analisi")
  }]] : [])
}

async function decidiInsieme(id, azione, motivo) {
  const r = await chiama("catalogo_sito", "decidi", id, azione, motivo)
  avviso(r.messaggio, r.ok ? "giusto" : "pieno")
  amministra()
  segnalazioniAdmin()
  cercaNelCatalogo()
}

async function bloccaAccount(account, motivo, blocca) {
  const r = await chiama("catalogo_sito", "blocca", account, motivo, blocca)
  avviso(r.messaggio, r.ok ? "giusto" : "pieno")
  if (r.ok) amministra()
}

async function segnalazioniAdmin() {
  const r = await chiama("catalogo_sito", "segnalazioni", $("k-a-segn-stato").value)
  const box = $("k-a-segnalazioni")
  box.innerHTML = ""
  if (!r.ok) { box.textContent = r.messaggio; return }
  if (!r.reports.length) { box.textContent = "No reports."; return }
  box.append(el("table", {id: "k-a-segn-tabella"},
    el("tr", {}, el("th", {}, "Set"), el("th", {}, "Report"), el("th", {}, "")),
    r.reports.map(x => el("tr", {"data-id": x.id},
      el("td", {}, el("b", {}, x.set_title), el("div", {class: "nota"},
        `${STATO_PROPOSTA[x.set_state]} · ${conta(x.reports_on_set, "report", "reports")} on this set`)),
      el("td", {}, `${TIPO_SEGNALAZIONE[x.type]}: ${x.text}`,
         el("div", {class: "nota"}, [x.author ? `from ${x.author}` : "from someone not signed in",
                                     x.contact ? `contact: ${x.contact}` : "", x.created.slice(0, 10)].filter(Boolean).join(" · ")),
         x.state === "closed" ? el("div", {class: "nota"}, `Closed: ${x.outcome}`) : null),
      el("td", {}, el("div", {class: "riga"},
        el("button", {class: "guarda", onclick: () => guardaInsieme(x.set, x.set_title, null)}, "Look"),
        x.state === "open" && x.set_state === "approved" ? el("button", {class: "togli", onclick: () => chiediTesto(
          `Remove: ${x.set_title}`, "Reason", "Remove", m => decidiInsieme(x.set, "remove", m), "said to the author")},
          "Remove the set…") : null,
        x.state === "open" ? el("button", {class: "chiudi", onclick: () => chiediTesto("Close the report", "Outcome",
          "Close", async m => {
            const c = await chiama("catalogo_sito", "chiudi_segnalazione", x.id, m)
            avviso(c.messaggio, c.ok ? "giusto" : "pieno")
            segnalazioniAdmin()
          }, "what was done")}, "Close…") : null))))))
}

async function registroAdmin() {
  const r = await chiama("catalogo_sito", "registro")
  const box = $("k-a-righe")
  box.innerHTML = ""
  if (!r.ok) { box.textContent = r.messaggio; return }
  box.append(el("table", {}, r.log.map(x => el("tr", {},
    el("td", {}, x.quando.replace("T", " ").replace("Z", "")), el("td", {}, x.chi), el("td", {}, x.azione),
    el("td", {}, x.insieme ? `set ${x.insieme}` : ""), el("td", {}, x.nota)))))
}

$("k-a-stato").onchange = amministra
$("k-a-segn-stato").onchange = segnalazioniAdmin
$("k-a-registro").addEventListener("toggle", () => { if ($("k-a-registro").open) registroAdmin() })
$("k-a-blocca").onclick = () => bloccaAccount($("k-a-account").value, $("k-a-motivo").value.trim(), true)
$("k-a-sblocca").onclick = () => bloccaAccount($("k-a-account").value, "", false)

APRI.catalogo = () => {
  cercaNelCatalogo()
  if (chiamaSubito("catalogo_sito", "servizio").indirizzo) { sorgentiProposta(); mieProposte() }
}
ricordaCampi("k-genere", "k-livello", "k-ordine", "k-p-genere", "k-p-livello")
for (const id of ["k-genere", "k-livello", "k-ordine"]) $(id).addEventListener("change", cercaNelCatalogo)
for (const id of ["k-tema", "k-eco", "k-testo"])
  $(id).addEventListener("keydown", e => { if (e.key === "Enter") cercaNelCatalogo() })
$("k-cerca").onclick = cercaNelCatalogo
$("k-entra").onclick = () => accediLichess()
$("k-p-genere").onchange = () => { $("k-p-titolo").value = ""; sorgentiProposta() }
$("k-p-sorgente").onchange = () => { $("k-p-titolo").value = $("k-p-sorgente").value }
$("k-p-invia").onclick = async () => {
  if (!$("k-p-sorgente").value) { avviso("Choose what to propose"); return }
  if (!$("k-p-dichiaro").checked) {
    avviso("Tick the declaration: the material is yours or free to use")
    evidenzia($("k-p-dichiaro"))
    return
  }
  const r = await lavoro("Sending the proposal…", () => chiama("catalogo_sito", "proponi",
    $("k-p-genere").value, $("k-p-sorgente").value, $("k-p-titolo").value.trim(), $("k-p-descrizione").value.trim(),
    $("k-p-livello").value, $("k-p-temi").value, $("k-p-eco").value, $("k-p-origine").value.trim(), true))
  if (!r) return
  finestra("Propose a set", r.messaggio)
  if (r.ok) {
    for (const id of ["k-p-titolo", "k-p-descrizione", "k-p-temi", "k-p-eco", "k-p-origine"]) $(id).value = ""
    $("k-p-dichiaro").checked = false
    sorgentiProposta()
  }
  mieProposte()
}
$("o-catalogo").onclick = () => { $("k-genere").value = "openings"; scegliModo("catalogo") }
$("f-proponi").onclick = () => { scegliModo("catalogo"); evidenzia($("k-proponi")) }
$("e-catalogo").onclick = () => { $("k-genere").value = "endgames"; scegliModo("catalogo") }

// ================================================================== BrainMaster lessons
// The rules are those of the desktop (web/py/lezioni.py); the page only waits
// for the service, which can take a moment.
async function aggiornaCorsi() {
  opzioni($("l-base"), chiamaSubito("lezioni", "basi_con_lezioni"))
  const sv = chiamaSubito("lezioni", "servizio")
  $("l-amministra").hidden = !sv.admin
  $("l-amministra-nota").hidden = sv.admin
  $("l-benvenuto").hidden = !!sv.indirizzo
  $("l-corso").disabled = $("l-via").disabled = $("l-aggiorna").disabled = !sv.indirizzo
  if (!sv.indirizzo) { $("l-servizio").textContent = ""; opzioni($("l-corso"), [], null, "no service"); return }
  $("l-servizio").textContent = "BrainMaster: asking for the courses…"
  const r = await chiama("lezioni", "corsi")
  if (!r.ok) { $("l-servizio").textContent = r.messaggio; return }
  opzioni($("l-corso"), r.corsi, preferenze()["l-corso"])
  $("l-servizio").textContent = `BrainMaster: ${r.corsi.length} course${r.corsi.length === 1 ? "" : "s"} · ` +
    (r.entrato ? `logged in as ${r.studente}` : "Log in first: Setup, BrainMaster (Register once, free)")
}
APRI.lezioni = () => { aggiornaCorsi().catch(e => $("l-servizio").textContent = e.message) }
ricordaCampi("l-corso", "l-intro", "l-mosse")
function statoLezione(s) {
  const [testo, classe] = {
    introduzione: ["The moves of the question are replayed…", ""],
    risolvi: [`${s.tocca} to move: find the best move`, "turno"],
    continua: ["Next (N) when you are ready", ""],
    fine: [s.da_inviare ? "The answers are not saved yet: Send the answers" : "Lesson over: Next lesson when you are ready",
           "fine"],
  }[s.fase] || ["", ""]
  $("l-stato").textContent = testo
  $("l-stato").className = classe
}
DISEGNA.lezioni = s => {
  $("l-sessione").hidden = false
  const fine = s.fase === "fine"
  $("l-intestazione").textContent = `Course ${s.corso}` + (fine ? "" : ` · lesson ${s.lezione}` + (s.descrizione ? ` · ${s.descrizione}` : ""))
  statoLezione(s)
  $("l-conti").textContent = fine ? "" :
    (s.nuova ? `Question ${s.domande} of ${s.totale}` : "A missed question, again") +
    ` · ${s.giuste} right at the first try · ${s.da_ripetere} to repeat` +
    (s.nuova_lezione ? ` · new lesson unlocked: ${s.nuova_lezione}` : "")
  // the solution of a question missed before; right after the mistake the message already says it
  $("l-soluzione").hidden = s.fase !== "risolvi" || s.nuova || /^Not the right move/.test(s.messaggio || "")
  $("l-altre").disabled = s.fase !== "continua"
  $("l-prossima").disabled = s.fase === "risolvi" || s.fase === "introduzione" || (fine && s.da_inviare)
  $("l-prossima").textContent = fine ? "Next lesson" : "Next"
  $("l-esci").hidden = fine
  $("l-invia").hidden = !s.da_inviare
  motoreSpento(s.fase === "risolvi" || s.fase === "introduzione")
}
async function introduzioneLezione(s) {
  while (s && s.fase === "introduzione") {
    await attesa(600)
    if (modo !== "lezioni") return
    s = chiamaSubito("lezioni", "passo_introduzione").stato
    disegna(s)
  }
}
async function continuazioneLezione() {
  while (modo === "lezioni") {
    const r = await chiama("lezioni", "continua")
    disegna(r.stato)
    if (!r.altre) break
    await attesa(500)
  }
}
DOPO.lezioni = async r => {
  if (r.esito === "giusta") { await pausa(400); await continuazioneLezione() }
  else if (r.esito === "sbagliata") { await pausa(2500); disegna(chiamaSubito("lezioni", "ritira").stato) }
}
async function nuovaDomanda(r) {
  if (!r) return
  if (!r.ok) { if (r.messaggio) finestra("BrainMaster", r.messaggio); else if (r.stato) disegna(r.stato); return }
  disegna(r.stato)
  occupato = true
  try { await introduzioneLezione(r.stato) } finally { occupato = false }
}
$("l-via").onclick = async () => {
  if (occupato) return
  const s = chiamaSubito("lezioni", "stato").stato
  if (s.attiva !== false && s.fase !== "fine") {
    if (!confirm("End this lesson and start a new one? The answers given go to BrainMaster.")) return
    const fine = await lavoro("Sending the answers to BrainMaster…", () => chiama("lezioni", "esci"))
    if (fine) disegna(fine.stato)
    if (!fine || fine.stato.da_inviare) return
  }
  const r = await lavoro("Asking BrainMaster for a lesson…", () => chiama("lezioni", "inizia", $("l-corso").value,
                                                                          Number($("l-mosse").value), $("l-intro").value))
  if (r && r.nuova_lezione && !r.ok) avviso(`New lesson unlocked: ${r.nuova_lezione}`)
  await nuovaDomanda(r)
}
$("l-aggiorna").onclick = () => APRI.lezioni()
$("l-prossima").onclick = async () => {
  if (stato && stato.fase === "fine" && !occupato) { $("l-via").onclick(); return }
  if (!stato || occupato) return
  const r = await lavoro("Next question…", () => chiama("lezioni", "prossima"))
  await nuovaDomanda(r)
}
$("l-soluzione").onclick = () => azione("soluzione")
$("l-altre").onclick = async () => {
  azione("altre_mosse")
  occupato = true
  try { await continuazioneLezione() } finally { occupato = false }
}
$("l-esci").onclick = async () => {
  if (!stato || stato.fase === "fine" || occupato) return
  const r = await lavoro("Sending the answers to BrainMaster…", () => chiama("lezioni", "esci"))
  if (r) disegna(r.stato)
}
$("l-invia").onclick = async () => {
  const r = await lavoro("Sending the answers to BrainMaster…", () => chiama("lezioni", "invia"))
  if (r) disegna(r.stato)
}
$("l-crea").onclick = async () => {
  const base = $("l-base").value
  if (!base) { finestra("Create a course", "No learning base has lessons: unroll a PGN into a base as lesson first (Files & bases)."); return }
  const r = await lavoro("Creating the course on BrainMaster…", () => chiama("lezioni", "crea_corso", base))
  if (r) { finestra("Create a course", r.messaggio); if (r.ok) aggiornaCorsi() }
}

// ================================================================== study openings
// the repertoires of the folder openings, then the files of the folder pgn with variations (value "pgn/<name>")
function repertori(scelto) {
  const nomi = chiamaSubito("archivio", "nomi_pgn", "openings")
  const partite = chiamaSubito("aperture", "con_varianti", "pgn")
  const sel = $("o-file")
  const prima = scelto ?? sel.value
  sel.innerHTML = ""
  if (!nomi.length && !partite.length) sel.append(el("option", {value: ""}, "no repertoires yet"))
  if (nomi.length) sel.append(el("optgroup", {label: "Repertoires (folder openings)"},
                                 nomi.map(n => el("option", {value: n}, n))))
  if (partite.length) sel.append(el("optgroup", {label: "Games with variations (folder pgn)"},
                                    partite.map(n => el("option", {value: "pgn/" + n}, n))))
  if ([...sel.options].some(o => o.value === prima)) sel.value = prima
  const tutti = nomi.length + partite.length
  sel.disabled = $("o-via").disabled = !tutti
  $("o-benvenuto").hidden = tutti > 0
  coloreDelFile()
}
// [folder, name] of the chosen file
function fileScelto() {
  const v = $("o-file").value
  return v.startsWith("pgn/") ? ["pgn", v.slice(4)] : ["openings", v]
}
function coloreDelFile() {
  const [cartella, nome] = fileScelto()
  const c = chiamaSubito("aperture", "colore_del_file", nome, cartella)
  $("o-colore").options[0].textContent = c ? `From the file (${c === "w" ? "White" : "Black"})` : "From the file"
}
APRI.aperture = () => {
  repertori()
  if (chiamaSubito("aperture", "stato").stato.attiva === false) $("o-sessione").hidden = true
}
$("o-file").onchange = coloreDelFile
$("o-carica").onclick = () => caricaIn("openings", ".pgn", nomi => {
  repertori(nomi[0].replace(/\.pgn$/i, ""))
  avviso("Uploaded into openings: " + nomi.join(", "), "giusto")
})
$("o-analisi").onclick = () => {
  scegliModo("analisi")
  avviso("Play your lines, with the opponent's answers as variations, then Save into the folder openings", "")
}
// what to do now; the verdict is the message under the board
function statoApertura(s) {
  let testo = "", classe = ""
  if (s.finita) { testo = "Line complete: Next (N) for another line"; classe = "fine" }
  else if (s.umano) { testo = `${s.tocca} to move: play your repertoire move`; classe = "turno" }
  else if (s.in_continua) testo = s.fuori_libro ? `End of your line: the engine shows ${s.altre} more moves`
                                                : `The line goes on: ${s.altre} more moves`
  $("o-stato").textContent = testo
  $("o-stato").className = classe
}
DISEGNA.aperture = s => {
  $("o-sessione").hidden = false
  const da = s.cartella === "pgn" ? " (folder pgn)" : s.cartella ? "" : " (the game of Analysis)"
  $("o-titolo").textContent = `${s.file}${da} · you play ${s.colore === "w" ? "White" : "Black"}`
  statoApertura(s)
  $("o-linea").textContent = s.linea
  const n = (k, cosa) => `${k} ${cosa}${k === 1 ? "" : "s"}`
  $("o-conti").textContent = `${n(s.linee, "line")} done · ${s.al_primo} right at the first try · ${n(s.sbagliate, "wrong move")}`
  $("o-suggerimento").disabled = !s.umano
  $("o-indietro").disabled = !s.token.length
  $("o-ripassa").hidden = !s.sbagliate
  $("o-ripassa").title = `Solve positions on ${s.base}`
  motoreSpento(!s.finita)
}
$("o-ripassa").onclick = () => stato && allenati(stato.base)
async function continuaApertura(s) {
  while (modo === "aperture" && s && s.in_continua && !s.finita) {
    await attesa(600)
    const r = await chiama("aperture", "continua")
    s = r.stato
    disegna(s)
  }
}
DOPO.aperture = async r => {
  if (r.esito === "giusta") await continuaApertura(r.stato)
  else if (r.esito === "sbagliata" && r.casella) board.addMarker(MARKER_TYPE.frame, r.casella)
}
async function nuovaLinea(r) {
  if (!r.ok) {
    avviso(r.messaggio)
    if (chiamaSubito("aperture", "stato").stato.attiva === false) { $("o-sessione").hidden = true; stato = null; motoreSpento(false) }
    return
  }
  disegna(r.stato)
  occupato = true
  try { await continuaApertura(r.stato) } finally { occupato = false }
}
$("o-via").onclick = () => {
  if (!$("o-file").value) { avviso("No repertoire yet: Upload a repertoire"); return }
  const [cartella, nome] = fileScelto()
  nuovaLinea(chiamaSubito("aperture", "inizia", nome, $("o-colore").value || null,
                          $("o-intro").value === "skip", Number($("o-mosse").value), cartella))
}
// Study as opening (Analysis, and the games of a file with variations): the game of Analysis in Study openings,
// with the settings of that screen
function studiaComeApertura() {
  const r = chiamaSubito("aperture", "inizia_partita", $("o-colore").value || null,
                         $("o-intro").value === "skip", Number($("o-mosse").value))
  if (!r.ok) { avviso(r.messaggio); return }
  scegliModo("aperture")
  nuovaLinea(r)
}
$("o-prossima").onclick = () => stato && nuovaLinea(chiamaSubito("aperture", "prossima"))
$("o-suggerimento").onclick = () => azione("suggerimento")
// Z or Left: back to your previous move, to play it again
$("o-indietro").onclick = () => { if (stato && !occupato) azione("indietro") }

// ================================================================== endgames
function fileDiFinali(scelto) {
  const nomi = chiamaSubito("archivio", "nomi_pgn", "endgames")
  opzioni($("e-file"), nomi, scelto, nomi.length ? null : "no endgames yet")
  $("e-file").disabled = $("e-via").disabled = !nomi.length
  $("e-benvenuto").hidden = nomi.length > 0
}
APRI.finali = () => {
  fileDiFinali()
  if (chiamaSubito("finali", "stato").stato.attiva === false) $("e-sessione").hidden = true
}
// the basic endgames of the page (web/dati), copied into the folder endgames
$("e-base").onclick = async () => {
  const r = await fetch("dati/basic_endgames.pgn")
  if (!r.ok) { avviso("The basic endgames cannot be loaded: " + r.status); return }
  scriviFile("endgames", "basics.pgn", new Uint8Array(await r.arrayBuffer()))
  archivio.salva()
  fileDiFinali("basics")
  avviso("The basic endgames are in the file basics: Start", "giusto")
}
$("e-carica").onclick = () => caricaIn("endgames", ".pgn", nomi => {
  fileDiFinali(nomi[0].replace(/\.pgn$/i, ""))
  avviso("Uploaded into endgames: " + nomi.join(", "), "giusto")
})
$("e-analisi").onclick = () => {
  scegliModo("analisi")
  avviso("Press U to set up the position, then Save into the folder endgames", "")
}
const OBIETTIVO = {win: "win", draw: "hold the draw", lose: "resist as long as you can"}
function statoFinale(s) {
  let testo = "", classe = ""
  if (s.finita) { testo = "Game over: Next (N) for another position"; classe = "fine" }
  else if (s.umano) { testo = `${s.tocca} to move: ${OBIETTIVO[s.obiettivo] || "play the best moves"}`; classe = "turno" }
  else testo = "The opponent is thinking…"
  $("e-stato").textContent = testo
  $("e-stato").className = classe
}
DISEGNA.finali = s => {
  $("e-sessione").hidden = false
  $("e-titolo").textContent = `${s.titolo} (${s.numero} of ${s.totale}) · you play ${s.colore === "w" ? "White" : "Black"}`
  statoFinale(s)
  const wdl = {2: "win", 1: "win, but the 50-move rule can save the defender", 0: "draw",
               "-1": "loss, but the 50-move rule can save you", "-2": "loss"}
  $("e-info").textContent = `${s.pezzi} pieces · ` + (
    s.senza_rete ? "the tablebase cannot be reached: the engine judges"
    : s.wdl === null || s.wdl === undefined ? "more than 7 pieces: the engine judges"
    : "tablebase: " + wdl[s.wdl] + " for the side to move")
  $("e-linea").textContent = s.linea
  const n = (k, cosa) => `${k} ${cosa}${k === 1 ? "" : "s"}`
  $("e-conti").textContent = `${n(s.fatte, "position")} played · ${s.riuscite} goals reached · ${n(s.sbagliate, "wrong move")}`
  $("e-suggerimento").disabled = !s.umano
  $("e-ripassa").hidden = !s.sbagliate
  $("e-ripassa").title = `Solve positions on ${s.base}`
  motoreSpento(!s.finita)
}
$("e-ripassa").onclick = () => stato && allenati(stato.base)
async function rispostaFinale(s) {
  while (modo === "finali" && s && !s.finita && !s.umano) {
    await attesa(350)
    const r = await chiama("finali", "risposta")
    s = r.stato
    disegna(s)
  }
}
DOPO.finali = async r => { if (r.esito === "giusta") await rispostaFinale(r.stato) }
async function nuovoFinale(promessa) {
  occupato = true
  try {
    const r = await promessa
    if (!r.ok) {
      avviso(r.messaggio)
      if (chiamaSubito("finali", "stato").stato.attiva === false) { $("e-sessione").hidden = true; stato = null; motoreSpento(false) }
      return
    }
    disegna(r.stato)
    await rispostaFinale(r.stato)
  } catch (e) { avviso(e.message) } finally { occupato = false }
}
$("e-via").onclick = () => {
  if (!$("e-file").value) { avviso("No endgames yet: Add the basic endgames"); return }
  nuovoFinale(chiama("finali", "inizia", $("e-file").value))
}
$("e-prossima").onclick = () => stato && nuovoFinale(chiama("finali", "prossima"))
$("e-suggerimento").onclick = async () => {
  occupato = true
  try { disegna((await chiama("finali", "suggerimento")).stato) } finally { occupato = false }
}

// ================================================================== improve
ricordaCampi("i-chesscom", "i-lichess", "i-sito", "i-colore", "i-quante", "i-focus", "i-sforzo",
             "c-user", "c-colore", "t-player", "d-user", "d-sito", "p-ordine", "p-intro", "p-mosse", "o-intro", "o-mosse",
             "g-colore", "g-elo", "g-max", "a-auto")
forzaElo()
const plurale = (k, cosa) => `${k} ${cosa}${k === 1 ? "" : "s"}`
// Site follows the names written, until the user chooses it
function sitoDaiNomi() {
  if (preferenze()["i-sito"] !== undefined) return
  const c = $("i-chesscom").value.trim(), l = $("i-lichess").value.trim()
  if (c || l) $("i-sito").value = c && l ? "both" : c ? "chesscom" : "lichess"
}
function stimaMigliora() {
  const q = $("i-quante").value
  const t = q ? chiamaSubito("lavori", "stima", Number(q), $("i-focus").value, $("i-sforzo").value) : ""
  $("i-stima").textContent = (t ? `The first time it takes ${t}, the next times only the new games. `
                                : "With All the time depends on how many games you have. ")
    + "Keep the page open while it works: Stop keeps what is done."
}
function praticaMigliora(x) {
  return x.da_ripassare ? el("button", {class: "primario", title: `Solve positions on ${x.base}`, onclick: () => allenati(x.base)},
                             `Practise ${x.etichetta.toLowerCase()}`) : ""
}
// the bases already made for these names, for who comes back
function basiMigliora() {
  const box = $("i-basi")
  box.innerHTML = ""
  if ($("i-esito").childElementCount) return
  const b = chiamaSubito("lavori", "basi_di", $("i-chesscom").value, $("i-lichess").value, $("i-sito").value)
  if (!b.length) return
  box.append(el("h3", {}, "Your bases"))
  b.forEach(x => box.append(el("div", {class: "riga"},
    el("span", {}, `${x.etichetta}: ${plurale(x.da_ripassare, "position")} to practise` + (x.fino ? ` · games up to ${x.fino}` : "")),
    praticaMigliora(x))))
}
// the user names come from Your accounts when the fields are empty
APRI.migliora = () => {
  const a = account()
  if (!$("i-chesscom").value.trim()) $("i-chesscom").value = a.chesscom
  if (!$("i-lichess").value.trim()) $("i-lichess").value = a.lichess
  sitoDaiNomi()
  stimaMigliora()
  basiMigliora()
}
for (const id of ["i-chesscom", "i-lichess"]) $(id).addEventListener("input", () => { sitoDaiNomi(); basiMigliora() })
$("i-sito").addEventListener("change", basiMigliora)
for (const id of ["i-quante", "i-focus", "i-sforzo"]) $(id).addEventListener("change", stimaMigliora)
$("i-via").onclick = async () => {
  const q = $("i-quante").value
  const r = await lavoro("Starting…", () => chiama("lavori", "migliora", $("i-chesscom").value, $("i-colore").value || null,
    $("i-focus").value, $("i-sforzo").value, q ? Number(q) : null, $("i-lichess").value, $("i-sito").value))
  const box = $("i-esito")
  box.innerHTML = ""
  if (!r) return
  if (!r.ok) { box.append(el("p", {class: "esito-ko"}, r.messaggio)); return }
  $("i-basi").innerHTML = ""
  r.avvisi.forEach(a => box.append(el("p", {class: "esito-ko"}, a)))
  if (r.titolo) box.append(el("h3", {}, r.titolo))
  r.letture.forEach(t => box.append(el("p", {class: "nota"}, t)))
  r.risultati.forEach(x => box.append(el("div", {class: "riga"},
    el("span", {}, `${x.etichetta}: `
      + (x.lette && !r.fermato ? `${plurale(x.lette, "game")} analysed, ${plurale(x.nuovi_errori, "new mistake")} · ` : "")
      + `${plurale(x.da_ripassare, "position")} to practise`),
    praticaMigliora(x))))
  if (r.risultati.length && r.risultati.every(x => !x.posizioni)) box.append(el("p", {}, "No mistakes found in these games."))
}

function allenati(base) {
  scegliModo("posizioni")
  $("p-base").value = base
  $("p-eco").value = ""
  $("p-via").onclick()
}

// ================================================================== study advisor
// the names of the ECO codes (web/dati/eco.json, from the Lichess openings, public domain)
let NOMI_ECO = null
async function nomiEco() {
  if (!NOMI_ECO) {
    try { const r = await fetch("dati/eco.json"); NOMI_ECO = r.ok ? await r.json() : {} } catch (e) { NOMI_ECO = {} }
  }
  return NOMI_ECO
}
// the file that is Your games, without .pgn
const tuePartite = () => (chiamaSubito("archivio", "impostazioni").reference_db || "").split(/[\\/]/).pop().replace(/\.pgn$/i, "")
APRI.consiglio = () => {
  const nomi = chiamaSubito("archivio", "nomi_pgn", "pgn")
  opzioni($("c-pgn"), nomi, preferenze()["c-pgn"] || tuePartite(), nomi.length ? undefined : "no games yet")
  $("c-benvenuto").hidden = nomi.length > 0
  $("c-via").disabled = $("c-pgn").disabled = !nomi.length
  if (!nomi.length) $("c-azioni").replaceChildren(azioniPartite(() => APRI.consiglio()))
  const a = account()
  if (!$("c-user").value.trim()) $("c-user").value = [a.chesscom, a.lichess].filter(Boolean).join(", ")
}
$("c-pgn").addEventListener("change", () => ricorda("c-pgn", $("c-pgn").value))
$("c-via").onclick = async () => {
  const user = $("c-user").value.trim(), colore = $("c-colore").value || null, pgn = $("c-pgn").value
  const r = await lavoro("Reading your games…", () => chiama("lavori", "consiglio", user, colore, pgn))
  const box = $("c-esito")
  box.innerHTML = ""
  if (!r) return
  if (!r.ok || !r.righe.length) { box.append(el("p", {class: "esito-ko"}, r.messaggio)); return }
  const eco = await nomiEco()
  const perse = r.righe.filter(x => x.deficit > 0), altre = r.righe.filter(x => !(x.deficit > 0))
  const massimo = Math.max(...perse.map(x => x.deficit), 1)
  const pratica = x => x.da_ripassare ? `Practise (${x.da_ripassare})` : "Practise"
  const riga = x => {
    const bottone = el("button", {class: "piccolo"}, pratica(x))
    return el("tr", {class: "cliccabile", title: "Look for your mistakes in these games and practise them",
      onclick: async () => {
        const y = await lavoro(`Analysing your ${x.eco} games…`, () => chiama("lavori", "consiglio_apertura", x.eco, user, colore, pgn))
        if (!y) return
        if (!y.ok) { finestra(`${x.eco} ${eco[x.eco] || ""}`, y.messaggio, y.a_improve ? [["Improve", () => scegliModo("migliora")]] : []); return }
        bottone.textContent = pratica(y)
        allenati(y.base)
      }},
      el("td", {}, x.eco), el("td", {}, eco[x.eco] || ""), el("td", {class: "n"}, x.partite), el("td", {class: "n"}, `${x.w}/${x.d}/${x.l}`),
      el("td", {class: "n"}, x.win + "%"),
      el("td", {}, x.deficit > 0 ? el("div", {class: "punti"},
        el("div", {class: "barra", style: `width:${Math.max(2, Math.round(90 * x.deficit / massimo))}px`}), el("span", {}, String(x.deficit))) : ""),
      el("td", {}, bottone))
  }
  const tabella = righe => el("table", {},
    el("tr", {}, el("th", {}, "ECO"), el("th", {}, "Opening"), el("th", {class: "n"}, "Games"), el("th", {class: "n"}, "W/D/L"),
       el("th", {class: "n", title: "A draw is half a point"}, "Score %"),
       el("th", {title: "The points below 50%: a loss is 1, a draw a half"}, "Points lost"), el("th", {}, "")),
    righe.map(riga))
  box.append(el("p", {class: "nota"}, `${plurale(r.partite, "game")} of ${user} in ${plurale(r.righe.length, "opening")}. `
    + (perse.length ? "At the top those that cost you the most points: click one to look for your mistakes in its first 16 moves and practise them."
                    : "You score 50% or more in every opening.")))
  if (perse.length) box.append(tabella(perse))
  if (altre.length) box.append(el("details", {id: "c-altre"},
    el("summary", {}, `${plurale(altre.length, "opening")} where you score 50% or more`), tabella(altre)))
}

// ================================================================== files & bases
// the folders shown, with what they are for (data holds the settings and the
// bases, which have the table above)
const CARTELLE_MOSTRATE = [
  ["pgn", "Your games and other game files: Analysis, the Study advisor, the tools."],
  ["openings", "Repertoires, for Study openings."],
  ["endgames", "Endgame positions, for Endgames."],
  ["books", "Opening books (.bin), chosen in Setup."],
]
const analisiDellaBase = b => `first ${b.movesToAnalyze} moves, mistakes over ${b.blunderValue / 100} pawns, `
  + `${b.ponderTime} s a move${b.useBook ? ", with the book" : ""}`
function scaricaFile(nome, dati) {
  const a = el("a", {href: URL.createObjectURL(new Blob([dati])), download: nome})
  a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
// the files of a base, one after the other, to take it to the desktop
async function scaricaBase(nome) {
  for (const f of chiamaSubito("archivio", "file_base", nome)) { scaricaFile(f, leggiFile("data", f)); await pausa(400) }
}
async function spazio() {
  let testo = `Your files take ${kb(chiamaSubito("archivio", "file_utente"))}`
  try {
    const s = await navigator.storage.estimate()
    if (s.quota) testo += `; this browser lets the site keep about ${kb(s.quota)}`
  } catch (e) {}
  $("f-spazio").textContent = testo + "."
}
function aggiornaFile() {
  const basi = chiamaSubito("archivio", "basi")
  const tb = el("table", {}, el("tr", {}, el("th", {}, "Base"), el("th", {class: "n"}, "Positions"), el("th", {class: "n"}, "To practise"),
                                    el("th", {class: "n"}, "Learned"), el("th", {}, "How the games are analysed"), el("th", {}, "")))
  basi.forEach(b => tb.append(el("tr", {},
    el("td", {}, b.nome), el("td", {class: "n"}, b.posizioni), el("td", {class: "n"}, b.da_ripassare), el("td", {class: "n"}, b.imparate),
    el("td", {class: "nota"}, analisiDellaBase(b)),
    el("td", {},
       el("button", {class: "piccolo", disabled: !b.da_ripassare, onclick: () => allenati(b.nome)}, "Practise"), " ",
       el("button", {class: "piccolo", disabled: !b.imparate, title: "The learned positions come back to practise",
                     onclick: () => { avviso(chiamaSubito("archivio", "ripristina_imparate", b.nome).messaggio, "giusto"); aggiornaFile() }}, "Review again"), " ",
       el("button", {class: "piccolo", title: "Its files, for the data folder of the desktop program", onclick: () => scaricaBase(b.nome)}, "Download"), " ",
       el("button", {class: "piccolo", onclick: () => { if (confirm(`Delete the base ${b.nome} and all its positions?`)) { chiamaSubito("archivio", "togli_base", b.nome); aggiornaFile() } }}, "Delete")))))
  const fb = $("f-basi")
  fb.innerHTML = ""
  fb.append(basi.length ? tb : el("p", {class: "nota"}, "No learning bases yet."))

  // the tools: a choice only when there is something to choose
  const pgn = chiamaSubito("archivio", "nomi_pgn", "pgn"), nomi = basi.map(b => b.nome)
  document.querySelectorAll(".sel-pgn").forEach(s => { opzioni(s, pgn, undefined, pgn.length ? undefined : "no PGN files yet"); s.disabled = !pgn.length })
  document.querySelectorAll(".sel-base").forEach(s => { opzioni(s, nomi, undefined, nomi.length ? undefined : "no bases yet"); s.disabled = !nomi.length })
  $("t-aggiorna").disabled = $("u-via").disabled = !pgn.length || !nomi.length

  const box = $("f-cartelle")
  box.innerHTML = ""
  for (const [c, uso] of CARTELLE_MOSTRATE) {
    const file = chiamaSubito("archivio", "file", c)
    const ingresso = el("input", {type: "file", id: "carica-" + c, multiple: true, hidden: true, onchange: async e => {
      for (const f of e.target.files) scriviFile(c, f.name, new Uint8Array(await f.arrayBuffer()))
      archivio.salva()
      aggiornaFile()
    }})
    const t = el("table", {})
    file.forEach(f => t.append(el("tr", {}, el("td", {}, f.nome), el("td", {class: "n nota"}, kb(f.byte)),
      el("td", {}, el("button", {class: "piccolo", onclick: () => scaricaFile(f.nome, leggiFile(c, f.nome))}, "Download"), " ",
      el("button", {class: "piccolo", onclick: () => {
        const u = chiamaSubito("archivio", "in_uso", c, f.nome)
        if (!confirm(u ? `${f.nome} is ${u}: delete it?` : `Delete ${f.nome}?`)) return
        chiamaSubito("archivio", "togli", c, f.nome)
        aggiornaFile()
        if (u) avviso(`${f.nome} deleted: ${u} is now None`)
      }}, "Delete")))))
    box.append(el("h3", {}, c), el("p", {class: "nota"}, uso), file.length ? t : el("p", {class: "nota"}, "Empty."),
               el("div", {class: "riga"}, el("button", {onclick: () => ingresso.click()}, `Upload into ${c}…`), ingresso))
  }
  spazio()
}
const kb = n => n < 1024 ? n + " B" : n < 1048576 ? (n / 1024).toFixed(0) + " KB"
  : n < 1073741824 ? (n / 1048576).toFixed(1) + " MB" : (n / 1073741824).toFixed(1) + " GB"
// Download your games: the user of Your accounts for the site chosen, unless
// the field holds a name of its own; the file is <user>_games.pgn unless one is written
function utenteDownload() {
  const a = account()
  const u = $("d-user").value.trim()
  if (!u || u === a.chesscom || u === a.lichess) $("d-user").value = $("d-sito").value === "lichess" ? a.lichess : a.chesscom
  fileDownload()
}
const fileDownload = () => { $("d-file").placeholder = `${$("d-user").value.trim() || "user"}_games.pgn` }
$("d-sito").addEventListener("change", utenteDownload)
$("d-user").addEventListener("input", fileDownload)
APRI.file = () => {
  aggiornaFile()
  utenteDownload()
  const a = account()
  if (!$("t-player").value.trim()) $("t-player").value = a.chesscom || a.lichess
}
// a base from the desktop: its files into data, then it is loaded
$("f-importa").onclick = () => caricaIn("data", ".json,.csv", nomi => {
  const presenti = chiamaSubito("archivio", "basi").map(b => b.nome)
  const nuove = nomi.filter(n => /^base_.+\.json$/i.test(n)).map(n => n.slice(5, -5)).filter(n => presenti.includes(n))
  aggiornaFile()
  if (nuove.length) avviso(`Uploaded: ${nuove.join(", ")}`, "giusto")
  else finestra("Upload a base", "A base is two files from the data folder of the desktop program: base_<name>.json and <name>.csv. Upload both.")
})

$("f-crea").onclick = () => {
  const r = chiamaSubito("archivio", "crea_base", $("f-nome").value, Number($("f-mosse").value),
                         Math.round(Number($("f-blunder").value) * 100), Number($("f-ponder").value), $("f-libro").checked)
  if (r.ok) { avviso(r.messaggio + ": fill it with Update a base or Positions from a PGN file", "giusto"); $("f-nome").value = ""; aggiornaFile() }
  else { avviso(""); finestra("New base", r.messaggio) }
}
$("t-aggiorna").onclick = async () => {
  avviso("")
  const r = await lavoro("Updating the base…", () => chiama("lavori", "aggiorna_base", $("t-pgn").value, $("t-base").value, $("t-player").value))
  if (r) { finestra("Update a base", r.messaggio); aggiornaFile() }
}
$("u-via").onclick = async () => {
  avviso("")
  const r = await lavoro("Adding the positions…", async () => chiama("archivio", "srotola", $("u-pgn").value, $("u-base").value,
                                                          $("u-colore").value === "1", $("u-lezione").checked))
  if (r) { finestra("Positions from a PGN file", r.messaggio); aggiornaFile() }
}
$("d-via").onclick = async () => {
  avviso("")
  const user = $("d-user").value.trim()
  if (!user) { vaiAgliAccount(); return }
  const q = $("d-quante").value
  const r = await lavoro("Downloading…", () => chiama("lavori", "scarica", $("d-sito").value, user,
                                                        $("d-file").value || `${user}_games.pgn`,
                                                        $("d-colore").value || null, q ? Number(q) : null))
  if (r) { finestra("Download games", r.messaggio); aggiornaFile() }
}

// ================================================================== setup
// [key, label, kind, explanation]; kind: si (a tick), libro, db, numero,
// percento (kept as a share, shown as %), segreto. The groups in this order;
// Advanced is closed until opened.
const GRUPPI = [
  ["Your games and the book", "", [
    ["reference_db", "Your games", "db", "The PGN with your games: Your games and Repertoire gaps in Analysis read it"],
    ["book", "Opening book", "libro", "A Polyglot book (.bin): its moves in Analysis, and in the bases that use the book"],
    ["engine_usebook", "In Play the engine plays the book moves first", "si", "Only with an opening book"],
  ]],
  ["Solve positions", "", [
    ["maxErrorsToConsider", "Positions in play at once", "numero", "How many positions a session goes round"],
    ["correctsToSolve", "Right answers in a row to end the session", "numero", ""],
    ["correctsToLearn", "Right answers in a row to learn a position for good", "numero",
     "A learned position is not asked again; Review again in Files & bases brings it back"],
  ]],
  ["BrainMaster", "For who runs the site's BrainMaster: with its admin token you create courses from a base.", [
    ["admin_token", "Admin token", "segreto", "Only to create courses"],
  ]],
  ["Advanced", "", [
    ["lichess_token", "Lichess token", "segreto", "Set by Sign in with Lichess in Your accounts; or paste one of your own"],
    ["lichess_cache_days", "Keep the Lichess answers for (days)", "numero", "The same question is not asked again for this long"],
    ["plan_depth", "Plans: how far they look (half-moves)", "numero", "The master games are followed this many half-moves"],
    ["plan_min_share", "Plans: follow the moves played in at least (%)", "percento", "Of the master games in that position"],
    ["plan_min_games", "Plans: only positions with at least this many master games", "numero", ""],
    ["plan_max_branch", "Plans: moves followed in each position", "numero", ""],
    ["plan_min_support", "Plans: a plan counts when it is in at least (%) of the lines", "percento", ""],
    ["plan_max_shown", "Plans: how many to show", "numero", ""],
  ]],
]
const percento = x => Math.round(x * 1000) / 10
function campoSetup(k, testo, tipo, spiega, v) {
  let input
  if (tipo === "si") input = el("input", {type: "checkbox", checked: !!v[k]})
  else if (tipo === "libro" || tipo === "db") {
    input = el("select", {})
    const valori = tipo === "libro" ? chiamaSubito("archivio", "file", "books").map(f => f.nome)
                                    : chiamaSubito("archivio", "nomi_pgn", "pgn").map(n => [`/app/pgn/${n}.pgn`, n])
    opzioni(input, valori, v[k] || "", "None")
  } else input = el("input", {type: tipo === "segreto" ? "password" : tipo === "numero" || tipo === "percento" ? "number" : "text",
                               step: tipo === "numero" ? "1" : tipo === "percento" ? "any" : null, autocomplete: "off",
                               value: tipo === "percento" ? percento(v[k] ?? 0) : v[k] ?? ""})
  Object.assign(input.dataset, {k, tipo, testo})
  input.addEventListener("change", () => salvaCampo(input))
  return el("label", {class: tipo === "segreto" ? "lungo" : null, title: spiega || null}, testo, input)
}
// where a book or Your games come from, when there are none
function senzaFile(k) {
  if (k === "book" && !chiamaSubito("archivio", "file", "books").length)
    return el("div", {class: "riga"}, el("span", {class: "nota"}, "No opening book yet: upload one (.bin) into books."),
              el("button", {class: "piccolo", onclick: () => scegliModo("file")}, "Files & bases"))
  if (k !== "reference_db" || chiamaSubito("archivio", "nomi_pgn", "pgn").length) return null
  const riga = azioniPartite(() => APRI.impostazioni())
  riga.prepend(el("span", {class: "nota"}, "No games of yours yet:"))
  return riga
}
APRI.impostazioni = () => {
  const v = chiamaSubito("archivio", "impostazioni")
  const box = $("imp-campi")
  box.innerHTML = ""
  for (const [titolo, nota, campi] of GRUPPI) {
    const corpo = [nota ? el("p", {class: "nota"}, nota) : null,
                   el("div", {class: "campi"}, campi.map(([k, testo, tipo, spiega]) => campoSetup(k, testo, tipo, spiega, v))),
                   campi.map(([k]) => senzaFile(k))]
    box.append(titolo === "Advanced" ? el("details", {id: "imp-avanzate"}, el("summary", {}, titolo), corpo)
                                     : el("div", {}, el("h3", {}, titolo), corpo))
  }
  $("acc-chesscom").value = v.chesscom_user || ""
  $("acc-lichess").value = v.lichess_user || ""
  statoLichess(v.lichess_token)
  statoBrainMaster()
}

// The BrainMaster account (web/py/lezioni.py: account, iscriviti, entra, esci_account;
// BrainMaster task 25478). Without a BrainMaster on the site the panel is hidden.
function statoBrainMaster(a = chiamaSubito("lezioni", "account")) {
  $("bm-account").hidden = !a.indirizzo
  $("bm-stato").textContent = a.testo
  $("bm-entra").hidden = a.entrato || !$("bm-iscrizione").hidden
  $("bm-uscita").hidden = !a.entrato
  if (!a.entrato && !$("bm-email").value) $("bm-email").value = a.email
}
$("bm-apri-iscrizione").onclick = () => {
  $("bm-iscrizione").hidden = false
  $("bm-i-email").value = $("bm-email").value
  statoBrainMaster()
}
$("bm-annulla").onclick = () => { $("bm-iscrizione").hidden = true; statoBrainMaster() }
$("bm-login").onclick = async () => {
  const r = await lavoro("Logging in to BrainMaster…",
                         () => chiama("lezioni", "entra", $("bm-email").value, $("bm-password").value))
  if (!r) return
  $("bm-password").value = ""
  if (r.ok) avviso(r.messaggio)
  else finestra("Not logged in", r.messaggio)
  statoBrainMaster()
}
$("bm-iscriviti").onclick = async () => {
  const v = id => $(id).value
  const r = await lavoro("Registering on BrainMaster…", () => chiama("lezioni", "iscriviti",
    v("bm-i-email"), v("bm-i-nome"), v("bm-i-cognome"), v("bm-i-nascita"), v("bm-i-luogo"),
    v("bm-i-password"), v("bm-i-ripetuta")))
  if (!r) return
  $("bm-i-password").value = $("bm-i-ripetuta").value = ""
  if (!r.ok) { finestra("Not registered", r.messaggio); return }
  $("bm-email").value = v("bm-i-email").trim()
  for (const id of ["bm-i-email", "bm-i-nome", "bm-i-cognome", "bm-i-nascita", "bm-i-luogo"]) $(id).value = ""
  $("bm-iscrizione").hidden = true
  finestra("Registered", r.messaggio)
  statoBrainMaster()
}
$("bm-esci").onclick = () => {
  if (!confirm("Log out of BrainMaster? This browser forgets its key: Log in again to go on with the lessons.")) return
  statoBrainMaster(chiamaSubito("lezioni", "esci_account").account)
  avviso("Logged out of BrainMaster")
}
// one field, saved as soon as it changes; a number out of its limits is refused
function salvaCampo(input) {
  const {k, tipo, testo} = input.dataset
  let valore = tipo === "si" ? input.checked : input.value
  if (tipo === "numero" || tipo === "percento") valore = valore === "" ? null : Number(valore) / (tipo === "percento" ? 100 : 1)
  const r = chiamaSubito("archivio", "imposta_campo", k, valore)
  if (r.ok) {
    avviso("Saved", "giusto")
    if (k === "lichess_token") statoLichess(r.valore)
    return
  }
  input.value = tipo === "percento" ? percento(r.valore ?? 0) : r.valore ?? ""
  const da = tipo === "percento" ? percento(r.da) + "%" : r.da, a = tipo === "percento" ? percento(r.a) + "%" : r.a
  avviso(`${testo.replace(/ \(.*\)$/, "")}: from ${da} to ${a}`)
  evidenzia(input)
}
const valoriAccount = () => ({chesscom_user: $("acc-chesscom").value.trim(), lichess_user: $("acc-lichess").value.trim()})
for (const id of ["acc-chesscom", "acc-lichess"]) $(id).addEventListener("change", () => {
  chiamaSubito("archivio", "imposta", valoriAccount())
  avviso("Accounts saved", "giusto")
})

// ================================================================== Sign in with Lichess
// Lichess's own sign-in for pages (OAuth 2 with PKCE, no secret and no server):
// the user confirms on lichess.org, Lichess sends the page back with a code, the
// page trades it for the user's token, which goes into Setup like a pasted one.
// No scope: the explorer only wants to know who asks. The token stays in this
// browser; Sign out revokes it on Lichess too.
const LICHESS = "https://lichess.org"
const LICHESS_APP = "hires-chess-trainer"
const LICHESS_SESSIONE = "hires_lichess_accesso"
const b64url = buf => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "")
const casuale = n => b64url(crypto.getRandomValues(new Uint8Array(n)))
const ritornoLichess = () => location.origin + location.pathname

async function accediLichess() {
  const verifier = casuale(32), state = casuale(16)
  const challenge = b64url(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier)))
  sessionStorage.setItem(LICHESS_SESSIONE, JSON.stringify({verifier, state, modo}))
  // the page is left: what was written a moment ago is copied to the browser storage first
  await archivio.subito()
  const q = new URLSearchParams({response_type: "code", client_id: LICHESS_APP, redirect_uri: ritornoLichess(),
                                 code_challenge_method: "S256", code_challenge: challenge, state})
  location.assign(`${LICHESS}/oauth?${q}`)
}

// At start: the page coming back from lichess.org. Null when it is not.
async function ritornoDaLichess() {
  const q = new URLSearchParams(location.search)
  if (!q.has("code") && !q.has("error")) return null
  let salvato = null
  try { salvato = JSON.parse(sessionStorage.getItem(LICHESS_SESSIONE) || "null") } catch (e) {}
  sessionStorage.removeItem(LICHESS_SESSIONE)
  const pulito = new URLSearchParams(location.search)
  for (const k of ["code", "state", "error", "error_description"]) pulito.delete(k)
  history.replaceState(null, "", location.pathname + (pulito.toString() ? "?" + pulito : ""))
  const modoPrima = salvato?.modo || "impostazioni"
  if (q.get("error")) return {ok: false, modo: modoPrima, messaggio: q.get("error") === "access_denied"
    ? "Lichess sign-in cancelled" : `Lichess sign-in failed: ${q.get("error_description") || q.get("error")}`}
  if (!salvato || salvato.state !== q.get("state"))
    return {ok: false, modo: modoPrima, messaggio: "Lichess sign-in failed: the answer is not for this page, try again"}
  try {
    const r = await fetch(`${LICHESS}/api/token`, {method: "POST", body: new URLSearchParams({
      grant_type: "authorization_code", code: q.get("code"), code_verifier: salvato.verifier,
      redirect_uri: ritornoLichess(), client_id: LICHESS_APP})})
    if (!r.ok) throw new Error(`Lichess answered ${r.status}`)
    const token = (await r.json()).access_token
    if (!token) throw new Error("no token in the answer")
    chiamaSubito("archivio", "imposta", {lichess_token: token})
    const utente = await utenteLichess(token)
    // the Lichess user of Your accounts, when not written yet
    if (utente && !account().lichess) chiamaSubito("archivio", "imposta", {lichess_user: utente})
    return {ok: true, modo: modoPrima, messaggio: utente ? `Signed in to Lichess as ${utente}` : "Signed in to Lichess"}
  } catch (e) {
    return {ok: false, modo: modoPrima, messaggio: `Lichess sign-in failed: ${e.message}`}
  }
}

// The Lichess user of a token: the name, "" when Lichess refuses the token,
// null when Lichess cannot be reached.
async function utenteLichess(token) {
  try {
    const r = await fetch(`${LICHESS}/api/account`, {headers: {Authorization: `Bearer ${token}`}})
    if (r.status === 401) return ""
    return r.ok ? (await r.json()).username || "" : null
  } catch (e) { return null }
}

let controlloLichess = 0
async function statoLichess(token) {
  const n = ++controlloLichess
  const testo = $("lichess-stato"), entra = $("lichess-entra"), esci = $("lichess-esci")
  esci.hidden = !token
  entra.hidden = !!token
  if (!token) { testo.textContent = "Not signed in to Lichess: the Lichess database (D) needs it."; return }
  testo.textContent = "Lichess: checking the token…"
  const utente = await utenteLichess(token)
  if (n !== controlloLichess) return
  if (utente) testo.textContent = `Signed in to Lichess as ${utente}`
  else if (utente === "") { testo.textContent = "The Lichess token is not valid any more: sign in again."; entra.hidden = false }
  else testo.textContent = "Lichess token set (Lichess cannot be reached now)."
}

$("lichess-entra").onclick = () => accediLichess()
$("lichess-esci").onclick = async () => {
  if (!confirm("Sign out of Lichess? The token is revoked on Lichess and removed from this browser.")) return
  const token = chiamaSubito("archivio", "impostazioni").lichess_token
  try { await fetch(`${LICHESS}/api/token`, {method: "DELETE", headers: {Authorization: `Bearer ${token}`}}) } catch (e) {}
  chiamaSubito("archivio", "imposta", {lichess_token: ""})
  avviso("Signed out of Lichess")
  APRI.impostazioni()
}

// ================================================================== keys and help
// The keys of each screen, as the desktop's help (H, or the right mouse button there)
const TASTI_COMUNI = [
  ["E", "engine on and off"], ["F", "flip the board"], ["Shift+F", "copy the position (FEN)"],
  ["Shift+P", "copy the game (PGN)"], ["M", "show or hide the next moves"], ["<  >", "moves on the board slower, faster"],
  ["?", "this list"]]
const TASTI = {
  analisi: [["← →", "previous, next move (at a branch → lets you choose the variation: ↑ ↓, Enter; Esc cancels)"],
            ["Home  End", "first, last move"], ["↑ ↓", "the move on the line above, below in the moves"],
            ["Click on a move", "the board goes there; a move played from there becomes a variation"],
            ["A", "annotate the move (! ? !? ± …)"], ["T", "comment the move"], ["V", "the moves"],
            ["P", "promote the variation to main line"], ["Del", "delete the moves after this position"],
            ["Backspace", "delete the variation you are in"], ["J  N", "original, next twin of this position"],
            ["Shift+J", "find a position (FEN) in the game"], ["L", "lock the board orientation"],
            ["B", "opening book"], ["Y", "this position in your games"], ["D", "Lichess database"],
            ["G", "masters plans, then 1…9 their arrows"], ["I", "your ideas for this pawn structure"],
            ["X", "next repertoire gap"], ["Shift+X", "search the gaps again"], ["C", "coach on the move"],
            ["K", "save the move as a tactic"], ["U", "set up a position"], ["O", "games of the file"],
            ["S", "save to a file"], ["R", "new game"], ["H", "this list"], ["Esc", "close the panel"]],
  gioco: [["←", "take back your last move"], ["Home  End  →", "look at the game again (the game waits; End goes back)"],
          ["Click on a move", "look at that position"], ["C", "coach on the move shown"], ["S", "save the game to a file"],
          ["B", "opening book"], ["H", "this list"]],
  posizioni: [["H", "show the solution"], ["+", "two more moves of the continuation"], ["N", "next position"],
              ["B", "opening book (after your answer)"]],
  lezioni: [["H", "show the solution"], ["+", "two more moves"], ["N", "next question"], ["Q", "end the lesson"],
            ["B", "opening book (after your answer)"]],
  aperture: [["Z  ←", "take back to your previous move"], ["H", "hint: the next correct move"], ["N", "next line"],
             ["B", "opening book (after the line)"]],
  finali: [["H", "hint: the correct move"], ["N", "next endgame"]],
}
function aiuto() {
  const righe = [...(TASTI[modo] || []), ...(SU_BOARD[modo] ? TASTI_COMUNI : [])]
  if (!righe.length) { finestra("Keys", "This screen has no keys of its own: Analysis, Play and the drills have them."); return }
  const nome = document.querySelector(`#modi [data-modo="${modo}"]`).textContent
  finestra(`Keys: ${nome}`, el("table", {class: "tasti-aiuto"},
    righe.map(([t, cosa]) => el("tr", {}, el("td", {}, el("kbd", {}, t)), el("td", {}, cosa)))))
}

// A: the annotation of the move, all the desktop's symbols (move and position)
function annota() {
  if (!stato || stato.radice) { avviso("Play or select a move to annotate it"); return }
  const scelte = chiamaSubito("analisi", "scelte_nag")
  finestra("Annotate the move", el("div", {class: "riga", id: "nag-scelta"},
    scelte.map(x => el("button", {class: x.nag === stato.nag ? "scelto" : null, title: x.label.replace(/^\S+\s+/, ""),
      onclick: () => { $("finestra").close(); azione("nag", x.nag) }}, x.label)),
    el("button", {onclick: () => { $("finestra").close(); azione("nag", 0) }}, "(remove all)")))
}

// ↑ ↓ in Analysis: the move on the line above or below in the moves, the nearest one (the desktop's notation panel)
function rigaMosse(verso) {
  // in the tree view, the rows of the tree (the moves of a closed branch are not on screen)
  const box = vistaAlbero ? "#albero" : "#mosse"
  const mosse = [...document.querySelectorAll(box + " .m")].filter(m => m.getClientRects().length)
  if (!mosse.length) return
  const cur = document.querySelector(box + " .m.cur")
  if (!cur) { mosse[verso > 0 ? 0 : mosse.length - 1].click(); return }
  const q = cur.getBoundingClientRect()
  const altre = mosse.map(m => [m, m.getBoundingClientRect()])
                     .filter(([, r]) => verso > 0 ? r.top >= q.bottom - 2 : r.bottom <= q.top + 2)
  if (!altre.length) return
  const y = verso > 0 ? Math.min(...altre.map(([, r]) => r.top)) : Math.max(...altre.map(([, r]) => r.top))
  const riga = altre.filter(([, r]) => Math.abs(r.top - y) < 4)
  riga.sort((a, b) => Math.abs(a[1].left - q.left) - Math.abs(b[1].left - q.left))
  riga[0][0].click()
}

// Right at a branch: choose the variation, as the desktop's picker
function sceltaConTasti(k) {
  const n = stato.seguenti.length
  if (k === "arrowdown") sceltaVariante = (sceltaVariante + 1) % n
  else if (k === "arrowup") sceltaVariante = (sceltaVariante + n - 1) % n
  else if (k === "enter" || k === "arrowright") { const i = sceltaVariante; sceltaVariante = null; azione("seguente", i); return }
  else if (k === "arrowleft" || k === "escape") sceltaVariante = null
  disegnaSeguenti(stato)
}

document.addEventListener("keydown", e => {
  if (!pronta || e.target.closest("textarea, input, select") || $("finestra").open || !$("lavoro").hidden) return
  if (e.ctrlKey || e.altKey || e.metaKey) return
  const k = e.key.toLowerCase()
  if (editando) {
    if (k === "enter") { e.preventDefault(); applicaEditor() }
    if (k === "escape") { e.preventDefault(); chiudiEditor() }
    return
  }
  if (e.key === "?") { e.preventDefault(); aiuto(); return }
  if (!SU_BOARD[modo]) return
  if (e.shiftKey && k === "f") { e.preventDefault(); copiaFen(); return }
  if (e.shiftKey && k === "p") { e.preventDefault(); copiaPgn(); return }
  if (e.key === "<") { e.preventDefault(); velocita(1.2); return }
  if (e.key === ">") { e.preventDefault(); velocita(1 / 1.2); return }
  if (k === "e") { e.preventDefault(); $("b-motore").disabled || accendiMotore(); return }
  if (k === "f") { e.preventDefault(); tasto("gira"); return }
  if (k === "m") { e.preventDefault(); attivaSeguenti(); return }
  if (k === "b" && modo !== "analisi") { e.preventDefault(); attivaLibroGiro(); return }
  if (modo === "analisi") {
    if (sceltaVariante !== null && stato && ["arrowup", "arrowdown", "arrowleft", "arrowright", "enter", "escape"].includes(k)) {
      e.preventDefault(); sceltaConTasti(k); return
    }
    if (k === "arrowright" && stato && stato.seguenti.length > 1) { e.preventDefault(); sceltaVariante = 0; disegnaSeguenti(stato); return }
    if (k === "arrowup" || k === "arrowdown") { e.preventDefault(); rigaMosse(k === "arrowdown" ? 1 : -1); return }
    if (e.shiftKey && k === "j") { e.preventDefault(); evidenzia($("a-fen")); avviso("Write or paste the FEN, then Find in game", ""); return }
    if (e.shiftKey && k === "x") { e.preventDefault(); infoAperta = null; strumento("lacune"); return }
    if (k === "u") { e.preventDefault(); apriEditor(); return }
    const nav = {arrowleft: "indietro", arrowright: "avanti", home: "inizio", end: "fine", j: "originale", n: "gemella", l: "blocca"}
    const str = {b: "libro", y: "statistiche", d: "db_lichess", g: "piani", i: "idee", x: "lacune", c: "coach", k: "tattica"}
    if (nav[k]) { e.preventDefault(); azione(nav[k]); return }
    if (str[k]) { e.preventDefault(); strumento(str[k]); return }
    if (/^[0-9]$/.test(k) && infoAperta === "piani") { frecce(Number(k)); return }
    if (k === "o") { elencoPartite(0); return }
    if (k === "s") { $("b-salva").onclick(); return }
    if (k === "h") { e.preventDefault(); aiuto(); return }
    if (k === "a") { e.preventDefault(); annota(); return }
    if (k === "t") { e.preventDefault(); if (!$("commento").disabled) evidenzia($("commento")); return }
    if (k === "v") { e.preventDefault(); evidenzia($("a-albero")); return }
    if (k === "p") { e.preventDefault(); $("b-promuovi").disabled || azione("promuovi"); return }
    if (k === "delete") { e.preventDefault(); azioneConfermata("tronca"); return }
    if (k === "backspace") { e.preventDefault(); $("b-togli-linea").disabled || azioneConfermata("togli_linea"); return }
    if (k === "r") { e.preventDefault(); $("b-nuova").onclick(); return }
    if (k === "escape") chiudiInfo()
  } else if (modo === "posizioni") {
    if (k === "h") $("p-soluzione").disabled || $("p-soluzione").onclick()
    if (k === "n") $("p-prossima").disabled || $("p-prossima").onclick()
    if (k === "+") $("p-altre").disabled || $("p-altre").onclick()
  } else if (modo === "lezioni") {
    if (k === "h") $("l-soluzione").hidden || $("l-soluzione").onclick()
    if (k === "n") $("l-prossima").disabled || $("l-prossima").onclick()
    if (k === "+") $("l-altre").disabled || $("l-altre").onclick()
    if (k === "q") $("l-esci").hidden || $("l-esci").onclick()
  } else if (modo === "aperture") {
    if (k === "h") $("o-suggerimento").onclick()
    if (k === "n") $("o-prossima").onclick()
    if (k === "z" || k === "arrowleft") { e.preventDefault(); $("o-indietro").disabled || $("o-indietro").onclick() }
  } else if (modo === "finali") {
    if (k === "h") $("e-suggerimento").onclick()
    if (k === "n") $("e-prossima").onclick()
  } else if (modo === "gioco") {
    if (k === "arrowleft") { e.preventDefault(); $("g-indietro").disabled || $("g-indietro").onclick() }
    const vista = {home: "inizio", end: "fine", arrowright: "avanti"}
    if (vista[k]) { e.preventDefault(); tasto(vista[k]) }
    if (k === "c" && !$("g-partita").hidden) $("g-coach").disabled || $("g-coach").onclick()
    if (k === "s" && !$("g-partita").hidden) $("g-salva").onclick()
    if (k === "h") aiuto()
  }
})
$("b-motore").onclick = () => pronta && !editando && accendiMotore()
$("b-fen").onclick = () => pronta && copiaFen()
$("b-pgn").onclick = () => pronta && copiaPgn()
$("b-prossime").onclick = () => pronta && attivaSeguenti()
$("b-libro-giro").onclick = () => pronta && attivaLibroGiro()
$("b-aiuto").onclick = () => pronta && aiuto()

// ================================================================== start
avvia(t => $("caricamento").textContent = t).then(async () => {
  const daLichess = await ritornoDaLichess()
  await serviziDelSito()
  const nag = $("nag")
  // every symbol of the desktop: the move (! ? …) and the position (= ∞ ± …)
  chiamaSubito("analisi", "scelte_nag").forEach(x => {
    const b = el("button", {"data-nag": x.nag, title: x.label.replace(/^\S+\s+/, "")}, x.label.split(" ")[0])
    b.onclick = () => azione("nag", Number(b.dataset.nag) === stato.nag ? 0 : x.nag)
    nag.append(b)
  })
  const pref = preferenze()
  mostraSeguenti = !!pref.seguenti
  vistaAlbero = !!pref.albero
  if (pref.ritmo) { ritmo = pref.ritmo; board.props.style.animationDuration = Math.round(180 * ritmo) }
  pronta = true
  let salvata = null
  try { salvata = localStorage.getItem(MEMORIA) } catch (e) {}
  if (salvata) { chiamaSubito("analisi", "carica_pgn", salvata); chiamaSubito("analisi", "fine") }
  // the game kept by the browser goes back to its file, if the game there is still that one
  let legame = null
  try { legame = JSON.parse(localStorage.getItem(LEGAME) || "null") } catch (e) {}
  if (salvata && legame && legame.file) {
    const r = chiamaSubito("analisi", "ricollega", legame.cartella, legame.file, legame.indice, legame.mia, legame.nel_file)
    if (!r.ok) avvisoPgn(`Game #${legame.indice + 1} of ${legame.file}.pgn is no longer the one you were working on: ` +
                         "this game is not linked to it any more. Save to file keeps it")
  }
  board.enableMoveInput(suMossa)
  $("caricamento").remove()
  const iniziale = daLichess?.modo || new URLSearchParams(location.search).get("modo") || preferenze().modo || "analisi"
  scegliModo(document.querySelector(`#modi [data-modo="${iniziale}"]`) ? iniziale : "analisi")
  if (daLichess) avviso(daLichess.messaggio, daLichess.ok ? "giusto" : "pieno")
  console.log("PAGINA_PRONTA")
}).catch(e => {
  $("caricamento").textContent = "The page could not start: " + e.message
  console.log("PAGINA_ERRORE " + e.message)
})
