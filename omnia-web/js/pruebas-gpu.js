// js/pruebas-gpu.js — compara cada kernel con su equivalente en JavaScript.
import { KERNEL_MATVEC, KERNEL_RMSNORM, KERNEL_SWIGLU } from "./motor/kernels.js";

function aleatorio(n, escala = 1, semilla = 1) {
  let s = semilla;
  const a = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    s = (s * 1664525 + 1013904223) >>> 0;
    a[i] = ((s / 4294967296) * 2 - 1) * escala;
  }
  return a;
}

async function dispositivo() {
  const adaptador = await navigator.gpu?.requestAdapter();
  if (!adaptador) throw new Error("WebGPU no disponible");
  return adaptador.requestDevice();
}

function buffer(d, datos, uso = GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_SRC | GPUBufferUsage.COPY_DST) {
  const b = d.createBuffer({ size: Math.max(16, Math.ceil(datos.byteLength / 4) * 4), usage: uso });
  d.queue.writeBuffer(b, 0, datos);
  return b;
}

function uniforme(d, valores) {
  const datos = new ArrayBuffer(Math.max(16, Math.ceil(valores.length / 4) * 16));
  const v = new DataView(datos);
  valores.forEach((x, i) => (typeof x === "object" ? v.setFloat32(i * 4, x.f32, true) : v.setUint32(i * 4, x, true)));
  return buffer(d, new Uint8Array(datos), GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST);
}

async function ejecutar(d, codigo, buffers, despacho, salida, bytes) {
  const pipeline = d.createComputePipeline({ layout: "auto", compute: { module: d.createShaderModule({ code: codigo }), entryPoint: "main" } });
  const grupo = d.createBindGroup({ layout: pipeline.getBindGroupLayout(0), entries: buffers.map((b, i) => ({ binding: i, resource: { buffer: b } })) });
  const lectura = d.createBuffer({ size: bytes, usage: GPUBufferUsage.MAP_READ | GPUBufferUsage.COPY_DST });
  const cod = d.createCommandEncoder();
  const pase = cod.beginComputePass();
  pase.setPipeline(pipeline);
  pase.setBindGroup(0, grupo);
  pase.dispatchWorkgroups(...despacho);
  pase.end();
  cod.copyBufferToBuffer(salida, 0, lectura, 0, bytes);
  d.queue.submit([cod.finish()]);
  await lectura.mapAsync(GPUMapMode.READ);
  const r = new Float32Array(lectura.getMappedRange().slice(0));
  lectura.unmap();
  return r;
}

function difMax(a, b) {
  let m = 0;
  for (let i = 0; i < a.length; i++) m = Math.max(m, Math.abs(a[i] - b[i]));
  return m;
}

async function probarMatvec(d) {
  const n = 96, k = 128, grupo = 32;
  const x = aleatorio(k, 1, 3);
  const pesos = new Int8Array(n * k);
  const base = aleatorio(n * k, 127, 5);
  for (let i = 0; i < pesos.length; i++) pesos[i] = Math.round(base[i]);
  const escalas = aleatorio(n * (k / grupo), 0.01, 7).map(Math.abs);
  const esperado = new Float32Array(n);
  for (let f = 0; f < n; f++) {
    let s = 0;
    for (let c = 0; c < k; c++) s += pesos[f * k + c] * escalas[f * (k / grupo) + Math.floor(c / grupo)] * x[c];
    esperado[f] = s;
  }
  const y = buffer(d, new Float32Array(n));
  const r = await ejecutar(d, KERNEL_MATVEC,
    [buffer(d, x), buffer(d, new Uint8Array(pesos.buffer)), buffer(d, escalas), y, uniforme(d, [n, k, grupo, 0])],
    [n, 1, 1], y, n * 4);
  return difMax(r, esperado);
}

async function probarRmsnorm(d) {
  const n = 384;
  const x = aleatorio(n, 2, 11);
  const p = aleatorio(n, 1, 13);
  let s = 0;
  for (const v of x) s += v * v;
  const inv = 1 / Math.sqrt(s / n + 1e-5);
  const esperado = x.map((v, i) => v * inv * p[i]);
  const y = buffer(d, new Float32Array(n));
  const r = await ejecutar(d, KERNEL_RMSNORM, [buffer(d, x), buffer(d, p), y, uniforme(d, [n, { f32: 1e-5 }, 0, 0])], [1, 1, 1], y, n * 4);
  return difMax(r, esperado);
}

async function probarSwiglu(d) {
  const n = 512;
  const g = aleatorio(n, 3, 17);
  const u = aleatorio(n, 1, 19);
  const esperado = g.map((a, i) => (a / (1 + Math.exp(-a))) * u[i]);
  const bg = buffer(d, g);
  const r = await ejecutar(d, KERNEL_SWIGLU, [bg, buffer(d, u), uniforme(d, [n, 0, 0, 0])], [Math.ceil(n / 64), 1, 1], bg, n * 4);
  return difMax(r, esperado);
}

const lista = document.getElementById("resultados");
const estado = document.getElementById("estado");
try {
  const d = await dispositivo();
  const pruebas = [["matvec int8", probarMatvec, 1e-3], ["rmsnorm", probarRmsnorm, 1e-4], ["swiglu", probarSwiglu, 1e-4]];
  let fallos = 0;
  for (const [nombre, f, tol] of pruebas) {
    const dif = await f(d);
    const ok = dif <= tol;
    if (!ok) fallos++;
    const li = document.createElement("li");
    li.textContent = `${ok ? "✓" : "✗"} ${nombre}: diferencia máxima ${dif.toExponential(2)} (tolerancia ${tol})`;
    lista.append(li);
  }
  estado.textContent = fallos ? `${fallos} prueba(s) fallaron` : "Todas las pruebas pasaron";
} catch (e) {
  estado.textContent = `No se pudo probar: ${e.message}`;
}
