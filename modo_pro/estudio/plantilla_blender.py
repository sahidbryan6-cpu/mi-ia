"""Constructor de escenas que corre DENTRO de Blender (blender -b --factory-startup --python escena.py).

No importa nada de Mi IA: recibe la variable SPEC (un diccionario ya resuelto por estudio/escena.py, con números y no
nombres de plantillas) y las rutas SALIDA_PNG, SALIDA_BLEND e INFORME. Arma la escena, la renderiza con Cycles y escribe
un informe JSON con lo que se puede medir: cajas de los objetos, dónde quedó el objeto principal en el cuadro, energía de
cada luz, polígonos, aristas abiertas y tiempo de render. Ese informe es lo que permite corregir con números.

Escrito para Blender 4.2 a 5.x (nombres de entradas del nodo Principled de la versión 4 en adelante).
"""
import json
import math
import time

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

SPEC = globals().get("SPEC", {})
SALIDA_PNG = globals().get("SALIDA_PNG", "render.png")
SALIDA_BLEND = globals().get("SALIDA_BLEND", "")
INFORME = globals().get("INFORME", "informe.json")
AVISOS = []


def entrada(nodo, *nombres):
    for n in nombres:
        if n in nodo.inputs:
            return nodo.inputs[n]
    return None


def poner(nodo, valor, *nombres):
    e = entrada(nodo, *nombres)
    if e is not None:
        e.default_value = valor


# ---------------------------------------------------------------------------- escena y render
def preparar_escena():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    r = SPEC["render"]
    s.render.engine = "CYCLES"
    s.cycles.device = "GPU" if r.get("gpu") else "CPU"
    s.cycles.samples = int(r["muestras"])
    s.cycles.use_denoising = bool(r.get("ruido", True))
    s.cycles.max_bounces = int(r.get("rebotes", 8))
    s.cycles.transparent_max_bounces = max(8, int(r.get("rebotes", 8)))
    s.render.resolution_x, s.render.resolution_y = int(r["ancho"]), int(r["alto"])
    s.render.resolution_percentage = 100
    s.render.film_transparent = bool(r.get("transparente", False))
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGBA" if r.get("transparente") else "RGB"
    try:
        s.view_settings.view_transform = "AgX"
        s.view_settings.look = r.get("look", "AgX - Medium High Contrast")
    except Exception as e:  # Blender viejo: se queda con lo que tenga
        AVISOS.append(f"manejo de color: {e}")
    s.view_settings.exposure = float(r.get("exposicion", 0.0))
    return s


