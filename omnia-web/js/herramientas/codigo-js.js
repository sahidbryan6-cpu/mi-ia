// js/herramientas/codigo-js.js
// Ejecuta código en un worker desechable (sandbox-js.worker.js), sin red ni almacenamiento.


const urlPreludio = new URL("./sandbox-js.worker.js", import.meta.url);

export function ejecutarJS(codigo, { datos = null, tiempoMaximoMs = 5000 } = {}) {
  return new Promise((resolver) => {
    const w = new Worker(urlPreludio);
    const temporizador = setTimeout(() => {
      w.terminate();
      resolver({ ok: false, error: `Tiempo agotado (${tiempoMaximoMs} ms): posible bucle infinito` });
    }, tiempoMaximoMs);
    w.onmessage = (e) => {
      clearTimeout(temporizador);
      w.terminate();
      resolver(e.data);
    };
    w.onerror = (e) => {
      clearTimeout(temporizador);
      w.terminate();
      resolver({ ok: false, error: e.message || "Error de sintaxis" });
    };
    w.postMessage({ codigo, datos });
  });
}
