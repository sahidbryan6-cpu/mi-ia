// js/workers/figuras.worker.js
// Genera una figura con el modelo propio de imagen (entrega «Mi IA y OMNIA», Parte 26.4.3) sin
// bloquear la página: carga una sola vez los pesos f32 y el vocabulario, y muestrea con flujo.
import { Pesos } from "../imagen/cpu/modelos.js";
import { muestrearFlow, aImageData } from "../imagen/muestreo.js";
import { Vocabulario } from "../imagen/vocabulario.js";

const BASE = new URL("../../modelos/imagen/", import.meta.url);
const REDUCCION_VAE = 8; // el VAE reduce cada lado 8 veces: 64 px ↔ latente de 8 × 8
let cargado = null;

async function cargar() {
  if (cargado) return cargado;
  const [cabecera, pesos, vocab] = await Promise.all([
    fetch(new URL("cabecera.json", BASE), { cache: "no-cache" }).then((r) => {
      if (!r.ok) throw new Error(`No encontré el generador (${r.status})`);
      return r.json();
    }),
    fetch(new URL("pesos.bin", BASE), { cache: "no-cache" }).then((r) => {
      if (!r.ok) throw new Error(`No encontré los pesos del generador (${r.status})`);
      return r.arrayBuffer();
    }),
    Vocabulario.cargar(new URL("vocab.json", BASE).href),
  ]);
  cargado = { P: new Pesos(cabecera, pesos), vocab };
  return cargado;
}

self.onmessage = async ({ data }) => {
  const { id, texto, tamano = 64, pasos = 30, guia = 4, semilla = 0 } = data;
  try {
    const { P, vocab } = await cargar();
    const e = vocab.entrada(texto);
    const v = vocab.entrada("");
    const lado = Math.max(1, Math.round(tamano / REDUCCION_VAE));
    const img = muestrearFlow(P, {
      ids: e.ids, mascara: e.mascara, idsVacio: v.ids, mascaraVacia: v.mascara,
      alto: lado, ancho: lado, pasos, guia, semilla,
      alPaso: (p) => self.postMessage({ id, progreso: p }),
    });
    self.postMessage({ id, imagen: aImageData(img), desconocidas: vocab.desconocidas(texto) });
  } catch (error) {
    self.postMessage({ id, error: String(error?.message || error) });
  }
};
