// js/herramientas/medios/subtitulos.js
function aMs(t) {
  const m = /(?:(\d+):)?(\d{1,2}):(\d{2})[,.](\d{3})/.exec(t.trim());
  if (!m) throw new Error(`Tiempo inválido: ${t}`);
  return ((Number(m[1] || 0) * 60 + Number(m[2])) * 60 + Number(m[3])) * 1000 + Number(m[4]);
}

function deMs(ms, separador = ",") {
  const h = Math.floor(ms / 3600000);
  const m = Math.floor((ms % 3600000) / 60000);
  const s = Math.floor((ms % 60000) / 1000);
  const r = ms % 1000;
  const p = (n, l = 2) => String(n).padStart(l, "0");
  return `${p(h)}:${p(m)}:${p(s)}${separador}${p(r, 3)}`;
}

export function leerSubtitulos(texto) {
  const bloques = texto.replace(/\r/g, "").replace(/^WEBVTT[^\n]*\n/, "").split(/\n{2,}/);
  const salida = [];
  for (const b of bloques) {
    const lineas = b.split("\n").filter(Boolean);
    const i = lineas.findIndex((l) => l.includes("-->"));
    if (i < 0) continue;
    const [ini, fin] = lineas[i].split("-->");
    salida.push({ inicio: aMs(ini), fin: aMs(fin.split(" ").filter(Boolean)[0]), texto: lineas.slice(i + 1).join("\n") });
  }
  return salida;
}

export function escribirSrt(subs) {
  return subs.map((s, i) => `${i + 1}\n${deMs(s.inicio)} --> ${deMs(s.fin)}\n${s.texto}`).join("\n\n") + "\n";
}

export function escribirVtt(subs) {
  return "WEBVTT\n\n" + subs.map((s) => `${deMs(s.inicio, ".")} --> ${deMs(s.fin, ".")}\n${s.texto}`).join("\n\n") + "\n";
}

export function desplazar(subs, ms) {
  return subs.map((s) => ({ ...s, inicio: Math.max(0, s.inicio + ms), fin: Math.max(0, s.fin + ms) }));
}

// Divide un texto en subtítulos de máximo 42 caracteres por línea y 2 líneas,
// repartiendo el tiempo según la longitud.
export function textoASubtitulos(texto, inicioMs, finMs) {
  const palabras = texto.split(/\s+/).filter(Boolean);
  const bloques = [];
  let actual = [];
  for (const p of palabras) {
    if ([...actual, p].join(" ").length > 84) {
      bloques.push(actual.join(" "));
      actual = [];
    }
    actual.push(p);
  }
  if (actual.length) bloques.push(actual.join(" "));
  const total = bloques.reduce((s, b) => s + b.length, 0) || 1;
  let t = inicioMs;
  return bloques.map((b) => {
    const dur = Math.round(((finMs - inicioMs) * b.length) / total);
    const corte = b.length > 42 ? b.lastIndexOf(" ", 42) : -1;
    const textoBloque = corte > 0 ? `${b.slice(0, corte)}\n${b.slice(corte + 1)}` : b;
    const s = { inicio: t, fin: t + dur, texto: textoBloque };
    t += dur;
    return s;
  });
}
