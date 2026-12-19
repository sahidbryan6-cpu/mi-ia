// js/ui/estudio-comun.js
// Utilidades de DOM compartidas por las herramientas del Estudio.

export function el(etiqueta, atributos = {}, ...hijos) {
  const e = document.createElement(etiqueta);
  for (const [k, v] of Object.entries(atributos)) {
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "texto") e.textContent = v;
    else e.setAttribute(k, v);
  }
  e.append(...hijos.filter(Boolean));
  return e;
}

export function descargar(blob, nombre) {
  const a = el("a", { href: URL.createObjectURL(blob), download: nombre });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

export function campoTexto(id, etiqueta, filas = 8, valor = "") {
  const area = el("textarea", { id, rows: String(filas), spellcheck: "false" });
  area.value = valor;
  return [el("label", { for: id, texto: etiqueta }), area];
}

export function salida(id) {
  return el("pre", { id, class: "salida", role: "status", "aria-live": "polite" });
}
