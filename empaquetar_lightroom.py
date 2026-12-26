# -*- coding: utf-8 -*-
"""Empaqueta el plugin de Lightroom Classic en un ZIP para la release.

El ZIP lleva la carpeta PublicarEnInstagram.lrplugin y las instrucciones
INSTALL_LIGHTROOM.txt. No lleva ruta_app.txt: esa ruta es de cada PC.

Uso:

    python empaquetar_lightroom.py [salida/LightSeeAI-Lightroom.zip]
"""

import sys
import zipfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PLUGIN_DIR = BASE_DIR / "integracion_lightroom" / "PublicarEnInstagram.lrplugin"
INSTALAR = BASE_DIR / "integracion_lightroom" / "INSTALL_LIGHTROOM.txt"
DESTINO_DEFECTO = BASE_DIR / "salida" / "LightSeeAI-Lightroom.zip"
EXCLUIR = {"ruta_app.txt"}


def archivos_lightroom():
    """Devuelve (nombre en el ZIP, ruta local) del plugin y las instrucciones."""
    if not PLUGIN_DIR.is_dir():
        raise FileNotFoundError(f"Missing folder: {PLUGIN_DIR}")
    archivos = []
    for ruta in sorted(PLUGIN_DIR.rglob("*")):
        if ruta.is_file() and ruta.name.lower() not in EXCLUIR:
            nombre = ruta.relative_to(PLUGIN_DIR).as_posix()
            archivos.append((f"PublicarEnInstagram.lrplugin/{nombre}", ruta))
    if INSTALAR.is_file():
        archivos.append(("INSTALL_LIGHTROOM.txt", INSTALAR))
    return archivos


def crear_zip(destino=None):
    """Escribe el ZIP y devuelve su ruta."""
    destino = Path(destino) if destino else DESTINO_DEFECTO
    destino.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as comprimido:
        for nombre, ruta in archivos_lightroom():
            comprimido.write(ruta, nombre)
    return destino


if __name__ == "__main__":
    print(crear_zip(sys.argv[1] if len(sys.argv) > 1 else None))
