// The page's Stockfish (19 lite, single thread, in Web Workers).
//
// Two engines, each in its own worker:
// * the panel: infinite analysis of the shown position, MultiPV 3 (key E);
// * `lavoro`: the searches the modes ask for (the computer's move, the judge of
//   a move, the analysis of your games), one at a time, from a queue. Python
//   awaits them through `globalThis.lavoro.cerca`.

const FILE = "engine/stockfish-19-lite-single.js"

function linea(riga) {
  const t = riga.split(" ")
  const pv = t.indexOf("pv")
  if (pv < 0) return null
  const v = k => { const i = t.indexOf(k); return i >= 0 ? t[i + 1] : null }
  const l = {multipv: Number(v("multipv") || 1), depth: Number(v("depth") || 0), pv: t.slice(pv + 1)}
  const sc = t.indexOf("score")
  if (sc < 0) return null
  if (t[sc + 1] === "mate") l.mate = Number(t[sc + 2]); else l.cp = Number(t[sc + 2])
  return {l, nodi: Number(v("nodes") || 0), tempo: Number(v("time") || 0)}
}

// ------------------------------------------------------------------ panel
export const pannello = {worker: null, acceso: false, cerca: false, fen: null, prossima: null, scarta: false,
                         nome: "Stockfish", linee: new Map(), cambiate: false, info: ""}

function invia(cmd) { pannello.worker.postMessage(cmd) }

function avviaPannello() {
  pannello.worker = new Worker(FILE)
  pannello.worker.onmessage = e => rigaPannello(String(e.data))
  invia("uci")
  invia("setoption name MultiPV value 3")
  invia("isready")
}

function rigaPannello(riga) {
  if (riga.startsWith("id name ")) { pannello.nome = riga.slice(8); return }
  if (riga.startsWith("bestmove")) {
    pannello.cerca = false
    pannello.scarta = false
    if (pannello.prossima) { const f = pannello.prossima; pannello.prossima = null; cerca(f) }
    return
  }
  // while a stopped search winds down, its last lines belong to the old position
  if (!riga.startsWith("info ") || pannello.scarta || riga.includes(" currmove ")) return
  const x = linea(riga)
  if (!x) return
  pannello.linee.set(x.l.multipv, x.l)
  pannello.info = `Depth ${x.l.depth} · ${(x.nodi / 1000).toFixed(0)}k nodes · ${(x.tempo / 1000).toFixed(1)} s`
  pannello.cambiate = true
}

function cerca(fen) {
  pannello.fen = fen
  pannello.linee.clear()
  pannello.cambiate = true
  pannello.cerca = true
  invia("position fen " + fen)
  invia("go infinite")
}

function ferma() {
  if (pannello.cerca && !pannello.scarta) { pannello.scarta = true; invia("stop") }
}

export function analizza(fen, finita) {
  if (!pannello.acceso) return
  if (fen === pannello.fen && pannello.cerca && !pannello.scarta) return     // already on it
  if (fen === pannello.prossima) return
  if (finita) {                     // checkmate or stalemate: nothing to search
    pannello.prossima = null
    ferma()
    pannello.fen = fen; pannello.linee.clear(); pannello.info = finita; pannello.cambiate = true
    return
  }
  if (pannello.cerca) { pannello.prossima = fen; ferma() }
  else cerca(fen)
}

export function accendi(si, fen, finita) {
  pannello.acceso = si
  if (si) {
    if (!pannello.worker) avviaPannello()
    pannello.fen = null
    analizza(fen, finita)
  } else {
    pannello.prossima = null
    ferma()
  }
}

// ------------------------------------------------------------------ jobs
// cerca(fen, opzioni) -> JSON {bestmove, linee: [{multipv, depth, cp | mate, pv}]}
// opzioni: movetime (ms), depth, nodes, multipv, elo (UCI_LimitStrength + UCI_Elo)
const lavori = {worker: null, coda: [], corrente: null, linee: new Map(), pronto: null}

function avviaLavori() {
  lavori.worker = new Worker(FILE)
  lavori.pronto = new Promise(ok => {
    lavori.worker.onmessage = e => {
      const riga = String(e.data)
      if (riga === "readyok") { ok(); return }
      rigaLavoro(riga)
    }
  })
  lavori.worker.postMessage("uci")
  lavori.worker.postMessage("isready")
}

function rigaLavoro(riga) {
  const c = lavori.corrente
  if (!c) return
  if (riga.startsWith("info ") && !riga.includes(" currmove ")) {
    const x = linea(riga)
    if (x) lavori.linee.set(x.l.multipv, x.l)
  } else if (riga.startsWith("bestmove")) {
    const bm = riga.split(" ")[1]
    lavori.corrente = null
    c.ok(JSON.stringify({bestmove: bm, linee: [...lavori.linee.values()]}))
    prossimoLavoro()
  }
}

async function prossimoLavoro() {
  if (lavori.corrente || !lavori.coda.length) return
  const c = lavori.coda.shift()
  lavori.corrente = c
  lavori.linee.clear()
  if (!lavori.worker) avviaLavori()
  await lavori.pronto
  const o = c.opzioni
  const w = lavori.worker
  w.postMessage("setoption name MultiPV value " + (o.multipv || 1))
  if (o.elo) {
    w.postMessage("setoption name UCI_LimitStrength value true")
    w.postMessage("setoption name UCI_Elo value " + Math.max(1320, Math.min(3190, o.elo)))
  } else {
    w.postMessage("setoption name UCI_LimitStrength value false")
  }
  w.postMessage("position fen " + c.fen)
  const go = ["go"]
  if (o.depth) go.push("depth", o.depth)
  if (o.nodes) go.push("nodes", o.nodes)
  if (o.movetime || go.length === 1) go.push("movetime", o.movetime || 500)
  w.postMessage(go.join(" "))
}

export const lavoro = {
  cerca(fen, opzioniJson) {
    return new Promise(ok => {
      lavori.coda.push({fen, opzioni: JSON.parse(opzioniJson || "{}"), ok})
      prossimoLavoro()
    })
  },
}
globalThis.lavoro = lavoro
