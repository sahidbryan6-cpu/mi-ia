// js/memoria/cifrado.js
// PBKDF2-SHA-256 → AES-GCM-256. Formato versionado. La frase nunca se guarda.

const ITERACIONES = 600000;
const codificador = new TextEncoder();
const decodificador = new TextDecoder();

export function aBase64(bytes) {
  let s = "";
  const b = new Uint8Array(bytes);
  for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode(...b.subarray(i, i + 0x8000));
  return btoa(s);
}

export function deBase64(texto) {
  const s = atob(texto);
  const b = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) b[i] = s.charCodeAt(i);
  return b;
}

export async function derivarClave(frase, sal, iteraciones = ITERACIONES) {
  const material = await crypto.subtle.importKey("raw", codificador.encode(frase.normalize("NFC")), "PBKDF2", false, ["deriveKey"]);
  return crypto.subtle.deriveKey(
    { name: "PBKDF2", hash: "SHA-256", salt: sal, iterations: iteraciones },
    material,
    { name: "AES-GCM", length: 256 },
    false,
    ["encrypt", "decrypt"],
  );
}

export async function cifrarConFrase(frase, objeto) {
  const sal = crypto.getRandomValues(new Uint8Array(16));
  const clave = await derivarClave(frase, sal);
  return cifrarConClave(clave, objeto, { sal, iteraciones: ITERACIONES });
}

export async function cifrarConClave(clave, objeto, { sal, iteraciones }) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const datos = codificador.encode(JSON.stringify(objeto));
  const cifrado = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, clave, datos);
  return {
    v: 1,
    kdf: "pbkdf2-sha256",
    it: iteraciones,
    sal: aBase64(sal),
    iv: aBase64(iv),
    datos: aBase64(cifrado),
  };
}

export async function descifrarConFrase(frase, sobre) {
  if (sobre?.v !== 1 || sobre.kdf !== "pbkdf2-sha256") throw new Error("Formato de cifrado desconocido");
  const clave = await derivarClave(frase, deBase64(sobre.sal), sobre.it);
  return descifrarConClave(clave, sobre);
}

export async function descifrarConClave(clave, sobre) {
  try {
    const claro = await crypto.subtle.decrypt({ name: "AES-GCM", iv: deBase64(sobre.iv) }, clave, deBase64(sobre.datos));
    return JSON.parse(decodificador.decode(claro));
  } catch {
    throw new Error("No se pudo descifrar: la frase es incorrecta o el archivo fue alterado.");
  }
}

// Frase de recuperación: 12 palabras de una lista de 2048 (128 bits + verificación simple).
export function generarFraseRecuperacion(lista) {
  if (!Array.isArray(lista) || lista.length !== 2048) throw new Error("La lista debe tener 2048 palabras");
  const aleatorios = crypto.getRandomValues(new Uint16Array(12));
  return Array.from(aleatorios, (n) => lista[n % 2048]).join(" ");
}

// Clave local no extraíble para "recordar en este dispositivo".
export async function claveLocal() {
  const { obtener, poner } = await import("../datos/almacen.js");
  const guardada = await obtener("ajustes", "clave_local");
  if (guardada?.valor) return guardada.valor;
  const clave = await crypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
  await poner("ajustes", { clave: "clave_local", valor: clave });
  return clave;
}
