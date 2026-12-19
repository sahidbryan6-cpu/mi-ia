// js/herramientas/sandbox-js.worker.js — worker clásico y desechable para el código del usuario.
// Es un archivo propio (no un Blob) para que no herede la CSP de la página, que prohíbe
// evaluar texto como código; el aislamiento lo dan el worker, el preludio y el tiempo máximo.
"use strict";
const prohibidos = ["fetch", "XMLHttpRequest", "WebSocket", "EventSource", "indexedDB", "caches",
  "importScripts", "BroadcastChannel", "navigator", "location"];
for (const n of prohibidos) {
  try { Object.defineProperty(self, n, { value: undefined, configurable: false, writable: false }); } catch {}
}
const salida = [];
const consola = {
  log: (...a) => salida.push(a.map((x) => typeof x === "string" ? x : JSON.stringify(x)).join(" ")),
};
self.onmessage = async (e) => {
  try {
    const f = new Function("console", "datos", "return (async () => {" + e.data.codigo + "\n})();");
    const valor = await f(consola, e.data.datos);
    let serializado;
    try { serializado = JSON.parse(JSON.stringify(valor)); } catch { serializado = String(valor); }
    self.postMessage({ ok: true, valor: serializado, salida: salida.slice(0, 1000) });
  } catch (err) {
    self.postMessage({ ok: false, error: String(err && err.message || err), salida: salida.slice(0, 1000) });
  }
};
