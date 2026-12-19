// js/investigacion/limpieza.js
// Convierte HTML a texto plano sin DOM (seguro en workers y en Node).

const ENTIDADES = {
  amp: "&", lt: "<", gt: ">", quot: "\"", apos: "'", nbsp: " ",
  aacute: "á", eacute: "é", iacute: "í", oacute: "ó", uacute: "ú", ntilde: "ñ",
  Aacute: "Á", Eacute: "É", Iacute: "Í", Oacute: "Ó", Uacute: "Ú", Ntilde: "Ñ",
  uuml: "ü", Uuml: "Ü", iexcl: "¡", iquest: "¿", laquo: "«", raquo: "»", mdash: "—", ndash: "–", hellip: "…",
};

export function decodificarEntidades(texto) {
  return texto.replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi, (m, e) => {
    if (e[0] === "#") {
      const n = e[1] === "x" || e[1] === "X" ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10);
      return Number.isFinite(n) && n > 0 && n < 0x110000 ? String.fromCodePoint(n) : "";
    }
    return ENTIDADES[e] ?? m;
  });
}

export function htmlATexto(html, { maxCaracteres = 200000 } = {}) {
  let t = String(html).slice(0, maxCaracteres * 3);
  t = t.replace(/<!--[\s\S]*?-->/g, " ");
  t = t.replace(/<(script|style|noscript|template|svg|iframe|object)[\s\S]*?<\/\1>/gi, " ");
  t = t.replace(/<(br|\/p|\/div|\/li|\/h[1-6]|\/tr|\/section|\/article)\s*\/?>/gi, "\n");
  t = t.replace(/<li[^>]*>/gi, "\n• ");
  t = t.replace(/<[^>]+>/g, " ");
  t = decodificarEntidades(t);
  t = t.replace(/[ \t\f\v]+/g, " ").replace(/\n\s*\n\s*\n+/g, "\n\n").trim();
  return t.slice(0, maxCaracteres);
}

export function extraerTitulo(html) {
  const m = /<title[^>]*>([\s\S]*?)<\/title>/i.exec(html);
  return m ? decodificarEntidades(m[1]).trim().slice(0, 300) : "";
}

export function recortar(texto, max = 600) {
  if (texto.length <= max) return texto;
  const corte = texto.lastIndexOf(" ", max);
  return `${texto.slice(0, corte > 0 ? corte : max)}…`;
}

// Divide un texto largo en fragmentos con solapamiento para leerlo por partes.
export function fragmentar(texto, { tam = 1800, solape = 200 } = {}) {
  const parrafos = texto.split(/\n{2,}/);
  const salida = [];
  let actual = "";
  for (const p of parrafos) {
    if ((actual + "\n\n" + p).length > tam && actual) {
      salida.push(actual);
      actual = actual.slice(-solape) + "\n\n" + p;
    } else {
      actual = actual ? `${actual}\n\n${p}` : p;
    }
  }
  if (actual) salida.push(actual);
  return salida;
}
