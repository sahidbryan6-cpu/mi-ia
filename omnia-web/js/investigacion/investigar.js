// js/investigacion/investigar.js
import { CONECTORES, RUTAS_POR_TIPO } from "./conectores/indice.js";
import { fragmentar } from "./limpieza.js";

export function clasificarConsulta(texto) {
  const t = texto.toLowerCase();
  if (/\b(estudio|investigaci[óo]n|art[íi]culo|paper|evidencia|ensayo cl[íi]nico|revista)\b/.test(t)) return "ciencia";
  if (/\b(c[óo]digo|error|javascript|python|api|funci[óo]n|librer[íi]a|compilar|excepci[óo]n)\b/.test(t)) return "programacion";
  if (/\b(poblaci[óo]n|capital|fecha de|naci[óo]|altura|superficie|fundad[oa])\b/.test(t)) return "dato_estructurado";
  if (/\b(hoy|actual|ahora|reciente|[úu]ltim[oa]s?|este a[ñn]o)\b/.test(t)) return "actualidad";
  return "general";
}

export async function investigar({ cliente, consulta, opciones = {}, alPaso = () => {}, senal }) {
  const tipo = opciones.tipo || clasificarConsulta(consulta);
  const rutas = (opciones.fuentes || RUTAS_POR_TIPO[tipo]).filter((n) => {
    const c = CONECTORES[n];
    return c && (!c.requiereProxy || cliente.proxy);
  });
  alPaso({ paso: "investigando", fuentes: rutas });

  const resultados = [];
  const errores = [];
  await Promise.all(rutas.map(async (nombre) => {
    try {
      const r = await CONECTORES[nombre].buscar(cliente, consulta, { ...opciones, senal });
      resultados.push(...r);
    } catch (e) {
      errores.push({ fuente: nombre, error: e.message });
    }
  }));

  // Lectura profunda de las mejores páginas de enciclopedia.
  const lecturas = [];
  const paraLeer = resultados.filter((r) => r.fuente === "enciclopedia").slice(0, opciones.leer ?? 2);
  if (paraLeer.length) alPaso({ paso: "leyendo" });
  for (const r of paraLeer) {
    try {
      const pagina = await CONECTORES.enciclopedia.obtener(cliente, r.titulo, { idioma: opciones.idioma || "es", senal });
      if (pagina?.texto) lecturas.push({ ...pagina, fragmentos: fragmentar(pagina.texto) });
    } catch (e) {
      errores.push({ fuente: "enciclopedia", error: e.message });
    }
  }
  return { tipo, consulta, resultados, lecturas, errores, fecha: new Date().toISOString() };
}

// Elige los fragmentos más útiles para el contexto (presupuesto en caracteres).
export function seleccionarEvidencia(investigacion, consulta, presupuesto = 6000) {
  const terminos = new Set(consulta.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").split(/\W+/).filter((t) => t.length > 2));
  const candidatos = [];
  for (const l of investigacion.lecturas) {
    for (const f of l.fragmentos) {
      const norm = f.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
      let puntaje = 0;
      for (const t of terminos) if (norm.includes(t)) puntaje++;
      candidatos.push({ texto: f, puntaje, titulo: l.titulo, url: l.url, fecha: l.fecha });
    }
  }
  for (const r of investigacion.resultados) {
    if (r.fragmento) candidatos.push({ texto: r.fragmento, puntaje: 0.5, titulo: r.titulo, url: r.url, fecha: r.fecha });
  }
  candidatos.sort((a, b) => b.puntaje - a.puntaje);
  const elegidos = [];
  let usado = 0;
  for (const c of candidatos) {
    if (usado + c.texto.length > presupuesto) continue;
    elegidos.push(c);
    usado += c.texto.length;
  }
  return elegidos;
}
