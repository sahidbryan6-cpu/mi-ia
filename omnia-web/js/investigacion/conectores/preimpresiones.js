// js/investigacion/conectores/preimpresiones.js
// Preimpresiones científicas (Atom). Va por el proxy porque no ofrece CORS.
import { resultado } from "../cliente.js";
import { decodificarEntidades } from "../limpieza.js";

const LIMITES = { porSegundo: 0.33, porDia: 500 };

function etiqueta(xml, nombre) {
  const m = new RegExp(`<${nombre}[^>]*>([\\s\\S]*?)</${nombre}>`).exec(xml);
  return m ? decodificarEntidades(m[1]).replace(/\s+/g, " ").trim() : "";
}

export const preimpresiones = {
  nombre: "preimpresiones",
  dominios: ["export.arxiv.org"],
  licencia: "metadatos abiertos; cada artículo tiene su licencia",
  requiereProxy: true,

  async buscar(cliente, consulta, { limite = 5, senal } = {}) {
    const p = new URLSearchParams({ search_query: `all:${consulta}`, start: "0", max_results: String(limite) });
    const xml = await cliente.obtenerTexto(`https://export.arxiv.org/api/query?${p}`, {
      fuente: "preimpresiones", limites: LIMITES, ttl: 86400, viaProxy: true, senal,
    });
    const entradas = xml.split("<entry>").slice(1).map((e) => e.split("</entry>")[0]);
    return entradas.map((e) => resultado({
      titulo: etiqueta(e, "title"),
      url: etiqueta(e, "id"),
      fragmento: etiqueta(e, "summary").slice(0, 800),
      fecha: etiqueta(e, "published").slice(0, 10) || null,
      licencia: "ver la página del artículo",
      fuente: "preimpresiones",
      tipo: "preimpresion",
      extra: { advertencia: "preimpresión sin revisión por pares" },
    }));
  },
};
