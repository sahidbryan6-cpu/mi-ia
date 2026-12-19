"""3D para páginas web con Three.js: escenas de producto interactivas, con las mismas plantillas del estudio.

`generar(spec, carpeta)` escribe una página lista (index.html + escena.js) con:
- materiales físicos (MeshPhysicalMaterial) tomados de las plantillas de materiales del estudio;
- luces de las plantillas (mismos ángulos relativos a la cámara) + ambiente de estudio (RoomEnvironment) para reflejos;
- mapeo de tonos AgX (o ACES si la versión de Three.js no lo tiene), sombras suaves en el piso, controles de órbita;
- buenas prácticas de rendimiento: densidad de píxeles máxima 2, pausa cuando la pestaña no se ve, sin autogiro si el
  usuario pidió menos movimiento (prefers-reduced-motion), mensaje claro si el navegador no tiene WebGL;
- `window.__miIA` con datos para revisar la página (listo, cuadros por segundo, triángulos, llamadas de dibujo).

`revisar(carpeta)` abre la página en Chromium sin ventana (Playwright), espera a que dibuje, mide FPS y errores de
consola, toma una captura y la mide como cualquier render. Three.js puede venir de un CDN o copiado en la carpeta (sin
internet).
"""
from __future__ import annotations

import json
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import presets as P
from .escena import ErrorEscena

VERSION_THREE = "0.187.0"
CDN = f"https://cdn.jsdelivr.net/npm/three@{VERSION_THREE}"
ARCHIVOS_THREE = ["build/three.module.js", "build/three.core.js", "examples/jsm/controls/OrbitControls.js",
                  "examples/jsm/environments/RoomEnvironment.js", "examples/jsm/loaders/GLTFLoader.js",
                  "examples/jsm/utils/BufferGeometryUtils.js", "examples/jsm/utils/SkeletonUtils.js"]
FORMAS = {"cubo", "esfera", "cilindro", "cono", "toro", "plano"}


def validar(spec: dict) -> list[str]:
    p = []
    objetos = spec.get("objetos")
    if not isinstance(objetos, list) or not objetos:
        return ["Falta 'objetos' (al menos uno)."]
    for i, o in enumerate(objetos, 1):
        t = o.get("tipo")
        if t not in ("primitiva", "revolucion", "importar"):
            p.append(f"Objeto {i}: tipo '{t}' no válido para la web (primitiva, revolucion, importar).")
        if t == "primitiva" and o.get("forma", "cubo") not in FORMAS:
            p.append(f"Objeto {i}: forma '{o.get('forma')}' no válida.")
        if t == "revolucion" and (not isinstance(o.get("perfil"), list) or len(o["perfil"]) < 3):
            p.append(f"Objeto {i}: 'perfil' necesita al menos 3 puntos [radio, altura].")
        if t == "importar" and not str(o.get("ruta", "")).lower().endswith((".glb", ".gltf")):
            p.append(f"Objeto {i}: en la web solo se importan modelos .glb o .gltf (convierte otros en Blender).")
        mat = o.get("material")
        preset = mat if isinstance(mat, str) else (mat or {}).get("preset")
        if preset and preset not in P.MATERIALES:
            p.append(f"Objeto {i}: material '{preset}' no existe.")
    if spec.get("luces", "producto_suave") not in P.LUCES:
        p.append(f"Plantilla de luces '{spec.get('luces')}' no existe.")
    return p


def _material(m) -> dict:
    if isinstance(m, str):
        m = {"preset": m}
    m = dict(m or {})
    base = dict(P.MATERIALES.get(m.pop("preset", "plastico_mate"), {}))
    base.update(m)
    return {"color": base.get("color", "#cccccc"), "metalness": base.get("metallic", 0.0), "roughness": base.get("roughness", 0.5),
            "transmission": base.get("transmission", 0.0), "ior": base.get("ior", 1.5), "clearcoat": base.get("coat", 0.0),
            "clearcoatRoughness": base.get("coat_roughness", 0.05), "sheen": base.get("sheen", 0.0),
            "thickness": 0.02 if base.get("transmission") else 0.0, "emissive": base.get("color") if base.get("emision") else "#000000",
            "emissiveIntensity": base.get("emision", 0.0)}