# ---------------------------------------------------------------------------- materiales
def material(nombre, m):
    mat = bpy.data.materials.new(nombre)
    mat.use_nodes = True
    nodos, enlaces = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodos.get("Principled BSDF")
    poner(bsdf, (*m.get("color", (0.8, 0.8, 0.8)), 1.0), "Base Color")
    poner(bsdf, m.get("metallic", 0.0), "Metallic")
    poner(bsdf, m.get("roughness", 0.5), "Roughness")
    poner(bsdf, m.get("ior", 1.5), "IOR")
    poner(bsdf, m.get("transmission", 0.0), "Transmission Weight", "Transmission")
    poner(bsdf, m.get("coat", 0.0), "Coat Weight", "Clearcoat")
    poner(bsdf, m.get("coat_roughness", 0.03), "Coat Roughness", "Clearcoat Roughness")
    poner(bsdf, m.get("sheen", 0.0), "Sheen Weight", "Sheen")
    poner(bsdf, m.get("subsurface", 0.0), "Subsurface Weight", "Subsurface")
    poner(bsdf, m.get("anisotropic", 0.0), "Anisotropic")
    if m.get("emision"):
        poner(bsdf, (*m.get("color", (1, 1, 1)), 1.0), "Emission Color", "Emission")
        poner(bsdf, float(m["emision"]), "Emission Strength")
    base = entrada(bsdf, "Base Color")
    proc = m.get("procedural")
    if proc:
        coord = nodos.new("ShaderNodeTexCoord")
        rampa = nodos.new("ShaderNodeValToRGB")
        c = m.get("color", (0.8, 0.8, 0.8))
        oscuro = tuple(x * (0.45 if proc in ("madera", "cuero") else 0.75) for x in c)
        rampa.color_ramp.elements[0].color = (*oscuro, 1)
        rampa.color_ramp.elements[1].color = (*c, 1)
        if proc == "madera":
            tex = nodos.new("ShaderNodeTexWave")
            poner(tex, 6.0, "Scale"); poner(tex, 8.0, "Distortion"); poner(tex, 2.0, "Detail")
        elif proc == "marmol":
            tex = nodos.new("ShaderNodeTexWave")
            poner(tex, 2.0, "Scale"); poner(tex, 14.0, "Distortion"); poner(tex, 6.0, "Detail")
            rampa.color_ramp.elements[0].position = 0.85
        elif proc == "malla":
            tex = nodos.new("ShaderNodeTexVoronoi")
            poner(tex, 220.0, "Scale")
        elif proc == "cuero":
            tex = nodos.new("ShaderNodeTexVoronoi")
            poner(tex, 120.0, "Scale")
            rampa.color_ramp.elements[0].position = 0.4
        else:
            tex = nodos.new("ShaderNodeTexNoise")
            poner(tex, 40.0, "Scale"); poner(tex, 8.0, "Detail")
            rampa.color_ramp.elements[0].position = 0.35
        enlaces.new(coord.outputs["Object"], tex.inputs["Vector"])
        salida = tex.outputs.get("Fac") or tex.outputs.get("Distance") or tex.outputs[0]
        enlaces.new(salida, rampa.inputs["Fac"])
        enlaces.new(rampa.outputs["Color"], base)
        relieve = nodos.new("ShaderNodeBump")
        poner(relieve, 0.15 if proc in ("malla", "cuero", "ruido") else 0.04, "Strength")
        enlaces.new(salida, relieve.inputs["Height"])
        enlaces.new(relieve.outputs["Normal"], bsdf.inputs["Normal"])
    if m.get("textura"):
        try:
            img = bpy.data.images.load(m["textura"])
            tex = nodos.new("ShaderNodeTexImage")
            tex.image = img
            tex.projection = {"caja": "BOX", "tubo": "TUBE", "esfera": "SPHERE"}.get(m.get("proyeccion", "caja"), "FLAT")
            tex.projection_blend = 0.15
            coord = nodos.new("ShaderNodeTexCoord")
            enlaces.new(coord.outputs["Object" if tex.projection != "FLAT" else "UV"], tex.inputs["Vector"])
            enlaces.new(tex.outputs["Color"], base)
        except Exception as e:
            AVISOS.append(f"no se pudo cargar la textura {m['textura']}: {e}")
    return mat


