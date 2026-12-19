// js/investigacion/conectores/codigo.js
// Repositorios de código públicos (búsqueda) y foros técnicos.
import { resultado } from "../cliente.js";
import { htmlATexto } from "../limpieza.js";

export const repositoriosCodigo = {
  nombre: "repositorios_codigo",
  dominios: ["api.github.com"],
  licencia: "según cada repositorio",

  async buscar(cliente, consulta, { limite = 5, senal } = {}) {
    const p = new URLSearchParams({ q: consulta, per_page: String(limite), sort: "stars" });
    const datos = await cliente.obtenerJSON(`https://api.github.com/search/repositories?${p}`, {
      fuente: "repositorios_codigo", limites: { porSegundo: 0.15, porDia: 300 }, ttl: 86400, senal,
      encabezados: { Accept: "application/vnd.github+json" },
    });
    return (datos.items || []).map((r) => resultado({
      titulo: r.full_name,
      url: r.html_url,
      fragmento: r.description || "",
      fecha: r.pushed_at?.slice(0, 10) ?? null,
      licencia: r.license?.spdx_id || "sin licencia declarada",
      fuente: "repositorios_codigo",
      tipo: "repositorio",
      extra: { estrellas: r.stargazers_count, archivado: r.archived },
    }));
  },
};

export const foroTecnico = {
  nombre: "foro_tecnico",
  dominios: ["api.stackexchange.com"],
  licencia: "CC BY-SA",

  async buscar(cliente, consulta, { limite = 5, sitio = "stackoverflow", senal } = {}) {
    const p = new URLSearchParams({
      order: "desc", sort: "relevance", q: consulta, site: sitio,
      pagesize: String(limite), filter: "withbody", accepted: "True",
    });
    const datos = await cliente.obtenerJSON(`https://api.stackexchange.com/2.3/search/advanced?${p}`, {
      fuente: "foro_tecnico", limites: { porSegundo: 1, porDia: 250 }, ttl: 86400, senal,
    });
    return (datos.items || []).map((q) => resultado({
      titulo: htmlATexto(q.title),
      url: q.link,
      fragmento: htmlATexto(q.body || "").slice(0, 800),
      fecha: new Date(q.last_activity_date * 1000).toISOString().slice(0, 10),
      licencia: this.licencia,
      fuente: "foro_tecnico",
      tipo: "pregunta",
      extra: { puntaje: q.score, respondida: q.is_answered },
    }));
  },
};
