// js/imagen/muestreo.js
import { tensor } from "./cpu/ops.js";
import { unet, codificadorTexto, decodificarVAE } from "./cpu/modelos.js";
import { mulberry32 } from "./marca-agua.js";

export function ruidoGaussiano(c, h, w, semilla) {
  const r = mulberry32(semilla);
  const x = tensor(c, h, w);
  for (let i = 0; i < x.d.length; i += 2) {
    const u1 = Math.max(r(), 1e-12);
    const u2 = r();
    const m = Math.sqrt(-2 * Math.log(u1));
    x.d[i] = m * Math.cos(2 * Math.PI * u2);
    if (i + 1 < x.d.length) x.d[i + 1] = m * Math.sin(2 * Math.PI * u2);
  }
  return x;
}

export function muestrearFlow(P, { ids, mascara, idsVacio, mascaraVacia, alto, ancho, pasos = 4, guia = 4, semilla = 0, alPaso = () => {} }) {
  const cfg = P.config;
  const texto = codificadorTexto(P, ids, mascara);
  const vacio = codificadorTexto(P, idsVacio, mascaraVacia);
  let x = ruidoGaussiano(cfg.canales_latente, alto, ancho, semilla);
  for (let i = 0; i < pasos; i++) {
    const t = i / pasos;
    const vc = unet(P, x, t, texto, mascara);
    const vv = guia === 1 ? vc : unet(P, x, t, vacio, mascaraVacia);
    const nuevo = tensor(x.c, x.h, x.w);
    for (let k = 0; k < x.d.length; k++) {
      const v = vv.d[k] + guia * (vc.d[k] - vv.d[k]);
      nuevo.d[k] = x.d[k] + v / pasos;
    }
    x = nuevo;
    alPaso({ paso: i + 1, de: pasos });
  }
  const z = tensor(x.c, x.h, x.w);
  for (let k = 0; k < x.d.length; k++) z.d[k] = x.d[k] / cfg.escala_latente;
  return decodificarVAE(P, z);
}

// Convierte la salida del VAE (C=3, valores en [-1, 1]) a ImageData RGBA.
export function aImageData(img) {
  const n = img.h * img.w;
  const data = new Uint8ClampedArray(n * 4);
  for (let p = 0; p < n; p++) {
    for (let c = 0; c < 3; c++) data[p * 4 + c] = Math.round((img.d[c * n + p] + 1) * 127.5);
    data[p * 4 + 3] = 255;
  }
  return { width: img.w, height: img.h, data };
}