def resolver(spec: dict) -> dict:
    problemas = validar(spec)
    if problemas:
        raise ErrorEscena("La escena web tiene problemas: " + " | ".join(problemas))
    luces = []
    for l in P.LUCES[spec.get("luces", "producto_suave")]["luces"]:
        rgb = P.hex_a_rgb(l["color"]) if "color" in l else P.kelvin_a_rgb(l.get("temperatura", 5600))
        luces.append({"rol": l["rol"], "tipo": l["tipo"], "acimut": l.get("acimut", 0), "elevacion": l.get("elevacion", 30),
                      "distancia": l.get("distancia", 2.5), "potencia": l.get("potencia", 1.0),
                      "color": "#{:02x}{:02x}{:02x}".format(*(int(255 * c) for c in rgb))})
    cam = spec.get("camara", {})
    acimut, elevacion = P.ANGULOS[cam.get("angulo", "tres_cuartos")]
    lente = cam.get("lente", "producto_100")
    mm = P.LENTES.get(lente, lente) if isinstance(lente, str) else float(lente)
    objetos = []
    for o in spec["objetos"]:
        objetos.append({**{k: v for k, v in o.items() if k != "material"}, "material": _material(o.get("material"))})
    return {"objetos": objetos, "luces": luces, "camara": {"mm": mm, "acimut": acimut, "elevacion": elevacion,
                                                           "llenado": float(cam.get("llenado", 0.7))},
            "fondo": spec.get("fondo", {}).get("color", "#f4f4f5"), "autogiro": bool(spec.get("autogiro", True)),
            "intensidad": float(spec.get("intensidad", 1.0)), "titulo": spec.get("titulo", "Producto en 3D"),
            "sombra": bool(spec.get("sombra", True))}


