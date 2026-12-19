"""Línea de comandos del modo profesional.

    python -m modo_pro "arregla la función suma y agrega pruebas" --proyecto C:/ruta/proyecto
    python -m modo_pro --comando "/diagnostico"
    python -m modo_pro --configurar          (crea ~/.mi_ia/config.json con valores por defecto)
"""
from __future__ import annotations

import argparse
import sys

from .integracion import AYUDA, atender
from .nucleo.config import Config


def main(argv: list[str] | None = None) -> int:
    a = argparse.ArgumentParser(prog="modo_pro", description="Modo profesional de Mi IA")
    a.add_argument("pedido", nargs="?", help="la tarea, entre comillas")
    a.add_argument("--proyecto", default=".", help="carpeta del proyecto (por defecto, la actual)")
    a.add_argument("--comando", help='un comando como "/diagnostico" o "/investiga ..."')
    a.add_argument("--configurar", action="store_true")
    a.add_argument("--datos", help="carpeta de datos de Mi IA (por defecto ~/.mi_ia)")
    args = a.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    config = Config.cargar(args.datos)
    if args.configurar:
        ruta = config.guardar()
        print(f"Configuración guardada en {ruta}. Edítala para cambiar modelos, límites o carpetas permitidas.")
        return 0
    if args.comando:
        r = atender(args.comando, proyecto=args.proyecto, config=config)
        print(r if r is not None else AYUDA)
        return 0
    if not args.pedido:
        print(AYUDA)
        return 0
    print(atender("/pro " + args.pedido, proyecto=args.proyecto, config=config))
    return 0


if __name__ == "__main__":
    sys.exit(main())
