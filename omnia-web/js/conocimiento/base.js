// js/conocimiento/base.js
import { todos, ponerVarios, obtener, poner } from "../datos/almacen.js";
import { IndiceBM25, vectorHashing, coseno, fusionarRangos } from "../memoria/vectores.js";
import { verificarTodo } from "./verificar.js";

export class BaseConocimiento {
  constructor() {
    this.indice = new IndiceBM25();
    this.vectores = new Map();
    this.cache = new Map();
    this.cargada = false;
  }

  async cargar() {
    const afirmaciones = await todos("conocimiento_afirmaciones");
    for (const a of afirmaciones) this.#indexar(a);
    this.cargada = true;
    return afirmaciones.length;
  }

  #indexar(a) {
    if (a.estado === "retirada") {
      this.indice.quitar(a.id);
      this.vectores.delete(a.id);
      this.cache.delete(a.id);
      return;
    }
    this.indice.agregar(a.id, `${a.tema} ${a.entidades.join(" ")} ${a.texto}`);
    this.vectores.set(a.id, vectorHashing(a.texto));
    this.cache.set(a.id, a);
  }

  // Carga incremental del conocimiento público publicado por la investigación programada.
  async sincronizarPublico(urlBase) {
    const r = await fetch(`${urlBase}/indice.json`, { cache: "no-cache" });
    if (!r.ok) return 0;
    const indice = await r.json();
    const local = (await obtener("ajustes", "conocimiento_publico")) || { clave: "conocimiento_publico", versiones: {} };
    let nuevas = 0;
    for (const tema of indice.temas) {
      if (local.versiones[tema.archivo] === tema.version) continue;
      const rt = await fetch(`${urlBase}/${tema.archivo}`, { cache: "no-cache" });
      if (!rt.ok) continue;
      const datos = await rt.json();
      const afirmaciones = datos.afirmaciones.map((a) => ({ ...a, origen: "publico" }));
      await ponerVarios("conocimiento_afirmaciones", afirmaciones);
      for (const a of afirmaciones) this.#indexar(a);
      local.versiones[tema.archivo] = tema.version;
      nuevas += afirmaciones.length;
    }
    await poner("ajustes", local);
    return nuevas;
  }

  async integrar(candidatas) {
    // Une las candidatas nuevas con las existentes parecidas y re-verifica.
    const afectadas = [];
    for (const c of candidatas) {
      const similares = this.buscarSimilares(c.texto, 5);
      afectadas.push(...similares);
    }
    const verificadas = verificarTodo([...afectadas, ...candidatas]);
    const ids = new Set(afectadas.map((a) => a.id));
    const resultado = verificadas.map((v) => (ids.has(v.id) ? { ...v, version: (v.version || 1) + 1 } : v));
    await ponerVarios("conocimiento_afirmaciones", resultado);
    for (const a of resultado) this.#indexar(a);
    return resultado;
  }

  buscarSimilares(texto, limite = 5) {
    const v = vectorHashing(texto);
    return [...this.vectores.entries()]
      .map(([id, vec]) => ({ id, s: coseno(v, vec) }))
      .filter((x) => x.s > 0.7)
      .sort((a, b) => b.s - a.s)
      .slice(0, limite)
      .map((x) => this.cache.get(x.id))
      .filter(Boolean);
  }

  recuperar(consulta, { limite = 8, incluirDisputa = true } = {}) {
    const lexico = this.indice.buscar(consulta, 40);
    const v = vectorHashing(consulta);
    const vectorial = [...this.vectores.entries()]
      .map(([id, vec]) => ({ id, puntaje: coseno(v, vec) }))
      .filter((x) => x.puntaje > 0.2)
      .sort((a, b) => b.puntaje - a.puntaje)
      .slice(0, 40);
    const ahora = new Date().toISOString();
    return fusionarRangos([lexico, vectorial], 60, limite * 2)
      .map((r) => this.cache.get(r.id))
      .filter((a) => a && (incluirDisputa || a.estado !== "en_disputa"))
      .map((a) => ({ ...a, vigente: a.caduca > ahora }))
      .slice(0, limite);
  }

  async retirar(id, motivo) {
    const a = this.cache.get(id) || (await obtener("conocimiento_afirmaciones", id));
    if (!a) return false;
    const retirada = { ...a, estado: "retirada", motivo_retiro: motivo, revisada: new Date().toISOString() };
    await poner("conocimiento_afirmaciones", retirada);
    this.#indexar(retirada);
    return true;
  }

  resumen() {
    const porEstado = {};
    const porTema = {};
    for (const a of this.cache.values()) {
      porEstado[a.estado] = (porEstado[a.estado] || 0) + 1;
      porTema[a.tema] = (porTema[a.tema] || 0) + 1;
    }
    const temas = Object.entries(porTema).sort((x, y) => y[1] - x[1]).slice(0, 10);
    return { total: this.cache.size, porEstado, temasPrincipales: temas };
  }

  // Texto compacto para el contexto del modelo.
  formatearParaContexto(afirmaciones) {
    return afirmaciones.map((a, i) => {
      const fuentes = a.fuentes.slice(0, 2).map((f) => f.url).join(" · ");
      const aviso = !a.vigente ? " [posiblemente desactualizada]" : a.estado === "en_disputa" ? " [en disputa]" : "";
      return `[C${i + 1}] ${a.texto} (confianza ${a.confianza}, ${a.estado}${aviso}; fuentes: ${fuentes})`;
    }).join("\n");
  }
}
