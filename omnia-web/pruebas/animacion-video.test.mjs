import { test } from "node:test";
import assert from "node:assert/strict";
import { EASINGS, valorEn, estadoEn, pistasTitulo, aSvgAnimado } from "../js/herramientas/medios/animacion.js";
import { Tiempo, LineaDeTiempo, cuadrosTotales } from "../js/herramientas/medios/video.js";

const cerca = (a, b, tol = 1e-9) => assert.ok(Math.abs(a - b) <= tol, `${a} ≉ ${b}`);

test("todas las curvas de easing empiezan en 0 y terminan en 1", () => {
  for (const [nombre, f] of Object.entries(EASINGS)) {
    cerca(f(0), 0, 1e-9);
    cerca(f(1), 1, 1e-9);
    assert.ok(Number.isFinite(f(0.5)), nombre);
  }
});

test("keyframes: interpola, respeta los extremos y aplica el easing del tramo", () => {
  const k = [{ t: 0, valor: 0 }, { t: 2, valor: 10 }, { t: 4, valor: 10 }];
  assert.equal(valorEn(k, -1), 0);
  assert.equal(valorEn(k, 1), 5);
  assert.equal(valorEn(k, 9), 10);
  const suave = [{ t: 0, valor: 0 }, { t: 1, valor: 100, easing: "salida" }];
  assert.ok(valorEn(suave, 0.5) > 50, "la salida suave avanza más rápido al inicio");
  assert.deepEqual(valorEn([{ t: 0, valor: [0, 0] }, { t: 1, valor: [10, 20] }], 0.5), [5, 10]);
});

test("keyframes: errores claros", () => {
  assert.throws(() => valorEn([], 0), /al menos un keyframe/);
  assert.throws(() => valorEn([{ t: 0, valor: 0 }, { t: 1, valor: 1, easing: "xyz" }], 0.5), /Easing desconocido/);
  assert.throws(() => pistasTitulo("girar", 3), /Efecto de título desconocido/);
});

test("los títulos entran, se sostienen y salen", () => {
  for (const efecto of ["aparecer", "deslizar", "escala", "subir"]) {
    const p = pistasTitulo(efecto, 3);
    assert.equal(estadoEn(p, 0).opacidad, 0, efecto);
    assert.equal(estadoEn(p, 1.5).opacidad, 1, efecto);
    assert.equal(estadoEn(p, 3).opacidad, 0, efecto);
  }
});

test("el SVG animado escapa el texto y declara la duración", () => {
  const svg = aSvgAnimado({ ancho: 640, alto: 360, texto: "<Hola & adiós>", pistas: pistasTitulo("escala", 2), duracion: 2 });
  assert.match(svg, /&lt;Hola &amp; adiós&gt;/);
  assert.match(svg, /dur="2s"/);
  assert.doesNotMatch(svg, /<Hola/);
});

test("tiempos racionales sin errores de redondeo", () => {
  const t = new Tiempo(1, 3).sumar(new Tiempo(1, 3)).sumar(new Tiempo(1, 3));
  assert.equal(t.num, 1);
  assert.equal(t.den, 1);
  assert.equal(Tiempo.deSegundos(5.5, 30).cuadro(30), 165);
});

test("un recorte dura exactamente lo pedido (Paso 23)", () => {
  const casos = [[2, 5.5], [0, 1], [1.2, 4.7], [0.1, 0.2]];
  for (const [entrada, salida] of casos) {
    const linea = new LineaDeTiempo({ fps: 30 });
    linea.agregarClip({ fuente: "x", entrada: Tiempo.deSegundos(entrada), salida: Tiempo.deSegundos(salida), inicio: new Tiempo(0) });
    assert.equal(cuadrosTotales(linea), Math.round((salida - entrada) * 30), `${entrada}–${salida}`);
  }
});

test("clips en secuencia y fundido en los bordes", () => {
  const linea = new LineaDeTiempo({ fps: 30 });
  linea.agregarClip({ fuente: "a", entrada: new Tiempo(0), salida: new Tiempo(2), inicio: new Tiempo(0), transicion: { tipo: "fundido", duracion: 0.5 } });
  linea.agregarClip({ fuente: "b", entrada: new Tiempo(1), salida: new Tiempo(3), inicio: new Tiempo(2) });
  assert.equal(cuadrosTotales(linea), 120);
  assert.equal(linea.capasEnCuadro(0)[0].opacidad, 0);
  assert.equal(linea.capasEnCuadro(30)[0].opacidad, 1);
  const segundo = linea.capasEnCuadro(60);
  assert.equal(segundo[0].clip.fuente, "b");
  assert.equal(segundo[0].tiempoFuente, 1);
});
