// js/ui/textos.js
// Español de México por defecto (Paso 27); inglés como segundo idioma de la interfaz.
let textos = {};
let actual = null;

export const IDIOMAS = { "es-MX": "Español (México)", en: "English" };
const CLAVE_PREFERENCIA = "omnia.idioma";

// "auto" (o nada) sigue al navegador: en-US → en, es-AR → es-MX; cualquier otro → es-MX.
export function resolverIdioma(preferido, navegador = "") {
  if (preferido && preferido !== "auto" && IDIOMAS[preferido]) return preferido;
  const base = String(navegador).toLowerCase().split("-")[0];
  return base === "en" ? "en" : "es-MX";
}

export function preferenciaIdioma() {
  try { return localStorage.getItem(CLAVE_PREFERENCIA) || "auto"; } catch { return "auto"; }
}

export function guardarPreferenciaIdioma(valor) {
  localStorage.setItem(CLAVE_PREFERENCIA, valor);
}

export const idiomaActual = () => actual;

export async function cargarTextos(idioma = resolverIdioma(preferenciaIdioma(), navigator.language)) {
  const candidatos = [idioma, "es-MX"].filter((c, i, a) => IDIOMAS[c] && a.indexOf(c) === i);
  for (const c of candidatos) {
    try {
      const r = await fetch(new URL(`../../i18n/${c}.json`, import.meta.url));
      if (r.ok) {
        textos = await r.json();
        actual = c;
        document.documentElement.lang = c === "en" ? "en" : "es";
        return c;
      }
    } catch { /* probar el siguiente */ }
  }
  return null;
}

// Traduce los textos fijos de la página marcados con data-i18n, data-i18n-placeholder y data-i18n-aria.
export function aplicarTextos(raiz = document) {
  for (const el of raiz.querySelectorAll("[data-i18n]")) {
    const valor = t(el.dataset.i18n);
    if (valor !== el.dataset.i18n) el.textContent = valor;
    if (el.hidden !== undefined && el.id === "aviso-idioma") el.hidden = !valor;
  }
  for (const el of raiz.querySelectorAll("[data-i18n-placeholder]")) el.placeholder = t(el.dataset.i18nPlaceholder);
  for (const el of raiz.querySelectorAll("[data-i18n-aria]")) el.setAttribute("aria-label", t(el.dataset.i18nAria));
  const titulo = t("app.lema");
  if (titulo !== "app.lema") document.title = `ÓMNIA — ${titulo}`;
}

export function t(clave, variables = {}) {
  let s = textos[clave] ?? clave;
  for (const [k, v] of Object.entries(variables)) s = s.replaceAll(`{${k}}`, String(v));
  return s;
}
