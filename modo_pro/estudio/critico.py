"""El crítico: un "ojo" de director de arte sobre la imagen terminada.

Las medidas numéricas (medir.py) atrapan exposición, ruido y encuadre, pero no si la composición es atractiva o si el
material se ve barato. Para eso está el crítico, que mira la imagen con una rúbrica fija y responde en JSON:
- local: el modelo de visión de la PC (Qwen3.5), gratis y privado, pero con un ojo más débil;
- nube (opcional, con permiso): un modelo grande con visión de GitHub Models, solo para criticar el render final (pocas
  consultas al día, justo donde más falta hace un buen ojo).

El crítico no corrige nada por su cuenta: sus observaciones se le pasan al autor (o al usuario como director de arte).
"""
from __future__ import annotations

import io
import json
from dataclasses import dataclass, field
from pathlib import Path

RUBRICA_RENDER = [
    "Composición: el objeto principal domina, hay aire alrededor, el encuadre sigue una intención (centro o tercios).",
    "Luz: forma el volumen (luces y sombras suaves), reflejos limpios en metales y vidrio, contorno que separa del fondo.",
    "Materiales: se ven reales (rugosidad, reflejo, transparencia) y no de plástico genérico.",
    "Color: armonía con la marca, sin dominantes raras, blancos limpios.",
    "Acabado: sin ruido, sin cortes raros, sin objetos flotando, sombras de contacto en el piso.",
]
RUBRICA_GRAFICO = [
    "Jerarquía: se lee primero lo más importante (título), luego lo demás.",
    "Retícula y márgenes: todo alineado, márgenes generosos y parejos.",
    "Tipografía: máximo dos familias, tamaños con contraste claro, líneas no muy largas.",
    "Color y contraste: texto legible sobre el fondo, paleta limitada y consistente con la marca.",
    "Mensaje: una sola idea principal y un llamado a la acción claro.",
]
ESQUEMA = {"type": "object", "properties": {
    "puntaje": {"type": "integer"},
    "observaciones": {"type": "array", "items": {"type": "object", "properties": {
        "aspecto": {"type": "string"}, "gravedad": {"type": "string", "enum": ["alta", "media", "baja"]},
        "que": {"type": "string"}, "como": {"type": "string"}}, "required": ["aspecto", "gravedad", "que", "como"]}},
    "resumen": {"type": "string"}}, "required": ["puntaje", "observaciones", "resumen"]}


@dataclass
class Critica:
    puntaje: int
    observaciones: list[dict] = field(default_factory=list)
    resumen: str = ""
    quien: str = ""
    error: str = ""

    def texto(self) -> str:
        if self.error:
            return f"El crítico no pudo revisar: {self.error}"
        lineas = [f"Crítica ({self.quien}): {self.puntaje}/100. {self.resumen}"]
        lineas += [f"- [{o.get('gravedad')}] {o.get('aspecto')}: {o.get('que')} → {o.get('como')}" for o in self.observaciones[:8]]
        return "\n".join(lineas)


def _imagen_para_mandar(ruta: str | Path, lado: int = 1024) -> bytes:
    from PIL import Image
    img = Image.open(ruta).convert("RGB")
    img.thumbnail((lado, lado))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=88)
    return buf.getvalue()


def _mensajes(pedido: str, rubrica: list[str], medidas: str) -> list[dict]:
    sistema = ("Eres director de arte de un estudio profesional. Critica la imagen con exigencia y con correcciones "
               "concretas y medibles (por ejemplo: 'baja la luz principal 20 %', 'acerca la cámara', 'margen de 64 px'). "
               "Responde SOLO con JSON: puntaje (0-100), observaciones (aspecto, gravedad alta|media|baja, que, como), resumen.")
    usuario = (f"Lo que se pidió: {pedido}\n\nRúbrica:\n" + "\n".join(f"- {r}" for r in rubrica) +
               (f"\n\nMedidas del programa (son exactas, úsalas):\n{medidas}" if medidas else ""))
    return [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}]


def criticar_local(motor, modelo_vision: str, ruta: str | Path, pedido: str, tipo: str = "render", medidas: str = "") -> Critica:
    if not modelo_vision:
        return Critica(0, error="no hay modelo con visión instalado (ollama pull qwen3.5:4b)")
    rubrica = RUBRICA_RENDER if tipo == "render" else RUBRICA_GRAFICO
    try:
        texto = motor.chat(modelo_vision, _mensajes(pedido, rubrica, medidas), formato=ESQUEMA, temperatura=0.1,
                           imagenes=[_imagen_para_mandar(ruta)])
        d = json.loads(texto)
        return Critica(int(d.get("puntaje", 0)), d.get("observaciones", []), d.get("resumen", ""), f"local: {modelo_vision}")
    except Exception as e:
        return Critica(0, error=f"{type(e).__name__}: {e}")


def criticar_nube(nube, modelo: str, ruta: str | Path, pedido: str, tipo: str = "render", medidas: str = "") -> Critica:
    """Solo con permiso del usuario (lo pide quien llama). Manda la imagen reducida a 1024 px, sin datos personales."""
    from ..motor.nube import ErrorNube
    rubrica = RUBRICA_RENDER if tipo == "render" else RUBRICA_GRAFICO
    try:
        r = nube.conversar(modelo, _mensajes(pedido, rubrica, medidas), temperatura=0.2, max_tokens=900,
                           imagenes=[_imagen_para_mandar(ruta)])
        from ..nucleo.llm import extraer_json
        d = extraer_json(r.texto)
        return Critica(int(d.get("puntaje", 0)), d.get("observaciones", []), d.get("resumen", ""), r.modelo)
    except ErrorNube as e:
        return Critica(0, error=str(e))
    except Exception as e:
        return Critica(0, error=f"respuesta no válida ({type(e).__name__})")
