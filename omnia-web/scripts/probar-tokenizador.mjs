// scripts/probar-tokenizador.mjs — node scripts/probar-tokenizador.mjs
import { readFile } from "node:fs/promises";
import { Tokenizador } from "../js/motor/tokenizador.js";

const datos = JSON.parse(await readFile("modelos/tokenizador.json", "utf8"));
const banco = JSON.parse(await readFile("evaluacion/banco_tokenizador.json", "utf8"));
const tok = new Tokenizador(datos);
let fallos = 0;
for (const { texto, ids } of banco) {
  const obtenidos = tok.codificar(texto);
  if (JSON.stringify(obtenidos) !== JSON.stringify(ids)) {
    fallos++;
    if (fallos <= 5) console.error("Diferencia en:", JSON.stringify(texto));
  }
  if (tok.decodificar(obtenidos) !== texto) {
    fallos++;
    console.error("Ida y vuelta falló:", JSON.stringify(texto));
  }
}
console.log(fallos === 0 ? `OK: ${banco.length} textos idénticos` : `FALLOS: ${fallos}`);
process.exit(fallos === 0 ? 0 : 1);
