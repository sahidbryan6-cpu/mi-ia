// js/conocimiento/verificar.js
// Agrupa afirmaciones equivalentes, mide independencia de fuentes y asigna estado.
import { vectorHashing, coseno } from "../memoria/vectores.js";

const PESO_FUENTE = {
  datos_estructurados: 0.8,
  enciclopedia: 0.7,
  catalogo_cientifico: 0.85,
  metadatos_cientificos: 0.85,
  preimpresiones: 0.55,
  foro_tecnico: 0.5,
  repositorios_codigo: 0.5,
  pagina: 0.4,
};

function numeros(texto) {
  return (texto.match(/-?\d[\d.,]*/g) || []).map((n) => Number(n.replace(/,/g, ""))).filter(Number.isFinite);
}

function dominio(url) {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

// Dos textos casi idénticos de dominios distintos probablemente se copian.
export function pareceCopia(textoA, textoB) {
  return coseno(vectorHashing(textoA), vectorHashing(textoB)) > 0.97;
}

export function equivalentes(a, b) {
  const sim = coseno(vectorHashing(a.texto), vectorHashing(b.texto));
  if (sim < 0.75) return { equivalentes: false, contradiccion: false };
  const na = numeros(a.texto);
  const nb = numeros(b.texto);
  if (na.length && nb.length) {
    const mismos = na.length === nb.length && na.every((x, i) => Math.abs(x - nb[i]) <= Math.max(1, Math.abs(x) * 0.02));
    return { equivalentes: mismos, contradiccion: !mismos && sim > 0.85 };
  }
  const negA = /\bno\b|\bnunca\b|\bjam[áa]s\b/i.test(a.texto);
  const negB = /\bno\b|\bnunca\b|\bjam[áa]s\b/i.test(b.texto);
  if (negA !== negB && sim > 0.8) return { equivalentes: false, contradiccion: true };
  return { equivalentes: sim > 0.85, contradiccion: false };
}

export function agrupar(afirmaciones) {
  const grupos = [];
  for (const a of afirmaciones) {
    let destino = null;
    for (const g of grupos) {
      const r = equivalentes(g.representante, a);
      if (r.equivalentes) { destino = g; break; }
      if (r.contradiccion) g.contradicciones.push(a);
    }
    if (destino) destino.miembros.push(a);
    else grupos.push({ representante: a, miembros: [a], contradicciones: [] });
  }
  return grupos;
}

export function fuentesIndependientes(miembros) {
  const vistos = [];
  for (const m of miembros) {
    for (const f of m.fuentes) {
      const d = dominio(f.url);
      const copia = vistos.some((v) => v.dominio === d || (m.citas[0] && v.cita && pareceCopia(m.citas[0], v.cita)));
      if (!copia) vistos.push({ dominio: d, tipo: f.tipo || "pagina", cita: m.citas[0] });
    }
  }
  return vistos;
}

export function calcularConfianza(independientes, contradicciones) {
  if (!independientes.length) return 0;
  let p = 1;
  for (const f of independientes) p *= 1 - (PESO_FUENTE[f.tipo] ?? 0.4);
  let confianza = 1 - p;
  if (contradicciones.length) confianza *= 0.4;
  return Math.round(confianza * 100) / 100;
}

export function estadoPara(independientes, contradicciones, confianza) {
  if (contradicciones.length) return "en_disputa";
  if (independientes.length >= 2 && confianza >= 0.85) return "verificada";
  return "una_fuente";
}

export function verificarGrupo(grupo) {
  const independientes = fuentesIndependientes(grupo.miembros);
  const confianza = calcularConfianza(independientes, grupo.contradicciones);
  const base = grupo.representante;
  return {
    ...base,
    fuentes: grupo.miembros.flatMap((m) => m.fuentes).filter((f, i, arr) => arr.findIndex((x) => x.url === f.url) === i),
    citas: grupo.miembros.flatMap((m) => m.citas).slice(0, 5),
    confianza,
    estado: estadoPara(independientes, grupo.contradicciones, confianza),
    contradice: grupo.contradicciones.map((c) => ({ texto: c.texto, fuentes: c.fuentes })),
    revisada: new Date().toISOString(),
  };
}

export function verificarTodo(afirmaciones) {
  return agrupar(afirmaciones).map(verificarGrupo);
}