# ---------------------------------------------------------------------------- objetos
def malla_revolucion(nombre, perfil, segmentos=96):
    """Perfil [(radio, altura), ...] girado alrededor del eje Z: botellas, latas, vasos, frascos."""
    bm = bmesh.new()
    anillos = []
    for r, z in perfil:
        if r <= 1e-6:
            anillos.append([bm.verts.new((0.0, 0.0, z))])
            continue
        anillos.append([bm.verts.new((r * math.cos(2 * math.pi * i / segmentos), r * math.sin(2 * math.pi * i / segmentos), z))
                        for i in range(segmentos)])
    for a, b in zip(anillos, anillos[1:]):
        if len(a) == 1 and len(b) == 1:
            continue
        if len(a) == 1:
            for i in range(segmentos):
                bm.faces.new((a[0], b[i], b[(i + 1) % segmentos]))
        elif len(b) == 1:
            for i in range(segmentos):
                bm.faces.new((a[i], a[(i + 1) % segmentos], b[0]))
        else:
            for i in range(segmentos):
                bm.faces.new((a[i], a[(i + 1) % segmentos], b[(i + 1) % segmentos], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(nombre)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(nombre, me)
    bpy.context.collection.objects.link(ob)
    return ob


def crear_objeto(o):
    tipo, nombre = o["tipo"], o.get("nombre", o["tipo"])
    nuevos = []
    if tipo == "primitiva":
        forma = o.get("forma", "cubo")
        ops = {"cubo": bpy.ops.mesh.primitive_cube_add, "esfera": bpy.ops.mesh.primitive_uv_sphere_add,
               "cilindro": bpy.ops.mesh.primitive_cylinder_add, "cono": bpy.ops.mesh.primitive_cone_add,
               "toro": bpy.ops.mesh.primitive_torus_add, "plano": bpy.ops.mesh.primitive_plane_add,
               "icosfera": bpy.ops.mesh.primitive_ico_sphere_add}
        extra = {"segments": 64, "ring_count": 32} if forma == "esfera" else ({"vertices": 96} if forma in ("cilindro", "cono") else {})
        ops[forma](**extra)
        ob = bpy.context.object
        ob.name = nombre
        nuevos = [ob]
    elif tipo == "caja_redondeada":
        bpy.ops.mesh.primitive_cube_add()
        ob = bpy.context.object
        ob.name = nombre
        nuevos = [ob]
    elif tipo == "revolucion":
        nuevos = [malla_revolucion(nombre, o["perfil"])]
    elif tipo == "texto3d":
        cu = bpy.data.curves.new(nombre, "FONT")
        cu.body = o.get("texto", "Mi IA")
        cu.align_x, cu.align_y = "CENTER", "CENTER"
        cu.extrude = float(o.get("grosor", 0.08))
        cu.bevel_depth = float(o.get("bisel", 0.01))
        cu.bevel_resolution = 4
        cu.size = float(o.get("tamano_letra", 1.0))
        ob = bpy.data.objects.new(nombre, cu)
        bpy.context.collection.objects.link(ob)
        ob.rotation_euler = (math.radians(90), 0, 0)   # de pie, mirando a la cámara
        nuevos = [ob]
    elif tipo == "importar":
        antes = set(bpy.data.objects)
        ruta = o["ruta"]
        ext = ruta.lower().rsplit(".", 1)[-1]
        if ext in ("glb", "gltf"):
            bpy.ops.import_scene.gltf(filepath=ruta)
        elif ext == "obj":
            bpy.ops.wm.obj_import(filepath=ruta)
        elif ext == "stl":
            bpy.ops.wm.stl_import(filepath=ruta)
        elif ext == "fbx":
            bpy.ops.import_scene.fbx(filepath=ruta)
        elif ext == "blend":
            with bpy.data.libraries.load(ruta) as (desde, hacia):
                hacia.objects = desde.objects
            for ob in hacia.objects:
                if ob is not None:
                    bpy.context.collection.objects.link(ob)
        nuevos = [x for x in bpy.data.objects if x not in antes and x.type in ("MESH", "CURVE", "FONT", "EMPTY")]
        if not nuevos:
            raise RuntimeError(f"no se importó nada de {ruta}")
    else:
        raise ValueError(f"tipo de objeto desconocido: {tipo}")

    for ob in nuevos:
        if o.get("tamano") and tipo in ("primitiva", "caja_redondeada"):
            ob.dimensions = o["tamano"]
            bpy.context.view_layer.update()
            ob.scale = ob.scale  # aplica
        if o.get("escala") not in (None, 1, 1.0):
            ob.scale = tuple(x * float(o["escala"]) for x in ob.scale)
        if o.get("rotacion"):
            ob.rotation_euler = tuple(math.radians(a) for a in o["rotacion"])
        if o.get("posicion"):
            ob.location = o["posicion"]
        if ob.type == "MESH":
            for p in ob.data.polygons:
                p.use_smooth = bool(o.get("suave", tipo in ("revolucion", "importar") or o.get("forma") in ("esfera", "cilindro", "cono", "toro")))
            if o.get("bisel") or tipo == "caja_redondeada":
                b = ob.modifiers.new("bisel", "BEVEL")
                b.width = float(o.get("bisel") or 0.02 * max(ob.dimensions))
                b.segments = 5
                b.limit_method = "ANGLE"
            if o.get("suavizado"):
                sub = ob.modifiers.new("suavizado", "SUBSURF")
                sub.levels = sub.render_levels = int(o["suavizado"])
        if "material" in o and ob.type in ("MESH", "CURVE", "FONT"):
            mat = material(f"{nombre}_mat", o["material"])
            if ob.data.materials:
                ob.data.materials[0] = mat
            else:
                ob.data.materials.append(mat)
    return nuevos


def caja_mundial(objetos):
    deps = bpy.context.evaluated_depsgraph_get()
    pts = []
    for ob in objetos:
        ev = ob.evaluated_get(deps)
        pts += [ev.matrix_world @ Vector(c) for c in ev.bound_box]
    minimo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    maximo = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return minimo, maximo, pts


# ---------------------------------------------------------------------------- fondo, ambiente, luces, cámara
def fondo(f, centro, tam, piso_z, cam_az):
    tipo = f.get("tipo", "ciclorama")
    if tipo in ("ciclorama", "piso_reflejante"):
        s = tam
        L, W, H, R, D = 8 * s, 14 * s, 7 * s, 1.6 * s, 1.4 * s
        perfil = [(-L, 0.0)] + [(D + R * math.sin(t), R * (1 - math.cos(t))) for t in [i * (math.pi / 2) / 12 for i in range(13)]] + [(D + R, H)]
        bm = bmesh.new()
        filas = []
        for x in (-W / 2, W / 2):
            filas.append([bm.verts.new((x, y, z)) for y, z in perfil])
        for i in range(len(perfil) - 1):
            bm.faces.new((filas[0][i], filas[1][i], filas[1][i + 1], filas[0][i + 1]))
        me = bpy.data.meshes.new("fondo")
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new("fondo", me)
        bpy.context.collection.objects.link(ob)
        for p in me.polygons:
            p.use_smooth = True
        ob.location = (centro.x, centro.y, piso_z)
        ob.rotation_euler = (0, 0, math.radians(cam_az))
        m = {"color": f.get("color_lineal", (0.85, 0.85, 0.85)), "roughness": 0.12 if tipo == "piso_reflejante" else 0.6}
        ob.data.materials.append(material("fondo_mat", m))
        return ob
    if tipo == "transparente":
        bpy.ops.mesh.primitive_plane_add(size=12 * tam, location=(centro.x, centro.y, piso_z))
        ob = bpy.context.object
        ob.name = "atrapa_sombras"
        ob.is_shadow_catcher = True
        return ob
    return None


def ambiente(a, fuerza, color_lineal):
    w = bpy.data.worlds.new("ambiente")
    bpy.context.scene.world = w
    w.use_nodes = True
    nodos, enlaces = w.node_tree.nodes, w.node_tree.links
    fondo_n = nodos.get("Background")
    if a == "cielo":
        cielo = nodos.new("ShaderNodeTexSky")
        for tipo in ("HOSEK_WILKIE", "PREETHAM", "NISHITA"):
            try:
                cielo.sky_type = tipo
                break
            except Exception:
                continue
        enlaces.new(cielo.outputs["Color"], fondo_n.inputs["Color"])
        fondo_n.inputs["Strength"].default_value = max(0.3, fuerza)
    elif isinstance(a, str) and a.lower().endswith((".hdr", ".exr")):
        try:
            env = nodos.new("ShaderNodeTexEnvironment")
            env.image = bpy.data.images.load(a)
            enlaces.new(env.outputs["Color"], fondo_n.inputs["Color"])
            fondo_n.inputs["Strength"].default_value = max(0.2, fuerza)
        except Exception as e:
            AVISOS.append(f"no se pudo cargar el HDRI: {e}")
    else:
        fondo_n.inputs["Color"].default_value = (*color_lineal, 1)
        fondo_n.inputs["Strength"].default_value = fuerza


def direccion(acimut, elevacion):
    a, e = math.radians(acimut), math.radians(elevacion)
    return Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))


