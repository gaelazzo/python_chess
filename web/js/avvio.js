// Start of the page: Pyodide, python-chess, the desktop modules and the
// browser storage that stands in for the program's folders.
//
// The desktop modules are fetched as they are from the folder above (../) into
// /app, the page's own modules (py/) into /app/web. The folders data/, pgn/,
// openings/, endgames/ and books/ are mounted on the browser's storage
// (IndexedDB): what the desktop code writes there is still there at the next
// visit. config.json, which the desktop keeps next to the program, is a link to
// data/config.json so that it is kept too.

const RADICE = "../"
// the desktop modules the page imports (web/py), followed recursively
const MODULI = [
  "BrainMaster.py", "GameState.py", "LearningBase.py", "Quiz.py", "UCIEngines.py", "analyzer.py", "book.py",
  "chess_com_download.py", "config.py", "exercise_guide.py", "guide_book.py", "json_helper.py",
  "lichess_download.py", "lichess_plans.py", "move_review.py", "opening_ideas.py", "opening_names.py",
  "pawn_structure.py",
  "pgngamelist.py", "plan_analysis.py", "position_setup.py", "position_stats.py", "repertoire_gaps.py",
  "state.py", "syzygy_helper.py",
  "modes/__init__.py", "modes/board_session.py", "modes/common.py", "modes/endgames.py", "modes/improve.py",
  "modes/openings.py", "modes/replay.py", "modes/study_advisor.py",
]
const PAGINA = ["finti.py", "tavola.py", "motore_web.py", "archivio.py", "rete.py", "analisi.py",
                "posizioni.py", "aperture.py", "finali.py", "gioco.py", "lavori.py", "lezioni.py", "catalogo_sito.py",
                "pagina.py"]
export const CARTELLE = ["data", "pgn", "openings", "endgames", "books"]

export let py = null
let porta = null

function syncfs(carica) {
  return new Promise((ok, ko) => py.FS.syncfs(carica, e => e ? ko(e) : ok()))
}

// ------------------------------------------------------------------ storage
// Python calls archivio.salva() after each write; the copy to the browser
// storage is made once, a moment after the last of a burst of writes.
let attesa = null
let inCorso = Promise.resolve()
export const archivio = {
  salva() {
    clearTimeout(attesa)
    attesa = setTimeout(() => { inCorso = inCorso.then(() => syncfs(false)).catch(e => console.log("syncfs", e)) }, 400)
  },
  async subito() {
    clearTimeout(attesa)
    inCorso = inCorso.then(() => syncfs(false))
    await inCorso
  },
}
globalThis.archivio = archivio
addEventListener("pagehide", () => { if (py) py.FS.syncfs(false, () => {}) })

// ------------------------------------------------------------------ calls
// chiama("analisi", "gioca", "e2", "e4") -> the action's result (awaits async ones)
export async function chiama(modulo, nome, ...argomenti) {
  let r = porta.chiama(modulo, nome, JSON.stringify(argomenti))
  if (typeof r !== "string") {
    const futuro = r
    try { r = await futuro } finally { futuro.destroy && futuro.destroy() }
  }
  const x = JSON.parse(r)
  if (x && x.errore) throw new Error(x.errore)
  return x
}

// the synchronous form, for the board's move input (only for sync actions)
export function chiamaSubito(modulo, nome, ...argomenti) {
  const r = porta.chiama(modulo, nome, JSON.stringify(argomenti))
  if (typeof r !== "string") return {promessa: r}
  const x = JSON.parse(r)
  if (x && x.errore) throw new Error(x.errore)
  return x
}

export function leggiFile(cartella, nome) {
  return py.FS.readFile(`/app/${cartella}/${nome}`)
}

export function scriviFile(cartella, nome, byte) {
  py.FS.writeFile(`/app/${cartella}/${nome}`, byte)
}

// ------------------------------------------------------------------ start
export async function avvia(passo) {
  passo("Loading Python…")
  py = await loadPyodide()
  passo("Loading python-chess…")
  await py.loadPackage("micropip")
  await py.pyimport("micropip").install(new URL("wheels/chess-1.11.2-py3-none-any.whl", location.href).href)

  passo("Opening your saved files…")
  py.FS.mkdirTree("/app/modes")
  py.FS.mkdirTree("/app/web")
  for (const c of CARTELLE) {
    py.FS.mkdirTree("/app/" + c)
    py.FS.mount(py.FS.filesystems.IDBFS, {}, "/app/" + c)
  }
  await syncfs(true)
  if (!py.FS.analyzePath("/app/data/config.json").exists) py.FS.writeFile("/app/data/config.json", "{}")
  py.FS.symlink("/app/data/config.json", "/app/config.json")

  passo("Loading the trainer…")
  const testi = await Promise.all([
    ...MODULI.map(m => fetch(RADICE + m).then(r => { if (!r.ok) throw new Error(m + ": " + r.status); return r.text() })),
    ...PAGINA.map(m => fetch("py/" + m).then(r => { if (!r.ok) throw new Error(m + ": " + r.status); return r.text() })),
  ])
  MODULI.forEach((m, i) => py.FS.writeFile("/app/" + m, testi[i]))
  PAGINA.forEach((m, i) => py.FS.writeFile("/app/web/" + m, testi[MODULI.length + i]))
  py.runPython("import os, sys; os.chdir('/app'); sys.path[:0] = ['/app/web', '/app']")
  porta = py.pyimport("pagina")
  porta.avvia()
  archivio.salva()
}
