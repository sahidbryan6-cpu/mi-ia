// js/herramientas/codigo-python.js
// Python compilado a WebAssembly, alojado en el propio sitio (vendor/python/),
// cargado solo cuando se necesita, en su propio worker.

const CODIGO_WORKER = `
let py = null;
async function cargar(base) {
  if (py) return py;
  importScripts(base + "pyodide.js");
  py = await loadPyodide({ indexURL: base });
  await py.runPythonAsync("import sys, io");
  return py;
}
self.onmessage = async (e) => {
  const { codigo, base, paquetes = [] } = e.data;
  try {
    const p = await cargar(base);
    if (paquetes.length) await p.loadPackage(paquetes);
    p.runPython("sys.stdout = io.StringIO(); sys.stderr = io.StringIO()");
    const valor = await p.runPythonAsync(codigo);
    const salida = p.runPython("sys.stdout.getvalue()");
    const errores = p.runPython("sys.stderr.getvalue()");
    let v = valor;
    if (v && typeof v.toJs === "function") v = v.toJs({ dict_converter: Object.fromEntries });
    self.postMessage({ ok: true, valor: v === undefined ? null : v, salida, errores });
  } catch (err) {
    self.postMessage({ ok: false, error: String(err && err.message || err) });
  }
};
`;

let trabajador = null;

function obtenerTrabajador() {
  if (!trabajador) {
    const url = URL.createObjectURL(new Blob([CODIGO_WORKER], { type: "text/javascript" }));
    trabajador = new Worker(url);
  }
  return trabajador;
}

export function ejecutarPython(codigo, { paquetes = [], tiempoMaximoMs = 60000, base = new URL("../../vendor/python/", import.meta.url).href } = {}) {
  const w = obtenerTrabajador();
  return new Promise((resolver) => {
    const temporizador = setTimeout(() => {
      w.terminate();
      trabajador = null;
      resolver({ ok: false, error: "Tiempo agotado; el entorno de Python se reinició." });
    }, tiempoMaximoMs);
    w.onmessage = (e) => {
      clearTimeout(temporizador);
      resolver(e.data);
    };
    w.postMessage({ codigo, base, paquetes });
  });
}
