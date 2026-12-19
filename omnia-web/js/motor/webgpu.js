// js/motor/webgpu.js
// Inferencia token a token con WebGPU. Un paso = embedding → n capas → norma → logits.

import {
  KERNEL_MATVEC, KERNEL_RMSNORM, KERNEL_EMBEDDING,
  KERNEL_ROPE_CACHE, KERNEL_ATENCION, KERNEL_SWIGLU,
} from "./kernels.js";

const USO_ALMACEN = GPUBufferUsage?.STORAGE | GPUBufferUsage?.COPY_DST | GPUBufferUsage?.COPY_SRC;

function relleno4(bytes) {
  return Math.ceil(bytes / 4) * 4;
}

export class MotorWebGPU {
  constructor() {
    this.dispositivo = null;
    this.config = null;
    this.buffers = {};
    this.pasos = [];
    this.perdido = false;
  }

  static async disponible() {
    if (!navigator.gpu) return false;
    try {
      return Boolean(await navigator.gpu.requestAdapter());
    } catch {
      return false;
    }
  }

  async iniciar(lector, { alProgreso = () => {} } = {}) {
    const adaptador = await navigator.gpu.requestAdapter({ powerPreference: "high-performance" });
    if (!adaptador) throw new Error("No hay adaptador WebGPU");
    const limites = {
      maxStorageBufferBindingSize: adaptador.limits.maxStorageBufferBindingSize,
      maxBufferSize: adaptador.limits.maxBufferSize,
    };
    this.dispositivo = await adaptador.requestDevice({ requiredLimits: limites });
    this.dispositivo.lost.then((info) => {
      this.perdido = true;
      console.warn("Dispositivo WebGPU perdido:", info.message);
    });

    this.config = lector.cabecera.config;
    const c = this.config;
    this.hd = c.d_modelo / c.n_cabezas;
    this.kvDim = this.hd * c.n_cabezas_kv;

    this.#crearPipelines();
    this.#crearBuffersTrabajo();
    await this.#subirPesos(lector, alProgreso);
    this.#crearPasos();
    return { talla: lector.cabecera.version };
  }

