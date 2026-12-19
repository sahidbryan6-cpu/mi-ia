// js/conocimiento/consolidar.js
// Se ejecuta una vez al día cuando la página está abierta e inactiva.
import { todos, ponerVarios } from "../datos/almacen.js";
import { verificarTodo } from "./verificar.js";

export async function consolidar({ base, cola }) {
  const ahora = new Date().toISOString();
  const todas = await todos("conocimiento_afirmaciones");
  const informe = { caducadas: 0, reverificadas: 0, lagunasNuevas: 0, duplicadosUnidos: 0 };

  // 1. Marcar caducadas y pedir re-investigación de las importantes.
  const caducadas = todas.filter((a) => a.estado !== "retirada" && a.estado !== "caducada" && a.caduca < ahora);
  for (const a of caducadas) {
    a.estado = "caducada";
    informe.caducadas++;
    if (a.tipo === "dato_cambiante" || a.tipo === "cifra") {
      await cola.registrar({ consulta: a.texto.slice(0, 120), tema: a.tema, cobertura: 0.3, motivo: "dato caducado" });
      informe.lagunasNuevas++;
    }
  }
  await ponerVarios("conocimiento_afirmaciones", caducadas);

  // 2. Unir duplicados por tema.
  const porTema = new Map();
  for (const a of todas.filter((x) => x.estado !== "retirada" && x.estado !== "caducada")) {
    if (!porTema.has(a.tema)) porTema.set(a.tema, []);
    porTema.get(a.tema).push(a);
  }
  for (const [, lista] of porTema) {
    if (lista.length < 2) continue;
    const verificadas = verificarTodo(lista);
    informe.duplicadosUnidos += lista.length - verificadas.length;
    const idsConservados = new Set(verificadas.map((v) => v.id));
    const retiradas = lista
      .filter((a) => !idsConservados.has(a.id))
      .map((a) => ({ ...a, estado: "retirada", motivo_retiro: "unida con otra equivalente", revisada: ahora }));
    await ponerVarios("conocimiento_afirmaciones", [...verificadas, ...retiradas]);
    informe.reverificadas += verificadas.length;
  }

  await base.cargar();
  return informe;
}
