// js/skills/cargador.js
const cache = new Map();

export async function cargarIndice(base = new URL("../../skills/", import.meta.url)) {
  const r = await fetch(new URL("indice.json", base));
  if (!r.ok) return [];
  return (await r.json()).skills;
}

const normalizar = (t) => t.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");

// El disparador debe aparecer como palabra o frase completa ("ui" no se activa con "quién").
function contiene(texto, disparador) {
  const d = normalizar(disparador).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return new RegExp(`(?<![\\p{L}\\p{N}])${d}(?![\\p{L}\\p{N}])`, "u").test(texto);
}

export function elegirSkills(indice, texto, tipos) {
  const t = normalizar(texto);
  const porFrase = indice.filter((s) => s.disparadores.some((d) => contiene(t, d)));
  const porTipo = indice.filter((s) => !porFrase.includes(s) && s.tipos.some((x) => tipos.includes(x)));
  return [...porFrase, ...porTipo].slice(0, 2);
}

export async function cargarSkill(skill, base = new URL("../../skills/", import.meta.url)) {
  if (cache.has(skill.nombre)) return cache.get(skill.nombre);
  const r = await fetch(new URL(skill.archivo, base));
  if (!r.ok) throw new Error(`No pude cargar la skill ${skill.nombre}`);
  const texto = await r.text();
  cache.set(skill.nombre, texto);
  return texto;
}
