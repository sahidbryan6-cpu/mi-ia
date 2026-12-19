// js/memoria/memoria.js
import { poner, todos, obtener, transaccion } from "../datos/almacen.js";
import { revisarRecuerdo } from "./reglas.js";
import { vectorHashing, coseno, IndiceBM25, fusionarRangos } from "./vectores.js";

const RUTAS_VALIDAS = /^\/(perfil|preferencias|temas\/[a-z0-9-]+|areas\/[a-z0-9-]+|personas\/[a-z0-9-]+|marcas\/[a-z0-9-]+|sesiones\/[a-z0-9-]+)$/;

// Identificador estable del dispositivo para los relojes vectoriales. La memoria corre
// dentro de un worker, donde no existe localStorage: se guarda en IndexedDB.
function idLocalSiExiste() {
  try {
    return globalThis.localStorage?.getItem("omnia.dispositivo") || null;
  } catch {
    return null;
  }
}

async function idDispositivo(propuesto) {
  const guardado = await obtener("ajustes", "dispositivo");
  if (guardado?.valor) return guardado.valor;
  const id = propuesto || crypto.randomUUID();
  await poner("ajustes", { clave: "dispositivo", valor: id });
  return id;
}

function ahora() {
  return new Date().toISOString();
}

export class Memoria {
  constructor() {
    this.indice = new IndiceBM25();
    this.vectores = new Map();
    this.cargada = false;
    this.dispositivo = idLocalSiExiste();
    this.alCambiar = () => {};
  }

  async cargar() {
    this.dispositivo = await idDispositivo(this.dispositivo);
    const lineas = await todos("memoria");
    for (const l of lineas) {
      if (l.borrado) continue;
      this.indice.agregar(l.id, `${l.ruta} ${l.texto}`);
      this.vectores.set(l.id, vectorHashing(l.texto));
    }
    this.cargada = true;
    return lineas.filter((l) => !l.borrado).length;
  }

  async guardar({ ruta, texto, etiqueta = "dicho" }) {
    if (!this.cargada) await this.cargar();
    if (!RUTAS_VALIDAS.test(ruta)) throw new Error(`Ruta de memoria no válida: ${ruta}`);
    const revision = revisarRecuerdo(texto);
    if (!revision.permitido) return { guardado: false, mensaje: revision.mensaje };
    const existentes = await this.lineasDe(ruta);
    const parecida = existentes.find((l) => coseno(vectorHashing(l.texto), vectorHashing(texto)) > 0.92);
    if (parecida) return { guardado: false, mensaje: "Eso ya lo tenía guardado.", id: parecida.id };

    const linea = {
      id: crypto.randomUUID(),
      ruta,
      texto: texto.trim(),
      etiqueta,
      creado: ahora(),
      actualizado: ahora(),
      reloj: { [this.dispositivo]: 1 },
      dispositivo: this.dispositivo,
      borrado: false,
    };
    await poner("memoria", linea);
    this.indice.agregar(linea.id, `${ruta} ${linea.texto}`);
    this.vectores.set(linea.id, vectorHashing(linea.texto));
    this.alCambiar({ tipo: "guardar", linea });
    return { guardado: true, id: linea.id };
  }

  async editar(id, textoNuevo) {
    const l = await obtener("memoria", id);
    if (!l || l.borrado) throw new Error("No existe ese recuerdo");
    const revision = revisarRecuerdo(textoNuevo);
    if (!revision.permitido) return { guardado: false, mensaje: revision.mensaje };
    l.texto = textoNuevo.trim();
    l.actualizado = ahora();
    l.reloj = { ...l.reloj, [this.dispositivo]: (l.reloj?.[this.dispositivo] || 0) + 1 };
    await poner("memoria", l);
    this.indice.agregar(id, `${l.ruta} ${l.texto}`);
    this.vectores.set(id, vectorHashing(l.texto));
    this.alCambiar({ tipo: "editar", linea: l });
    return { guardado: true };
  }

  // Olvidar deja una lápida para que el borrado se propague a otros dispositivos.
  async olvidar(id) {
    const l = await obtener("memoria", id);
    if (!l) return false;
    l.texto = "";
    l.borrado = true;
    l.actualizado = ahora();
    l.reloj = { ...l.reloj, [this.dispositivo]: (l.reloj?.[this.dispositivo] || 0) + 1 };
    await poner("memoria", l);
    this.indice.quitar(id);
    this.vectores.delete(id);
    this.alCambiar({ tipo: "olvidar", id });
    return true;
  }

  async olvidarTodo() {
    const lineas = await todos("memoria");
    for (const l of lineas) if (!l.borrado) await this.olvidar(l.id);
  }

  async lineasDe(ruta) {
    return (await todos("memoria", { indice: "ruta", rango: IDBKeyRange.only(ruta) })).filter((l) => !l.borrado);
  }

  async buscar(consulta, limite = 8) {
    if (!this.cargada) await this.cargar();
    const lexico = this.indice.buscar(consulta, 30);
    const vc = vectorHashing(consulta);
    const vectorial = [...this.vectores.entries()]
      .map(([id, v]) => ({ id, puntaje: coseno(vc, v) }))
      .filter((r) => r.puntaje > 0.15)
      .sort((a, b) => b.puntaje - a.puntaje)
      .slice(0, 30);
    const fusion = fusionarRangos([lexico, vectorial], 60, limite);
    const salida = [];
    for (const r of fusion) {
      const l = await obtener("memoria", r.id);
      if (l && !l.borrado) salida.push({ ...l, relevancia: r.puntaje });
    }
    return salida;
  }

  async exportar() {
    const lineas = (await todos("memoria")).filter((l) => !l.borrado);
    const porRuta = {};
    for (const l of lineas) (porRuta[l.ruta] ||= []).push({ texto: l.texto, etiqueta: l.etiqueta, creado: l.creado });
    return { formato: "omnia-memoria", version: 1, exportado: ahora(), documentos: porRuta };
  }

  async importar(datos) {
    if (datos?.formato !== "omnia-memoria") throw new Error("Archivo de memoria no reconocido");
    let n = 0;
    for (const [ruta, lineas] of Object.entries(datos.documentos)) {
      for (const l of lineas) {
        const r = await this.guardar({ ruta, texto: l.texto, etiqueta: l.etiqueta || "dicho" });
        if (r.guardado) n++;
      }
    }
    return n;
  }

  // Todas las líneas, incluidas lápidas, para sincronizar.
  async paraSincronizar() {
    return todos("memoria");
  }

  async aplicarRemotas(lineas) {
    await transaccion(["memoria"], "readwrite", async (tx) => {
      const os = tx.objectStore("memoria");
      for (const l of lineas) os.put(l);
    });
    this.indice = new IndiceBM25();
    this.vectores.clear();
    await this.cargar();
    this.alCambiar({ tipo: "sincronizado", cantidad: lineas.length });
  }
}
