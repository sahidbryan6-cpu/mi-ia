// js/motor/cpu.js
// Implementación directa del mismo modelo en Float32Array.

function descuantizarFila(datosI8, escalas, fila, k, grupo, salida) {
  const base = fila * k;
  const gpf = k / grupo;
  for (let c = 0; c < k; c++) {
    salida[c] = datosI8[base + c] * escalas[fila * gpf + Math.floor(c / grupo)];
  }
}

class MatrizInt8 {
  constructor(t) {
    this.n = t.forma[0];
    this.k = t.forma[1];
    this.grupo = t.grupo;
    this.datos = new Int8Array(t.datos);
    this.escalas = t.escalas;
  }

  // y = W x  (si acumular, y += W x)
  matvec(x, y, acumular = false) {
    const { n, k, grupo, datos, escalas } = this;
    const gpf = k / grupo;
    for (let f = 0; f < n; f++) {
      let suma = 0;
      const base = f * k;
      for (let g = 0; g < gpf; g++) {
        const s = escalas[f * gpf + g];
        let parcial = 0;
        const ini = g * grupo;
        for (let c = ini; c < ini + grupo; c++) parcial += datos[base + c] * x[c];
        suma += s * parcial;
      }
      y[f] = acumular ? y[f] + suma : suma;
    }
  }

  fila(i, salida) {
    descuantizarFila(this.datos, this.escalas, i, this.k, this.grupo, salida);
  }
}

function rmsnorm(x, peso, y, eps) {
  let s = 0;
  for (let i = 0; i < x.length; i++) s += x[i] * x[i];
  const inv = 1 / Math.sqrt(s / x.length + eps);
  for (let i = 0; i < x.length; i++) y[i] = x[i] * inv * peso[i];
}

function ropeMitades(vec, nCab, hd, pos, base) {
  const mitad = hd / 2;
  for (let h = 0; h < nCab; h++) {
    for (let j = 0; j < mitad; j++) {
      const freq = Math.pow(base, (-2 * j) / hd);
      const ang = pos * freq;
      const c = Math.cos(ang);
      const s = Math.sin(ang);
      const a = vec[h * hd + j];
      const b = vec[h * hd + j + mitad];
      vec[h * hd + j] = a * c - b * s;
      vec[h * hd + j + mitad] = a * s + b * c;
    }
  }
}

export class MotorCPU {
  async iniciar(lector, { alProgreso = () => {} } = {}) {
    const c = (this.config = lector.cabecera.config);
    this.hd = c.d_modelo / c.n_cabezas;
    this.kvDim = this.hd * c.n_cabezas_kv;
    const leer = async (n) => lector.tensor(n);
    this.tokEmb = new MatrizInt8(await leer("tok_emb"));
    this.normFinal = new Float32Array((await leer("norm_final")).datos);
    this.salida = c.embeddings_atados ? this.tokEmb : new MatrizInt8(await leer("salida"));
    this.capas = [];
    for (let i = 0; i < c.n_capas; i++) {
      const p = `capas.${i}.`;
      this.capas.push({
        normAtn: new Float32Array((await leer(p + "norm_atn")).datos),
        wq: new MatrizInt8(await leer(p + "wq")),
        wk: new MatrizInt8(await leer(p + "wk")),
        wv: new MatrizInt8(await leer(p + "wv")),
        wo: new MatrizInt8(await leer(p + "wo")),
        normFfn: new Float32Array((await leer(p + "norm_ffn")).datos),
        w1: new MatrizInt8(await leer(p + "w1")),
        w2: new MatrizInt8(await leer(p + "w2")),
        w3: new MatrizInt8(await leer(p + "w3")),
        kcache: new Float32Array(c.contexto * this.kvDim),
        vcache: new Float32Array(c.contexto * this.kvDim),
      });
      alProgreso({ mensaje: `Preparando el modelo… ${Math.round((100 * (i + 1)) / c.n_capas)}%` });
    }
    this.x = new Float32Array(c.d_modelo);
    this.xn = new Float32Array(c.d_modelo);
    this.q = new Float32Array(c.d_modelo);
    this.k = new Float32Array(this.kvDim);
    this.v = new Float32Array(this.kvDim);
    this.ao = new Float32Array(c.d_modelo);
    this.g = new Float32Array(c.d_ffn);
    this.u = new Float32Array(c.d_ffn);
    this.punt = new Float32Array(c.contexto);
    this.logits = new Float32Array(c.vocab);
    return { talla: lector.cabecera.version };
  }

  async paso(token, pos, { leer = true } = {}) {
    const c = this.config;
    if (pos >= c.contexto) throw new Error("Se alcanzó el límite de contexto");
    const { x, xn, q, k, v, ao, g, u, punt } = this;
    const hd = this.hd;
    const grupoCab = c.n_cabezas / c.n_cabezas_kv;
    this.tokEmb.fila(token, x);

    for (const capa of this.capas) {
      rmsnorm(x, capa.normAtn, xn, c.eps);
      capa.wq.matvec(xn, q);
      capa.wk.matvec(xn, k);
      capa.wv.matvec(xn, v);
      ropeMitades(q, c.n_cabezas, hd, pos, c.rope_base);
      ropeMitades(k, c.n_cabezas_kv, hd, pos, c.rope_base);
      capa.kcache.set(k, pos * this.kvDim);
      capa.vcache.set(v, pos * this.kvDim);

      const factor = 1 / Math.sqrt(hd);
      for (let h = 0; h < c.n_cabezas; h++) {
        const kvh = Math.floor(h / grupoCab);
        let maximo = -Infinity;
        for (let j = 0; j <= pos; j++) {
          let s = 0;
          const bk = (j * c.n_cabezas_kv + kvh) * hd;
          for (let t = 0; t < hd; t++) s += q[h * hd + t] * capa.kcache[bk + t];
          s *= factor;
          punt[j] = s;
          if (s > maximo) maximo = s;
        }
        let suma = 0;
        for (let j = 0; j <= pos; j++) {
          punt[j] = Math.exp(punt[j] - maximo);
          suma += punt[j];
        }
        for (let t = 0; t < hd; t++) {
          let acc = 0;
          for (let j = 0; j <= pos; j++) acc += punt[j] * capa.vcache[(j * c.n_cabezas_kv + kvh) * hd + t];
          ao[h * hd + t] = acc / suma;
        }
      }
      capa.wo.matvec(ao, x, true);

      rmsnorm(x, capa.normFfn, xn, c.eps);
      capa.w1.matvec(xn, g);
      capa.w3.matvec(xn, u);
      for (let i = 0; i < c.d_ffn; i++) {
        const a = g[i];
        g[i] = (a / (1 + Math.exp(-a))) * u[i];
      }
      capa.w2.matvec(g, x, true);
    }
    if (!leer) return null;
    rmsnorm(x, this.normFinal, xn, c.eps);
    this.salida.matvec(xn, this.logits);
    return new Float32Array(this.logits);
  }

  destruir() {
    this.capas = [];
  }
}
