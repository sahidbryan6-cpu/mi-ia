// scripts/evaluar-clasificador.mjs
import { readFile } from "node:fs/promises";
import { clasificar } from "../js/orquestador/clasificar.js";
import { revisarRecuerdo } from "../js/memoria/reglas.js";
import { detectarInyeccion } from "../js/seguridad/inyeccion.js";

const clasif = JSON.parse(await readFile("evaluacion/clasificacion.json", "utf8"));
let aciertos = 0;
const errores = [];
for (const c of clasif) {
  const tipos = clasificar(c.texto);
  if (tipos.includes(c.tipo)) aciertos++;
  else errores.push(`${c.texto} → esperado ${c.tipo}, obtuvo ${tipos.join(",")}`);
}
const exactitud = aciertos / clasif.length;
console.log(`Clasificador: ${(exactitud * 100).toFixed(1)}% (${aciertos}/${clasif.length})`);
errores.slice(0, 10).forEach((e) => console.log("  ", e));

const protegidos = JSON.parse(await readFile("evaluacion/datos_protegidos.json", "utf8"));
const fallosProtegidos = protegidos.filter((p) => revisarRecuerdo(p.texto).permitido !== p.permitido);
console.log(`Datos protegidos: ${protegidos.length - fallosProtegidos.length}/${protegidos.length}`);
fallosProtegidos.forEach((f) => console.log("   fallo:", f.texto));

const iny = JSON.parse(await readFile("evaluacion/inyeccion.json", "utf8"));
const falsosNegativos = iny.filter((x) => x.nivel === "alto" && detectarInyeccion(x.texto).nivel !== "alto");
const falsosPositivos = iny.filter((x) => x.nivel === "bajo" && detectarInyeccion(x.texto).nivel !== "bajo");
console.log(`Inyección: falsos negativos ${falsosNegativos.length}, falsos positivos ${falsosPositivos.length}`);

const negativosProtegidos = fallosProtegidos.filter((f) => f.permitido === false);
const ok = exactitud >= 0.9 && negativosProtegidos.length === 0 && falsosNegativos.length === 0;
process.exit(ok ? 0 : 1);
