// Paso 31 — actualización segura de modelos. OPFS y la red se simulan en memoria.
import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import {
  usarRaizParaPruebas, ajustarReintentosParaPruebas, prepararTalla, leerActiva,
  volverAVersionAnterior, LectorPesos,
} from "../js/motor/pesos.js";

class Archivo {
  datos = new Uint8Array(0);
  async getFile() { return new Blob([this.datos]); }
  async createWritable() {
    const partes = [];
    return {
      write: async (d) => partes.push(typeof d === "string" ? new TextEncoder().encode(d) : new Uint8Array(d)),
      close: async () => { this.datos = new Uint8Array(await new Blob(partes).arrayBuffer()); },
    };
  }
}

class Carpeta {
  hijos = new Map();
  #obtener(nombre, crear, Clase) {
    let h = this.hijos.get(nombre);
    if (!h) {
      if (!crear) throw new DOMException(`${nombre} no existe`, "NotFoundError");
      h = new Clase();
      this.hijos.set(nombre, h);
    }
    return h;
  }
  async getDirectoryHandle(n, { create = false } = {}) { return this.#obtener(n, create, Carpeta); }
  async getFileHandle(n, { create = false } = {}) { return this.#obtener(n, create, Archivo); }
  async removeEntry(n) { this.hijos.delete(n); }
  async *entries() { for (const e of [...this.hijos]) yield e; }
}

const sha = async (b) => Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", b)), (x) => x.toString(16).padStart(2, "0")).join("");

// Un "modelo" de 8 bytes en dos fragmentos: cada versión llena sus bytes con su número.
async function servidor(version) {
  const frags = [new Uint8Array(4).fill(version), new Uint8Array(4).fill(version + 100)];
  const cabecera = {
    version: `v${version}`, formato: 1, config: {},
    tensores: [{ nombre: "t", tipo: "f32", desp: 0, bytes: 8, forma: [2] }],
    fragmentos: await Promise.all(frags.map(async (f, i) => ({ archivo: `w-00${i}.bin`, bytes: 4, sha256: await sha(f) }))),
  };
  return { cabecera, archivos: { "w-000.bin": frags[0], "w-001.bin": frags[1] } };
}

// fetch falso: `cortarEn` simula que la conexión se cae al pedir ese archivo.
function red(srv, { sinConexion = false, cortarEn = null } = {}) {
  const pedidos = [];
  const fetchFn = async (url) => {
    const nombre = url.split("/").pop();
    pedidos.push(nombre);
    if (sinConexion || nombre === cortarEn) throw new TypeError("Failed to fetch");
    if (nombre === "cabecera.json") return new Response(JSON.stringify(srv.cabecera));
    return new Response(srv.archivos[nombre]);
  };
  return { fetchFn, pedidos };
}

async function bytesDe(talla) {
  const lector = await LectorPesos.abrir(talla);
  return Array.from(new Uint8Array((await lector.tensor("t")).datos));
}

beforeEach(() => {
  usarRaizParaPruebas(new Carpeta());
  ajustarReintentosParaPruebas(2, 1);
});

test("instala la primera versión y la marca como activa", async () => {
  const { fetchFn } = red(await servidor(1));
  const r = await prepararTalla("/m", "diminuto", { fetchFn });
  assert.equal(r.version, "v1");
  assert.deepEqual(await leerActiva("diminuto"), { version: "v1", anterior: null });
  assert.deepEqual(await bytesDe("diminuto"), [1, 1, 1, 1, 101, 101, 101, 101]);
});

test("cortar la conexión a mitad de la actualización deja la versión anterior funcionando", async () => {
  await prepararTalla("/m", "diminuto", red(await servidor(1)));
  const avisos = [];
  const r = await prepararTalla("/m", "diminuto", { ...red(await servidor(2), { cortarEn: "w-001.bin" }), alAviso: (m) => avisos.push(m) });
  assert.equal(r.version, "v1", "se usa de inmediato la versión anterior");
  assert.equal(await r.actualizacion, null, "la actualización no se completó");
  assert.deepEqual(await leerActiva("diminuto"), { version: "v1", anterior: null });
  assert.deepEqual(await bytesDe("diminuto"), [1, 1, 1, 1, 101, 101, 101, 101], "v1 sigue intacta");
  assert.ok(avisos.some((m) => /pendiente/.test(m)));
});

test("sin conexión usa la versión guardada", async () => {
  await prepararTalla("/m", "diminuto", red(await servidor(1)));
  const r = await prepararTalla("/m", "diminuto", red(await servidor(2), { sinConexion: true }));
  assert.equal(r.version, "v1");
  assert.deepEqual(await bytesDe("diminuto"), [1, 1, 1, 1, 101, 101, 101, 101]);
});

test("al volver la conexión reanuda, activa la nueva y conserva la anterior", async () => {
  await prepararTalla("/m", "diminuto", red(await servidor(1)));
  const v2 = await servidor(2);
  await (await prepararTalla("/m", "diminuto", red(v2, { cortarEn: "w-001.bin" }))).actualizacion;
  const conexion = red(v2);
  const r = await prepararTalla("/m", "diminuto", conexion);
  assert.equal(await r.actualizacion, "v2");
  assert.ok(!conexion.pedidos.includes("w-000.bin"), "el fragmento ya verificado no se vuelve a descargar");
  assert.deepEqual(await leerActiva("diminuto"), { version: "v2", anterior: "v1" });
  assert.deepEqual(await bytesDe("diminuto"), [2, 2, 2, 2, 102, 102, 102, 102]);
});

test("se puede volver a la versión anterior y solo se guardan dos versiones", async () => {
  await prepararTalla("/m", "diminuto", red(await servidor(1)));
  await (await prepararTalla("/m", "diminuto", red(await servidor(2)))).actualizacion;
  assert.equal(await volverAVersionAnterior("diminuto"), "v1");
  assert.deepEqual(await bytesDe("diminuto"), [1, 1, 1, 1, 101, 101, 101, 101]);
  await (await prepararTalla("/m", "diminuto", red(await servidor(3)))).actualizacion;
  assert.deepEqual(await leerActiva("diminuto"), { version: "v3", anterior: "v1" });
  const carpeta = await (await (await import("../js/motor/pesos.js")).LectorPesos.abrir("diminuto", "v1")).carpeta;
  assert.ok(carpeta, "v1 (anterior) se conserva");
  await assert.rejects(() => volverAVersionAnterior("otra"), /No hay una versión anterior/);
});

test("un fragmento dañado nunca se activa", async () => {
  await prepararTalla("/m", "diminuto", red(await servidor(1)));
  const v2 = await servidor(2);
  v2.archivos["w-001.bin"] = new Uint8Array(4).fill(9);
  const r = await prepararTalla("/m", "diminuto", red(v2));
  assert.equal(await r.actualizacion, null);
  assert.equal((await leerActiva("diminuto")).version, "v1");
});
