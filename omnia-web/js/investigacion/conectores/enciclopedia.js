// js/investigacion/conectores/enciclopedia.js
// Enciclopedia libre: búsqueda y extracto en texto plano. CORS anónimo con origin=*.
import { resultado } from "../cliente.js";
import { htmlATexto } from "../limpieza.js";

const LIMITES = { porSegundo: 2, porDia: 3000 };

function base(idioma) {
  if (!/^[a-z]{2,3}$/.test(idioma)) throw new Error("Idioma no válido");
  return `https://${idioma}.wikipedia.org/w/api.php`;
}

export const enciclopedia = {
  nombre: "enciclopedia",
  dominios: ["*.wikipedia.org"],
  licencia: "CC BY-SA 4.0",

  async buscar(cliente, consulta, { idioma = "es", limite = 5, senal } = {}) {
    const p = new URLSearchParams({
      action: "query", list: "search", srsearch: consulta, srlimit: String(limite),
      format: "json", formatversion: "2", origin: "*",
    });
    const datos = await cliente.obtenerJSON(`${base(idioma)}?${p}`, {
      fuente: "enciclopedia", limites: LIMITES, encabezados: cliente.encabezadosIdentidad(), ttl: 86400, senal,
    });
    return (datos.query?.search || []).map((r) => resultado({
      titulo: r.title,
      url: `https://${idioma}.wikipedia.org/wiki/${encodeURIComponent(r.title.replace(/ /g, "_"))}`,
      fragmento: htmlATexto(r.snippet || ""),
      fecha: r.timestamp?.slice(0, 10) ?? null,
      licencia: this.licencia,
      fuente: "enciclopedia",
      tipo: "enciclopedia",
    }));
  },

  async obtener(cliente, titulo, { idioma = "es", senal } = {}) {
    const p = new URLSearchParams({
      action: "query", prop: "extracts|info|revisions", explaintext: "1", exsectionformat: "plain",
      inprop: "url", rvprop: "timestamp", titles: titulo, redirects: "1",
      format: "json", formatversion: "2", origin: "*",
    });
    const datos = await cliente.obtenerJSON(`${base(idioma)}?${p}`, {
      fuente: "enciclopedia", limites: LIMITES, encabezados: cliente.encabezadosIdentidad(), ttl: 86400, senal,
    });
    const pagina = datos.query?.pages?.[0];
    if (!pagina || pagina.missing) return null;
    return {
      titulo: pagina.title,
      url: pagina.fullurl,
      texto: pagina.extract || "",
      fecha: pagina.revisions?.[0]?.timestamp?.slice(0, 10) ?? null,
      licencia: this.licencia,
      fuente: "enciclopedia",
    };
  },
};
