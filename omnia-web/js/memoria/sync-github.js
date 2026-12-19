// js/memoria/sync-github.js
// Usa la API de contenidos. El token es de permisos mínimos (contenido de un repo).
const API = "https://api.github.com";
const RUTA = "omnia-memoria.json.enc";

function codificarB64Utf8(texto) {
  const bytes = new TextEncoder().encode(texto);
  let s = "";
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s);
}

function decodificarB64Utf8(b64) {
  const s = atob(b64.replace(/\n/g, ""));
  const bytes = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) bytes[i] = s.charCodeAt(i);
  return new TextDecoder().decode(bytes);
}

export class SyncGitHub {
  constructor({ token, propietario, repositorio }) {
    this.token = token;
    this.base = `${API}/repos/${encodeURIComponent(propietario)}/${encodeURIComponent(repositorio)}/contents/${RUTA}`;
  }

  #encabezados() {
    return {
      Authorization: `Bearer ${this.token}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
    };
  }

  async descargar() {
    const r = await fetch(this.base, { headers: this.#encabezados(), cache: "no-store" });
    if (r.status === 404) return { sobre: null, version: null };
    if (r.status === 401 || r.status === 403) throw new Error("El token no es válido o no tiene permiso sobre ese repositorio.");
    if (!r.ok) throw new Error(`Error al leer la memoria remota (${r.status})`);
    const datos = await r.json();
    return { sobre: JSON.parse(decodificarB64Utf8(datos.content)), version: datos.sha };
  }

  async subir(sobre, versionAnterior) {
    const cuerpo = {
      message: "Actualizar memoria cifrada de ÓMNIA",
      content: codificarB64Utf8(JSON.stringify(sobre)),
    };
    if (versionAnterior) cuerpo.sha = versionAnterior;
    const r = await fetch(this.base, {
      method: "PUT",
      headers: { ...this.#encabezados(), "Content-Type": "application/json" },
      body: JSON.stringify(cuerpo),
    });
    if (r.status === 409 || r.status === 422) return { conflicto: true };
    if (!r.ok) throw new Error(`Error al guardar la memoria remota (${r.status})`);
    const datos = await r.json();
    return { conflicto: false, version: datos.content.sha };
  }

  async probar() {
    const r = await fetch(this.base.replace(`/contents/${RUTA}`, ""), { headers: this.#encabezados() });
    if (!r.ok) throw new Error("No pude acceder al repositorio. Revisa el nombre y los permisos del token.");
    const repo = await r.json();
    if (!repo.private) throw new Error("Por seguridad, el repositorio debe ser privado.");
    return true;
  }
}
