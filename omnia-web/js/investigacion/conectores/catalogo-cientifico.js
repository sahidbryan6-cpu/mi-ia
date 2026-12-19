// js/investigacion/conectores/catalogo-cientifico.js
// Catálogo científico abierto. Requiere clave gratuita del usuario (opcional).
import { resultado } from "../cliente.js";

const LIMITES = { porSegundo: 5, porDia: 2000 };

function reconstruirResumen(indiceInvertido) {
  if (!indiceInvertido) return "";
  const posiciones = [];
  for (const [palabra, lugares] of Object.entries(indiceInvertido)) {
    for (const p of lugares) posiciones[p] = palabra;
  }
  return posiciones.filter(Boolean).join(" ");
}

export const catalogoCientifico = {
  nombre: "catalogo_cientifico",
  dominios: ["api.openalex.org"],
  licencia: "CC0",

  async buscar(cliente, consulta, { limite = 5, clave, senal } = {}) {
    const p = new URLSearchParams({ search: consulta, "per-page": String(limite) });
    if (clave) p.set("api_key", clave);
    const datos = await cliente.obtenerJSON(`https://api.openalex.org/works?${p}`, {
      fuente: "catalogo_cientifico", limites: LIMITES, ttl: 7 * 86400, senal,
    });
    return (datos.results || []).map((w) => resultado({
      titulo: w.display_name || w.title || "(sin título)",
      url: w.doi || w.id,
      fragmento: reconstruirResumen(w.abstract_inverted_index).slice(0, 800),
      fecha: w.publication_date || null,
      licencia: this.licencia,
      fuente: "catalogo_cientifico",
      tipo: "articulo",
      extra: {
        citas: w.cited_by_count ?? null,
        accesoAbierto: w.open_access?.is_oa ?? null,
        urlAbierta: w.open_access?.oa_url ?? null,
        retractado: w.is_retracted ?? false,
      },
    }));
  },
};
