"""Video y animación sin GPU: motion graphics desde un guion y edición con ffmpeg.

Orden de trabajo (método profesional): guion → escenas → tiempos → animación → render → revisión.
- El guion es un JSON con escenas (título, viñetas, barras, imagen con zoom, cita, cierre).
- Se valida antes de renderizar: tiempos de lectura (≈3 palabras por segundo), contraste del
  texto, máximo de viñetas, formato del destino.
- Cada fotograma se dibuja con Pillow y se manda a ffmpeg por una tubería (H.264, preset veryfast).
- Se revisa con ffprobe (duración, tamaño, fps) y con fotogramas clave en PNG.
Edición: cortar, unir, pasar a vertical para TikTok con fondo desenfocado y normalizar el audio.

Límite honesto: video realista generado por IA (personas o escenas filmadas) no es posible en una
laptop sin GPU NVIDIA; ver imagen_realista.py y la sección de Colab.
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess

from ..herramientas.prioridad import opciones_ligeras
from dataclasses import asdict, dataclass, field
from pathlib import Path

FORMATOS = {"vertical": (1080, 1920), "horizontal": (1920, 1080), "cuadrado": (1080, 1080)}
PALABRAS_POR_SEGUNDO = 3.0


@dataclass
class Escena:
    tipo: str                       # titulo | vinetas | barras | imagen | cita | cierre
    duracion: float
    titulo: str = ""
    texto: str = ""
    vinetas: list[str] = field(default_factory=list)
    datos: dict[str, float] = field(default_factory=dict)
    imagen: str = ""
    narracion: str = ""             # texto de subtítulos de la escena
    fondo: str = "#101820"
    color_texto: str = "#ffffff"
    acento: str = "#ffb000"


@dataclass
class Guion:
    titulo: str
    escenas: list[Escena]
    formato: str = "horizontal"
    fps: int = 30
    audio: str = ""
    transicion: float = 0.4
    subtitulos: bool = True

    @classmethod
    def desde_dict(cls, d: dict) -> "Guion":
        escenas = [Escena(**{k: v for k, v in e.items() if k in Escena.__dataclass_fields__}) for e in d["escenas"]]
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__ and k != "escenas"}, escenas=escenas)

    def a_dict(self) -> dict:
        return asdict(self)

    @property
    def duracion(self) -> float:
        return sum(e.duracion for e in self.escenas)


def palabras(e: Escena) -> int:
    return len(" ".join([e.titulo, e.texto, *e.vinetas, *e.datos.keys()]).split())


def validar_guion(g: Guion) -> list[str]:
    from .diseno import contraste
    errores = []
    if g.formato not in FORMATOS:
        errores.append(f"Formato '{g.formato}' desconocido; usa {', '.join(FORMATOS)}.")
    if not 12 <= g.fps <= 60:
        errores.append("fps debe estar entre 12 y 60.")
    if not g.escenas:
        errores.append("El guion no tiene escenas.")
    for i, e in enumerate(g.escenas, 1):
        if e.tipo not in ("titulo", "vinetas", "barras", "imagen", "cita", "cierre"):
            errores.append(f"Escena {i}: tipo '{e.tipo}' desconocido.")
        if e.duracion <= 0:
            errores.append(f"Escena {i}: la duración debe ser positiva.")
        minimo = palabras(e) / PALABRAS_POR_SEGUNDO + 1.0
        if e.duracion < minimo:
            errores.append(f"Escena {i}: {palabras(e)} palabras necesitan al menos {minimo:.1f} s para leerse (tiene {e.duracion} s).")
        if len(e.vinetas) > 5:
            errores.append(f"Escena {i}: más de 5 viñetas; divide la escena.")
        if e.tipo == "barras" and not e.datos:
            errores.append(f"Escena {i}: una escena de barras necesita datos.")
        if e.tipo == "imagen" and not Path(e.imagen).is_file():
            errores.append(f"Escena {i}: no existe la imagen {e.imagen}.")
        try:
            c = contraste(e.color_texto, e.fondo)
            if c < 4.5:
                errores.append(f"Escena {i}: contraste {c}:1 entre texto y fondo (mínimo 4.5:1).")
        except ValueError as ex:
            errores.append(f"Escena {i}: {ex}")
    if g.audio and not Path(g.audio).is_file():
        errores.append(f"No existe el audio {g.audio}.")
    return errores


def _fuente(tam: int):
    from PIL import ImageFont
    for ruta in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                 r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arialbd.ttf",
                 r"C:\Windows\Fonts\arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"):
        if Path(ruta).exists():
            return ImageFont.truetype(ruta, tam)
    try:
        return ImageFont.load_default(size=tam)
    except TypeError:
        return ImageFont.load_default()


def _rgb(c: str) -> tuple[int, int, int]:
    from .diseno import a_rgb
    return tuple(int(round(x)) for x in a_rgb(c))  # type: ignore[return-value]


def _suave(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def _envolver(draw, texto: str, fuente, ancho: int) -> list[str]:
    lineas, actual = [], ""
    for palabra in texto.split():
        prueba = (actual + " " + palabra).strip()
        if draw.textlength(prueba, font=fuente) <= ancho:
            actual = prueba
        else:
            if actual:
                lineas.append(actual)
            actual = palabra
    if actual:
        lineas.append(actual)
    return lineas


class Renderizador:
    def __init__(self, g: Guion):
        self.g = g
        self.W, self.H = FORMATOS[g.formato]
        base = min(self.W, self.H)
        vertical = self.H > self.W   # en el celular el texto debe verse más grande
        self.f_titulo = _fuente(int(base * (0.088 if vertical else 0.075)))
        self.f_texto = _fuente(int(base * (0.06 if vertical else 0.045)))
        self.f_sub = _fuente(int(base * (0.045 if vertical else 0.038)))
        self._imagenes: dict[str, object] = {}

    def fotograma(self, i_escena: int, t: float):
        """Dibuja el fotograma de la escena i en el segundo t (desde el inicio de la escena)."""
        from PIL import Image, ImageDraw
        e = self.g.escenas[i_escena]
        W, H, m = self.W, self.H, int(min(self.W, self.H) * 0.08)
        img = Image.new("RGB", (W, H), _rgb(e.fondo))
        d = ImageDraw.Draw(img)
        blanco, acento = _rgb(e.color_texto), _rgb(e.acento)
        entrada = _suave(t / 0.6)
        if e.tipo == "imagen" and e.imagen:
            if e.imagen not in self._imagenes:
                self._imagenes[e.imagen] = Image.open(e.imagen).convert("RGB")
            foto = self._imagenes[e.imagen]
            zoom = 1.0 + 0.08 * (t / max(e.duracion, 0.01))       # efecto Ken Burns
            esc = max(W / foto.width, H / foto.height) * zoom
            fw, fh = int(foto.width * esc), int(foto.height * esc)
            grande = foto.resize((fw, fh), Image.LANCZOS)
            img.paste(grande, ((W - fw) // 2, (H - fh) // 2))
            d = ImageDraw.Draw(img)
            if e.titulo:
                d.rectangle([0, H - int(H * 0.18), W, H], fill=_rgb(e.fondo))
                d.text((m, H - int(H * 0.15)), e.titulo, font=self.f_texto, fill=blanco)
        if e.tipo in ("titulo", "cierre", "cita"):
            fuente = self.f_titulo if e.tipo != "cita" else self.f_texto
            texto = e.titulo if e.tipo != "cita" else f"«{e.texto}»"
            lineas = _envolver(d, texto, fuente, W - 2 * m)
            alto_linea = int(fuente.size * 1.25)
            y0 = (H - alto_linea * len(lineas)) // 2 + int((1 - entrada) * H * 0.05)
            color = tuple(int(c * entrada + f * (1 - entrada)) for c, f in zip(blanco, _rgb(e.fondo)))
            for k, l in enumerate(lineas):
                w = d.textlength(l, font=fuente)
                d.text(((W - w) / 2, y0 + k * alto_linea), l, font=fuente, fill=color)
            if e.tipo == "titulo" and e.texto:
                w = d.textlength(e.texto, font=self.f_texto)
                d.text(((W - w) / 2, y0 + len(lineas) * alto_linea + m // 2), e.texto, font=self.f_texto, fill=acento)
            ancho_barra = int((W - 2 * m) * 0.3 * entrada)
            d.rectangle([(W - ancho_barra) // 2, y0 - m // 2, (W + ancho_barra) // 2, y0 - m // 2 + 8], fill=acento)
        if e.tipo == "vinetas":
            d.text((m, m), e.titulo, font=self.f_titulo, fill=blanco)
            alto_l = int(self.f_texto.size * 1.2)
            bloques = [_envolver(d, v, self.f_texto, W - 2 * m - 50) for v in e.vinetas]
            alto_total = sum(len(b) * alto_l + int(self.f_texto.size * 0.7) for b in bloques)
            arriba = m + int(self.f_titulo.size * 1.8)
            # El bloque de viñetas se centra en el espacio libre (antes quedaba pegado arriba).
            y = max(arriba, (H - alto_total) // 2)
            n = max(1, len(e.vinetas))
            por = max(0.5, (e.duracion - 1.0) / n)
            for k, v in enumerate(e.vinetas):
                a = _suave((t - 0.4 - k * por * 0.6) / 0.5)
                if a <= 0:
                    break
                x = m + int((1 - a) * 60)
                r = max(8, self.f_texto.size // 4)
                cy = y + self.f_texto.size // 2 + 4
                d.ellipse([x, cy - r, x + 2 * r, cy + r], fill=acento)
                for j, l in enumerate(bloques[k]):
                    d.text((x + 2 * r + 22, y + j * alto_l), l, font=self.f_texto, fill=blanco)
                y += len(bloques[k]) * alto_l + int(self.f_texto.size * 0.7)
        if e.tipo == "barras":
            d.text((m, m), e.titulo, font=self.f_titulo, fill=blanco)
            datos = list(e.datos.items())
            maximo = max((v for _, v in datos), default=1) or 1
            alto_area = H - 2 * m - int(self.f_titulo.size * 2.5)
            fila = alto_area / max(1, len(datos))
            crecimiento = _suave((t - 0.3) / 1.2)
            for k, (etq, v) in enumerate(datos):
                y = m + int(self.f_titulo.size * 2) + int(k * fila)
                d.text((m, y), etq, font=self.f_texto, fill=blanco)
                largo = int((W - 2 * m) * 0.95 * (v / maximo) * crecimiento)
                yb = y + int(self.f_texto.size * 1.3)
                d.rectangle([m, yb, m + max(2, largo), yb + int(fila * 0.35)], fill=acento)
                d.text((m + largo + 12, yb), f"{v:g}", font=self.f_texto, fill=blanco)
        if self.g.subtitulos and e.narracion:
            lineas = _envolver(d, e.narracion, self.f_sub, W - 2 * m)[-2:]
            alto = int(self.f_sub.size * 1.3)
            # Zona segura: en TikTok/Reels el 20 % inferior lo tapan los botones y el texto de la app.
            abajo = int(H * 0.2) if H > W else m
            y0 = H - abajo - alto * len(lineas)
            d.rectangle([m // 2, y0 - 12, W - m // 2, y0 + alto * len(lineas) + 12], fill=(0, 0, 0))
            for k, l in enumerate(lineas):
                w = d.textlength(l, font=self.f_sub)
                d.text(((W - w) / 2, y0 + k * alto), l, font=self.f_sub, fill=(255, 255, 255))
        # Fundido a negro al entrar y salir de la escena.
        tr = self.g.transicion
        if tr > 0:
            f = min(1.0, t / tr, (e.duracion - t) / tr)
            if f < 1.0:
                img = Image.blend(Image.new("RGB", (W, H), (0, 0, 0)), img, max(0.0, f))
        return img


def ffmpeg() -> str:
    r = shutil.which("ffmpeg")
    if not r:
        raise RuntimeError("No encontré ffmpeg. Instálalo (winget install -e --id Gyan.FFmpeg) y vuelve a intentar.")
    return r


def renderizar(g: Guion, salida: str | Path, crf: int = 20, nota=lambda _: None) -> dict:
    errores = validar_guion(g)
    if errores:
        raise ValueError("El guion no es válido:\n- " + "\n- ".join(errores))
    salida = Path(salida)
    salida.parent.mkdir(parents=True, exist_ok=True)
    r = Renderizador(g)
    cmd = [ffmpeg(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{r.W}x{r.H}", "-r", str(g.fps), "-i", "-"]
    if g.audio:
        cmd += ["-i", g.audio, "-c:a", "aac", "-b:a", "160k", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-shortest"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(salida)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, **opciones_ligeras())
    total = 0
    try:
        for i, e in enumerate(g.escenas):
            n = int(round(e.duracion * g.fps))
            for k in range(n):
                proc.stdin.write(r.fotograma(i, k / g.fps).tobytes())
            total += n
            nota(f"Escena {i + 1}/{len(g.escenas)} renderizada ({n} fotogramas)")
        proc.stdin.close()
    except BrokenPipeError:
        pass
    err = proc.stderr.read().decode("utf-8", "replace")
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg falló: {err[-800:]}")
    srt = salida.with_suffix(".srt")
    srt.write_text(a_srt(g), encoding="utf-8")
    return {"video": str(salida), "subtitulos": str(srt), "fotogramas": total, "segundos": round(total / g.fps, 2)}


def _tiempo_srt(s: float) -> str:
    ms = int(round(s * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def a_srt(g: Guion) -> str:
    bloques, t, n = [], 0.0, 1
    for e in g.escenas:
        texto = e.narracion or (e.titulo if e.tipo in ("titulo", "cierre") else "")
        if texto:
            bloques.append(f"{n}\n{_tiempo_srt(t)} --> {_tiempo_srt(t + e.duracion)}\n{texto}\n")
            n += 1
        t += e.duracion
    return "\n".join(bloques)


def ffprobe(ruta: str | Path) -> dict:
    exe = shutil.which("ffprobe")
    if not exe:
        raise RuntimeError("No encontré ffprobe (viene con ffmpeg).")
    r = subprocess.run([exe, "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(ruta)],
                       capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"ffprobe no pudo leer {ruta}: {r.stderr[-300:]}")
    d = json.loads(r.stdout)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), {})
    a = next((s for s in d["streams"] if s["codec_type"] == "audio"), None)
    num, den = (v.get("r_frame_rate", "0/1").split("/") + ["1"])[:2]
    return {"duracion": round(float(d["format"].get("duration", 0)), 2), "ancho": v.get("width"), "alto": v.get("height"),
            "fps": round(float(num) / float(den or 1), 2) if float(den or 1) else 0, "codec": v.get("codec_name"),
            "audio": a is not None, "bytes": int(d["format"].get("size", 0))}


def verificar_video(ruta: str | Path, g: Guion | None = None, tolerancia_s: float = 0.25) -> tuple[bool, list[str], dict]:
    info = ffprobe(ruta)
    problemas = []
    if g:
        W, H = FORMATOS[g.formato]
        if (info["ancho"], info["alto"]) != (W, H):
            problemas.append(f"Tamaño {info['ancho']}×{info['alto']}, se esperaba {W}×{H}.")
        if abs(info["duracion"] - g.duracion) > tolerancia_s:
            problemas.append(f"Duración {info['duracion']} s, se esperaba {g.duracion} s.")
        if abs(info["fps"] - g.fps) > 0.5:
            problemas.append(f"{info['fps']} fps, se esperaba {g.fps}.")
        if g.audio and not info["audio"]:
            problemas.append("El video no tiene audio.")
    if info["codec"] != "h264":
        problemas.append(f"Códec {info['codec']}; para redes sociales conviene H.264.")
    return not problemas, problemas, info


def fotogramas_clave(ruta: str | Path, tiempos: list[float], carpeta: str | Path) -> list[str]:
    """Extrae fotogramas en PNG para revisarlos (con -ss antes de -i, que es rápido)."""
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    salidas = []
    for t in tiempos:
        destino = carpeta / f"fotograma_{t:07.2f}.png"
        subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(ruta), "-frames:v", "1", str(destino)],
                       check=True, timeout=60)
        salidas.append(str(destino))
    return salidas


def _correr(cmd: list[str]) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=3600, **opciones_ligeras())
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg falló: {r.stderr[-600:]}")


def cortar(entrada: str | Path, inicio: float, fin: float, salida: str | Path) -> str:
    if fin <= inicio:
        raise ValueError("El final debe ser mayor que el inicio.")
    _correr([ffmpeg(), "-y", "-loglevel", "error", "-ss", f"{inicio:.3f}", "-i", str(entrada), "-t", f"{fin - inicio:.3f}",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-movflags", "+faststart", str(salida)])
    return str(salida)


def unir(entradas: list[str | Path], salida: str | Path) -> str:
    """Une clips (se recodifican para evitar problemas de formatos distintos)."""
    if len(entradas) < 2:
        raise ValueError("Se necesitan al menos dos clips.")
    infos = [ffprobe(e) for e in entradas]
    W, H = infos[0]["ancho"], infos[0]["alto"]
    con_audio = all(i["audio"] for i in infos)
    filtros, mapas = [], []
    for k, _ in enumerate(entradas):
        filtros.append(f"[{k}:v]scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30[v{k}]")
        mapas.append(f"[v{k}]" + (f"[{k}:a]" if con_audio else ""))
    filtros.append("".join(mapas) + f"concat=n={len(entradas)}:v=1:a={1 if con_audio else 0}[v]" + ("[a]" if con_audio else ""))
    cmd = [ffmpeg(), "-y", "-loglevel", "error"]
    for e in entradas:
        cmd += ["-i", str(e)]
    cmd += ["-filter_complex", ";".join(filtros), "-map", "[v]"] + (["-map", "[a]", "-c:a", "aac"] if con_audio else []) + \
           ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(salida)]
    _correr(cmd)
    return str(salida)


def a_vertical(entrada: str | Path, salida: str | Path) -> str:
    """1080×1920 para TikTok/Reels: el video al centro y el mismo video desenfocado de fondo."""
    filtro = ("[0:v]split=2[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=20:2[fondo];"
              "[b]scale=1080:-2[frente];[fondo][frente]overlay=(W-w)/2:(H-h)/2,setsar=1[v]")
    info = ffprobe(entrada)
    _correr([ffmpeg(), "-y", "-loglevel", "error", "-i", str(entrada), "-filter_complex", filtro, "-map", "[v]"]
            + (["-map", "0:a", "-c:a", "aac"] if info["audio"] else [])
            + ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(salida)])
    return str(salida)


def normalizar_audio(entrada: str | Path, salida: str | Path, lufs: float = -16.0) -> str:
    _correr([ffmpeg(), "-y", "-loglevel", "error", "-i", str(entrada), "-af", f"loudnorm=I={lufs}:TP=-1.5:LRA=11",
             "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", str(salida)])
    return str(salida)


ESQUEMA_GUION = {"type": "object", "required": ["titulo", "formato", "escenas"],
                 "properties": {"titulo": {"type": "string"}, "formato": {"type": "string", "enum": list(FORMATOS)},
                                "escenas": {"type": "array", "minItems": 1, "items": {
                                    "type": "object", "required": ["tipo", "duracion"],
                                    "properties": {"tipo": {"type": "string", "enum": ["titulo", "vinetas", "barras", "imagen", "cita", "cierre"]},
                                                   "duracion": {"type": "number"}, "titulo": {"type": "string"}, "texto": {"type": "string"},
                                                   "vinetas": {"type": "array", "items": {"type": "string"}},
                                                   "datos": {"type": "object"}, "narracion": {"type": "string"}}}}}}


def guion_desde_pedido(cliente, modelo: str, pedido: str, formato: str = "horizontal") -> Guion:
    """El modelo escribe el guion (no el video). Se valida y, si falla, se le pide corregirlo."""
    from ..nucleo.llm import pedir_json

    def validar(d: dict) -> list[str]:
        try:
            return validar_guion(Guion.desde_dict(d))
        except (TypeError, KeyError) as e:
            return [f"Guion mal formado: {e}"]

    d = pedir_json(cliente, modelo, [
        {"role": "system", "content": "Escribes guiones de videos explicativos: guion → escenas → tiempos. Una idea por escena, "
                                      "textos cortos, ~3 palabras por segundo de lectura, máximo 5 viñetas por escena."},
        {"role": "user", "content": f"Pedido: {pedido}\nFormato: {formato}. Devuelve el guion en JSON."}],
        ESQUEMA_GUION, validar=validar)
    d["formato"] = d.get("formato") or formato
    return Guion.desde_dict(d)