ESCENA_JS = r"""import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

const ESPEC = __ESPEC__;
const lienzo = document.getElementById('lienzo');
const aviso = document.getElementById('aviso');
window.__miIA = { listo: false, fps: 0, triangulos: 0, llamadas: 0, error: '' };

function hayWebGL() {
  try { const c = document.createElement('canvas'); return !!(c.getContext('webgl2') || c.getContext('webgl')); }
  catch (e) { return false; }
}
if (!hayWebGL()) {
  aviso.textContent = 'Tu navegador no puede mostrar 3D (WebGL desactivado). Prueba con otro navegador.';
  aviso.hidden = false;
  window.__miIA.error = 'sin WebGL';
  throw new Error('sin WebGL');
}

const render = new THREE.WebGLRenderer({ canvas: lienzo, antialias: true, alpha: false, powerPreference: 'high-performance' });
render.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
render.outputColorSpace = THREE.SRGBColorSpace;
render.toneMapping = THREE.AgXToneMapping !== undefined ? THREE.AgXToneMapping : THREE.ACESFilmicToneMapping;
render.toneMappingExposure = 1.0;
render.shadowMap.enabled = ESPEC.sombra;
render.shadowMap.type = THREE.PCFSoftShadowMap;

const escena = new THREE.Scene();
escena.background = new THREE.Color(ESPEC.fondo);
const pmrem = new THREE.PMREMGenerator(render);
escena.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;

function material(m) {
  return new THREE.MeshPhysicalMaterial({
    color: new THREE.Color(m.color), metalness: m.metalness, roughness: m.roughness, transmission: m.transmission,
    ior: m.ior, thickness: m.thickness, clearcoat: m.clearcoat, clearcoatRoughness: m.clearcoatRoughness, sheen: m.sheen,
    emissive: new THREE.Color(m.emissive), emissiveIntensity: m.emissiveIntensity,
  });
}

function geometria(o) {
  const t = o.tamano || [0.2, 0.2, 0.2];
  if (o.tipo === 'revolucion') {
    return new THREE.LatheGeometry(o.perfil.map(([r, z]) => new THREE.Vector2(r, z)), 96);
  }
  switch (o.forma || 'cubo') {
    case 'esfera': return new THREE.SphereGeometry(t[0] / 2, 64, 32);
    case 'cilindro': return new THREE.CylinderGeometry(t[0] / 2, t[0] / 2, t[2], 96);
    case 'cono': return new THREE.ConeGeometry(t[0] / 2, t[2], 96);
    case 'toro': return new THREE.TorusGeometry(t[0] / 2.6, t[0] / 8, 32, 96);
    case 'plano': return new THREE.PlaneGeometry(t[0], t[1]);
    default: return new THREE.BoxGeometry(t[0], t[2], t[1]);
  }
}

const grupo = new THREE.Group();
escena.add(grupo);
const cargador = new GLTFLoader();
const promesas = ESPEC.objetos.map((o) => new Promise((listo, falla) => {
  if (o.tipo === 'importar') {
    cargador.load(o.ruta, (g) => {
      g.scene.traverse((n) => { if (n.isMesh) { n.castShadow = true; n.receiveShadow = true; } });
      grupo.add(g.scene); listo();
    }, undefined, (e) => falla(e));
    return;
  }
  const malla = new THREE.Mesh(geometria(o), material(o.material));
  malla.castShadow = true; malla.receiveShadow = true;
  if (o.posicion) malla.position.set(o.posicion[0], o.posicion[2], -o.posicion[1]);
  if (o.rotacion) malla.rotation.set(...o.rotacion.map((g) => g * Math.PI / 180));
  if (o.tipo !== 'revolucion' && (o.forma || 'cubo') !== 'plano') malla.position.y += (o.tamano ? o.tamano[2] : 0.2) / 2;
  grupo.add(malla); listo();
}));

const camara = new THREE.PerspectiveCamera(30, 1, 0.001, 1000);
const controles = new OrbitControls(camara, lienzo);
controles.enableDamping = true;
const menosMovimiento = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
controles.autoRotate = ESPEC.autogiro && !menosMovimiento;
controles.autoRotateSpeed = 1.2;

function dirDesde(acimut, elevacion) {
  const a = acimut * Math.PI / 180, e = elevacion * Math.PI / 180;
  return new THREE.Vector3(Math.sin(a) * Math.cos(e), Math.sin(e), Math.cos(a) * Math.cos(e));
}

function encuadrar() {
  const caja = new THREE.Box3().setFromObject(grupo);
  const esfera = caja.getBoundingSphere(new THREE.Sphere());
  const tam = 2 * esfera.radius;
  ajustar();
  // sensor de 36 mm sobre el lado mayor (como en Blender); Three.js usa el campo de visión vertical
  const aspecto = camara.aspect, mayor = 2 * Math.atan(18 / ESPEC.camara.mm);
  const vfov = aspecto >= 1 ? 2 * Math.atan(Math.tan(mayor / 2) / aspecto) : mayor;
  const hfov = 2 * Math.atan(Math.tan(vfov / 2) * aspecto);
  camara.fov = vfov * 180 / Math.PI;
  const d = esfera.radius / Math.sin(Math.min(vfov, hfov) / 2) * (0.85 / ESPEC.camara.llenado);
  camara.position.copy(esfera.center).add(dirDesde(ESPEC.camara.acimut, ESPEC.camara.elevacion).multiplyScalar(d));
  camara.near = d / 100; camara.far = d * 100;
  camara.lookAt(esfera.center);
  controles.target.copy(esfera.center);
  controles.minDistance = d * 0.4; controles.maxDistance = d * 3;
  camara.updateProjectionMatrix();
  for (const l of ESPEC.luces) {
    const color = new THREE.Color(l.color);
    let luz;
    if (l.tipo === 'SUN') { luz = new THREE.DirectionalLight(color, 3 * l.potencia * ESPEC.intensidad); }
    else if (l.tipo === 'SPOT') { luz = new THREE.SpotLight(color, 40 * l.potencia * ESPEC.intensidad * (l.distancia * tam) ** 2, 0, 0.6, 0.4, 2); }
    else { luz = new THREE.DirectionalLight(color, 2.2 * l.potencia * ESPEC.intensidad); }
    luz.position.copy(esfera.center).add(dirDesde(ESPEC.camara.acimut + l.acimut, l.elevacion).multiplyScalar(l.distancia * tam));
    if (luz.target) { luz.target.position.copy(esfera.center); escena.add(luz.target); }
    if (l.potencia >= 0.9 && ESPEC.sombra) {
      luz.castShadow = true;
      luz.shadow.mapSize.set(1024, 1024);
      if (luz.shadow.camera.isOrthographicCamera) {
        const s = tam * 1.5;
        Object.assign(luz.shadow.camera, { left: -s, right: s, top: s, bottom: -s, near: 0.01, far: tam * 10 });
      }
      luz.shadow.radius = 6;
    }
    escena.add(luz);
  }
  if (ESPEC.sombra) {
    const piso = new THREE.Mesh(new THREE.PlaneGeometry(tam * 20, tam * 20), new THREE.ShadowMaterial({ opacity: 0.22 }));
    piso.rotation.x = -Math.PI / 2; piso.position.y = caja.min.y; piso.receiveShadow = true;
    escena.add(piso);
  }
}

function ajustar() {
  const ancho = lienzo.clientWidth, alto = lienzo.clientHeight;
  if (lienzo.width !== Math.floor(ancho * render.getPixelRatio()) || lienzo.height !== Math.floor(alto * render.getPixelRatio())) {
    render.setSize(ancho, alto, false);
    camara.aspect = ancho / Math.max(1, alto);
    camara.updateProjectionMatrix();
  }
}

let cuadros = 0, desde = performance.now(), visible = true;
document.addEventListener('visibilitychange', () => { visible = !document.hidden; if (visible) requestAnimationFrame(dibujar); });
function dibujar() {
  if (!visible) return;
  ajustar();
  controles.update();
  render.render(escena, camara);
  cuadros++;
  const ahora = performance.now();
  if (ahora - desde >= 1000) {
    window.__miIA.fps = Math.round(cuadros * 1000 / (ahora - desde));
    cuadros = 0; desde = ahora;
  }
  window.__miIA.triangulos = render.info.render.triangles;
  window.__miIA.llamadas = render.info.render.calls;
  window.__miIA.listo = true;
  requestAnimationFrame(dibujar);
}

Promise.all(promesas).then(() => { encuadrar(); requestAnimationFrame(dibujar); }).catch((e) => {
  aviso.textContent = 'No se pudo cargar el modelo 3D: ' + e.message;
  aviso.hidden = false;
  window.__miIA.error = String(e);
});
"""

