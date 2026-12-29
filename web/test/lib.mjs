// Headless Chrome driven through the DevTools protocol, for the tests of the page.
import {spawn} from "node:child_process"
import {existsSync, mkdirSync, writeFileSync} from "node:fs"
import path from "node:path"

export const pausa = ms => new Promise(r => setTimeout(r, ms))

export function trovaChrome() {
  const candidati = [process.env.CHROME,
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
    "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
  const c = candidati.find(x => x && existsSync(x))
  if (!c) throw new Error("Chrome not found: set CHROME to its path")
  return c
}

export async function apriChrome(cartella, porta = 9333) {
  mkdirSync(cartella, {recursive: true})
  const proc = spawn(trovaChrome(), ["--headless=new", "--disable-gpu", `--remote-debugging-port=${porta}`,
    `--user-data-dir=${path.join(cartella, "profilo")}`, "--window-size=1280,1000", "about:blank"], {stdio: "ignore"})
  let lista
  for (let k = 0; k < 75; k++) {
    try { lista = await (await fetch(`http://127.0.0.1:${porta}/json/list`)).json(); if (lista.length) break } catch (e) {}
    await pausa(200)
  }
  const scheda = lista.find(t => t.type === "page")
  const ws = new WebSocket(scheda.webSocketDebuggerUrl)
  await new Promise(r => ws.onopen = r)
  let id = 0
  const attese = new Map()
  const p = {log: [], proc, cartella}
  ws.onmessage = m => {
    const d = JSON.parse(m.data)
    if (d.id && attese.has(d.id)) { const a = attese.get(d.id); attese.delete(d.id); d.error ? a.rej(new Error(d.error.message)) : a.res(d.result) }
    if (d.method === "Runtime.consoleAPICalled") p.log.push(d.params.args.map(a => a.value ?? a.description).join(" "))
    if (d.method === "Runtime.exceptionThrown") p.log.push("ECCEZIONE " + (d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text))
    if (d.method === "Page.javascriptDialogOpening") p.cdp("Page.handleJavaScriptDialog", {accept: true})
    if (d.method === "Fetch.requestPaused") rispondi(d.params)
  }
  // Requests answered by the test instead of the network (p.intercetta)
  let finta = null
  const rispondi = ({requestId, request}) => {
    const r = finta && finta(request)
    if (!r) return p.cdp("Fetch.continueRequest", {requestId}).catch(() => {})
    const headers = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "Authorization, Content-Type",
                     "Access-Control-Allow-Methods": "GET, POST, DELETE, OPTIONS", ...(r.headers || {})}
    const body = r.body === undefined ? "" : typeof r.body === "string" ? r.body : JSON.stringify(r.body)
    p.cdp("Fetch.fulfillRequest", {requestId, responseCode: r.status || 200,
      responseHeaders: Object.entries(headers).map(([name, value]) => ({name, value})),
      body: Buffer.from(body).toString("base64")}).catch(() => {})
  }
  p.cdp = (method, params = {}) => new Promise((res, rej) => {
    const n = ++id
    attese.set(n, {res, rej})
    ws.send(JSON.stringify({id: n, method, params}))
  })
  await p.cdp("Runtime.enable")
  await p.cdp("Page.enable")
  await p.cdp("DOM.enable")
  await p.cdp("Emulation.setDeviceMetricsOverride", {width: 1280, height: 1000, deviceScaleFactor: 1, mobile: false})
  // Lichess and Chess.com refuse the headless browser's signature
  // ("HeadlessChrome"): present it as the Chrome a user has
  const {userAgent} = await p.cdp("Browser.getVersion")
  await p.cdp("Emulation.setUserAgentOverride", {userAgent: userAgent.replace("HeadlessChrome", "Chrome")})

  // f(request) answers {status, headers, body} for the requests to urlPattern it
  // wants to fake, or null to let them go to the network; no f stops it.
  p.intercetta = async (urlPattern, f) => {
    finta = f || null
    if (f) await p.cdp("Fetch.enable", {patterns: [{urlPattern, requestStage: "Request"}]})
    else await p.cdp("Fetch.disable")
  }
  p.apri = async (url, attesa = 90000) => {
    p.log.length = 0
    const t0 = Date.now()
    await p.cdp("Page.navigate", {url})
    return p.pronta(attesa, t0)
  }
  // waits for the page to be ready again (after p.log was emptied and the page reloaded)
  p.pronta = async (attesa = 90000, t0 = Date.now()) => {
    while (Date.now() - t0 < attesa) {
      await pausa(200)
      const l = p.log.find(l => l.startsWith("PAGINA_"))
      if (l) { if (l !== "PAGINA_PRONTA") throw new Error(l); return Date.now() - t0 }
    }
    throw new Error("the page did not start in " + attesa / 1000 + " s")
  }
  p.valuta = async expr => {
    const r = await p.cdp("Runtime.evaluate", {expression: expr, returnByValue: true, awaitPromise: true})
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || JSON.stringify(r.exceptionDetails))
    return r.result.value
  }
  p.clic = async (x, y) => {
    for (const type of ["mousePressed", "mouseReleased"])
      await p.cdp("Input.dispatchMouseEvent", {type, x, y, button: "left", clickCount: 1, pointerType: "mouse"})
    await pausa(300)
  }
  p.clicSu = async sel => {
    const r = await p.valuta(`(() => { const e = document.querySelector(${JSON.stringify(sel)});
       if (!e) return null; e.scrollIntoView({block: "center"}); const b = e.getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2] })()`)
    if (!r) throw new Error("not found: " + sel)
    await p.clic(r[0], r[1])
  }
  p.casella = q => p.clicSu(`#board [data-square="${q}"]`)
  p.mossa = async (da, a) => { await p.casella(da); await p.casella(a); await pausa(250) }
  // shift: true for Shift+key (the key is then the capital letter, "F")
  p.tasto = async (key, code, shift = false) => {
    const modifiers = shift ? 8 : 0
    await p.cdp("Input.dispatchKeyEvent", {type: "keyDown", key, code: code || key, modifiers})
    await p.cdp("Input.dispatchKeyEvent", {type: "keyUp", key, code: code || key, modifiers})
    await pausa(250)
  }
  p.scrivi = async (sel, testo) => {
    await p.valuta(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); e.value = ${JSON.stringify(testo)};
                             e.dispatchEvent(new Event("input", {bubbles: true})); e.dispatchEvent(new Event("change", {bubbles: true})) })()`)
  }
  p.scegli = p.scrivi
  p.carica = async (sel, file) => {
    const doc = await p.cdp("DOM.getDocument", {depth: -1, pierce: true})
    const {nodeId} = await p.cdp("DOM.querySelector", {nodeId: doc.root.nodeId, selector: sel})
    await p.cdp("DOM.setFileInputFiles", {nodeId, files: file.map ? file : [file]})
    await pausa(800)
  }
  p.foto = async nome => {
    const r = await p.cdp("Page.captureScreenshot", {format: "png"})
    writeFileSync(path.join(cartella, `${nome}.png`), Buffer.from(r.data, "base64"))
  }
  p.testo = sel => p.valuta(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); return e ? e.innerText.replace(/\\s+/g, " ").trim() : null })()`)
  p.aspetta = async (cond, ms = 20000) => {
    const t = Date.now()
    while (Date.now() - t < ms) { if (await p.valuta(cond)) return true; await pausa(200) }
    throw new Error("timed out waiting for: " + cond)
  }
  // the piece drawn on a square ("wq", "bk"...), or null
  p.pezzo = q => p.valuta(`(() => { const e = document.querySelector('#board [data-piece][data-square="${q}"]'); return e ? e.dataset.piece : null })()`)
  p.chiudi = () => { try { ws.close(); proc.kill() } catch (e) {} }
  return p
}
