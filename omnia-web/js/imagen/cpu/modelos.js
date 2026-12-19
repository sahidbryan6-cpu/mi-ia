// js/imagen/cpu/modelos.js
import {
  conv2d, groupNorm, silu, sumar, sumarPorCanal, subir2x, concatCanales, lineal, vector,
  layerNorm, gelu, siluSecuencia, sumarSecuencias, atencion, aSecuencia, aImagen, embeddingTiempo,
} from "./ops.js";

export class Pesos {
  constructor(cabecera, buffer) {
    this.config = cabecera.config;
    this.mapa = new Map();
    for (const t of cabecera.tensores) {
      this.mapa.set(t.nombre, { forma: t.forma, datos: new Float32Array(buffer, t.desp, t.bytes / 4) });
    }
  }

  t(nombre) {
    const v = this.mapa.get(nombre);
    if (!v) throw new Error(`Falta el tensor ${nombre}`);
    return v;
  }

  tiene(nombre) {
    return this.mapa.has(nombre);
  }
}

function bloqueResidual(P, prefijo, x, emb, grupos) {
  let h = conv2d(silu(groupNorm(x, grupos, P.t(`${prefijo}.norma1.weight`), P.t(`${prefijo}.norma1.bias`))),
    P.t(`${prefijo}.conv1.weight`), P.t(`${prefijo}.conv1.bias`), { relleno: 1 });
  if (emb) {
    const v = lineal(siluSecuencia(emb), P.t(`${prefijo}.tiempo.weight`), P.t(`${prefijo}.tiempo.bias`));
    h = sumarPorCanal(h, v.d);
  }
  h = conv2d(silu(groupNorm(h, grupos, P.t(`${prefijo}.norma2.weight`), P.t(`${prefijo}.norma2.bias`))),
    P.t(`${prefijo}.conv2.weight`), P.t(`${prefijo}.conv2.bias`), { relleno: 1 });
  const atajo = P.tiene(`${prefijo}.atajo.weight`)
    ? conv2d(x, P.t(`${prefijo}.atajo.weight`), P.t(`${prefijo}.atajo.bias`))
    : x;
  return sumar(atajo, h);
}

function bloqueAtencion(P, prefijo, x, texto, mascara, grupos, cabezas) {
  const L = (n) => [P.t(`${prefijo}.${n}.weight`), P.t(`${prefijo}.${n}.bias`)];
  const n = aSecuencia(groupNorm(x, grupos, ...L("norma")));
  const a = atencion(lineal(n, ...L("q")), lineal(n, ...L("k")), lineal(n, ...L("v")), cabezas);
  const x2 = sumar(x, aImagen(lineal(a, ...L("o")), x.h, x.w));
  const h = aSecuencia(x2);
  const hn = layerNorm(h, ...L("norma_cruzada"));
  const c = atencion(lineal(hn, ...L("qc")), lineal(texto, ...L("kc")), lineal(texto, ...L("vc")), cabezas, mascara);
  return aImagen(sumarSecuencias(h, lineal(c, ...L("oc"))), x.h, x.w);
}

export function codificadorTexto(P, ids, mascara) {
  const cfg = P.config;
  const emb = P.t("texto.tokens.weight");
  const pos = P.t("texto.posiciones");
  const D = cfg.d_texto;
  let h = { n: ids.length, dim: D, d: new Float32Array(ids.length * D) };
  ids.forEach((id, p) => {
    for (let i = 0; i < D; i++) h.d[p * D + i] = emb.datos[id * D + i] + pos.datos[p * D + i];
  });
  for (let c = 0; c < cfg.capas_texto; c++) {
    const L = (n) => [P.t(`texto.capas.${c}.${n}.weight`), P.t(`texto.capas.${c}.${n}.bias`)];
    const a = layerNorm(h, ...L("n1"));
    const at = atencion(lineal(a, ...L("q")), lineal(a, ...L("k")), lineal(a, ...L("v")), cfg.cabezas, mascara);
    h = sumarSecuencias(h, lineal(at, ...L("o")));
    const f = layerNorm(h, ...L("n2"));
    h = sumarSecuencias(h, lineal(gelu(lineal(f, ...L("f1"))), ...L("f2")));
  }
  return layerNorm(h, P.t("texto.final.weight"), P.t("texto.final.bias"));
}

export function unet(P, x, t, texto, mascara) {
  const cfg = P.config;
  const g = cfg.grupos;
  const cab = cfg.cabezas;
  const niveles = cfg.multiplicadores_unet.length;
  const conAtn = new Set(cfg.niveles_atencion);
  let emb = vector(embeddingTiempo(t, cfg.canales_unet));
  emb = lineal(siluSecuencia(lineal(emb, P.t("unet.tiempo1.weight"), P.t("unet.tiempo1.bias"))),
    P.t("unet.tiempo2.weight"), P.t("unet.tiempo2.bias"));
  let h = conv2d(x, P.t("unet.entrada.weight"), P.t("unet.entrada.bias"), { relleno: 1 });
  const saltos = [];
  for (let i = 0; i < niveles; i++) {
    h = bloqueResidual(P, `unet.bajada_res.${i}`, h, emb, g);
    if (conAtn.has(i)) h = bloqueAtencion(P, `unet.bajada_atn.${i}`, h, texto, mascara, g, cab);
    saltos.push(h);
    if (i < niveles - 1) {
      h = conv2d(h, P.t(`unet.bajada_paso.${i}.weight`), P.t(`unet.bajada_paso.${i}.bias`), { paso: 2, relleno: 1 });
    }
  }
  h = bloqueResidual(P, "unet.medio1", h, emb, g);
  h = bloqueAtencion(P, "unet.medio_atn", h, texto, mascara, g, cab);
  h = bloqueResidual(P, "unet.medio2", h, emb, g);
  for (let j = 0; j < niveles; j++) {
    const nivel = niveles - 1 - j;
    h = bloqueResidual(P, `unet.subida_res.${j}`, concatCanales(h, saltos.pop()), emb, g);
    if (conAtn.has(nivel)) h = bloqueAtencion(P, `unet.subida_atn.${j}`, h, texto, mascara, g, cab);
    if (nivel > 0) {
      h = conv2d(subir2x(h), P.t(`unet.subida_paso.${j}.weight`), P.t(`unet.subida_paso.${j}.bias`), { relleno: 1 });
    }
  }
  h = silu(groupNorm(h, g, P.t("unet.norma_salida.weight"), P.t("unet.norma_salida.bias")));
  return conv2d(h, P.t("unet.salida.weight"), P.t("unet.salida.bias"), { relleno: 1 });
}

export function decodificarVAE(P, z) {
  const cfg = P.config;
  const g = cfg.grupos;
  const niveles = cfg.multiplicadores_vae.length;
  let h = conv2d(z, P.t("vae.dec_entrada.weight"), P.t("vae.dec_entrada.bias"), { relleno: 1 });
  for (let j = 0; j < niveles; j++) {
    const nivel = niveles - 1 - j;
    h = bloqueResidual(P, `vae.dec_bloques.${j}`, h, null, g);
    if (nivel > 0) {
      h = conv2d(subir2x(h), P.t(`vae.dec_subida.${j}.weight`), P.t(`vae.dec_subida.${j}.bias`), { relleno: 1 });
    }
  }
  h = silu(groupNorm(h, g, P.t("vae.dec_norma.weight"), P.t("vae.dec_norma.bias")));
  return conv2d(h, P.t("vae.dec_salida.weight"), P.t("vae.dec_salida.bias"), { relleno: 1 });
}
