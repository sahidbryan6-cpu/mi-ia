// js/memoria/sync-drive.js
// Permiso limitado a la carpeta oculta de datos de la aplicación.
const ALCANCE = "https://www.googleapis.com/auth/drive.appdata";
const NOMBRE = "omnia-memoria.json.enc";

export function urlAutorizacion({ idCliente, redireccion, estado }) {
  const p = new URLSearchParams({
    client_id: idCliente,
    redirect_uri: redireccion,
    response_type: "token",
    scope: ALCANCE,
    include_granted_scopes: "true",
    state: estado,
    prompt: "consent",
  });
  return `https://accounts.google.com/o/oauth2/v2/auth?${p}`;
}

// Abre una ventana de autorización y lee el token del fragmento de la URL de regreso.
export function autorizar({ idCliente, redireccion }) {
  const estado = crypto.randomUUID();
  const ventana = window.open(urlAutorizacion({ idCliente, redireccion, estado }), "omnia-drive", "width=480,height=640");
  return new Promise((resolver, rechazar) => {
    const intervalo = setInterval(() => {
      try {
        if (!ventana || ventana.closed) {
          clearInterval(intervalo);
          rechazar(new Error("Se cerró la ventana de autorización"));
          return;
        }
        const url = new URL(ventana.location.href);
        if (url.origin !== location.origin) return;
        const p = new URLSearchParams(url.hash.slice(1));
        clearInterval(intervalo);
        ventana.close();
        if (p.get("state") !== estado) return rechazar(new Error("Estado inválido en la autorización"));
        if (p.get("error")) return rechazar(new Error(`Autorización rechazada: ${p.get("error")}`));
        resolver({ token: p.get("access_token"), expira: Date.now() + Number(p.get("expires_in")) * 1000 });
      } catch {
        // Mientras la ventana está en el dominio del proveedor, no se puede leer; se espera.
      }
    }, 400);
  });
}

export class SyncDrive {
  constructor({ token }) {
    this.token = token;
  }

  #enc(extra = {}) {
    return { Authorization: `Bearer ${this.token}`, ...extra };
  }

  async #buscarArchivo() {
    const q = encodeURIComponent(`name='${NOMBRE}' and trashed=false`);
    const r = await fetch(`https://www.googleapis.com/drive/v3/files?spaces=appDataFolder&q=${q}&fields=files(id,version)`, { headers: this.#enc() });
    if (r.status === 401) throw new Error("La autorización expiró; vuelve a conectar tu nube.");
    if (!r.ok) throw new Error(`Error al buscar la memoria remota (${r.status})`);
    const { files } = await r.json();
    return files[0] || null;
  }

  async descargar() {
    const archivo = await this.#buscarArchivo();
    if (!archivo) return { sobre: null, version: null };
    const r = await fetch(`https://www.googleapis.com/drive/v3/files/${archivo.id}?alt=media`, { headers: this.#enc() });
    if (!r.ok) throw new Error(`Error al leer la memoria remota (${r.status})`);
    this.idArchivo = archivo.id;
    return { sobre: await r.json(), version: archivo.version };
  }

  async subir(sobre, versionAnterior) {
    const actual = await this.#buscarArchivo();
    if (actual && versionAnterior && actual.version !== versionAnterior) return { conflicto: true };
    const contenido = JSON.stringify(sobre);
    if (!actual) {
      const limite = `omnia${crypto.randomUUID()}`;
      const metadatos = JSON.stringify({ name: NOMBRE, parents: ["appDataFolder"] });
      const cuerpo = `--${limite}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n${metadatos}\r\n--${limite}\r\nContent-Type: application/json\r\n\r\n${contenido}\r\n--${limite}--`;
      const r = await fetch("https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&fields=id,version", {
        method: "POST",
        headers: this.#enc({ "Content-Type": `multipart/related; boundary=${limite}` }),
        body: cuerpo,
      });
      if (!r.ok) throw new Error(`Error al crear la memoria remota (${r.status})`);
      const d = await r.json();
      return { conflicto: false, version: d.version };
    }
    const r = await fetch(`https://www.googleapis.com/upload/drive/v3/files/${actual.id}?uploadType=media&fields=id,version`, {
      method: "PATCH",
      headers: this.#enc({ "Content-Type": "application/json" }),
      body: contenido,
    });
    if (!r.ok) throw new Error(`Error al guardar la memoria remota (${r.status})`);
    const d = await r.json();
    return { conflicto: false, version: d.version };
  }
}
