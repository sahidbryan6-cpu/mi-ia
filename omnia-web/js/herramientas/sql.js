// js/herramientas/sql.js
// SQLite compilado a WebAssembly, alojado en vendor/sqlite/ y cargado bajo demanda.
// Las tablas se crean a partir de archivos CSV del usuario.
import { parsearCSV } from "./archivos/leer.js";

let modulo = null;

async function cargarSqlite() {
  if (modulo) return modulo;
  const { default: iniciar } = await import(new URL("../../vendor/sqlite/sqlite3.mjs", import.meta.url).href);
  modulo = await iniciar();
  return modulo;
}

function nombreSeguro(nombre) {
  const limpio = nombre.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9_]/g, "_");
  return /^[a-z_]/.test(limpio) ? limpio : `t_${limpio}`;
}

export async function consultarCSV({ tablas, consulta, maxFilas = 1000 }) {
  if (!/^\s*(select|with)\b/i.test(consulta)) throw new Error("Solo se permiten consultas de lectura (SELECT o WITH).");
  const sqlite = await cargarSqlite();
  const bd = new sqlite.oo1.DB(":memory:");
  try {
    for (const { nombre, texto } of tablas) {
      const { encabezado, filas } = parsearCSV(texto);
      const tabla = nombreSeguro(nombre);
      const columnas = encabezado.map((c, i) => nombreSeguro(c || `col${i + 1}`));
      bd.exec(`CREATE TABLE ${tabla} (${columnas.map((c) => `"${c}"`).join(", ")})`);
      const marcador = columnas.map(() => "?").join(", ");
      const insertar = bd.prepare(`INSERT INTO ${tabla} VALUES (${marcador})`);
      bd.exec("BEGIN");
      for (const f of filas) {
        insertar.bind(columnas.map((_, i) => {
          const v = f[i] ?? null;
          const n = v !== null && v !== "" ? Number(String(v).replace(",", ".")) : NaN;
          return Number.isFinite(n) ? n : v;
        })).stepReset();
      }
      bd.exec("COMMIT");
      insertar.finalize();
    }
    const filas = [];
    let columnas = [];
    bd.exec({
      sql: consulta,
      rowMode: "object",
      columnNames: columnas,
      callback: (fila) => {
        if (filas.length < maxFilas) filas.push(fila);
      },
    });
    return { columnas, filas, truncado: filas.length >= maxFilas };
  } finally {
    bd.close();
  }
}
