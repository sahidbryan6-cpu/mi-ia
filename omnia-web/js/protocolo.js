// js/protocolo.js
// Comunicación tipada, con transmisión parcial, cancelación y tiempo máximo.

let siguienteId = 1;

export class CanalWorker {
  constructor(urlWorker, nombre) {
    this.nombre = nombre;
    this.worker = new Worker(urlWorker, { type: "module", name: nombre });
    this.pendientes = new Map();
    this.worker.addEventListener("message", (e) => this.#recibir(e.data));
    this.worker.addEventListener("error", (e) => {
      for (const [, p] of this.pendientes) {
        p.rechazar(new Error(`El worker ${nombre} falló: ${e.message || "error desconocido"}`));
      }
      this.pendientes.clear();
    });
  }

  #recibir(mensaje) {
    if (!mensaje || typeof mensaje.id !== "number") return;
    const p = this.pendientes.get(mensaje.id);
    if (!p) return;
    if (mensaje.tipo === "parcial") {
      p.alParcial?.(mensaje.datos);
      return;
    }
    clearTimeout(p.temporizador);
    this.pendientes.delete(mensaje.id);
    if (mensaje.ok) p.resolver(mensaje.datos);
    else p.rechazar(new Error(mensaje.error || "Error desconocido"));
  }

  solicitar(tipo, carga = {}, { alParcial, tiempoMaximoMs = 120000, transferir = [] } = {}) {
    const id = siguienteId++;
    const promesa = new Promise((resolver, rechazar) => {
      const temporizador = setTimeout(() => {
        this.pendientes.delete(id);
        this.worker.postMessage({ id, tipo: "cancelar" });
        rechazar(new Error(`Tiempo agotado en ${this.nombre}:${tipo}`));
      }, tiempoMaximoMs);
      this.pendientes.set(id, { resolver, rechazar, alParcial, temporizador });
    });
    this.worker.postMessage({ id, tipo, carga, origen: "ui" }, transferir);
    return {
      id,
      promesa,
      cancelar: () => {
        this.worker.postMessage({ id, tipo: "cancelar" });
      },
    };
  }

  terminar() {
    this.worker.terminate();
    this.pendientes.clear();
  }
}

// Lado del worker: registra manejadores y valida tipos permitidos.
export function servirWorker(manejadores) {
  const cancelados = new Set();
  self.addEventListener("message", async (e) => {
    const { id, tipo, carga } = e.data || {};
    if (typeof id !== "number" || typeof tipo !== "string") return;
    if (tipo === "cancelar") {
      cancelados.add(id);
      return;
    }
    const manejador = manejadores[tipo];
    if (!manejador) {
      self.postMessage({ id, ok: false, error: `Tipo no permitido: ${tipo}` });
      return;
    }
    const contexto = {
      parcial: (datos) => self.postMessage({ id, tipo: "parcial", datos }),
      cancelado: () => cancelados.has(id),
    };
    try {
      const datos = await manejador(carga ?? {}, contexto);
      self.postMessage({ id, ok: true, datos });
    } catch (error) {
      self.postMessage({ id, ok: false, error: String(error?.message || error) });
    } finally {
      cancelados.delete(id);
    }
  });
}
