// js/datos/almacen.js
const NOMBRE_BD = "omnia";
const VERSION_BD = 3;

const MIGRACIONES = {
  1(bd) {
    const memoria = bd.createObjectStore("memoria", { keyPath: "id" });
    memoria.createIndex("ruta", "ruta");
    memoria.createIndex("actualizado", "actualizado");
    bd.createObjectStore("ajustes", { keyPath: "clave" });
    bd.createObjectStore("tokens_cifrados", { keyPath: "servicio" });
  },
  2(bd) {
    const af = bd.createObjectStore("conocimiento_afirmaciones", { keyPath: "id" });
    af.createIndex("tema", "tema");
    af.createIndex("estado", "estado");
    af.createIndex("entidad", "entidades", { multiEntry: true });
    bd.createObjectStore("conocimiento_entidades", { keyPath: "id" });
    bd.createObjectStore("conocimiento_fuentes", { keyPath: "url" });
    const cola = bd.createObjectStore("cola_lagunas", { keyPath: "id" });
    cola.createIndex("prioridad", "prioridad");
    bd.createObjectStore("cache_investigacion", { keyPath: "clave" });
  },
  3(bd) {
    const diario = bd.createObjectStore("diario", { keyPath: "id", autoIncrement: true });
    diario.createIndex("fecha", "fecha");
    bd.createObjectStore("conversaciones", { keyPath: "id" });
    bd.createObjectStore("vectores", { keyPath: "id" });
  },
};

let conexion = null;

export function abrir() {
  if (conexion) return conexion;
  conexion = new Promise((resolver, rechazar) => {
    const peticion = indexedDB.open(NOMBRE_BD, VERSION_BD);
    peticion.onupgradeneeded = (e) => {
      const bd = peticion.result;
      for (let v = e.oldVersion + 1; v <= VERSION_BD; v++) MIGRACIONES[v]?.(bd, peticion.transaction);
    };
    peticion.onsuccess = () => {
      const bd = peticion.result;
      bd.onversionchange = () => {
        bd.close();
        conexion = null;
      };
      resolver(bd);
    };
    peticion.onerror = () => rechazar(peticion.error);
    peticion.onblocked = () => rechazar(new Error("Cierra otras pestañas de ÓMNIA para actualizar la base de datos"));
  });
  return conexion;
}

function promesa(peticion) {
  return new Promise((resolver, rechazar) => {
    peticion.onsuccess = () => resolver(peticion.result);
    peticion.onerror = () => rechazar(traducirError(peticion.error));
  });
}

function traducirError(error) {
  if (error?.name === "QuotaExceededError") {
    return new Error("El navegador no tiene más espacio para ÓMNIA. Libera espacio en Ajustes → Almacenamiento.");
  }
  return error;
}

export async function transaccion(almacenes, modo, trabajo) {
  const bd = await abrir();
  return new Promise((resolver, rechazar) => {
    const tx = bd.transaction(almacenes, modo);
    let resultado;
    tx.oncomplete = () => resolver(resultado);
    tx.onerror = () => rechazar(traducirError(tx.error));
    tx.onabort = () => rechazar(traducirError(tx.error || new Error("Transacción cancelada")));
    Promise.resolve(trabajo(tx)).then((r) => { resultado = r; }, (e) => { tx.abort(); rechazar(e); });
  });
}

export async function obtener(almacen, clave) {
  return transaccion([almacen], "readonly", (tx) => promesa(tx.objectStore(almacen).get(clave)));
}

export async function poner(almacen, valor) {
  return transaccion([almacen], "readwrite", (tx) => promesa(tx.objectStore(almacen).put(valor)));
}

export async function ponerVarios(almacen, valores) {
  return transaccion([almacen], "readwrite", async (tx) => {
    const os = tx.objectStore(almacen);
    for (const v of valores) os.put(v);
  });
}

export async function borrar(almacen, clave) {
  return transaccion([almacen], "readwrite", (tx) => promesa(tx.objectStore(almacen).delete(clave)));
}

export async function todos(almacen, { indice, rango, limite } = {}) {
  return transaccion([almacen], "readonly", (tx) => {
    const os = tx.objectStore(almacen);
    const fuente = indice ? os.index(indice) : os;
    return promesa(fuente.getAll(rango ?? null, limite));
  });
}

export async function vaciar(almacen) {
  return transaccion([almacen], "readwrite", (tx) => promesa(tx.objectStore(almacen).clear()));
}

export async function contar(almacen) {
  return transaccion([almacen], "readonly", (tx) => promesa(tx.objectStore(almacen).count()));
}

export async function espacio() {
  if (!navigator.storage?.estimate) return null;
  const { usage, quota } = await navigator.storage.estimate();
  return { usadoMb: usage / 1e6, cuotaMb: quota / 1e6, porcentaje: (100 * usage) / quota };
}
