"""Áreas de trabajo: cómo reconocerlas en un pedido y la lista de revisión de cada una.

Las listas vienen del método de trabajo profesional (programación, diseño, video,
documentación, datos) y se amplían con las áreas que Mi IA no cubría (investigación actual, OCR,
idiomas, PC, servicios externos e imágenes realistas).
"""
from __future__ import annotations

import re
import unicodedata

PALABRAS = {
    "programacion": ["programa", "codigo", "funcion", "error", "bug", "script", "python", "javascript", "react", "api", "base de datos",
                     "sql", "prueba", "test", "app", "pagina web", "html", "css", "node", "compila", "depura", "arregla", "refactor",
                     "repositorio", "clase", "endpoint", "backend", "frontend", "supabase", "formulario", "valida", "login",
                     "componente", "libreria", "framework"],
    "diseno": ["diseno", "poster", "cartel", "infografia", "logo", "interfaz", "paleta", "tipografia", "presentacion", "maqueta",
               "boton", "contraste", "accesib", "folleto", "portada", "banner", "flyer"],
    "video": ["video", "animacion", "motion", "subtitulo", "tiktok", "youtube", "reel", "ffmpeg", "render", "clip", "edita el video",
              "intro", "transicion"],
    "documentos": ["documento", "informe", "reporte", "ensayo", "readme", "manual", "redacta", "escribe", "resumen", "carta",
                   "tarea", "investigacion escolar", "articulo", "especificacion", "documentacion"],
    "datos": ["excel", "csv", "datos", "estadistica", "grafica", "dashboard", "tabla", "promedio", "analiza", "pandas"],
    "investigacion": ["noticia", "precio actual", "precio de", "precio del", "precio hoy", "actual", "hoy", "ultima", "reciente", "cuanto cuesta", "quien es", "2024", "2025", "2026",
                      "investiga", "busca en internet", "fuentes"],
    "ocr": ["escaneado", "escaneo", "escanea", "ocr", "foto de un documento", "pdf de imagen", "texto de la imagen", "texto de la foto"],
    "idiomas": ["traduce", "traduccion", "ingles", "frances", "portugues", "aleman", "idioma", "tono", "formal", "informal"],
    "sistema": ["ram", "memoria", "disco", "lenta", "onedrive", "proceso", "diagnostica", "mi pc", "laptop", "windows", "instala",
                "configura", "powershell", "tesseract"],
    "servicios": ["gmail", "correo", "drive", "github", "canva", "sube a", "publica", "envia", "push"],
    "imagen": ["foto realista", "imagen realista", "genera una imagen", "fotografia", "retrato", "dibuja una foto"],
}

