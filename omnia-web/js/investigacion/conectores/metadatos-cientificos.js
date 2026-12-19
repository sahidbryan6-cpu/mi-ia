// js/investigacion/conectores/metadatos-cientificos.js
// Metadatos de publicaciones (DOI). Fila cortés con mailto.
import { resultado } from "../cliente.js";
import { htmlATexto } from "../limpieza.js";

const LIMITES = { porSegundo: 2, porDia: 5000 };

export const metadatosCientificos = {
  nombre: "metadatos_cientificos",
  dominios: ["api.crossref.org"],
  licencia: "metadatos abiertos",

  async buscar(cliente, consulta, { limite = 5, correo, senal } = {}) {
    const p = new URLSearchParams({
      "query.bibliographic": consulta,
      rows: String(limite),
      select: "DOI,title,author,issued,container-title,abstract,type,URL",
    });
    if (correo) p.set("mailto", correo);
    const datos = await cliente.obtenerJSON(`https://api.crossref.org/works?${p}`, {
      fuente: "metadatos_cientificos", limites: LIMITES, ttl: 7 * 86400, senal,
    });
    return (datos.message?.items || []).map((w) => {
      const partes = w.issued?.["date-parts"]?.[0] || [];
      return resultado({
        titulo: (w.title || ["(sin título)"])[0],
        url: w.URL || `https://doi.org/${w.DOI}`,
        fragmento: w.abstract ? htmlATexto(w.abstract).slice(0, 800) : "",
        fecha: partes.length ? partes.join("-") : null,
        licencia: this.licencia,
        fuente: "metadatos_cientificos",
        tipo: "articulo",
        extra: {
          doi: w.DOI,
          revista: (w["container-title"] || [])[0] || null,
          autores: (w.author || []).slice(0, 6).map((a) => [a.given, a.family].filter(Boolean).join(" ")),
        },
      });
    });
  },
};
