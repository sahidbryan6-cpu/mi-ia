"""Conversar con Mi IA en la terminal (CMD o PowerShell), con respuesta en streaming, avisos y permisos.

    python -m modo_pro.terminal                 conversación en la carpeta actual
    python -m modo_pro.terminal --carpeta C:/Users/Ana/Documents/escuela
    python -m modo_pro.terminal --una "¿qué hora es?"   (una sola pregunta y termina)

Ctrl+C detiene la respuesta en curso; escribir "salir" (o Ctrl+C dos veces) cierra.
"""
from __future__ import annotations

import argparse
import sys
import threading
from pathlib import Path

GRIS, AMARILLO, ROJO, NORMAL = "\033[90m", "\033[33m", "\033[31m", "\033[0m"


def _color(texto: str, color: str, usar: bool) -> str:
    return f"{color}{texto}{NORMAL}" if usar else texto


class Consola:
    """Muestra los eventos del asistente y pregunta los permisos con input()."""

    def __init__(self, escribir=None, leer=input, colores: bool | None = None):
        self.escribir = escribir or (lambda s: (sys.stdout.write(s), sys.stdout.flush()))
        self.leer = leer
        self.colores = sys.stdout.isatty() if colores is None else colores
        self.mostrado = ""          # lo que se escribió desde la última herramienta: es lo que el modelo dio como respuesta
        self.en_linea = False       # si la última línea en pantalla quedó a medias
        self.reemplazado = False

    def evento(self, tipo: str, datos: dict) -> None:
        if tipo == "texto":
            t = datos.get("t", "")
            self.mostrado += t
            self.escribir(t)
            if t:
                self.en_linea = not t.endswith("\n")
        elif tipo in ("estado", "habilidad", "herramienta", "archivo"):
            texto = datos.get("texto") or (f"Archivo: {datos.get('ruta')}" if tipo == "archivo" else "")
            if texto:
                self.escribir(("\n" if self.en_linea else "") + _color(f"· {texto}", GRIS, self.colores) + "\n")
                self.en_linea = False
            if tipo == "herramienta":
                self.mostrado = ""   # lo escrito antes de usar una herramienta no es la respuesta final
        elif tipo in ("plan", "paso"):         # versión 7: el plan con su avance (☐ ▶ ☑ ✗)
            if tipo == "plan" or datos.get("texto"):
                titulo = "Plan de trabajo:" if tipo == "plan" else "Avance:"
                self.escribir(("\n" if self.en_linea else "") + _color(titulo + "\n" + datos.get("texto", ""), GRIS, self.colores) + "\n")
                self.en_linea = False
        elif tipo == "carril":
            if datos.get("nombre") == "proyecto":
                self.escribir(("\n" if self.en_linea else "") + _color(f"· {datos.get('texto', '')}", GRIS, self.colores) + "\n")
                self.en_linea = False
        elif tipo == "revision":
            self.escribir(("\n" if self.en_linea else "") + _color(datos.get("texto", ""), GRIS, self.colores) + "\n")
            self.en_linea = False
        elif tipo == "reemplazar":
            self.reemplazado = True
            self.escribir("\n" + _color("— Versión corregida después de la revisión —", AMARILLO, self.colores) + "\n" + datos.get("texto", "") + "\n")
            self.mostrado = datos.get("texto", "")

    def permitir(self, solicitud: dict) -> bool:
        self.escribir("\n" + _color(f"Mi IA pide permiso ({solicitud.get('riesgo', '')}):", AMARILLO, self.colores) + f"\n  {solicitud.get('texto', '')}\n")
        try:
            r = self.leer("¿Lo permito? (s/n): ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return False
        return r in ("s", "si", "sí", "y", "yes")

    def terminar(self, final: str) -> None:
        """Escribe lo que falte de la respuesta final (por ejemplo, la nota del revisor o una respuesta que no llegó en streaming)."""
        if self.reemplazado:
            resto = final[len(self.mostrado):] if final.startswith(self.mostrado) else ""
        elif final.startswith(self.mostrado):
            resto = final[len(self.mostrado):]
        else:
            resto = "\n" + final
        self.escribir(resto + ("\n" if self.en_linea or resto else ""))
        self.mostrado, self.reemplazado, self.en_linea = "", False, False


def main(argv: list[str] | None = None) -> int:
    from .asistente import Asistente
    from .nucleo.config import Config
    a = argparse.ArgumentParser(prog="modo_pro.terminal", description="Conversar con Mi IA en la terminal")
    a.add_argument("--carpeta", default=".", help="carpeta de trabajo (por defecto, la actual)")
    a.add_argument("--conversacion", default="terminal", help="nombre de la conversación (se guarda y se puede retomar)")
    a.add_argument("--una", help="hacer una sola pregunta y terminar")
    a.add_argument("--datos", help="carpeta de datos de Mi IA (por defecto ~/.mi_ia)")
    args = a.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if sys.platform == "win32":
        import os
        os.system("")                      # activa los colores ANSI en CMD
    config = Config.cargar(args.datos)
    carpeta = Path(args.carpeta).resolve()
    if str(carpeta) not in config.carpetas_permitidas:
        config.carpetas_permitidas = [str(carpeta)] + list(config.carpetas_permitidas)
    asistente = Asistente(config, carpeta=carpeta)
    if not asistente.motor.disponible():
        print("Ollama no responde. Ábrelo (o ejecuta: ollama serve) y vuelve a intentar.")
        return 1
    consola = Consola()

    def una_vez(texto: str) -> None:
        detener = threading.Event()
        try:
            final = asistente.responder(texto, conversacion=args.conversacion, al_evento=consola.evento,
                                        permitir=consola.permitir, cancelar=detener.is_set)
            consola.terminar(final)
        except KeyboardInterrupt:
            detener.set()
            print("\n(Detuve la respuesta.)")

    if args.una:
        una_vez(args.una)
        return 0
    print(f"{config.nombre_ia} — escribe /ayuda para ver los comandos y 'salir' para terminar.")
    while True:
        try:
            texto = input("\nTú: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if texto.lower() in ("salir", "exit", "adiós", "adios"):
            return 0
        if texto:
            print(f"{config.nombre_ia}: ", end="", flush=True)
            una_vez(texto)


if __name__ == "__main__":
    sys.exit(main())