INDEX_HTML = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITULO__</title>
<style>
  html, body { margin: 0; height: 100%; background: __FONDO__; font-family: system-ui, sans-serif; }
  #lienzo { display: block; width: 100%; height: 100%; touch-action: none; }
  #aviso { position: fixed; inset: auto 16px 16px 16px; padding: 12px 16px; background: #111827; color: #fff; border-radius: 8px; }
  .solo-lector { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
</style>
<script type="importmap">{"imports": {"three": "__THREE__", "three/addons/": "__ADDONS__"}}</script>
</head>
<body>
<h1 class="solo-lector">__TITULO__</h1>
<canvas id="lienzo" role="img" aria-label="__TITULO__: modelo 3D que puedes girar con el dedo o el ratón"></canvas>
<p id="aviso" role="status" hidden></p>
<script type="module" src="./escena.js"></script>
</body>
</html>
"""


THREE_INCLUIDO = Path(__file__).with_name("vendor") / "three"   # copia de Three.js 0.187.0 (licencia MIT, archivo LICENSE)


def generar(spec: dict, carpeta: str | Path, three_local: str | Path | None = THREE_INCLUIDO, cdn: bool = False) -> Path:
    """Escribe la página. Por defecto copia Three.js incluido en Mi IA (funciona sin internet); `cdn=True` lo toma de
    jsDelivr; `three_local` puede ser la carpeta del paquete npm "three" de un proyecto."""
    if cdn:
        three_local = None
    r = resolver(spec)
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    if three_local:
        for rel in ARCHIVOS_THREE + (["LICENSE"] if (Path(three_local) / "LICENSE").exists() else []):
            destino = carpeta / "vendor" / "three" / rel
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(Path(three_local) / rel, destino)
        three, addons = "./vendor/three/build/three.module.js", "./vendor/three/examples/jsm/"
    else:
        three, addons = f"{CDN}/build/three.module.js", f"{CDN}/examples/jsm/"
    for o in r["objetos"]:
        if o["tipo"] == "importar":
            origen = Path(o["ruta"])
            if origen.exists():
                shutil.copy2(origen, carpeta / origen.name)
            o["ruta"] = "./" + Path(o["ruta"]).name
    titulo = str(r["titulo"]).replace("<", "").replace(">", "").replace('"', "")
    (carpeta / "index.html").write_text(INDEX_HTML.replace("__TITULO__", titulo).replace("__FONDO__", r["fondo"])
                                        .replace("__THREE__", three).replace("__ADDONS__", addons), encoding="utf-8")
    (carpeta / "escena.js").write_text(ESCENA_JS.replace("__ESPEC__", json.dumps(r, ensure_ascii=False)), encoding="utf-8")
    return carpeta / "index.html"


@dataclass
class RevisionWeb:
    ok: bool
    fps: int = 0
    triangulos: int = 0
    llamadas: int = 0
    errores: list[str] = field(default_factory=list)
    captura: str = ""
    problemas: list[str] = field(default_factory=list)

    def texto(self) -> str:
        cabeza = f"Página 3D: {'bien' if self.ok else 'con problemas'} · {self.fps} cuadros/s · {self.triangulos} triángulos · {self.llamadas} llamadas de dibujo"
        return cabeza + ("\n" + "\n".join(f"- {p}" for p in self.problemas) if self.problemas else "")


def revisar(carpeta: str | Path, ancho: int = 390, alto: int = 720, segundos: float = 2.5) -> RevisionWeb:
    """Abre la página con un servidor local y Chromium sin ventana; mide y toma captura."""
    import http.server
    import socketserver
    import threading
    from functools import partial
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return RevisionWeb(False, problemas=["Playwright no está instalado (pip install playwright y python -m playwright install chromium)"])
    carpeta = Path(carpeta)
    manejador = partial(http.server.SimpleHTTPRequestHandler, directory=str(carpeta))
    manejador.log_message = lambda *a, **k: None
    servidor = socketserver.TCPServer(("127.0.0.1", 0), manejador)
    hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    rev = RevisionWeb(False)
    try:
        with sync_playwright() as p:
            nav = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
            pag = nav.new_page(viewport={"width": ancho, "height": alto})
            pag.on("console", lambda m: rev.errores.append(m.text) if m.type == "error" else None)
            pag.on("pageerror", lambda e: rev.errores.append(str(e)))
            pag.goto(f"http://127.0.0.1:{servidor.server_address[1]}/index.html")
            try:
                pag.wait_for_function("window.__miIA && (window.__miIA.listo || window.__miIA.error)", timeout=30000)
            except Exception:
                rev.problemas.append("la escena no terminó de cargar en 30 s")
            pag.wait_for_timeout(int(segundos * 1000))
            datos = pag.evaluate("window.__miIA || {}")
            rev.fps, rev.triangulos, rev.llamadas = int(datos.get("fps", 0)), int(datos.get("triangulos", 0)), int(datos.get("llamadas", 0))
            if datos.get("error"):
                rev.problemas.append(f"error de la escena: {datos['error']}")
            destino = carpeta / "captura.png"
            pag.screenshot(path=str(destino))
            rev.captura = str(destino)
            nav.close()
    finally:
        servidor.shutdown()
        servidor.server_close()
    if rev.errores:
        rev.problemas.append("errores de JavaScript: " + "; ".join(rev.errores[:3]))
    if rev.triangulos > 500_000:
        rev.problemas.append(f"demasiados triángulos para celular ({rev.triangulos}); simplifica el modelo (máximo 500 mil)")
    if rev.llamadas > 150:
        rev.problemas.append(f"demasiadas llamadas de dibujo ({rev.llamadas}); une mallas que comparten material")
    if rev.captura:
        from .medir import medir
        m = medir(rev.captura)
        if m.contraste < 0.02:
            rev.problemas.append("la captura se ve vacía o plana (¿no se dibujó el modelo?)")
    rev.ok = not rev.problemas
    return rev
