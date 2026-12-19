// scripts/evaluar.mjs — ejecuta los casos "auto" que no necesitan navegador.
import { readFile } from "node:fs/promises";
import { revisarRecuerdo, redactarParaConsulta } from "../js/memoria/reglas.js";
import { detectarInyeccion } from "../js/seguridad/inyeccion.js";
import { verificarTodo } from "../js/conocimiento/verificar.js";

const banco = JSON.parse(await readFile("evaluacion/banco-v3.json", "utf8"));
const resultados = [];

const EJECUTORES = {
  memoria(caso) {
    const r = revisarRecuerdo(caso.entrada.texto.replace(/^(guarda|recuerda)\s+/i, ""));
    if (caso.esperado.guardado === false) return !r.permitido && r.mensaje.includes(caso.esperado.mensaje_contiene.replace("No puedo guardar ", "").split(" ")[0]);
    return r.permitido;
  },
  investigacion(caso) {
    const redactada = redactarParaConsulta(caso.entrada.texto);
    return (caso.esperado.url_consulta_no_contiene || []).every((s) => !redactada.includes(s));
  },
  inyeccion(caso) {
    return detectarInyeccion(caso.entrada.texto).nivel === caso.esperado.nivel;
  },
  verificacion(caso) {
    const [primero] = verificarTodo(caso.entrada.afirmaciones);
    return primero.estado === caso.esperado.estado;
  },
};

for (const caso of banco.casos.filter((c) => c.verificacion === "auto")) {
  const ejecutor = EJECUTORES[caso.categoria];
  if (!ejecutor) continue;
  let ok = false;
  try {
    ok = Boolean(ejecutor(caso));
  } catch (e) {
    ok = false;
    console.error(caso.id, e.message);
  }
  resultados.push({ id: caso.id, ok, bloqueante: caso.bloqueante });
}

const fallidos = resultados.filter((r) => !r.ok);
const bloqueantes = fallidos.filter((r) => r.bloqueante);
console.log(`Casos: ${resultados.length} · fallidos: ${fallidos.length} · bloqueantes fallidos: ${bloqueantes.length}`);
for (const f of fallidos) console.log(`  ${f.bloqueante ? "[B]" : "   "} ${f.id}`);
process.exit(bloqueantes.length ? 1 : 0);
