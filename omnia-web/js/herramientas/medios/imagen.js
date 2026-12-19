// js/herramientas/medios/imagen.js
const VERTICES = `#version 300 es
in vec2 pos;
out vec2 uv;
void main() {
  uv = pos * 0.5 + 0.5;
  uv.y = 1.0 - uv.y;
  gl_Position = vec4(pos, 0.0, 1.0);
}`;

const FRAGMENTOS = `#version 300 es
precision highp float;
in vec2 uv;
out vec4 color;
uniform sampler2D imagen;
uniform float exposicion;
uniform float contraste;
uniform float saturacion;
uniform float temperatura;
uniform float vineta;

vec3 aLineal(vec3 c) { return pow(c, vec3(2.2)); }
vec3 aSRGB(vec3 c) { return pow(clamp(c, 0.0, 1.0), vec3(1.0 / 2.2)); }

void main() {
  vec3 c = aLineal(texture(imagen, uv).rgb);
  c *= pow(2.0, exposicion);
  c *= vec3(1.0 + temperatura * 0.1, 1.0, 1.0 - temperatura * 0.1);
  float luma = dot(c, vec3(0.2126, 0.7152, 0.0722));
  c = mix(vec3(luma), c, 1.0 + saturacion);
  c = aSRGB(c);
  c = (c - 0.5) * (1.0 + contraste) + 0.5;
  float d = distance(uv, vec2(0.5));
  c *= 1.0 - vineta * smoothstep(0.3, 0.8, d);
  color = vec4(clamp(c, 0.0, 1.0), texture(imagen, uv).a);
}`;

function compilar(gl, tipo, fuente) {
  const s = gl.createShader(tipo);
  gl.shaderSource(s, fuente);
  gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
  return s;
}

export class EditorImagen {
  constructor(lienzo) {
    this.lienzo = lienzo;
    const gl = (this.gl = lienzo.getContext("webgl2", { preserveDrawingBuffer: true }));
    if (!gl) throw new Error("WebGL2 no disponible");
    const p = (this.programa = gl.createProgram());
    gl.attachShader(p, compilar(gl, gl.VERTEX_SHADER, VERTICES));
    gl.attachShader(p, compilar(gl, gl.FRAGMENT_SHADER, FRAGMENTOS));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(p, "pos");
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    this.ajustes = { exposicion: 0, contraste: 0, saturacion: 0, temperatura: 0, vineta: 0 };
    this.historial = [];
  }

  async cargar(archivo) {
    const mapa = await createImageBitmap(archivo, { imageOrientation: "from-image" });
    this.lienzo.width = mapa.width;
    this.lienzo.height = mapa.height;
    const gl = this.gl;
    this.textura = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, this.textura);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, mapa);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    this.dibujar();
  }

  ajustar(cambios) {
    this.historial.push({ ...this.ajustes });
    Object.assign(this.ajustes, cambios);
    this.dibujar();
  }

  deshacer() {
    if (this.historial.length) {
      this.ajustes = this.historial.pop();
      this.dibujar();
    }
  }

  dibujar() {
    const gl = this.gl;
    gl.viewport(0, 0, this.lienzo.width, this.lienzo.height);
    gl.useProgram(this.programa);
    for (const [k, v] of Object.entries(this.ajustes)) gl.uniform1f(gl.getUniformLocation(this.programa, k), v);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  }

  // Exportar vuelve a codificar desde el lienzo: los metadatos (incluido GPS) no se copian.
  exportar(tipo = "image/jpeg", calidad = 0.92) {
    return new Promise((r) => this.lienzo.toBlob(r, tipo, calidad));
  }
}
