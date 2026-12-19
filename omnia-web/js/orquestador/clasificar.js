// js/orquestador/clasificar.js
// Clasificación por reglas (rápida y explicable). El modelo solo desempata.
// \b de JavaScript no reconoce letras acentuadas como parte de palabra, así que se
// usan límites Unicode explícitos.

const I = "(?<![\\p{L}\\p{N}_])";
const F = "(?![\\p{L}\\p{N}_])";
const r = (cuerpo) => new RegExp(cuerpo.replaceAll("<", I).replaceAll(">", F), "iu");

const REGLAS = [
  { tipo: "saludo", re: /^(hola|buen[oa]s( d[íi]as| tardes| noches)?|qu[ée] tal|hey|saludos)[\s!.,¿?]*$/iu },
  { tipo: "memoria_guardar", re: r("<(recuerda|guarda|anota|apunta)>.{0,15}<(que|esto|mi|me)>") },
  { tipo: "memoria_olvidar", re: r("<(olvida|borra de tu memoria|ya no recuerdes)>") },
  { tipo: "sobre_usuario", re: r("<(mi nombre|c[óo]mo me llamo|qu[ée] sabes de m[íi]|d[óo]nde vivo|mis preferencias)>") },
  { tipo: "calculo", re: /(\d+\s*[-+*/^%]\s*\d+)|(?<![\p{L}\p{N}_])(calcula|cu[áa]nto es|porcentaje|promedio|suma|ra[íi]z|derivada|integral)(?![\p{L}\p{N}_])/iu },
  { tipo: "programacion", re: r("<(c[óo]digo|programa|funci[óo]n|script|javascript|python|html|css|sql|error|bug|compila|compilar|api)>") },
  { tipo: "archivo", re: r("<(archivo|documento|pdf|excel|word|csv|tabla adjunta|este adjunto)>") },
  { tipo: "medios", re: r("<(imagen|foto|video|audio|grabaci[óo]n|animaci[óo]n|recorta|subt[íi]tulos|fondo de la imagen)>") },
  { tipo: "autoconocimiento", re: r("<(qu[ée] aprendiste|qu[ée] sabes hacer|qu[ée] eres|tu conocimiento|qu[ée] est[áa]s investigando)>") },
  { tipo: "sensible", re: r("(suicid|autolesi|me quiero morir|abuso|violencia|sobredosis)") },
];

const SENAL_ACTUAL = r("<(hoy|actualmente|actual|ahora|recientes?|[úu]ltim[oa]s?|este a[ñn]o|sigue|todav[íi]a)>");
const BUSQUEDA_ACTUAL = r("<(noticias|precio|cu[áa]nto cuesta|qui[ée]n es el actual)>");

function esPregunta(texto) {
  const t = texto.trim();
  return /[?¿]/.test(t) || /^(qu[ée]|c[óo]mo|cu[áa]l|cu[áa]ndo|d[óo]nde|qui[ée]n|por qu[ée]|cu[áa]nto)(?![\p{L}])/iu.test(t);
}

export function clasificar(texto, { adjuntos = [] } = {}) {
  const tipos = new Set();
  for (const regla of REGLAS) if (regla.re.test(texto)) tipos.add(regla.tipo);
  // "Actual" solo cuando se busca información, no en frases como "hoy fue un buen día".
  if (BUSQUEDA_ACTUAL.test(texto) || (SENAL_ACTUAL.test(texto) && esPregunta(texto))) tipos.add("actual");
  if (adjuntos.length) tipos.add(adjuntos.some((a) => /^(image|audio|video)\//.test(a.tipo)) ? "medios" : "archivo");
  if (!tipos.size) tipos.add(esPregunta(texto) ? "factual" : "conversacion");
  return [...tipos];
}

export function necesitaInvestigar(tipos, coberturaConocimiento) {
  if (tipos.includes("actual")) return true;
  if (tipos.includes("factual") && coberturaConocimiento < 0.6) return true;
  return false;
}