def mirar_a(ob, objetivo):
    """Orienta el objeto (cámara o luz) hacia el objetivo calculando la rotación directamente; las restricciones
    TRACK_TO no siempre se evalúan antes de medir en modo sin ventana."""
    destino = objetivo.location if hasattr(objetivo, "location") else Vector(objetivo)
    ob.rotation_mode = "QUATERNION"
    ob.rotation_quaternion = (destino - ob.location).to_track_quat("-Z", "Y")


def luces(lista, centro, tam, cam_az, objetivo, intensidad):
    salida = []
    for l in lista:
        datos = bpy.data.lights.new(l["rol"], l["tipo"])
        datos.color = l.get("rgb", (1, 1, 1))
        dist = l.get("distancia", 2.5) * tam
        if l["tipo"] == "SUN":
            datos.energy = 4.0 * l.get("potencia", 1.0) * intensidad
            datos.angle = math.radians(l.get("angulo", 0.6))
        else:
            datos.energy = l["w_base"] * l.get("potencia", 1.0) * intensidad * dist ** 2
            if l["tipo"] == "AREA":
                lado = l.get("tamano", 1.0) * tam
                if l.get("forma") == "RECTANGLE":
                    datos.shape = "RECTANGLE"
                    datos.size, datos.size_y = lado * 0.3, lado
                else:
                    datos.shape = "DISK"
                    datos.size = lado
            elif l["tipo"] == "SPOT":
                datos.spot_size = math.radians(l.get("angulo", 40))
                datos.spot_blend = 0.35
                datos.shadow_soft_size = l.get("tamano", 0.15) * tam
        ob = bpy.data.objects.new(l["rol"], datos)
        bpy.context.collection.objects.link(ob)
        ob.location = centro + direccion(cam_az + l.get("acimut", 0), l.get("elevacion", 30)) * dist
        mirar_a(ob, objetivo)
        salida.append({"rol": l["rol"], "tipo": l["tipo"], "energia": round(datos.energy, 2)})
    return salida


