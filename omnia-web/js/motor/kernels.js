// js/motor/kernels.js
// Kernels WGSL. Todos usan "rope por mitades" y pesos int8 con escala por grupo.

const COMUN = /* wgsl */ `
fn byte_con_signo(p: u32, i: u32) -> f32 {
  let b = (p >> (i * 8u)) & 0xFFu;
  return f32(bitcast<i32>(b << 24u) >> 24u);
}
struct Estado { token: u32, pos: u32, a: u32, b: u32 };
`;

export const KERNEL_MATVEC = COMUN + /* wgsl */ `
struct Dims { n: u32, k: u32, grupo: u32, acumular: u32 };
@group(0) @binding(0) var<storage, read> x: array<f32>;
@group(0) @binding(1) var<storage, read> w: array<u32>;
@group(0) @binding(2) var<storage, read> escala: array<f32>;
@group(0) @binding(3) var<storage, read_write> y: array<f32>;
@group(0) @binding(4) var<uniform> d: Dims;
var<workgroup> parcial: array<f32, 64>;

@compute @workgroup_size(64)
fn main(@builtin(workgroup_id) wg: vec3<u32>,
        @builtin(num_workgroups) nw: vec3<u32>,
        @builtin(local_invocation_id) li: vec3<u32>) {
  let fila = wg.x + wg.y * nw.x;
  let k4 = d.k / 4u;
  let gpf = d.k / d.grupo;
  var suma = 0.0;
  if (fila < d.n) {
    for (var i = li.x; i < k4; i = i + 64u) {
      let paq = w[fila * k4 + i];
      let col = i * 4u;
      let s = escala[fila * gpf + col / d.grupo];
      suma = suma + s * (byte_con_signo(paq, 0u) * x[col]
                       + byte_con_signo(paq, 1u) * x[col + 1u]
                       + byte_con_signo(paq, 2u) * x[col + 2u]
                       + byte_con_signo(paq, 3u) * x[col + 3u]);
    }
  }
  parcial[li.x] = suma;
  workgroupBarrier();
  var paso = 32u;
  loop {
    if (paso == 0u) { break; }
    if (li.x < paso) { parcial[li.x] = parcial[li.x] + parcial[li.x + paso]; }
    workgroupBarrier();
    paso = paso / 2u;
  }
  if (li.x == 0u && fila < d.n) {
    if (d.acumular == 1u) { y[fila] = y[fila] + parcial[0]; } else { y[fila] = parcial[0]; }
  }
}
`;

export const KERNEL_RMSNORM = /* wgsl */ `
struct Dims { n: u32, eps: f32, a: u32, b: u32 };
@group(0) @binding(0) var<storage, read> x: array<f32>;
@group(0) @binding(1) var<storage, read> peso: array<f32>;
@group(0) @binding(2) var<storage, read_write> y: array<f32>;
@group(0) @binding(3) var<uniform> d: Dims;
var<workgroup> parcial: array<f32, 256>;

@compute @workgroup_size(256)
fn main(@builtin(local_invocation_id) li: vec3<u32>) {
  var s = 0.0;
  for (var i = li.x; i < d.n; i = i + 256u) { s = s + x[i] * x[i]; }
  parcial[li.x] = s;
  workgroupBarrier();
  var paso = 128u;
  loop {
    if (paso == 0u) { break; }
    if (li.x < paso) { parcial[li.x] = parcial[li.x] + parcial[li.x + paso]; }
    workgroupBarrier();
    paso = paso / 2u;
  }
  let inv = inverseSqrt(parcial[0] / f32(d.n) + d.eps);
  for (var i = li.x; i < d.n; i = i + 256u) { y[i] = x[i] * inv * peso[i]; }
}
`;

export const KERNEL_EMBEDDING = COMUN + /* wgsl */ `
struct Dims { d: u32, grupo: u32, a: u32, b: u32 };
@group(0) @binding(0) var<storage, read> w: array<u32>;
@group(0) @binding(1) var<storage, read> escala: array<f32>;
@group(0) @binding(2) var<storage, read_write> x: array<f32>;
@group(0) @binding(3) var<uniform> dims: Dims;
@group(0) @binding(4) var<uniform> estado: Estado;

@compute @workgroup_size(64)
fn main(@builtin(global_invocation_id) gi: vec3<u32>) {
  let i = gi.x;
  if (i >= dims.d) { return; }
  let fila = estado.token;
  let paq = w[fila * (dims.d / 4u) + i / 4u];
  x[i] = byte_con_signo(paq, i % 4u) * escala[fila * (dims.d / dims.grupo) + i / dims.grupo];
}
`;