LISTAS = {
    "general": [
        "Leí el pedido completo y entendí qué se pide de verdad, no solo lo literal.",
        "Revisé las reglas del usuario (REGLAS.md/CLAUDE.md) y las lecciones guardadas.",
        "Medí antes de actuar (RAM, disco, archivos existentes).",
        "Cada paso del plan tiene una forma de comprobarse.",
        "Los cambios fueron pequeños y exactos; nada fuera de lo pedido se rompió.",
        "Verifiqué con evidencia (pruebas, comparación, ejecución real), no con suposiciones.",
        "El informe dice qué quedó, qué se probó, qué no se probó y qué falta.",
    ],
    "programacion": [
        "Leí el código existente antes de escribir nuevo.",
        "Revisé entradas: vacías, enormes, con acentos o maliciosas.",
        "Manejé errores donde de verdad pueden pasar: red, archivos, datos del usuario.",
        "Seguridad: sin claves en el código, consultas parametrizadas y RLS en bases de datos.",
        "Pruebas para la lógica importante (primero la prueba, luego el cambio).",
        "Ejecuté el programa de verdad antes de entregarlo.",
        "Nombres claros, funciones cortas y nada de código de depuración olvidado.",
    ],
    "diseno": [
        "Definí para quién es y qué debe sentir la persona.",
        "Paleta, tipografía, retícula y jerarquía elegidas con intención, no la plantilla genérica.",
        "Contraste mínimo 4.5:1 en texto normal (3:1 en texto grande).",
        "Botones y enlaces de al menos 44 × 44 px; se puede usar con teclado y el foco se ve.",
        "Funciona en modo claro y oscuro.",
        "Vi el resultado en una captura real y corregí lo que no se ve bien.",
        "Probé el peor caso: textos larguísimos, pantalla pequeña y datos vacíos.",
    ],
    "video": [
        "Guion → escenas → tiempos → animación → render, en ese orden.",
        "Movimiento con propósito: guía la mirada, no decora.",
        "Revisé fotogramas clave y la legibilidad de los textos (tamaño, contraste, tiempo en pantalla).",
        "Audio sincronizado y a volumen correcto (−14 a −16 LUFS para redes).",
        "Exporté en el formato del destino: vertical 1080×1920 para TikTok/Reels, 1920×1080 para YouTube.",
        "Comprobé el archivo final con ffprobe (duración, resolución, fotogramas por segundo).",
    ],
    "documentos": [
        "Escribí para el lector concreto (profesor, usuario o programador).",
        "Lo más importante va primero.",
        "Cada dato está comprobado contra el código o una fuente, y la fuente está citada.",
        "Frases cortas, palabras claras, sin relleno.",
        "Releí con ojos de quien no sabe nada del tema.",
        "En tareas escolares: portada con los datos que el usuario dio y referencias.",
    ],
    "datos": [
        "Revisé la calidad de los datos (nulos, duplicados, tipos, valores imposibles) antes de concluir.",
        "Separé lo que dicen los datos de lo que yo interpreto.",
        "Cada número de las conclusiones sale de un cálculo que se puede repetir.",
        "Las gráficas tienen título, ejes con unidades y colores distinguibles.",
    ],
    "investigacion": [
        "Usé fuentes consultadas hoy y anoté la fecha de cada dato.",
        "Comparé al menos dos fuentes independientes para datos importantes.",
        "Marqué cada dato como verificado, de una sola fuente o en disputa.",
        "No mandé datos personales del usuario a ningún buscador.",
        "Si no encontré el dato, lo dije en lugar de inventarlo.",
    ],
    "ocr": [
        "Comprobé si el PDF ya tenía texto antes de hacer OCR.",
        "Usé el idioma correcto (spa) y revisé la confianza de cada página.",
        "Marqué las páginas con confianza baja para revisión humana.",
    ],
    "idiomas": [
        "Detecté el idioma de origen.",
        "Conservé números, nombres, enlaces y código sin traducir.",
        "Ajusté el registro (formal, informal, escolar, técnico) al destinatario.",
    ],
    "sistema": [
        "Solo medí y leí; cualquier cambio en la PC lo pedí antes.",
        "Expliqué la causa probable con los números medidos.",
        "Di pasos concretos y reversibles.",
    ],
    "servicios": [
        "Mostré exactamente qué se va a enviar o publicar y a dónde, y pedí permiso.",
        "Primero borrador; envío solo con confirmación.",
        "No pedí contraseñas ni tokens en el chat; el inicio de sesión lo hace el usuario en la página oficial.",
    ],
    "imagen": [
        "La persona de la imagen es ficticia; no se parece a nadie real identificable.",
        "Sin contenido sexual, sin menores en situaciones de riesgo, sin documentos falsos.",
        "La imagen lleva la marca 'generada con IA' en sus metadatos.",
    ],
}


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def detectar_area(pedido: str) -> str:
    t = normalizar(pedido)
    puntos = {a: sum(1 for p in palabras if re.search(r"\b" + re.escape(p), t)) for a, palabras in PALABRAS.items()}
    if re.match(r"\s*(por favor\s+)?(instala|desinstala|actualiza)\b", t):
        puntos["sistema"] += 1  # "instala ffmpeg" es instalar un programa, no editar un video
    mejor = max(puntos, key=lambda a: puntos[a])
    return mejor if puntos[mejor] > 0 else "general"


def lista(area: str) -> list[str]:
    return LISTAS["general"] + LISTAS.get(area, [])
