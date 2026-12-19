// scripts/descargar-vendor.mjs — aloja en vendor/ las bibliotecas WebAssembly que la
// página carga bajo demanda (regla 8 del prompt de construcción: nada desde CDNs de
// terceros en tiempo de ejecución; versiones fijadas).
//   node scripts/descargar-vendor.mjs              (todos)
//   node scripts/descargar-vendor.mjs mp4-muxer    (solo los paquetes nombrados)
import { execFileSync, execSync } from "node:child_process";
import { mkdtempSync, mkdirSync, copyFileSync, existsSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const PAQUETES = [
  {
    nombre: "pyodide", version: "314.0.8", licencia: "MPL-2.0", destino: "vendor/python",
    archivos: ["pyodide.js", "pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"],
    carpeta: "",
  },
  {
    nombre: "@sqlite.org/sqlite-wasm", version: "3.55.0-build1", licencia: "Dominio público (SQLite)", destino: "vendor/sqlite",
    // index.mjs se copia como sqlite3.mjs (lo importa js/herramientas/sql.js).
    archivos: ["index.mjs", "sqlite3-bundler-friendly-CKJF5XEn.mjs", "sqlite3-worker1-promiser.mjs", "sqlite3.wasm"],
    renombrar: { "index.mjs": "sqlite3.mjs" },
    carpeta: "dist",
  },
  {
    // Multiplexor MP4 para el estudio de video (Parte 73.5): empaqueta lo que codifica WebCodecs.
    nombre: "mp4-muxer", version: "5.2.2", licencia: "MIT", destino: "vendor/mp4",
    archivos: ["mp4-muxer.mjs"],
    carpeta: "build",
  },
  {
    // Lector de PDF en el navegador (entrega «Mi IA y OMNIA»): la versión con la que se probó leer-pdf.js.
    nombre: "pdfjs-dist", version: "4.10.38", licencia: "Apache-2.0", destino: "vendor/pdfjs",
    archivos: ["pdf.mjs", "pdf.worker.mjs"],
    carpeta: "build",
  },
];

const pedidos = process.argv.slice(2);
const aDescargar = pedidos.length ? PAQUETES.filter((p) => pedidos.includes(p.nombre)) : PAQUETES;
if (pedidos.length && aDescargar.length !== pedidos.length) {
  throw new Error(`Paquete desconocido. Disponibles: ${PAQUETES.map((p) => p.nombre).join(", ")}`);
}

// Conserva el registro de los paquetes que no se vuelven a descargar.
const previo = existsSync("vendor/versiones.json") ? JSON.parse(readFileSync("vendor/versiones.json", "utf8")) : [];
const registro = previo.filter((r) => !aDescargar.some((p) => p.nombre === r.paquete));
for (const p of aDescargar) {
  const tmp = mkdtempSync(join(tmpdir(), "omnia-vendor-"));
  try {
    // Nombre y versión son constantes de este archivo (no vienen del usuario).
    execSync(`npm pack ${p.nombre}@${p.version} --silent`, { cwd: tmp, stdio: ["ignore", "ignore", "inherit"] });
    const tgz = readdirSync(tmp).find((f) => f.endsWith(".tgz"));
    execFileSync("tar", ["-xzf", tgz], { cwd: tmp });
    const origen = join(tmp, "package", p.carpeta);
    mkdirSync(p.destino, { recursive: true });
    for (const a of p.archivos) {
      if (!existsSync(join(origen, a))) throw new Error(`${p.nombre}: falta ${a} en el paquete`);
      copyFileSync(join(origen, a), join(p.destino, p.renombrar?.[a] || a));
    }
    registro.push({ paquete: p.nombre, version: p.version, licencia: p.licencia, carpeta: p.destino, archivos: p.archivos });
    console.log(`✔ ${p.nombre}@${p.version} → ${p.destino}`);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
}
writeFileSync("vendor/versiones.json", JSON.stringify(registro, null, 2));