  #modulo(codigo) {
    return this.dispositivo.createShaderModule({ code: codigo });
  }

  #pipeline(codigo) {
    return this.dispositivo.createComputePipeline({
      layout: "auto",
      compute: { module: this.#modulo(codigo), entryPoint: "main" },
    });
  }

  #crearPipelines() {
    this.p = {
      matvec: this.#pipeline(KERNEL_MATVEC),
      rmsnorm: this.#pipeline(KERNEL_RMSNORM),
      embedding: this.#pipeline(KERNEL_EMBEDDING),
      rope: this.#pipeline(KERNEL_ROPE_CACHE),
      atencion: this.#pipeline(KERNEL_ATENCION),
      swiglu: this.#pipeline(KERNEL_SWIGLU),
    };
  }

  #buffer(bytes, uso = USO_ALMACEN) {
    return this.dispositivo.createBuffer({ size: Math.max(16, relleno4(bytes)), usage: uso });
  }

  #uniforme(valoresU32oF32) {
    const datos = new ArrayBuffer(Math.max(16, Math.ceil(valoresU32oF32.length / 4) * 16));
    const vista = new DataView(datos);
    valoresU32oF32.forEach((v, i) => {
      if (typeof v === "object" && v.f32 !== undefined) vista.setFloat32(i * 4, v.f32, true);
      else vista.setUint32(i * 4, v, true);
    });
    const b = this.dispositivo.createBuffer({
      size: datos.byteLength,
      usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST,
    });
    this.dispositivo.queue.writeBuffer(b, 0, datos);
    return b;
  }

  #crearBuffersTrabajo() {
    const c = this.config;
    const f = 4;
    this.buffers.x = this.#buffer(c.d_modelo * f);
    this.buffers.xn = this.#buffer(c.d_modelo * f);
    this.buffers.q = this.#buffer(c.d_modelo * f);
    this.buffers.k = this.#buffer(this.kvDim * f);
    this.buffers.v = this.#buffer(this.kvDim * f);
    this.buffers.ao = this.#buffer(c.d_modelo * f);
    this.buffers.g = this.#buffer(c.d_ffn * f);
    this.buffers.u = this.#buffer(c.d_ffn * f);
    this.buffers.logits = this.#buffer(c.vocab * f);
    this.buffers.punt = this.#buffer(c.n_cabezas * c.contexto * f);
    this.buffers.lectura = this.dispositivo.createBuffer({
      size: c.vocab * f,
      usage: GPUBufferUsage.MAP_READ | GPUBufferUsage.COPY_DST,
    });
    this.buffers.estado = this.#uniforme([0, 0, 0, 0]);
    this.buffers.kcache = [];
    this.buffers.vcache = [];
    for (let i = 0; i < c.n_capas; i++) {
      this.buffers.kcache.push(this.#buffer(c.contexto * this.kvDim * f));
      this.buffers.vcache.push(this.#buffer(c.contexto * this.kvDim * f));
    }
  }

  async #subirTensor(lector, nombre) {
    const t = await lector.tensor(nombre);
    const datos = this.#buffer(t.datos.byteLength);
    this.dispositivo.queue.writeBuffer(datos, 0, t.datos);
    let escalas = null;
    if (t.escalas) {
      escalas = this.#buffer(t.escalas.byteLength);
      this.dispositivo.queue.writeBuffer(escalas, 0, t.escalas);
    }
    return { datos, escalas, forma: t.forma, grupo: t.grupo ?? 0 };
  }

  async #subirPesos(lector, alProgreso) {
    const c = this.config;
    const nombres = ["tok_emb", "norm_final"];
    for (let i = 0; i < c.n_capas; i++) {
      for (const n of ["norm_atn", "wq", "wk", "wv", "wo", "norm_ffn", "w1", "w2", "w3"]) {
        nombres.push(`capas.${i}.${n}`);
      }
    }
    if (!c.embeddings_atados) nombres.push("salida");
    this.w = {};
    for (let i = 0; i < nombres.length; i++) {
      this.w[nombres[i]] = await this.#subirTensor(lector, nombres[i]);
      alProgreso({ mensaje: `Preparando el modelo… ${Math.round((100 * (i + 1)) / nombres.length)}%` });
    }
    await this.dispositivo.queue.onSubmittedWorkDone();
  }

  #grupo(pipeline, entradas) {
    return this.dispositivo.createBindGroup({
      layout: pipeline.getBindGroupLayout(0),
      entries: entradas.map((b, i) => ({ binding: i, resource: { buffer: b } })),
    });
  }

  #pasoMatvec(x, tensor, y, acumular = false) {
    const [n, k] = tensor.forma;
    const uni = this.#uniforme([n, k, tensor.grupo, acumular ? 1 : 0]);
    const grupo = this.#grupo(this.p.matvec, [x, tensor.datos, tensor.escalas, y, uni]);
    const gx = Math.min(n, 65535);
    const gy = Math.ceil(n / 65535);
    return { pipeline: this.p.matvec, grupo, despacho: [gx, gy, 1] };
  }

  #pasoNorma(x, peso, y) {
    const uni = this.#uniforme([this.config.d_modelo, { f32: this.config.eps }, 0, 0]);
    return { pipeline: this.p.rmsnorm, grupo: this.#grupo(this.p.rmsnorm, [x, peso.datos, y, uni]), despacho: [1, 1, 1] };
  }

  #crearPasos() {
    const c = this.config;
    const b = this.buffers;
    const pasos = [];
    const emb = this.w.tok_emb;

    const uniEmb = this.#uniforme([c.d_modelo, emb.grupo, 0, 0]);
    pasos.push({
      pipeline: this.p.embedding,
      grupo: this.#grupo(this.p.embedding, [emb.datos, emb.escalas, b.x, uniEmb, b.estado]),
      despacho: [Math.ceil(c.d_modelo / 64), 1, 1],
    });

    const uniRope = this.#uniforme([c.n_cabezas, c.n_cabezas_kv, this.hd, c.contexto, { f32: c.rope_base }, 0, 0, 0]);
    const uniAtn = this.#uniforme([c.n_cabezas, c.n_cabezas_kv, this.hd, c.contexto]);
    const uniSw = this.#uniforme([c.d_ffn, 0, 0, 0]);

    for (let i = 0; i < c.n_capas; i++) {
      const w = (n) => this.w[`capas.${i}.${n}`];
      pasos.push(this.#pasoNorma(b.x, w("norm_atn"), b.xn));
      pasos.push(this.#pasoMatvec(b.xn, w("wq"), b.q));
      pasos.push(this.#pasoMatvec(b.xn, w("wk"), b.k));
      pasos.push(this.#pasoMatvec(b.xn, w("wv"), b.v));
      pasos.push({
        pipeline: this.p.rope,
        grupo: this.#grupo(this.p.rope, [b.q, b.k, b.v, b.kcache[i], b.vcache[i], uniRope, b.estado]),
        despacho: [Math.ceil((c.n_cabezas * this.hd) / 2 / 64), 1, 1],
      });
      pasos.push({
        pipeline: this.p.atencion,
        grupo: this.#grupo(this.p.atencion, [b.q, b.kcache[i], b.vcache[i], b.punt, b.ao, uniAtn, b.estado]),
        despacho: [c.n_cabezas, 1, 1],
      });
      pasos.push(this.#pasoMatvec(b.ao, w("wo"), b.x, true));
      pasos.push(this.#pasoNorma(b.x, w("norm_ffn"), b.xn));
      pasos.push(this.#pasoMatvec(b.xn, w("w1"), b.g));
      pasos.push(this.#pasoMatvec(b.xn, w("w3"), b.u));
      pasos.push({
        pipeline: this.p.swiglu,
        grupo: this.#grupo(this.p.swiglu, [b.g, b.u, uniSw]),
        despacho: [Math.ceil(c.d_ffn / 64), 1, 1],
      });
      pasos.push(this.#pasoMatvec(b.g, w("w2"), b.x, true));
    }
    pasos.push(this.#pasoNorma(b.x, this.w.norm_final, b.xn));
    const salida = c.embeddings_atados ? this.w.tok_emb : this.w.salida;
    pasos.push(this.#pasoMatvec(b.xn, salida, b.logits));
    this.pasos = pasos;
  }

  // Ejecuta un token en la posición indicada. Si leer=false no copia logits
  // (útil al procesar el prefijo, donde solo importa llenar la caché).
  async paso(token, pos, { leer = true } = {}) {
    if (this.perdido) throw new Error("La GPU se reinició; vuelve a cargar el modelo.");
    if (pos >= this.config.contexto) throw new Error("Se alcanzó el límite de contexto");
    this.dispositivo.queue.writeBuffer(this.buffers.estado, 0, new Uint32Array([token, pos, 0, 0]));
    const codificador = this.dispositivo.createCommandEncoder();
    const pase = codificador.beginComputePass();
    for (const p of this.pasos) {
      pase.setPipeline(p.pipeline);
      pase.setBindGroup(0, p.grupo);
      pase.dispatchWorkgroups(...p.despacho);
    }
    pase.end();
    if (leer) {
      codificador.copyBufferToBuffer(this.buffers.logits, 0, this.buffers.lectura, 0, this.config.vocab * 4);
    }
    this.dispositivo.queue.submit([codificador.finish()]);
    if (!leer) {
      await this.dispositivo.queue.onSubmittedWorkDone();
      return null;
    }
    await this.buffers.lectura.mapAsync(GPUMapMode.READ);
    const logits = new Float32Array(this.buffers.lectura.getMappedRange().slice(0));
    this.buffers.lectura.unmap();
    return logits;
  }

  destruir() {
    this.dispositivo?.destroy();
    this.dispositivo = null;
  }
}