def camara(c, centro, radio, formato):
    datos = bpy.data.cameras.new("camara")
    datos.lens = float(c["lente"])
    datos.sensor_width = 36.0
    datos.sensor_fit = "AUTO"
    ancho, alto = formato
    fov_mayor = 2 * math.atan(18.0 / datos.lens)
    fov_menor = 2 * math.atan(math.tan(fov_mayor / 2) * min(ancho, alto) / max(ancho, alto))
    llenado = max(0.2, min(0.98, float(c.get("llenado", 0.75))))
    d = radio / math.sin(fov_menor / 2) * (0.85 / llenado)   # la esfera que envuelve al objeto ocupa ~llenado/0.85 del lado corto
    ob = bpy.data.objects.new("camara", datos)
    bpy.context.collection.objects.link(ob)
    ob.location = centro + direccion(c["acimut"], c["elevacion"]) * d
    datos.clip_start = max(0.001, d / 1000)
    datos.clip_end = d * 100
    datos.shift_x, datos.shift_y = c.get("desplazamiento", (0.0, 0.0))
    if c.get("profundidad_de_campo"):
        datos.dof.use_dof = True
        datos.dof.focus_distance = d
        datos.dof.aperture_fstop = float(c.get("apertura", 2.8))
    mirar_a(ob, centro)
    bpy.context.scene.camera = ob
    return ob, d


def en_cuadro(cam, puntos):
    s = bpy.context.scene
    xs, ys = [], []
    for p in puntos:
        v = world_to_camera_view(s, cam, p)
        xs.append(v.x)
        ys.append(v.y)
    izq, der, abajo, arriba = min(xs), 1 - max(xs), min(ys), 1 - max(ys)
    ocupa = max(0.0, (max(xs) - min(xs))) * max(0.0, (max(ys) - min(ys)))
    centro = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
    return {"izquierda": round(izq, 4), "derecha": round(der, 4), "abajo": round(abajo, 4), "arriba": round(arriba, 4),
            "ocupacion": round(ocupa, 4), "centro": [round(centro[0], 4), round(centro[1], 4)],
            "dentro": min(izq, der, abajo, arriba) >= 0}


