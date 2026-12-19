// js/investigacion/conectores/datos-estructurados.js
// Base de datos estructurada libre: entidades, propiedades y valores con referencias.
import { resultado } from "../cliente.js";

const API = "https://www.wikidata.org/w/api.php";
const LIMITES = { porSegundo: 2, porDia: 3000 };

export const datosEstructurados = {
  nombre: "datos_estructurados",
  dominios: ["www.wikidata.org"],
  licencia: "CC0",

  async buscar(cliente, consulta, { idioma = "es", limite = 5, senal } = {}) {
    const p = new URLSearchParams({
      action: "wbsearchentities", search: consulta, language: idioma, uselang: idioma,
      limit: String(limite), format: "json", origin: "*",
    });
    const datos = await cliente.obtenerJSON(`${API}?${p}`, {
      fuente: "datos_estructurados", limites: LIMITES, encabezados: cliente.encabezadosIdentidad(), ttl: 86400, senal,
    });
    return (datos.search || []).map((e) => resultado({
      titulo: `${e.label}${e.description ? ` — ${e.description}` : ""}`,
      url: `https://www.wikidata.org/wiki/${e.id}`,
      fragmento: e.description || "",
      licencia: this.licencia,
      fuente: "datos_estructurados",
      tipo: "entidad",
      extra: { idEntidad: e.id },
    }));
  },

  async entidad(cliente, id, { idioma = "es", senal } = {}) {
    if (!/^Q\d+$/.test(id)) throw new Error("Identificador de entidad no válido");
    const p = new URLSearchParams({
      action: "wbgetentities", ids: id, languages: `${idioma}|en`, props: "labels|descriptions|claims|sitelinks",
      format: "json", origin: "*",
    });
    const datos = await cliente.obtenerJSON(`${API}?${p}`, {
      fuente: "datos_estructurados", limites: LIMITES, encabezados: cliente.encabezadosIdentidad(), ttl: 86400, senal,
    });
    const e = datos.entities?.[id];
    if (!e) return null;
    const etiqueta = e.labels?.[idioma]?.value || e.labels?.en?.value || id;
    const afirmaciones = [];
    for (const [propiedad, lista] of Object.entries(e.claims || {})) {
      // Primero los valores preferidos (el dato vigente, p. ej. el último censo); si no hay,
      // los primeros no obsoletos. Sin esto, el valor vigente podía quedar fuera del recorte.
      const preferidos = lista.filter((c) => c.rank === "preferred");
      const elegidos = (preferidos.length ? preferidos : lista.filter((c) => c.rank !== "deprecated")).slice(0, 5);
      for (const c of elegidos) {
        const valor = c.mainsnak?.datavalue?.value;
        if (valor === undefined) continue;
        afirmaciones.push({
          propiedad,
          valor: typeof valor === "object" ? (valor.id || valor.time || valor.amount || valor.text || JSON.stringify(valor)) : String(valor),
          rango: c.rank,
          tieneReferencias: Array.isArray(c.references) && c.references.length > 0,
        });
      }
    }
    return { id, etiqueta, descripcion: e.descriptions?.[idioma]?.value || "", afirmaciones, licencia: this.licencia };
  },
};