export const KERNEL_ROPE_CACHE = COMUN + /* wgsl */ `
struct Dims { n_cab: u32, n_kv: u32, hd: u32, ctx: u32, base: f32, a: u32, b: u32, c: u32 };
@group(0) @binding(0) var<storage, read_write> q: array<f32>;
@group(0) @binding(1) var<storage, read> k: array<f32>;
@group(0) @binding(2) var<storage, read> v: array<f32>;
@group(0) @binding(3) var<storage, read_write> kcache: array<f32>;
@group(0) @binding(4) var<storage, read_write> vcache: array<f32>;
@group(0) @binding(5) var<uniform> dims: Dims;
@group(0) @binding(6) var<uniform> estado: Estado;

@compute @workgroup_size(64)
fn main(@builtin(global_invocation_id) gi: vec3<u32>) {
  let i = gi.x;
  let mitad = dims.hd / 2u;
  let pos = f32(estado.pos);
  if (i < dims.n_cab * mitad) {
    let h = i / mitad;
    let j = i % mitad;
    let freq = pow(dims.base, -2.0 * f32(j) / f32(dims.hd));
    let ang = pos * freq;
    let c = cos(ang);
    let s = sin(ang);
    let a = q[h * dims.hd + j];
    let b = q[h * dims.hd + j + mitad];
    q[h * dims.hd + j] = a * c - b * s;
    q[h * dims.hd + j + mitad] = a * s + b * c;
  }
  if (i < dims.n_kv * mitad) {
    let h = i / mitad;
    let j = i % mitad;
    let freq = pow(dims.base, -2.0 * f32(j) / f32(dims.hd));
    let ang = pos * freq;
    let c = cos(ang);
    let s = sin(ang);
    let a = k[h * dims.hd + j];
    let b = k[h * dims.hd + j + mitad];
    let destino = (estado.pos * dims.n_kv + h) * dims.hd;
    kcache[destino + j] = a * c - b * s;
    kcache[destino + j + mitad] = a * s + b * c;
    vcache[destino + j] = v[h * dims.hd + j];
    vcache[destino + j + mitad] = v[h * dims.hd + j + mitad];
  }
}
`;

export const KERNEL_ATENCION = COMUN + /* wgsl */ `
struct Dims { n_cab: u32, n_kv: u32, hd: u32, ctx: u32 };
@group(0) @binding(0) var<storage, read> q: array<f32>;
@group(0) @binding(1) var<storage, read> kcache: array<f32>;
@group(0) @binding(2) var<storage, read> vcache: array<f32>;
@group(0) @binding(3) var<storage, read_write> punt: array<f32>;
@group(0) @binding(4) var<storage, read_write> salida: array<f32>;
@group(0) @binding(5) var<uniform> dims: Dims;
@group(0) @binding(6) var<uniform> estado: Estado;
var<workgroup> red: array<f32, 64>;

@compute @workgroup_size(64)
fn main(@builtin(workgroup_id) wg: vec3<u32>, @builtin(local_invocation_id) li: vec3<u32>) {
  let h = wg.x;
  let kvh = h / (dims.n_cab / dims.n_kv);
  let n = estado.pos + 1u;
  let factor = inverseSqrt(f32(dims.hd));
  let base_p = h * dims.ctx;

  var maximo = -3.0e38;
  for (var j = li.x; j < n; j = j + 64u) {
    var s = 0.0;
    let bk = (j * dims.n_kv + kvh) * dims.hd;
    for (var t = 0u; t < dims.hd; t = t + 1u) { s = s + q[h * dims.hd + t] * kcache[bk + t]; }
    s = s * factor;
    punt[base_p + j] = s;
    maximo = max(maximo, s);
  }
  red[li.x] = maximo;
  workgroupBarrier();
  var paso = 32u;
  loop {
    if (paso == 0u) { break; }
    if (li.x < paso) { red[li.x] = max(red[li.x], red[li.x + paso]); }
    workgroupBarrier();
    paso = paso / 2u;
  }
  let m = red[0];
  workgroupBarrier();

  var suma = 0.0;
  for (var j = li.x; j < n; j = j + 64u) {
    let e = exp(punt[base_p + j] - m);
    punt[base_p + j] = e;
    suma = suma + e;
  }
  red[li.x] = suma;
  storageBarrier();
  workgroupBarrier();
  paso = 32u;
  loop {
    if (paso == 0u) { break; }
    if (li.x < paso) { red[li.x] = red[li.x] + red[li.x + paso]; }
    workgroupBarrier();
    paso = paso / 2u;
  }
  let total = red[0];

  for (var t = li.x; t < dims.hd; t = t + 64u) {
    var acc = 0.0;
    for (var j = 0u; j < n; j = j + 1u) {
      acc = acc + punt[base_p + j] * vcache[(j * dims.n_kv + kvh) * dims.hd + t];
    }
    salida[h * dims.hd + t] = acc / total;
  }
}
`;

export const KERNEL_SWIGLU = /* wgsl */ `
struct Dims { n: u32, a: u32, b: u32, c: u32 };
@group(0) @binding(0) var<storage, read_write> g: array<f32>;
@group(0) @binding(1) var<storage, read> u: array<f32>;
@group(0) @binding(2) var<uniform> d: Dims;

@compute @workgroup_size(64)
fn main(@builtin(global_invocation_id) gi: vec3<u32>) {
  let i = gi.x;
  if (i >= d.n) { return; }
  let x = g[i];
  g[i] = x / (1.0 + exp(-x)) * u[i];
}
`;