def no_manifold(ob):
    if ob.type != "MESH":
        return 0
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    n = sum(1 for e in bm.edges if not e.is_manifold)
    bm.free()
    return n


# ---------------------------------------------------------------------------- principal
def construir_y_renderizar():
    t0 = time.time()
    preparar_escena()
    objetos, por_nombre = [], {}
    for o in SPEC["objetos"]:
        nuevos = crear_objeto(o)
        objetos += nuevos
        por_nombre[o.get("nombre", o["tipo"])] = nuevos
    bpy.context.view_layer.update()
    principal = por_nombre.get(SPEC.get("principal")) or objetos
    minimo, maximo, puntos = caja_mundial(principal)
    _, _, puntos_todos = caja_mundial(objetos)
    centro = (minimo + maximo) / 2
    radio = max((p - centro).length for p in puntos)
    tam = 2 * radio
    piso = min(p.z for p in puntos_todos)
    objetivo = bpy.data.objects.new("objetivo", None)
    bpy.context.collection.objects.link(objetivo)
    objetivo.location = centro
    c = SPEC["camara"]
    fondo(SPEC.get("fondo", {}), centro, tam, piso, c["acimut"])
    ambiente(SPEC.get("ambiente_tipo", "color"), SPEC.get("ambiente_fuerza", 0.1), SPEC.get("ambiente_color", (0.8, 0.8, 0.8)))
    info_luces = luces(SPEC["luces"], centro, tam, c["acimut"], objetivo, float(SPEC.get("intensidad", 1.0)))
    cam, distancia = camara(c, centro, radio, SPEC["render"]["formato"])
    bpy.context.view_layer.update()
    cuadro = en_cuadro(cam, puntos)
    bpy.context.scene.render.filepath = SALIDA_PNG
    t1 = time.time()
    if not SPEC.get("solo_medir"):
        bpy.ops.render.render(write_still=True)
    t2 = time.time()
    if SALIDA_BLEND:
        bpy.ops.wm.save_as_mainfile(filepath=SALIDA_BLEND, compress=True)
    r = SPEC["render"]
    informe = {
        "ok": True,
        "objetos": [{"nombre": ob.name, "tipo": ob.type,
                     "caras": len(ob.data.polygons) if ob.type == "MESH" else 0,
                     "aristas_abiertas": no_manifold(ob)} for ob in objetos],
        "caja_principal": {"min": [round(x, 4) for x in minimo], "max": [round(x, 4) for x in maximo],
                           "dimensiones": [round(x, 4) for x in (maximo - minimo)]},
        "en_cuadro": cuadro,
        "luces": info_luces,
        "camara": {"lente": c["lente"], "distancia": round(distancia, 4), "acimut": c["acimut"], "elevacion": c["elevacion"]},
        "render": {"motor": "CYCLES", "muestras": r["muestras"], "ancho": r["ancho"], "alto": r["alto"],
                   "look": bpy.context.scene.view_settings.look, "segundos_armado": round(t1 - t0, 2),
                   "segundos_render": round(t2 - t1, 2)},
        "avisos": AVISOS,
    }
    with open(INFORME, "w", encoding="utf-8") as f:
        json.dump(informe, f, ensure_ascii=False, indent=1)


try:
    construir_y_renderizar()
except Exception as error:   # el informe siempre se escribe: así Mi IA sabe qué falló
    import traceback
    with open(INFORME, "w", encoding="utf-8") as f:
        json.dump({"ok": False, "error": f"{type(error).__name__}: {error}", "detalle": traceback.format_exc()[-1500:],
                   "avisos": AVISOS}, f, ensure_ascii=False, indent=1)
