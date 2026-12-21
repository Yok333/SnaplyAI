# -*- coding: utf-8 -*-
"""Publish photos to Instagram.

Small window to pick photos from your computer and post them
to the feed, as a carousel, or to a story.
"""

import ctypes
import hashlib
import io
import json
import os
import queue
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import threading
import traceback
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from tkinter.scrolledtext import ScrolledText

try:  # Arrastrar y soltar fotos desde el Explorador de Windows
    from tkinterdnd2 import DND_FILES, TkinterDnD
except Exception:  # noqa: BLE001 - si falta el paquete, la app funciona igual
    DND_FILES = None
    TkinterDnD = None

from PIL import (
    ExifTags, Image, ImageCms, ImageDraw, ImageFont, ImageOps, ImageTk,
    UnidentifiedImageError,
)

try:
    from pillow_heif import register_heif_opener

    register_heif_opener()
    HEIF_DISPONIBLE = True
except Exception:  # noqa: BLE001 - sin la libreria, el HEIC se rechaza como antes
    HEIF_DISPONIBLE = False

import requests

try:  # Icono en la bandeja del sistema, junto al reloj
    import pystray
except Exception:  # noqa: BLE001 - sin la libreria, la app funciona igual
    pystray = None

from instagrapi import Client
from instagrapi import exceptions as errores_ig
from instagrapi.exceptions import (
    BadPassword,
    ChallengeRequired,
    LoginRequired,
    PleaseWaitFewMinutes,
    RateLimitError,
    TwoFactorRequired,
)


def carpeta_base():
    """Carpeta de la app.

    Si está empaquetada como .exe, la carpeta del programa; si no, la
    carpeta de este archivo.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


BASE_DIR = carpeta_base()
DATA_DIR = BASE_DIR / "datos"
# Ajustes e historial de los textos con IA, en la carpeta de datos de la app.
os.environ.setdefault("SNAPPLYAI_DIR", str(DATA_DIR / "ia"))
SESSION_FILE = DATA_DIR / "sesion.json"
USER_FILE = DATA_DIR / "usuario.txt"
PASSWORD_FILE = DATA_DIR / "clave.bin"
AJUSTES_FILE = DATA_DIR / "ajustes.json"
POSTED_FILE = DATA_DIR / "publicadas.txt"
POSTS_FILE = DATA_DIR / "posts.txt"
HUELLAS_FILE = DATA_DIR / "huellas.txt"
BORRADOR_FILE = DATA_DIR / "borrador.json"
TEXTOS_FILE = DATA_DIR / "textos.json"
ACTIVIDAD_FILE = DATA_DIR / "actividad.txt"
ENTRADA_FILE = DATA_DIR / "entrada.txt"
MAX_POSTS_DIA = 20       # posts al día antes de esperar a mañana
DIAS_AUTO = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
UNIDADES_PAUSA = ("minute(s)", "day(s)")

class _Blob(ctypes.Structure):
    """DATA_BLOB de Windows para cifrar datos con CryptProtectData."""

    _fields_ = [
        ("cbData", ctypes.c_uint32),
        ("pbData", ctypes.POINTER(ctypes.c_ubyte)),
    ]


def _blob(datos):
    """Prepara el buffer y su DATA_BLOB."""
    if not datos:
        return None, _Blob(0, None)
    bufer = ctypes.create_string_buffer(bytes(datos), len(datos))
    return bufer, _Blob(len(datos), ctypes.cast(bufer, ctypes.POINTER(ctypes.c_ubyte)))


def cifrar_clave(texto):
    """Cifra el texto para este usuario de Windows. Devuelve bytes o b"".

    Usa DPAPI: solo la misma cuenta de Windows puede leerlo, y el archivo
    no sirve en otro equipo ni con otra cuenta.
    """
    try:
        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32
    except AttributeError:  # no es Windows
        return b""
    bufer, entrada = _blob(texto.encode("utf-8"))
    salida = _Blob()
    try:
        correcto = crypt32.CryptProtectData(
            ctypes.byref(entrada), "SnaplyAI", None, None, None, 0x1,
            ctypes.byref(salida),
        )
    except (AttributeError, OSError):
        return b""
    del bufer
    if not correcto:
        return b""
    try:
        return ctypes.string_at(salida.pbData, salida.cbData)
    finally:
        kernel32.LocalFree(salida.pbData)


def descifrar_clave(datos):
    """Deshace lo que hizo cifrar_clave. Devuelve texto o ""."""
    if not datos:
        return ""
    try:
        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32
    except AttributeError:  # no es Windows
        return ""
    bufer, entrada = _blob(datos)
    salida = _Blob()
    try:
        correcto = crypt32.CryptUnprotectData(
            ctypes.byref(entrada), None, None, None, None, 0x1,
            ctypes.byref(salida),
        )
    except (AttributeError, OSError):
        return ""
    del bufer
    if not correcto:
        return ""
    try:
        return ctypes.string_at(salida.pbData, salida.cbData).decode("utf-8", "replace")
    finally:
        kernel32.LocalFree(salida.pbData)


NO_SOPORTADAS = (".heic", ".heif")
SUFIJOS = (".jpg", ".jpeg", ".png", ".webp", ".bmp") + NO_SOPORTADAS
EXTENSIONES = tuple(
    "*" + sufijo for sufijo in SUFIJOS
    if sufijo not in NO_SOPORTADAS or HEIF_DISPONIBLE
)
MAX_TEXTO = 2200
MAX_HASHTAGS = 30        # los que acepta Instagram en un pie de foto
MAX_CARRUSEL = 10        # fotos como máximo en un carrusel

# Motor de textos de CaptionAI, ya dentro de SnaplyAI.
MOTORES_CAPTION = {"Auto": "auto", "Local AI": "local", "Demo": "demo", "API": "api"}
IDIOMAS_CAPTION = {"English": "en", "Spanish": "es", "Swedish": "sv"}
TONOS_CAPTION = {
    "Artistic": "artistic",
    "Professional": "professional",
    "Emotional": "emotional",
    "Documentary": "documentary",
    "Funny": "funny",
}


def motor_caption():
    """Abre el motor de textos de SnaplyAI. Devuelve None si no esta."""
    try:
        from captionai import service as servicio
        from captionai.ai.api_check import check_api
        from captionai.config import (
            DEFAULT_API_BASE, DEFAULT_API_MODEL, load_settings, save_settings,
        )
        from captionai.local_ai import MODEL_NAME, local_ai
        from captionai.storage import HistoryStore
    except Exception:  # noqa: BLE001 - sin el motor la app funciona igual
        return None
    return {
        "servicio": servicio,
        "check_api": check_api,
        "base": DEFAULT_API_BASE,
        "modelo": DEFAULT_API_MODEL,
        "cargar": load_settings,
        "guardar": save_settings,
        "local_ai": local_ai,
        "modelo_local": MODEL_NAME,
        "HistoryStore": HistoryStore,
    }

# Hashtags de fotografía que pone la app. Van en inglés: son las que más
# gente busca en todo el mundo, y promueven la foto y al fotógrafo.
HASHTAGS_FOTOGRAFIA = (
    "#photography", "#photographer", "#photooftheday",
    "#photographylovers", "#photographyeveryday", "#ig_photography",
    "#instaphoto", "#picoftheday", "#visualsoflife", "#moodygrams",
    "#agameoftones", "#artofvisuals", "#visualambassadors", "#theimaged",
    "#framedinsquares", "#lensculture", "#photoartist", "#myphotography",
    "#photographerslife", "#travelphotography", "#portraitphotography",
    "#streetphotography", "#naturephotography",
    "#blackandwhitephotography", "#goldenhour", "#creativephotography",
    "#photographylife", "#shotdaily",
)


def limpiar_etiqueta(texto):
    """Devuelve el texto como un hashtag válido, o "" si no sirve."""
    limpio = re.sub(r"[^\w]", "", str(texto or "").strip().lstrip("#"))
    if len(limpio) < 2:
        return ""
    return "#" + limpio[:60]


def limpiar_lista(texto, maximo=MAX_HASHTAGS):
    """Devuelve los hashtags válidos de un texto, sin repetir, en orden."""
    vistos = set()
    salida = []
    for linea in str(texto or "").splitlines():
        for trozo in linea.split():
            etiqueta = limpiar_etiqueta(trozo)
            if len(etiqueta) < 3 or etiqueta.lower() in vistos:
                continue
            vistos.add(etiqueta.lower())
            salida.append(etiqueta)
            if len(salida) >= maximo:
                return salida
    return salida
LADO_MIN = 0.8      # 4:5, lo más alto que acepta el feed
LADO_MAX = 1.91     # 1.91:1, lo más ancho que acepta el feed

ESPERAS_RED = (20, 60, 120)      # segundos de espera si falla la red
ESPERAS_BLOQUEO = (300, 900)     # 5 y 15 minutos si Instagram pide esperar

# Colores del tema: oscuro con luces de neón
FONDO = "#07070f"
TARJETA = "#0e1020"
TARJETA_ALT = "#12162c"
BORDE = "#262d55"
TEXTO = "#eaeefe"
TEXTO_SUAVE = "#8b93c4"
ACENTO = "#ff2e88"
PREFIJO_FALLO = "(failed) "
COLOR_FALLO = "#ff8a80"
FONDO_FALLO = "#2a1420"
AUMID = "SnaplyAI.Desktop"

VERSION = "2.3"
URL_WEB = "https://github.com/Yok333/SnaplyAI"
URL_RELEASES = URL_WEB + "/releases"
URL_ULTIMA_VERSION = "https://api.github.com/repos/Yok333/SnaplyAI/releases/latest"
ICONO = "icono.ico"
LOGO = "logo.png"
LOGO_MARCA = "logo_marca.png"
ACENTO_CLARO = "#ff67a8"
CIAN = "#22d3ee"
MORADO = "#8b5cf6"
EXITO = "#3ddc97"
ERROR = "#ff5d6c"
AVISO = "#ffc857"
FUENTE = "Segoe UI"

VISTA_ANCHO = 366      # ancho de la caja de vista previa
VISTA_ALTO = 378       # alto cuando no hay foto
VISTA_ALTO_MAX = 430   # alto máximo con foto


def mezclar(color1, color2, t):
    """Mezcla dos colores hex. t va de 0 (color1) a 1 (color2)."""
    t = min(max(t, 0.0), 1.0)

    def canales(color):
        return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)

    r1, g1, b1 = canales(color1)
    r2, g2, b2 = canales(color2)
    return "#%02x%02x%02x" % (
        int(r1 + (r2 - r1) * t),
        int(g1 + (g2 - g1) * t),
        int(b1 + (b2 - b1) * t),
    )


def color_degradado(t):
    """Color de la línea de neón: magenta, morado y cian."""
    t = min(max(t, 0.0), 1.0)
    if t < 0.5:
        return mezclar(ACENTO, MORADO, t * 2)
    return mezclar(MORADO, CIAN, (t - 0.5) * 2)

FUENTES_FIRMA = ("arialbd.ttf", "segoeuib.ttf", "arial.ttf")

FUENTES_DISPONIBLES = {
    "Segoe UI": ("segoeui.ttf", "segoeuib.ttf"),
    "Arial": ("arial.ttf", "arialbd.ttf"),
    "Georgia": ("georgia.ttf", "georgiab.ttf"),
    "Times New Roman": ("times.ttf", "timesbd.ttf"),
    "Impact": ("impact.ttf",),
    "Consolas": ("consola.ttf", "consolab.ttf"),
    "Cursive": ("segoesc.ttf", "georgiai.ttf", "ariali.ttf"),
}

TAMANOS_FIRMA = {"Small": 0.7, "Normal": 1.0, "Large": 1.5}

POSICIONES = {
    "Bottom right": "abajo_derecha",
    "Bottom left": "abajo_izquierda",
    "Top right": "arriba_derecha",
    "Top left": "arriba_izquierda",
}

POSICION_TEXTO = {
    "abajo_derecha": "bottom right",
    "abajo_izquierda": "bottom left",
    "arriba_derecha": "top right",
    "arriba_izquierda": "top left",
}

# Nombres que quedaron guardados en español, en versiones anteriores.
POSICIONES_VIEJAS = {
    "Abajo derecha": "Bottom right",
    "Abajo izquierda": "Bottom left",
    "Arriba derecha": "Top right",
    "Arriba izquierda": "Top left",
}


def ajustar_imagen(imagen, borde_blanco=True, giro=0, voltear=False):
    """Ajusta la foto a la medida que acepta el feed.

    Con borde blanco, la foto queda cuadrada y se completa con blanco.
    Sin borde, recorta el centro a la relación del feed. Máximo 1440 px.
    El giro y el espejo se aplican antes de cuadrar la foto.
    """
    imagen = ImageOps.exif_transpose(imagen)
    if imagen.mode in ("RGBA", "LA", "P"):
        imagen = imagen.convert("RGBA")
        fondo = Image.new("RGB", imagen.size, (255, 255, 255))
        fondo.paste(imagen, mask=imagen.split()[-1])
        imagen = fondo
    else:
        imagen = imagen.convert("RGB")

    giro = int(giro or 0) % 360
    girar = getattr(Image, "Transpose", Image)
    if giro == 90:
        imagen = imagen.transpose(girar.ROTATE_270)
    elif giro == 180:
        imagen = imagen.transpose(girar.ROTATE_180)
    elif giro == 270:
        imagen = imagen.transpose(girar.ROTATE_90)
    if voltear:
        imagen = ImageOps.mirror(imagen)

    ancho, alto = imagen.size
    if ancho < 1 or alto < 1:
        raise ValueError("The image has no valid size.")

    if borde_blanco:
        lado = max(ancho, alto)
        lienzo = Image.new("RGB", (lado, lado), (255, 255, 255))
        lienzo.paste(imagen, ((lado - ancho) // 2, (lado - alto) // 2))
        imagen = lienzo
    else:
        relacion = ancho / alto
        objetivo = min(max(relacion, LADO_MIN), LADO_MAX)
        if objetivo != relacion:
            alto_recorte = max(1, int(round(ancho / objetivo)))
            imagen = ImageOps.fit(
                imagen, (ancho, alto_recorte), Image.Resampling.LANCZOS
            )

    if imagen.width > 1440:
        nuevo_alto = int(round(imagen.height * 1440 / imagen.width))
        imagen = imagen.resize((1440, max(1, nuevo_alto)), Image.Resampling.LANCZOS)
    return imagen


def fuente_firma(tamano, letra="Segoe UI"):
    """Devuelve la letra pedida del sistema, o la de reserva si no hay."""
    archivos = FUENTES_DISPONIBLES.get(letra) or FUENTES_DISPONIBLES["Segoe UI"]
    for nombre in archivos:
        try:
            return ImageFont.truetype(nombre, tamano)
        except OSError:
            continue
    for nombre in FUENTES_FIRMA:
        try:
            return ImageFont.truetype(nombre, tamano)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=tamano)
    except TypeError:
        return ImageFont.load_default()


def dibujar_firma(imagen, texto, posicion="abajo_derecha", estilo=None):
    """Escribe la firma en una esquina de la foto, con borde para leerla."""
    texto = (texto or "").strip()
    if not texto:
        return imagen

    estilo = estilo or {}
    factor = float(estilo.get("tamano", 1.0))
    opacidad = min(max(float(estilo.get("opacidad", 1.0)), 0.0), 1.0)
    letra = estilo.get("letra", "Segoe UI")
    if opacidad <= 0.02:
        return imagen

    tamano = max(8, int(imagen.width / 22 * factor))
    fuente = fuente_firma(tamano, letra)
    marco = max(1, tamano // 14)
    margen = max(6, imagen.width // 32)
    alfa = int(round(255 * opacidad))

    capa = Image.new("RGBA", imagen.size, (0, 0, 0, 0))
    dibujo = ImageDraw.Draw(capa)

    caja = dibujo.textbbox((0, 0), texto, font=fuente, stroke_width=marco)
    ancho = caja[2] - caja[0]
    alto = caja[3] - caja[1]
    if "derecha" in posicion:
        x = imagen.width - margen - ancho - caja[0]
    else:
        x = margen - caja[0]
    if "arriba" in posicion:
        y = margen - caja[1]
    else:
        y = imagen.height - margen - alto - caja[1]

    dibujo.text(
        (x, y), texto, font=fuente, fill=(255, 255, 255, alfa),
        stroke_width=marco, stroke_fill=(0, 0, 0, alfa),
    )
    base = imagen.convert("RGBA")
    return Image.alpha_composite(base, capa).convert("RGB")


def convertir_heic(ruta):
    """Convierte una foto HEIC o HEIF a JPG y devuelve la ruta del JPG.

    El JPG va a la carpeta de datos, con un nombre fijo para cada foto, así al
    añadirla otra vez no se repite. Si no se puede abrir, devuelve None.
    """
    if not HEIF_DISPONIBLE:
        return None
    origen = Path(ruta)
    try:
        with Image.open(origen) as abierta:
            perfil = abierta.info.get("icc_profile")
            imagen = ImageOps.exif_transpose(abierta)
            if imagen.mode in ("RGBA", "LA", "P"):
                imagen = imagen.convert("RGBA")
                fondo = Image.new("RGB", imagen.size, (255, 255, 255))
                fondo.paste(imagen, mask=imagen.split()[-1])
                imagen = fondo
            else:
                imagen = imagen.convert("RGB")
            imagen, perfil = pasar_a_srgb(imagen, perfil)
            huella = hashlib.sha1(
                str(origen.resolve()).lower().encode("utf-8")
            ).hexdigest()[:8]
            carpeta = DATA_DIR / "convertidas"
            carpeta.mkdir(parents=True, exist_ok=True)
            destino = carpeta / f"{origen.stem}-{huella}.jpg"
            if (destino.exists()
                    and destino.stat().st_mtime >= origen.stat().st_mtime):
                return destino
            extras = {}
            if perfil:
                extras["icc_profile"] = perfil
            try:
                datos = abierta.getexif()
                # Los píxeles ya están derechos: la marca de giro sobra.
                datos.pop(0x0112, None)
                if datos:
                    extras["exif"] = datos.tobytes()
            except Exception:  # noqa: BLE001 - sin EXIF el JPG sirve igual
                pass
            imagen.save(destino, "JPEG", quality=92, **extras)
            return destino
    except (OSError, ValueError, UnidentifiedImageError):
        return None


def carpeta_convertidas():
    """Carpeta donde la app guarda los JPG que crea para las fotos HEIC."""
    return DATA_DIR / "convertidas"

_TAGS_EXIF = {nombre: numero for numero, nombre in ExifTags.TAGS.items()}


def _valor_exif(exif, nombre):
    numero = _TAGS_EXIF.get(nombre)
    return exif.get(numero) if numero is not None else None


def _numero_exif(valor):
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


def _nombre_camara(make, model):
    make, model = str(make or "").strip(), str(model or "").strip()
    if not model:
        return make
    if make and model.lower().startswith(make.split()[0].lower()):
        return model
    return f"{make} {model}".strip()


def _obturador_exif(valor):
    segundos = _numero_exif(valor)
    if not segundos or segundos <= 0:
        return ""
    if segundos >= 1:
        return f"{segundos:g}s"
    return f"1/{round(1 / segundos)}s"


_MESES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _fecha_exif(valor):
    """La fecha de la foto como «12 Dec 2026», o ""."""
    texto = str(valor or "").strip()
    if not texto:
        return ""
    for formato in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y:%m:%d"):
        try:
            fecha = datetime.strptime(texto, formato)
        except ValueError:
            continue
        return f"{fecha.day} {_MESES[fecha.month - 1]} {fecha.year}"
    return ""


def _coordenadas_gps(exif):
    """Las coordenadas de la foto como «4.7110, -74.0721», o ""."""
    try:
        gps = exif.get_ifd(0x8825) or {}
    except Exception:  # noqa: BLE001 - sin GPS la línea sigue igual
        return ""

    def grados(valor):
        try:
            entero, minutos, segundos = (float(x) for x in valor)
        except (TypeError, ValueError):
            return None
        return entero + minutos / 60 + segundos / 3600

    latitud = grados(gps.get(2))
    longitud = grados(gps.get(4))
    if latitud is None or longitud is None:
        return ""
    if str(gps.get(1, "N")).upper() == "S":
        latitud = -latitud
    if str(gps.get(3, "E")).upper() == "W":
        longitud = -longitud
    return f"{latitud:.4f}, {longitud:.4f}"


def datos_camara(ruta, gps=False):
    """La cámara, sus ajustes, la fecha y el GPS en una línea, o ""."""
    try:
        with Image.open(ruta) as imagen:
            exif = imagen.getexif()
    except Exception:  # noqa: BLE001 - una foto sin EXIF no rompe el texto
        return ""
    partes = []
    camara = _nombre_camara(
        _valor_exif(exif, "Make"), _valor_exif(exif, "Model")
    )
    if camara:
        partes.append(camara)
    lente = str(_valor_exif(exif, "LensModel") or "").strip()
    if lente and lente != camara:
        partes.append(lente)
    focal = _numero_exif(_valor_exif(exif, "FocalLength"))
    if focal:
        partes.append(f"{focal:g}mm")
    apertura = _numero_exif(_valor_exif(exif, "FNumber"))
    if apertura:
        partes.append(f"f/{apertura:g}")
    obturador = _obturador_exif(_valor_exif(exif, "ExposureTime"))
    if obturador:
        partes.append(obturador)
    iso = _numero_exif(
        _valor_exif(exif, "ISOSpeedRatings")
        or _valor_exif(exif, "PhotographicSensitivity")
    )
    if iso:
        partes.append(f"ISO {int(iso)}")
    fecha = _fecha_exif(
        _valor_exif(exif, "DateTimeOriginal") or _valor_exif(exif, "DateTime")
    )
    if fecha:
        partes.append(fecha)
    if gps:
        coordenadas = _coordenadas_gps(exif)
        if coordenadas:
            partes.append(coordenadas)
    return " · ".join(partes)


def es_convertida(ruta):
    """Dice si la foto es un JPG que la app creó para una foto HEIC."""
    try:
        return Path(ruta).resolve().parent == carpeta_convertidas().resolve()
    except OSError:
        return False


def borrar_convertida(ruta):
    """Borra el JPG creado para una foto HEIC. Si no está, no pasa nada."""
    if not es_convertida(ruta):
        return
    try:
        Path(ruta).unlink(missing_ok=True)
    except OSError:
        pass


def pasar_a_srgb(imagen, perfil):
    """Pasa la foto a sRGB para que el color se vea igual en todas partes.

    Muchas fotos de iPhone vienen en Display P3. Instagram quita el perfil al
    subir la foto, y sin perfil todos los programas suponen sRGB: los colores
    salen apagados. Con esto los números ya son sRGB y el perfil no hace falta.
    Devuelve (imagen, None) si cambió los colores; si no, (imagen, perfil).
    """
    if not perfil:
        return imagen, perfil
    try:
        origen = ImageCms.ImageCmsProfile(io.BytesIO(perfil))
        if "srgb" in ImageCms.getProfileDescription(origen).lower():
            return imagen, perfil
        destino = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))
        convertida = ImageCms.profileToProfile(
            imagen.convert("RGB"), origen, destino,
            renderingIntent=0, outputMode="RGB",
        )
        return convertida, None
    except (OSError, ValueError, TypeError, ImageCms.PyCMSError):
        return imagen, perfil


def preparar_foto(origen, carpeta, borde_blanco=True, firma="",
                  posicion="abajo_derecha", estilo=None, giro=0,
                  voltear=False):
    """Copia la foto como JPEG, ajustada y con la firma si se pidió."""
    with Image.open(origen) as original:
        perfil = original.info.get("icc_profile")
        imagen = ajustar_imagen(original, borde_blanco, giro, voltear)
    imagen, perfil = pasar_a_srgb(imagen, perfil)
    imagen = dibujar_firma(imagen, firma, posicion, estilo)

    destino = Path(carpeta) / (Path(origen).stem + ".jpg")
    numero = 1
    while destino.exists():
        destino = Path(carpeta) / (Path(origen).stem + f"_{numero}.jpg")
        numero += 1
    if perfil:
        imagen.save(destino, "JPEG", quality=92, icc_profile=perfil)
    else:
        imagen.save(destino, "JPEG", quality=92)
    return destino


def leer_lineas(archivo):
    """Devuelve las líneas de un archivo de texto, o una lista vacía."""
    try:
        return archivo.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []


def escribir_lineas(archivo, lineas):
    """Escribe las líneas en un archivo de texto, una por renglón."""
    try:
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_text(
            "".join(str(linea) + "\n" for linea in lineas), encoding="utf-8"
        )
    except OSError:
        pass


def huella_archivo(ruta, limite=1 << 18):
    """Huella del principio del archivo y de su tamaño, o "".

    Con 256 KB basta para reconocer la misma foto en otra carpeta, y es
    rápido con fotos grandes.
    """
    try:
        tamano = Path(ruta).stat().st_size
        with open(ruta, "rb") as archivo:
            principio = archivo.read(limite)
    except (OSError, ValueError):
        return ""
    return f"{tamano}-{hashlib.md5(principio).hexdigest()}"


def _apuntar_actividad(texto):
    """Apunta una línea del registro en datos/actividad.txt."""
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if ACTIVIDAD_FILE.exists() and ACTIVIDAD_FILE.stat().st_size > 1_000_000:
            ACTIVIDAD_FILE.replace(ACTIVIDAD_FILE.with_name("actividad.old.txt"))
        with ACTIVIDAD_FILE.open("a", encoding="utf-8") as archivo:
            archivo.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {texto}\n")
    except OSError:
        pass


def segundos_hasta_manana(margen=120):
    """Segundos que faltan para pasada la medianoche, más un margen."""
    ahora = time.localtime()
    try:
        manana = time.mktime(
            (ahora.tm_year, ahora.tm_mon, ahora.tm_mday + 1, 0, 5, 0, 0, 0, -1)
        )
    except (OverflowError, ValueError):
        return 3600
    return max(60, int(manana - time.time()) + margen)


class Detenido(Exception):
    """El usuario pulsó «Detener»."""


ERRORES_RED = (
    requests.exceptions.ConnectionError,
    requests.exceptions.Timeout,
    requests.exceptions.ChunkedEncodingError,
)
ERRORES_BLOQUEO = (
    PleaseWaitFewMinutes,
    RateLimitError,
    getattr(errores_ig, "ClientThrottledError", RateLimitError),
)
# El cliente de Instagram lanza su propio error cuando no hay conexion.
_ERROR_CONEXION_IG = () if "ClientConnectionError" not in dir(errores_ig) else (
    errores_ig.ClientConnectionError,
)


def mensaje_claro(error):
    """Traduce los errores más comunes de instagrapi."""
    if isinstance(error, BadPassword):
        return "Instagram rejected the password. Check it and try again."
    if isinstance(error, TwoFactorRequired):
        return "The account asks for the two-step verification code."
    if isinstance(error, ChallengeRequired):
        return (
            "Instagram asked to verify the account. Open Instagram on your phone, "
            "confirm it was you, and try again."
        )
    if isinstance(error, LoginRequired):
        return "The saved session is no longer valid. Press «Connect» again."
    if isinstance(error, PleaseWaitFewMinutes):
        return "Instagram blocked the account for a few minutes. Wait and try again."
    if isinstance(error, RateLimitError):
        return "Too many requests to Instagram. Wait a while."
    if isinstance(error, ERRORES_RED + _ERROR_CONEXION_IG):
        return (
            "No connection to Instagram. Check the internet and try again. "
            "Instagram can also block the request for a while."
        )
    return str(error)


def ruta_recurso(nombre):
    """Archivo de la app (logo, icono), también dentro del .exe."""
    carpeta = Path(getattr(sys, "_MEIPASS", BASE_DIR))
    archivo = carpeta / nombre
    return archivo if archivo.exists() else BASE_DIR / nombre


def ruta_icono():
    return ruta_recurso(ICONO)


def imagen_logo(alto):
    """Logo de la app al alto que se pida, sin fondo."""
    try:
        with Image.open(ruta_recurso(LOGO)) as original:
            logo = original.convert("RGBA")
    except (OSError, UnidentifiedImageError):
        return None
    ancho = max(1, round(logo.width * alto / logo.height))
    return logo.resize((ancho, alto), Image.Resampling.LANCZOS)


def imagen_marca(alto):
    """El dibujo del logo (cámara y avión), sin la palabra, al alto pedido."""
    try:
        with Image.open(ruta_recurso(LOGO_MARCA)) as original:
            marca = original.convert("RGBA")
    except (OSError, UnidentifiedImageError):
        return None
    ancho = max(1, round(marca.width * alto / marca.height))
    return marca.resize((ancho, alto), Image.Resampling.LANCZOS)


def icono_fijo():
    """Copia el icono en la carpeta de datos y devuelve esa copia.

    Windows guarda la ruta, y la carpeta temporal del .exe se borra al cerrar.
    """
    destino = DATA_DIR / ICONO
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ruta_icono(), destino)
    except OSError:
        return ruta_icono()
    return destino


class App:
    def __init__(self, raiz, fotos_iniciales=None):
        self.raiz = raiz
        self._registrar_identidad()
        self.cliente = None
        self.cuenta = ""
        self.fotos = []
        self.ignoradas = set()
        self.publicadas = {}
        self.huellas = set()
        self._cache_huellas = {}
        self.textos_fotos = {}
        self.texto_comun = ""
        self._foto_texto = ""
        self._cargando_texto = False
        self.fallidas = set()
        self.ultimo_post = None
        self.posts_dia = 0
        self.tope_dia = MAX_POSTS_DIA
        self.textos_guardados = []
        self._ventana_textos = None
        self._ventana_caption = None
        self._ventana_textos_fotos = None
        self.avisadas = set()
        self.rechazadas = 0
        self.cola = queue.Queue()
        self.ocupado = False
        self._actualizando = False
        self._version_nueva = ""
        self._url_version = ""
        self._url_instalador = ""
        self._tamano_instalador = 0
        self._desde = time.time()
        self._ventana_normal = ""
        self.var_vigilar = tk.BooleanVar(value=False)
        self.var_auto = tk.BooleanVar(value=False)
        self.var_auto_hora = tk.StringVar(value="10")
        self.var_auto_dias = {
            clave: tk.BooleanVar(value=False) for clave in DIAS_AUTO
        }
        self._auto_hecho = ""
        self._auto_aviso = ""
        self._auto_fallido = ""
        self._motivo_auto = ""
        self._motivo_lote = ""
        self._id_auto = None
        self._cargando_ajustes = False
        self.var_tray = tk.BooleanVar(value=False)
        self._icono_tray = None
        self._saliendo = False
        self.var_carpeta = tk.StringVar(value="")
        self.var_subcarpetas = tk.BooleanVar(value=False)
        self.var_borde = tk.BooleanVar(value=True)
        self.var_firma = tk.BooleanVar(value=False)
        self.var_posicion = tk.StringVar(value="Bottom right")
        self.var_tamano = tk.StringVar(value="Small")
        self.var_letra = tk.StringVar(value="Segoe UI")
        self.var_opacidad = tk.DoubleVar(value=0.85)
        self.var_pausa = tk.IntVar(value=5)
        self.var_pausa_unidad = tk.StringVar(value="minute(s)")
        self.var_pausa_hora = tk.StringVar(value="10")
        self.var_reintentar = tk.BooleanVar(value=True)
        self.var_motor_caption = tk.StringVar(value="Auto")
        self.var_idioma_caption = tk.StringVar(value="English")
        self.var_tono_caption = tk.StringVar(value="Artistic")
        self.var_cantidades_ia = tk.StringVar(value="1")
        self.var_etiquetas_ia = tk.StringVar(value="12")
        self.transformaciones = {}
        self.var_hashtags = tk.BooleanVar(value=False)
        self.var_camara = tk.BooleanVar(value=False)
        self.var_gps = tk.BooleanVar(value=False)
        self.camara_puesta = ""
        self.var_texto_ia = tk.BooleanVar(value=False)
        self._ia_lote_hilo = None
        self._ia_lote_parar = threading.Event()
        self._auto_ia_cola = queue.Queue()
        self._auto_ia_pendientes = set()
        self._auto_ia_hilo = None
        self.hashtags_puestos = []
        self.var_tope = tk.StringVar(value=str(MAX_POSTS_DIA))
        self.hashtags = list(HASHTAGS_FOTOGRAFIA)
        self.nombre_hashtag = ""
        self.hashtags_por_post = 15
        self.hashtags_turno = 0
        self._ventana_hashtags = None
        self._ventana_revision = None
        self.detener = threading.Event()
        self._transporte_simple = False

        raiz.title("SnaplyAI")
        raiz.geometry("1200x990")
        raiz.minsize(1150, 700)
        try:
            raiz.iconbitmap(default=str(ruta_icono()))
        except tk.TclError:
            pass

        self._crear_widgets()
        self._cargar_usuario_guardado()
        self._cargar_ajustes()
        self._cargar_publicadas()
        self._cargar_huellas()
        self._cargar_posts()
        self._cargar_textos()
        self._cargar_borrador()
        if fotos_iniciales:
            self._agregar_rutas(fotos_iniciales)
        raiz.protocol("WM_DELETE_WINDOW", self._cerrar)
        raiz.bind("<Configure>", self._recordar_ventana)
        raiz.bind("<Unmap>", self._al_minimizar, add="+")
        self._id_cola = raiz.after(150, self._revisar_cola)
        self._id_carpeta = raiz.after(2000, self._revisar_carpeta)
        self._id_auto = raiz.after(15000, self._revisar_auto)
        if SESSION_FILE.exists():
            raiz.after(900, self.conectar)
        raiz.after(2500, self._revisar_version)
        self._escuchar_mostrar()

    def _escuchar_mostrar(self):
        """Muestra la ventana cuando se abre otra copia de la app."""
        if not EVENTO:
            return

        def esperar():
            try:
                kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
                kernel32.WaitForSingleObject.argtypes = [
                    ctypes.c_void_p, ctypes.c_uint
                ]
                kernel32.WaitForSingleObject.restype = ctypes.c_uint
                while kernel32.WaitForSingleObject(EVENTO, 0xFFFFFFFF) == 0:
                    self.cola.put(("mostrar", None))
            except (OSError, AttributeError):
                pass

        threading.Thread(target=esperar, daemon=True).start()

    # ------------------------------------------------------------------ vista
    def _crear_estilos(self):
        estilo = ttk.Style(self.raiz)
        try:
            estilo.theme_use("clam")
        except tk.TclError:
            pass
        estilo.configure(".", background=TARJETA, foreground=TEXTO, font=(FUENTE, 9))
        estilo.configure("TButton", background=TARJETA_ALT, foreground=TEXTO,
                         borderwidth=0, focusthickness=0, padding=(12, 7))
        estilo.map(
            "TButton",
            background=[("active", "#1d2450"), ("pressed", "#232b60"),
                        ("disabled", "#131734")],
            foreground=[("disabled", "#555d85")],
        )
        estilo.configure("Acento.TButton", background=ACENTO, foreground="#ffffff",
                         font=(FUENTE, 10, "bold"), padding=(18, 9))
        estilo.map(
            "Acento.TButton",
            background=[("active", ACENTO_CLARO), ("pressed", ACENTO_CLARO),
                        ("disabled", "#3a1b2c")],
            foreground=[("disabled", "#8b7484")],
        )
        estilo.configure("TEntry", fieldbackground=TARJETA_ALT, foreground=TEXTO,
                         insertcolor=TEXTO, bordercolor=BORDE, lightcolor=TARJETA_ALT,
                         darkcolor=TARJETA_ALT, padding=6)
        estilo.map("TEntry", bordercolor=[("focus", ACENTO)], lightcolor=[("focus", ACENTO)],
                   darkcolor=[("focus", ACENTO)])
        estilo.configure("TCombobox", fieldbackground=TARJETA_ALT, background=TARJETA_ALT,
                         foreground=TEXTO, arrowcolor=TEXTO_SUAVE, bordercolor=BORDE,
                         lightcolor=TARJETA_ALT, darkcolor=TARJETA_ALT, padding=4)
        estilo.map("TCombobox", fieldbackground=[("readonly", TARJETA_ALT)],
                   foreground=[("readonly", TEXTO)], bordercolor=[("focus", ACENTO)])
        estilo.configure("Pausa.TSpinbox", fieldbackground=TARJETA_ALT, background=TARJETA_ALT,
                         foreground=TEXTO, insertcolor=TEXTO, arrowcolor=TEXTO_SUAVE,
                         bordercolor=BORDE, lightcolor=TARJETA_ALT, darkcolor=TARJETA_ALT,
                         padding=4, arrowsize=10)
        estilo.map("Pausa.TSpinbox",
                   fieldbackground=[("disabled", TARJETA), ("readonly", TARJETA_ALT)],
                   foreground=[("disabled", "#4f5863")],
                   arrowcolor=[("disabled", "#3a424b")],
                   bordercolor=[("focus", ACENTO)])
        estilo.configure("Acento.Horizontal.TProgressbar", background=CIAN,
                         troughcolor="#0a0d1c", bordercolor="#0a0d1c",
                         borderwidth=0, thickness=6, lightcolor=CIAN,
                         darkcolor=CIAN)

        estilo.configure("Vertical.TScrollbar", background="#2a3166", darkcolor=TARJETA,
                         lightcolor=TARJETA, troughcolor="#0a0d1c",
                         bordercolor="#0a0d1c", arrowcolor=TEXTO_SUAVE,
                         arrowsize=10, width=9, gripcount=0, relief="flat")
        estilo.map("Vertical.TScrollbar",
                   background=[("active", CIAN), ("pressed", CIAN)],
                   arrowcolor=[("active", "#07070f")])

        self.raiz.option_add("*TCombobox*Listbox.background", TARJETA_ALT)
        self.raiz.option_add("*TCombobox*Listbox.foreground", TEXTO)
        self.raiz.option_add("*TCombobox*Listbox.selectBackground", ACENTO)
        self.raiz.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")

    def _linea_degradada(self, padre, alto=2):
        """Línea de neón que se estira con el ancho del marco."""
        lienzo = tk.Canvas(padre, bg=padre["bg"], height=alto,
                           highlightthickness=0, bd=0)

        def dibujar(_evento=None):
            lienzo.delete("neon")
            ancho = max(lienzo.winfo_width(), 40)
            pasos = max(24, ancho // 6)
            for i in range(pasos):
                x1 = i * ancho / pasos
                x2 = (i + 1) * ancho / pasos + 1
                lienzo.create_line(
                    x1, alto / 2, x2, alto / 2, width=alto, tags="neon",
                    fill=color_degradado(i / max(1, pasos - 1)),
                )

        lienzo.bind("<Configure>", dibujar)
        return lienzo

    def _tarjeta(self, padre, titulo, expandir=False):
        tarjeta = tk.Frame(padre, bg=TARJETA, highlightthickness=1,
                           highlightbackground=BORDE, bd=0)
        tarjeta.pack(fill="both" if expandir else "x", expand=expandir, pady=(0, 10))
        tk.Label(tarjeta, text=titulo, bg=TARJETA, fg=CIAN,
                 font=(FUENTE, 8, "bold")).pack(anchor="w", padx=16, pady=(12, 0))
        self._linea_degradada(tarjeta).pack(fill="x", padx=16, pady=(5, 0))
        cuerpo = tk.Frame(tarjeta, bg=TARJETA)
        cuerpo.pack(fill="both", expand=True, padx=16, pady=(6, 12))
        return tarjeta, cuerpo

    def _casilla(self, padre, texto, variable):
        return tk.Checkbutton(
            padre, text=texto, variable=variable, bg=TARJETA, fg=TEXTO,
            activebackground=TARJETA, activeforeground=CIAN, selectcolor="#0b1020",
            bd=0, highlightthickness=0, anchor="w", font=(FUENTE, 9), cursor="hand2",
        )

    def _opcion(self, padre, texto, valor):
        return tk.Radiobutton(
            padre, text=texto, value=valor, variable=self.var_destino, bg=TARJETA,
            fg=TEXTO, activebackground=TARJETA, activeforeground=CIAN,
            selectcolor="#0b1020", bd=0, highlightthickness=0, anchor="w",
            font=(FUENTE, 9), cursor="hand2",
        )

    def _columna(self, padre, ancho=0, padx=(0, 0)):
        """Crea una columna con barra de desplazamiento y devuelve su marco."""
        caja = tk.Frame(padre, bg=FONDO)
        caja.pack(side="right" if ancho else "left", fill="both",
                  expand=not ancho, padx=padx)
        lienzo = tk.Canvas(caja, bg=FONDO, highlightthickness=0, bd=0,
                           width=ancho)
        barra = ttk.Scrollbar(caja, orient="vertical", command=lienzo.yview)
        lienzo.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        lienzo.pack(side="left", fill="both", expand=True)
        marco = tk.Frame(lienzo, bg=FONDO)
        ventana = lienzo.create_window((0, 0), window=marco, anchor="nw")

        def ajustar(_evento=None):
            ancho_actual = max(340, lienzo.winfo_width())
            alto = max(marco.winfo_reqheight(), lienzo.winfo_height())
            lienzo.itemconfigure(ventana, width=ancho_actual, height=alto)
            lienzo.configure(scrollregion=(0, 0, ancho_actual, alto))

        lienzo.bind("<Configure>", ajustar)
        marco.bind("<Configure>", ajustar)
        return marco

    def _ventana_secundaria(self, titulo):
        """Crea una ventana con el marco de la app: título y línea."""
        ventana = tk.Toplevel(self.raiz)
        ventana.title(titulo)
        ventana.configure(bg=FONDO)
        ventana.transient(self.raiz)
        ventana.resizable(False, False)
        marco = tk.Frame(ventana, bg=TARJETA, padx=20, pady=16)
        marco.pack(padx=14, pady=14, fill="both", expand=True)
        marco.columnconfigure(0, weight=1)
        tk.Label(marco, text=titulo.upper(), bg=TARJETA, fg=CIAN,
                 font=(FUENTE, 8, "bold")).grid(row=0, column=0, sticky="w")
        self._linea_degradada(marco).grid(
            row=1, column=0, sticky="ew", pady=(6, 12)
        )
        barra_titulo_oscuro(ventana)
        try:
            ventana.iconbitmap(default=str(ruta_icono()))
        except tk.TclError:
            pass
        return ventana, marco

    def _menu_de_texto(self, area, al_cambiar=None):
        """Pega, copia y corta con el botón derecho en una caja de texto."""
        menu = None

        def crear():
            nuevo = tk.Menu(
                area, tearoff=0, bg=TARJETA_ALT, fg=TEXTO, bd=0,
                activebackground=ACENTO, activeforeground="#ffffff",
                font=(FUENTE, 9),
            )
            for etiqueta, orden in (("Paste", "<<Paste>>"),
                                    ("Copy", "<<Copy>>"),
                                    ("Cut", "<<Cut>>")):
                nuevo.add_command(
                    label=etiqueta,
                    command=lambda o=orden: (area.event_generate(o),
                                             al_cambiar and area.after(60, al_cambiar)),
                )
            nuevo.add_separator()
            nuevo.add_command(
                label="Select all",
                command=lambda: area.tag_add("sel", "1.0", "end"),
            )
            return nuevo

        def abrir(evento):
            nonlocal menu
            if menu is None:
                menu = crear()
            area.focus_set()
            try:
                menu.tk_popup(evento.x_root, evento.y_root)
            finally:
                menu.grab_release()
            return "break"

        area.bind("<Button-3>", abrir)
        return area

    def _crear_widgets(self):
        self.raiz.configure(bg=FONDO)
        self._crear_estilos()

        marco = tk.Frame(self.raiz, bg=FONDO)
        marco.pack(fill="both", expand=True, padx=18, pady=14)

        cabecera = tk.Frame(marco, bg=FONDO)
        cabecera.pack(fill="x")
        self._logo = None
        alto_logo = imagen_logo(64)
        if alto_logo is not None:
            self._logo = ImageTk.PhotoImage(alto_logo)
            tk.Label(cabecera, image=self._logo, bg=FONDO).pack(
                side="left", padx=(0, 14)
            )
        else:
            tk.Label(cabecera, text="SnaplyAI", bg=FONDO, fg=TEXTO,
                     font=(FUENTE, 17, "bold")).pack(side="left")
        tk.Label(cabecera, text="Publish to Instagram", bg=FONDO, fg=TEXTO_SUAVE,
                 font=(FUENTE, 9)).pack(side="left")
        self.etiqueta_version = tk.Label(
            cabecera, text=f"v{VERSION}", bg=FONDO, fg=TEXTO_SUAVE,
            font=(FUENTE, 9),
        )
        self.etiqueta_version.pack(side="left", padx=(10, 0))
        self.boton_actualizar = ttk.Button(
            cabecera, text="Update", style="Acento.TButton",
            command=self.instalar_actualizacion,
        )
        self.etiqueta_cuenta = tk.Label(
            cabecera, text="Not connected", bg="#141b3a", fg=CIAN,
            padx=12, pady=4, font=(FUENTE, 9),
        )
        self.etiqueta_cuenta.pack(side="right")
        self.etiqueta_posts = tk.Label(
            cabecera, text="", bg=FONDO, fg=TEXTO_SUAVE, font=(FUENTE, 9),
        )
        self.etiqueta_posts.pack(side="right", padx=(0, 14))
        ttk.Button(
            cabecera, text="Restore", command=self.restaurar_copia
        ).pack(side="right", padx=(0, 8))
        ttk.Button(
            cabecera, text="Backup", command=self.copiar_seguridad
        ).pack(side="right")

        self._linea_degradada(marco, alto=3).pack(fill="x", pady=(5, 6))

        self.raiz.bind("<Control-p>", lambda _e: self.publicar())
        self.raiz.bind("<Control-o>", lambda _e: self.agregar_fotos())
        self.raiz.bind("<Delete>", self._atajo_quitar)

        fila_estado = tk.Frame(marco, bg=FONDO)
        fila_estado.pack(fill="x", pady=(0, 12))
        self.etiqueta_estado = tk.Label(
            fila_estado, text="Connect your account to start.", bg=FONDO,
            fg=TEXTO_SUAVE, font=(FUENTE, 9), anchor="w",
        )
        self.etiqueta_estado.pack(side="left")
        casilla_tray = self._casilla(
            fila_estado, "Minimize to the tray",
            self.var_tray,
        )
        casilla_tray.configure(command=self._cambiar_tray)
        casilla_tray.pack(side="right")

        self.barra_fallos = tk.Frame(
            marco, bg=FONDO_FALLO, highlightbackground=COLOR_FALLO,
            highlightthickness=1,
        )
        self.etiqueta_fallos = tk.Label(
            self.barra_fallos, text="", bg=FONDO_FALLO, fg=COLOR_FALLO,
            font=(FUENTE, 9), anchor="w", justify="left", wraplength=760,
        )
        self.etiqueta_fallos.pack(
            side="left", fill="x", expand=True, padx=(10, 8), pady=7
        )
        ttk.Button(
            self.barra_fallos, text="Dismiss", command=self.descartar_fallos
        ).pack(side="right", padx=(0, 8), pady=5)
        ttk.Button(
            self.barra_fallos, text="Retry failed",
            command=self.reintentar_fallidos, style="Acento.TButton",
        ).pack(side="right", padx=(0, 6), pady=5)

        cuerpo = tk.Frame(marco, bg=FONDO)
        self.cuerpo = cuerpo
        cuerpo.pack(fill="both", expand=True)

        derecha = self._columna(cuerpo, ancho=399, padx=(16, 0))

        izquierda = self._columna(cuerpo)

        # --- Cuenta ---
        _, cuenta = self._tarjeta(izquierda, "1 · YOUR ACCOUNT")

        tk.Label(cuenta, text="Username", bg=TARJETA, fg=TEXTO_SUAVE,
                 font=(FUENTE, 9)).grid(row=0, column=0, sticky="w")
        self.entrada_usuario = ttk.Entry(cuenta, width=18)
        self.entrada_usuario.grid(row=0, column=1, padx=(8, 16), sticky="w")

        tk.Label(cuenta, text="Password", bg=TARJETA, fg=TEXTO_SUAVE,
                 font=(FUENTE, 9)).grid(row=0, column=2, sticky="w")
        self.entrada_clave = ttk.Entry(cuenta, width=18, show="\u2022")
        self.entrada_clave.grid(row=0, column=3, padx=(8, 16), sticky="w")
        self.entrada_clave.bind("<Return>", lambda _e: self.conectar())

        self.boton_conectar = ttk.Button(
            cuenta, text="Connect", command=self.conectar, style="Acento.TButton"
        )
        self.boton_conectar.grid(row=0, column=4, sticky="w")

        self.var_recordar = tk.BooleanVar(value=True)
        self._casilla(cuenta, "Remember username", self.var_recordar).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(10, 0)
        )
        self.var_recordar_clave = tk.BooleanVar(value=False)
        self._casilla(
            cuenta, "Remember password", self.var_recordar_clave
        ).grid(row=1, column=2, columnspan=3, sticky="w", pady=(10, 0))
        self.var_recordar.trace_add("write", self._olvidar_clave_si_toca)
        self.var_recordar_clave.trace_add("write", self._olvidar_clave_si_toca)

        # --- Fotos ---
        _, fotos = self._tarjeta(izquierda, "2 · PHOTOS", expandir=True)

        self._fila_vista = None
        fila_lista = tk.Frame(fotos, bg=TARJETA)
        fila_lista.pack(fill="both", expand=True)

        self.lista = tk.Listbox(
            fila_lista, height=5, activestyle="none", bg=TARJETA_ALT, fg=TEXTO,
            selectbackground=ACENTO, selectforeground="#ffffff", highlightthickness=0,
            bd=0, font=(FUENTE, 9), exportselection=False,
            selectmode="extended",
        )
        self.lista.pack(side="left", fill="both", expand=True)
        self.lista.bind("<<ListboxSelect>>", self._mostrar_vista)
        self.lista.bind("<Button-1>", self._recordar_fila, add="+")
        barra = ttk.Scrollbar(fila_lista, orient="vertical", command=self.lista.yview)
        barra.pack(side="left", fill="y", padx=(6, 0))
        self.lista.configure(yscrollcommand=barra.set)
        self._permitir_soltar(self.lista)

        botones = tk.Frame(fila_lista, bg=TARJETA)
        botones.pack(side="left", fill="y", padx=(14, 0))
        ttk.Button(botones, text="Add photos", command=self.agregar_fotos,
                   style="Acento.TButton").pack(fill="x")
        ttk.Button(botones, text="Add folder", command=self.agregar_carpeta).pack(
            fill="x", pady=(6, 0)
        )
        ttk.Button(botones, text="Remove photos", command=self.quitar_foto).pack(
            fill="x", pady=6
        )
        ttk.Button(botones, text="Remove all", command=self.limpiar_fotos).pack(fill="x")

        fila_orden = tk.Frame(botones, bg=TARJETA)
        fila_orden.pack(fill="x", pady=(6, 0))
        fila_orden.columnconfigure(0, weight=1, uniform="orden")
        fila_orden.columnconfigure(1, weight=1, uniform="orden")
        ttk.Button(fila_orden, text="Up", command=self.subir_foto).grid(
            row=0, column=0, sticky="ew"
        )
        ttk.Button(fila_orden, text="Down", command=self.bajar_foto).grid(
            row=0, column=1, sticky="ew", padx=(6, 0)
        )

        fila_carpeta = tk.Frame(fotos, bg=TARJETA)
        fila_carpeta.pack(fill="x", pady=(10, 0))
        self._casilla(
            fila_carpeta, "Watch folder for new photos", self.var_vigilar
        ).pack(side="left")
        ttk.Button(
            fila_carpeta, text="Choose folder", command=self.elegir_carpeta
        ).pack(side="left", padx=10)
        self.etiqueta_carpeta = tk.Label(
            fila_carpeta, text="No folder", bg=TARJETA, fg=TEXTO_SUAVE,
            font=(FUENTE, 8), anchor="w",
        )
        self.etiqueta_carpeta.pack(side="left", padx=4)

        fila_subcarpetas = tk.Frame(fotos, bg=TARJETA)
        fila_subcarpetas.pack(fill="x", pady=(2, 0))
        self._casilla(
            fila_subcarpetas, "Include subfolders", self.var_subcarpetas
        ).pack(side="left")

        # --- Texto ---
        tarjeta_texto, texto = self._tarjeta(izquierda, "3 · POST TEXT")
        self.texto = tk.Text(
            texto, height=3, wrap="word", bg=TARJETA_ALT, fg=TEXTO,
            insertbackground=TEXTO, relief="flat", bd=0, font=(FUENTE, 10),
            padx=10, pady=8, highlightthickness=1, highlightbackground=BORDE,
            highlightcolor=ACENTO,
        )
        self.texto.pack(fill="both", expand=True)
        self.texto.bind("<KeyRelease>", self._contar_texto)
        self.texto.bind("<<Paste>>", lambda _e: self.raiz.after(50, self._contar_texto))
        self._menu_de_texto(self.texto, self._contar_texto)
        fila_ia = tk.Frame(texto, bg=TARJETA)
        fila_ia.pack(fill="x", pady=(7, 0))
        self.casilla_hashtags = self._casilla(
            fila_ia, "Add photo hashtags", self.var_hashtags
        )
        self.casilla_hashtags.configure(command=self.poner_hashtags)
        self.casilla_hashtags.pack(side="left")
        ttk.Button(
            fila_ia, text="Edit hashtags", command=self.editar_hashtags
        ).pack(side="left", padx=(10, 0))
        self.casilla_camara = self._casilla(
            fila_ia, "Add camera + EXIF", self.var_camara
        )
        self.casilla_camara.configure(command=self.poner_camara)
        self.casilla_camara.pack(side="left", padx=(12, 0))
        self.casilla_gps = self._casilla(fila_ia, "Add GPS", self.var_gps)
        self.casilla_gps.configure(command=self.poner_camara)
        self.casilla_gps.pack(side="left", padx=(12, 0))
        fila_ajustes_ia = tk.Frame(texto, bg=TARJETA)
        fila_ajustes_ia.pack(fill="x", pady=(7, 0))
        tk.Label(fila_ajustes_ia, text="AI", bg=TARJETA, fg=CIAN,
                 font=(FUENTE, 8, "bold")).pack(side="left")
        ttk.Combobox(
            fila_ajustes_ia, textvariable=self.var_motor_caption,
            state="readonly", width=9, values=list(MOTORES_CAPTION),
        ).pack(side="left", padx=(6, 0))
        tk.Label(fila_ajustes_ia, text="Text in", bg=TARJETA, fg=TEXTO_SUAVE,
                 font=(FUENTE, 8)).pack(side="left", padx=(10, 0))
        ttk.Combobox(
            fila_ajustes_ia, textvariable=self.var_idioma_caption,
            state="readonly", width=8, values=list(IDIOMAS_CAPTION),
        ).pack(side="left", padx=(6, 0))
        tk.Label(fila_ajustes_ia, text="Tone", bg=TARJETA, fg=TEXTO_SUAVE,
                 font=(FUENTE, 8)).pack(side="left", padx=(10, 0))
        ttk.Combobox(
            fila_ajustes_ia, textvariable=self.var_tono_caption,
            state="readonly", width=12, values=list(TONOS_CAPTION),
        ).pack(side="left", padx=(6, 0))
        tk.Label(fila_ajustes_ia, text="Captions", bg=TARJETA, fg=TEXTO_SUAVE,
                 font=(FUENTE, 8)).pack(side="left", padx=(10, 0))
        ttk.Spinbox(
            fila_ajustes_ia, from_=1, to=5, width=3,
            textvariable=self.var_cantidades_ia, style="Pausa.TSpinbox",
        ).pack(side="left", padx=(6, 0))
        tk.Label(fila_ajustes_ia, text="Hashtags", bg=TARJETA, fg=TEXTO_SUAVE,
                 font=(FUENTE, 8)).pack(side="left", padx=(10, 0))
        ttk.Spinbox(
            fila_ajustes_ia, from_=5, to=30, width=3,
            textvariable=self.var_etiquetas_ia, style="Pausa.TSpinbox",
        ).pack(side="left", padx=(6, 0))
        self.etiqueta_contador = tk.Label(
            fila_ia, text=f"0 / {MAX_TEXTO}", bg=TARJETA, fg=TEXTO_SUAVE,
            font=(FUENTE, 8),
        )
        self.etiqueta_contador.pack(side="right", padx=(8, 8))

        # Texto con IA para cada foto, en lote.
        fila_texto_ia = tk.Frame(texto, bg=TARJETA)
        fila_texto_ia.pack(fill="x", pady=(7, 0))
        casilla_ia = self._casilla(
            fila_texto_ia, "AI text for each photo", self.var_texto_ia
        )
        casilla_ia.configure(command=self._cambiar_texto_ia)
        casilla_ia.pack(side="left")
        self.boton_ia_lote = ttk.Button(
            fila_texto_ia, text="Write all with AI", command=self.escribir_ia_lote
        )
        self.boton_ia_lote.pack(side="left", padx=(10, 0))
        self.etiqueta_ia_lote = tk.Label(
            fila_texto_ia, text="Ready for «One photo per post». Press once for all.",
            bg=TARJETA, fg=TEXTO_SUAVE, font=(FUENTE, 8), anchor="w",
            justify="left", wraplength=430,
        )
        self.etiqueta_ia_lote.pack(side="left", padx=(10, 0))

        cabecera_texto = tk.Frame(tarjeta_texto, bg=TARJETA)
        cabecera_texto.place(relx=1.0, x=-16, y=7, anchor="ne")

        def boton_cabecera(padre, texto, comando, color):
            return tk.Button(
                padre, text=texto, command=comando, bg="#10142a", fg=color,
                activebackground="#1b2350", activeforeground=CIAN, bd=0,
                highlightthickness=0, font=(FUENTE, 8), cursor="hand2",
                padx=8, pady=1,
            )

        self.boton_textos = boton_cabecera(
            cabecera_texto, "My texts", self.abrir_textos, CIAN
        )
        self.boton_textos.pack(side="right")
        boton_cabecera(
            cabecera_texto, "Save text", self.guardar_texto, TEXTO_SUAVE
        ).pack(side="right", padx=(0, 6))
        boton_cabecera(
            cabecera_texto, "Text for each photo", self.abrir_textos_fotos,
            TEXTO_SUAVE,
        ).pack(side="right", padx=(0, 6))
        boton_cabecera(
            cabecera_texto, "AI caption options", self.abrir_caption, ACENTO_CLARO
        ).pack(side="right", padx=(0, 6))

        # --- Borde y firma ---
        _, ajustes = self._tarjeta(izquierda, "4 · BORDER AND SIGNATURE")

        self._casilla(
            ajustes,
            "White border: makes the photo square (turn it off to crop)",
            self.var_borde,
        ).grid(row=0, column=0, columnspan=4, sticky="w")

        self._casilla(ajustes, "Signature on every photo", self.var_firma).grid(
            row=1, column=0, sticky="w", pady=(10, 0)
        )

        self.entrada_firma = ttk.Entry(ajustes, width=22)
        self.entrada_firma.grid(row=1, column=1, padx=(10, 14), pady=(10, 0), sticky="w")

        tk.Label(ajustes, text="Position", bg=TARJETA, fg=TEXTO_SUAVE,
                 font=(FUENTE, 9)).grid(row=1, column=2, sticky="e", pady=(10, 0))
        self.combo_posicion = ttk.Combobox(
            ajustes, textvariable=self.var_posicion, state="readonly",
            width=16, values=list(POSICIONES),
        )
        self.combo_posicion.grid(row=1, column=3, padx=(8, 0), pady=(10, 0), sticky="w")

        opciones = tk.Frame(ajustes, bg=TARJETA)
        opciones.grid(row=2, column=0, columnspan=4, sticky="w", pady=(10, 0))

        tk.Label(opciones, text="Size", bg=TARJETA, fg=TEXTO_SUAVE,
                 font=(FUENTE, 9)).pack(side="left")
        self.combo_tamano = ttk.Combobox(
            opciones, textvariable=self.var_tamano, state="readonly",
            width=9, values=list(TAMANOS_FIRMA),
        )
        self.combo_tamano.pack(side="left", padx=(8, 16))

        tk.Label(opciones, text="Font", bg=TARJETA, fg=TEXTO_SUAVE,
                 font=(FUENTE, 9)).pack(side="left")
        self.combo_letra = ttk.Combobox(
            opciones, textvariable=self.var_letra, state="readonly",
            width=15, values=list(FUENTES_DISPONIBLES),
        )
        self.combo_letra.pack(side="left", padx=(8, 16))
        self.combo_tamano.bind(
            "<<ComboboxSelected>>", lambda _e: self._guardar_ajustes()
        )
        self.combo_letra.bind(
            "<<ComboboxSelected>>", lambda _e: self._guardar_ajustes()
        )

        tk.Label(opciones, text="Opacity", bg=TARJETA, fg=TEXTO_SUAVE,
                 font=(FUENTE, 9)).pack(side="left")
        self.escala_opacidad = tk.Scale(
            opciones, from_=0.2, to=1.0, resolution=0.05,
            orient="horizontal", variable=self.var_opacidad, showvalue=0,
            length=120, width=12, sliderlength=18, sliderrelief="flat",
            bg=ACENTO_CLARO, fg=TEXTO, troughcolor="#0a0d1c", bd=0,
            highlightthickness=0, activebackground=ACENTO_CLARO,
            command=self._cambiar_opacidad,
        )
        self.escala_opacidad.pack(side="left", padx=(8, 6))
        self.etiqueta_opacidad = tk.Label(
            opciones, text="85%", bg=TARJETA, fg=TEXTO_SUAVE, width=4,
            font=(FUENTE, 8), anchor="w",
        )
        self.etiqueta_opacidad.pack(side="left")
        self.escala_opacidad.bind(
            "<ButtonRelease-1>", lambda _e: self._mostrar_vista()
        )

        self.var_tamano.trace_add("write", lambda *_: self._mostrar_vista())
        self.var_letra.trace_add("write", lambda *_: self._mostrar_vista())
        self.var_borde.trace_add("write", lambda *_: self._mostrar_vista())
        self.var_firma.trace_add("write", lambda *_: self._mostrar_vista())
        self.var_posicion.trace_add("write", lambda *_: self._mostrar_vista())
        self.entrada_firma.bind("<KeyRelease>", lambda _e: self._mostrar_vista())

        # --- Actividad ---
        _, registro = self._tarjeta(izquierda, "5 · ACTIVITY", expandir=True)
        self.registro = ScrolledText(
            registro, height=2, state="disabled", wrap="word", bg=TARJETA_ALT,
            fg=TEXTO_SUAVE, relief="flat", bd=0, font=("Consolas", 9),
            padx=8, pady=6, insertbackground=TEXTO,
        )
        self.registro.pack(fill="both", expand=True)
        self.registro.vbar.destroy()
        self.registro.vbar = ttk.Scrollbar(
            registro, orient="vertical", command=self.registro.yview
        )
        self.registro.vbar.pack(side="right", fill="y")
        self.registro.configure(yscrollcommand=self.registro.vbar.set)

        # --- Vista previa ---
        _, vista = self._tarjeta(derecha, "PREVIEW")
        self.caja_vista = tk.Frame(
            vista, bg=TARJETA_ALT, width=VISTA_ANCHO, height=VISTA_ALTO,
            highlightthickness=1, bd=0,
            highlightbackground=mezclar(CIAN, FONDO, 0.55),
        )
        self.caja_vista.pack(fill="x")
        self.caja_vista.pack_propagate(False)

        self.lienzo_vista = tk.Label(
            self.caja_vista, bg=TARJETA_ALT, fg=TEXTO_SUAVE, justify="center",
            text="Choose a photo\nto see it here", font=(FUENTE, 10),
        )
        self.lienzo_vista.pack(fill="both", expand=True)
        self._permitir_soltar(self.lienzo_vista)
        self._foto_vista = None

        self.etiqueta_vista = tk.Label(
            vista, text="No photo", bg=TARJETA, fg=TEXTO_SUAVE,
            font=(FUENTE, 8), anchor="w", justify="left",
        )
        self.etiqueta_vista.pack(fill="x", pady=(8, 0))
        fila_giro = tk.Frame(vista, bg=TARJETA)
        fila_giro.pack(fill="x", pady=(8, 0))
        tk.Label(fila_giro, text="Rotate", bg=TARJETA, fg=TEXTO_SUAVE,
                 font=(FUENTE, 8)).pack(side="left")
        ttk.Button(fila_giro, text="Left", width=6,
                   command=lambda: self.girar_foto(-90)).pack(
            side="left", padx=(6, 0)
        )
        ttk.Button(fila_giro, text="Right", width=6,
                   command=lambda: self.girar_foto(90)).pack(
            side="left", padx=(4, 0)
        )
        ttk.Button(fila_giro, text="Flip", width=6,
                   command=self.voltear_foto).pack(side="left", padx=(10, 0))
        ttk.Button(fila_giro, text="Reset", width=6,
                   command=self.enderezar_foto).pack(side="left", padx=(4, 0))

        # --- Destino y acción, pegado al borde inferior ---
        tarjeta_publicar, accion = self._tarjeta(derecha, "PUBLISH")
        tarjeta_publicar.pack_forget()
        tarjeta_publicar.pack(side="bottom", fill="x", pady=(0, 10))

        self.var_destino = tk.StringVar(value="feed")
        self._opcion(accion, "Carousel: all photos in one post", "feed").pack(anchor="w")
        self._opcion(accion, "One photo per post", "separadas").pack(
            anchor="w", pady=(6, 0)
        )
        self._opcion(accion, "Story: only the first photo", "historia").pack(
            anchor="w", pady=(6, 0)
        )

        fila_pausa = tk.Frame(accion, bg=TARJETA)
        fila_pausa.pack(fill="x", pady=(10, 0))
        tk.Label(fila_pausa, text="Pause", bg=TARJETA, fg=TEXTO_SUAVE,
                 font=(FUENTE, 9)).pack(side="left")
        self.spin_pausa = ttk.Spinbox(
            fila_pausa, from_=1, to=60, width=4, textvariable=self.var_pausa,
            style="Pausa.TSpinbox",
        )
        self.spin_pausa.pack(side="left", padx=8)
        ttk.Combobox(
            fila_pausa, textvariable=self.var_pausa_unidad, state="readonly",
            width=9, values=list(UNIDADES_PAUSA),
        ).pack(side="left", padx=(8, 0))
        tk.Label(fila_pausa, text="between posts", bg=TARJETA, fg=TEXTO_SUAVE,
                 font=(FUENTE, 9)).pack(side="left", padx=(6, 0))

        self.fila_pausa_hora = tk.Frame(accion, bg=TARJETA)
        tk.Label(self.fila_pausa_hora, text="One post each day at",
                 bg=TARJETA, fg=TEXTO_SUAVE,
                 font=(FUENTE, 9)).pack(side="left")
        self.spin_pausa_hora = ttk.Spinbox(
            self.fila_pausa_hora, from_=0, to=23, width=3,
            textvariable=self.var_pausa_hora, style="Pausa.TSpinbox",
            command=self._cambiar_pausa_unidad,
        )
        self.spin_pausa_hora.pack(side="left", padx=6)
        tk.Label(self.fila_pausa_hora, text="h", bg=TARJETA, fg=TEXTO_SUAVE,
                 font=(FUENTE, 9)).pack(side="left")
        self.var_pausa_unidad.trace_add("write", lambda *_: self._cambiar_pausa_unidad())
        self.var_pausa_hora.trace_add("write", lambda *_: self._guardar_ajustes())

        self.casilla_reintentar = self._casilla(
            accion, "Retry if the network fails or Instagram asks to wait",
            self.var_reintentar,
        )
        self.casilla_reintentar.pack(anchor="w", pady=(10, 0))

        fila_tope = tk.Frame(accion, bg=TARJETA)
        fila_tope.pack(fill="x", pady=(10, 0))
        tk.Label(fila_tope, text="Max posts a day", bg=TARJETA, fg=TEXTO_SUAVE,
                 font=(FUENTE, 9)).pack(side="left")
        self.spin_tope = ttk.Spinbox(
            fila_tope, from_=1, to=60, width=4, textvariable=self.var_tope,
            style="Pausa.TSpinbox", command=self._cambiar_tope,
        )
        self.spin_tope.pack(side="left", padx=8)
        self.var_tope.trace_add("write", lambda *_: self._cambiar_tope())
        tk.Label(fila_tope, text="then it waits for the next day", bg=TARJETA,
                 fg=TEXTO_SUAVE, font=(FUENTE, 8)).pack(side="left")

        fila_auto = tk.Frame(accion, bg=TARJETA)
        fila_auto.pack(fill="x", pady=(10, 0))
        casilla_auto = self._casilla(fila_auto, "Auto post", self.var_auto)
        casilla_auto.configure(command=self._cambiar_auto)
        casilla_auto.pack(side="left")
        tk.Label(fila_auto, text="at", bg=TARJETA, fg=TEXTO_SUAVE,
                 font=(FUENTE, 9)).pack(side="left", padx=(10, 0))
        self.spin_auto_hora = ttk.Spinbox(
            fila_auto, from_=0, to=23, width=3,
            textvariable=self.var_auto_hora, style="Pausa.TSpinbox",
            command=self._cambiar_auto,
        )
        self.spin_auto_hora.pack(side="left", padx=6)
        tk.Label(fila_auto, text="h, \u00b159 min", bg=TARJETA, fg=TEXTO_SUAVE,
                 font=(FUENTE, 8)).pack(side="left")

        fila_dias = tk.Frame(accion, bg=TARJETA)
        fila_dias.pack(fill="x", pady=(4, 0))
        for clave in DIAS_AUTO:
            casilla_dia = self._casilla(
                fila_dias, clave, self.var_auto_dias[clave]
            )
            casilla_dia.configure(command=self._cambiar_auto, padx=2)
            casilla_dia.pack(side="left", padx=(0, 4))

        self.etiqueta_auto = tk.Label(
            accion, text="", bg=TARJETA, fg=TEXTO_SUAVE,
            font=(FUENTE, 8), anchor="w", justify="left", wraplength=380,
        )
        self.etiqueta_auto.pack(fill="x", pady=(2, 0))
        self.var_auto_hora.trace_add("write", lambda *_: self._cambiar_auto())

        self.boton_borrar = ttk.Button(
            accion, text="Delete last post", command=self.borrar_ultimo,
            state="disabled",
        )
        self.boton_borrar.pack(anchor="w", pady=(10, 0))

        self.progreso = ttk.Progressbar(
            accion, mode="determinate", maximum=100, value=0,
            style="Acento.Horizontal.TProgressbar",
        )
        self.progreso.pack(fill="x", pady=(14, 10))

        fila_botones = tk.Frame(accion, bg=TARJETA)
        fila_botones.pack(fill="x")
        self.boton_publicar = ttk.Button(
            fila_botones, text="Publish", command=self.publicar,
            state="disabled", style="Acento.TButton",
        )
        self.boton_publicar.pack(side="right")
        self.boton_detener = ttk.Button(
            fila_botones, text="Stop", command=self.detener_tanda, state="disabled"
        )
        self.boton_detener.pack(side="right", padx=(0, 8))

        self.var_destino.trace_add("write", lambda *_: self._actualizar_destino())
        self._actualizar_destino()

    # ------------------------------------------------------------- utilidades
    def escribir(self, texto):
        self.registro.configure(state="normal")
        self.registro.insert("end", texto + "\n")
        self.registro.see("end")
        self.registro.configure(state="disabled")
        _apuntar_actividad(str(texto))

    def _cambiar_tope(self, _evento=None):
        self.tope_dia = self._tope_caja()
        self._mostrar_posts()

    def _tope_caja(self):
        try:
            tope = int(float(str(self.var_tope.get()).replace(",", ".")))
        except (ValueError, tk.TclError):
            tope = MAX_POSTS_DIA
        return max(1, min(60, tope))

    # ------------------------------------------------------------ auto post
    def _hora_auto(self):
        return self._hora_de_caja(self.var_auto_hora)

    @staticmethod
    def _minuto_auto(fecha):
        """Minuto al azar de ese dia, siempre el mismo aunque reinicies."""
        return random.Random("auto-" + str(fecha)).randrange(60)

    def _dias_auto(self):
        return [
            indice for indice, clave in enumerate(DIAS_AUTO)
            if self.var_auto_dias[clave].get()
        ]

    def _momento_auto(self, fecha):
        return datetime(
            fecha.year, fecha.month, fecha.day, self._hora_auto(),
            self._minuto_auto(fecha.strftime("%Y-%m-%d")),
        )

    def _proxima_auto(self, ahora=None):
        """El proximo dia y hora en que va a publicar, o None."""
        if not self.var_auto.get():
            return None
        dias = self._dias_auto()
        if not dias:
            return None
        ahora = ahora or datetime.now()
        for salto in range(8):
            dia = ahora.date() + timedelta(days=salto)
            if dia.weekday() not in dias:
                continue
            if dia.strftime("%Y-%m-%d") == self._auto_hecho:
                continue
            momento = self._momento_auto(dia)
            if momento > ahora:
                return momento
        return None

    def _cambiar_auto(self, *_args):
        """Guarda la casilla, los dias y la hora del auto post."""
        if self._cargando_ajustes:
            return
        self._actualizar_etiqueta_auto()
        self._guardar_ajustes()

    def _actualizar_etiqueta_auto(self):
        if not hasattr(self, "etiqueta_auto"):
            return
        if not self.var_auto.get():
            self.etiqueta_auto.configure(
                text="One photo from the watched folder, on the days you "
                "pick."
            )
            return
        proxima = self._proxima_auto()
        if proxima is None:
            texto = "Choose at least one day."
        else:
            texto = "Next auto post: " + proxima.strftime("%a %d %b, %H:%M")
        self.etiqueta_auto.configure(text=texto)

    def _revisar_auto(self):
        """Cada medio minuto mira si toca publicar solo."""
        try:
            self._auto_intentar()
        except Exception as error:  # noqa: BLE001 - no corta el reloj
            self.escribir(f"Auto post: {mensaje_claro(error)}")
        finally:
            self._actualizar_etiqueta_auto()
            self._id_auto = self.raiz.after(30000, self._revisar_auto)

    def _auto_intentar(self, ahora=None):
        """Publica una foto si hoy toca y ya llego la hora."""
        if not self.var_auto.get() or self.ocupado or self.cliente is None:
            return
        if self._ventana_revision is not None:
            return
        dias = self._dias_auto()
        ahora = ahora or datetime.now()
        if ahora.weekday() not in dias:
            return
        fecha = ahora.strftime("%Y-%m-%d")
        if self._auto_hecho == fecha:
            return
        momento = self._momento_auto(ahora.date())
        if ahora < momento:
            return
        if ahora >= momento + timedelta(minutes=60):
            # La hora de hoy ya paso: no se publica a deshoras.
            self._auto_cerrar_dia(fecha)
            return
        if self.var_firma.get() and not self.entrada_firma.get().strip():
            self.escribir(
                "Auto post: the signature is on but its text is empty."
            )
            self._auto_cerrar_dia(fecha)
            return
        carpeta = self.var_carpeta.get()
        if not carpeta or not Path(carpeta).is_dir():
            self._auto_avisar("carpeta", "Auto post: choose a folder first.")
            return
        ruta = self._proxima_foto_auto(carpeta)
        if not ruta:
            self._auto_avisar(
                fecha,
                "Auto post: there is no new photo in the watched folder.",
            )
            return
        self._auto_cerrar_dia(fecha)
        self._auto_publicar(ruta)

    def _auto_avisar(self, clave, texto):
        """Anota un aviso del auto post una sola vez por clave."""
        if self._auto_aviso != clave:
            self._auto_aviso = clave
            self.escribir(texto)

    def _auto_cerrar_dia(self, fecha):
        """Marca el dia como hecho, para no publicar dos veces."""
        self._auto_hecho = fecha
        self._guardar_ajustes()

    def _proxima_foto_auto(self, carpeta):
        """La primera foto de la carpeta que todavia no se publico."""
        for ruta in self._fotos_de_carpeta(carpeta, self.var_subcarpetas.get()):
            if self._clave_ruta(ruta) in self.publicadas:
                continue
            huella = self._huella_de(ruta)
            if huella and huella in self.huellas:
                continue
            return ruta
        return ""

    def _texto_auto(self, ruta):
        """El texto de la foto automatica: los ajustes del panel."""
        if self.var_texto_ia.get():
            texto = self.textos_fotos.get(ruta) or self.texto_comun
        else:
            texto = self._texto()
        if self.var_camara.get():
            datos = datos_camara(ruta, self.var_gps.get())
            if datos and datos not in texto:
                texto = f"{texto}\n\n{datos}".strip()
        if self.var_hashtags.get() and texto:
            ya = {
                etiqueta.lower()
                for etiqueta in re.findall(r"#[^\s#]+", texto)
            }
            nuevas = [
                etiqueta for etiqueta in self._lista_hashtags()
                if etiqueta.lower() not in ya
            ][:max(0, MAX_HASHTAGS - len(ya))]
            while nuevas and len(texto + "\n\n" + " ".join(nuevas)) > MAX_TEXTO:
                nuevas.pop()
            if nuevas:
                texto = texto + "\n\n" + " ".join(nuevas)
                self._avanzar_turno()
                self._guardar_ajustes()
        return texto.strip()[:MAX_TEXTO]

    def _auto_publicar(self, ruta):
        """Publica la foto sin pasar por la ventana de revision."""
        texto = self._texto_auto(ruta)
        destino = self.var_destino.get()
        borde = self.var_borde.get()
        firma = self.entrada_firma.get().strip() if self.var_firma.get() else ""
        self.escribir(f"Auto post: {Path(ruta).name}")
        self.estado("Auto post: publishing...", "#555")
        self._auto_fallido = ""
        self._motivo_auto = ""
        self._actualizar_barra_fallos()
        self._enviar(
            destino, [ruta], texto, borde, firma, self._posicion(),
            self._estilo_firma(), self._leer_pausa(), auto=True,
        )

    # --------------------------------------------------------------- bandeja
    def _cambiar_tray(self):
        """Guarda la casilla de la bandeja."""
        self._guardar_ajustes()
        if not self.var_tray.get():
            self._detener_tray()

    def _imagen_tray(self):
        """El icono de la app para la bandeja, en cuadrado y transparente."""
        try:
            with Image.open(ruta_icono()) as original:
                icono = original.convert("RGBA")
        except (OSError, UnidentifiedImageError):
            return None
        lado = max(icono.size)
        fondo = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
        fondo.paste(icono, ((lado - icono.width) // 2,
                            (lado - icono.height) // 2))
        return fondo.resize((64, 64), Image.Resampling.LANCZOS)

    def _iniciar_tray(self):
        """Pone el icono junto al reloj."""
        if pystray is None or self._icono_tray is not None:
            return
        imagen = self._imagen_tray()
        if imagen is None:
            return
        menu = pystray.Menu(
            pystray.MenuItem(
                "Open SnaplyAI",
                lambda *_: self.cola.put(("tray", "abrir")),
                default=True,
            ),
            pystray.MenuItem(
                "Exit", lambda *_: self.cola.put(("tray", "salir"))
            ),
        )
        self._icono_tray = pystray.Icon(
            "SnaplyAI", imagen, f"SnaplyAI {VERSION}", menu
        )
        self._icono_tray.run_detached()

    def _detener_tray(self):
        """Quita el icono de la bandeja."""
        icono = self._icono_tray
        self._icono_tray = None
        if icono is not None:
            try:
                icono.stop()
            except Exception:  # noqa: BLE001 - la bandeja no rompe el cierre
                pass

    def _a_tray(self):
        """Esconde la ventana y deja la app corriendo en la bandeja."""
        self._iniciar_tray()
        if self._icono_tray is None:
            # Sin icono no habría forma de volver a la ventana.
            self.escribir(
                "The tray icon could not be added. The window stays open."
            )
            return
        self._guardar_ajustes()
        self.raiz.withdraw()
        self.escribir(
            "SnaplyAI keeps running in the tray, next to the clock. "
            "Open it from the icon or close it from its menu."
        )
        try:
            self._icono_tray.notify(
                "Still running here. Auto post keeps working.", "SnaplyAI"
            )
        except Exception:  # noqa: BLE001 - el aviso es opcional
            pass

    def _mostrar_ventana(self):
        """Muestra la ventana otra vez, aunque esté minimizada o en la bandeja."""
        self._detener_tray()
        try:
            self.raiz.deiconify()
            self.raiz.state("normal")
            self.raiz.lift()
            self.raiz.attributes("-topmost", True)
            self.raiz.after(
                300, lambda: self.raiz.attributes("-topmost", False)
            )
            self.raiz.focus_force()
        except tk.TclError:
            pass

    def _salir_desde_tray(self):
        """Cierra la app desde el menu de la bandeja."""
        self.raiz.deiconify()
        self._saliendo = True
        try:
            self._cerrar()
        finally:
            self._saliendo = False

    def _al_minimizar(self, evento=None):
        """Si la opcion esta puesta, minimizar manda la app a la bandeja."""
        if evento is not None and evento.widget is not self.raiz:
            return
        if not self.var_tray.get() or pystray is None or self._saliendo:
            return
        try:
            if self.raiz.state() == "iconic":
                self._a_tray()
        except tk.TclError:
            pass

    def _mostrar_posts(self):
        if not hasattr(self, "etiqueta_posts"):
            return
        self.etiqueta_posts.configure(
            text=f"Today: {self.posts_dia} / {self.tope_dia} posts",
            fg=AVISO if self.posts_dia >= self.tope_dia else TEXTO_SUAVE,
        )
        if hasattr(self, "boton_borrar"):
            libre = not self.ocupado and self.ultimo_post is not None
            self.boton_borrar.configure(state="normal" if libre else "disabled")

    def _campo_de_texto(self):
        """True si el foco está en una caja donde se escribe."""
        try:
            foco = self.raiz.focus_get()
        except (KeyError, tk.TclError):
            return False
        return isinstance(
            foco, (tk.Text, tk.Entry, ttk.Entry, ttk.Spinbox, ttk.Combobox)
        )

    def _atajo_quitar(self, _evento=None):
        if self._campo_de_texto():
            return None
        self.quitar_foto()
        return "break"

    def estado(self, texto, color="#333"):
        tonos = {
            "#333": TEXTO, "#555": TEXTO_SUAVE, "#2a7": EXITO,
            "#a33": ERROR, "#a55": AVISO,
        }
        self.etiqueta_estado.configure(text=texto, fg=tonos.get(color, color or TEXTO_SUAVE))

    def _cargar_usuario_guardado(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if USER_FILE.exists():
            try:
                usuario = USER_FILE.read_text(encoding="utf-8").strip()
            except OSError:
                usuario = ""
            if usuario:
                self.entrada_usuario.insert(0, usuario)
            else:
                PASSWORD_FILE.unlink(missing_ok=True)
        if self.entrada_usuario.get().strip() and PASSWORD_FILE.exists():
            try:
                clave = descifrar_clave(PASSWORD_FILE.read_bytes())
            except OSError:
                clave = ""
            if clave:
                self.entrada_clave.insert(0, clave)
                self.var_recordar_clave.set(True)
            else:
                PASSWORD_FILE.unlink(missing_ok=True)


    def _cargar_ajustes(self):
        if not AJUSTES_FILE.exists():
            return
        try:
            ajustes = json.loads(AJUSTES_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        self._cargando_ajustes = True
        self.var_borde.set(bool(ajustes.get("borde_blanco", True)))
        self.var_firma.set(bool(ajustes.get("firma_activa", False)))
        posicion = str(ajustes.get("posicion", "Bottom right"))
        posicion = POSICIONES_VIEJAS.get(posicion, posicion)
        if posicion in POSICIONES:
            self.var_posicion.set(posicion)
        firma = str(ajustes.get("firma", ""))
        if firma:
            self.entrada_firma.insert(0, firma)
        letra = str(ajustes.get("firma_letra", "Segoe UI"))
        if letra in FUENTES_DISPONIBLES:
            self.var_letra.set(letra)
        self.var_hashtags.set(bool(ajustes.get("hashtags", False)))
        self.var_camara.set(bool(ajustes.get("camara", False)))
        self.var_gps.set(bool(ajustes.get("gps", False)))
        self._estado_gps()
        self.var_texto_ia.set(bool(ajustes.get("texto_ia", False)))
        try:
            tope = int(ajustes.get("max_posts_dia", MAX_POSTS_DIA))
        except (TypeError, ValueError):
            tope = MAX_POSTS_DIA
        self.tope_dia = max(1, min(60, tope))
        self.var_tope.set(str(self.tope_dia))
        guardadas = ajustes.get("hashtags_lista")
        if isinstance(guardadas, list):
            lista = limpiar_lista("\n".join(str(x) for x in guardadas))
            if lista:
                self.hashtags = lista
        self.nombre_hashtag = str(ajustes.get("hashtags_nombre", ""))
        try:
            self.hashtags_por_post = max(
                1, min(MAX_HASHTAGS, int(ajustes.get("hashtags_por_post", 15)))
            )
        except (TypeError, ValueError):
            self.hashtags_por_post = 15
        try:
            self.hashtags_turno = max(0, int(ajustes.get("hashtags_turno", 0)))
        except (TypeError, ValueError):
            self.hashtags_turno = 0
        motor = motor_caption()
        if motor is not None:
            try:
                self._poner_controles_ia(motor["cargar"]())
            except Exception:  # noqa: BLE001 - quedan los de reserva
                pass
        try:
            guardada = float(ajustes.get("firma_opacidad", 0.85))
            self.var_opacidad.set(min(max(guardada, 0.2), 1.0))
        except (TypeError, ValueError):
            pass
        self._cambiar_opacidad()
        try:
            self.var_pausa.set(max(1, min(60, int(ajustes.get("pausa_minutos", 5)))))
        except (TypeError, ValueError):
            pass
        unidad = str(ajustes.get("pausa_unidad", "minute(s)"))
        if unidad in UNIDADES_PAUSA:
            self.var_pausa_unidad.set(unidad)
        try:
            hora = int(ajustes.get("pausa_hora", 10))
        except (TypeError, ValueError):
            hora = 10
        self.var_pausa_hora.set(str(max(0, min(23, hora))))
        destino = ajustes.get("destino", "feed")
        if destino in ("feed", "separadas", "historia"):
            self.var_destino.set(destino)
        self.var_reintentar.set(bool(ajustes.get("reintentar", True)))
        self.var_vigilar.set(bool(ajustes.get("vigilar", False)))
        self.var_subcarpetas.set(bool(ajustes.get("subcarpetas", False)))
        self.var_carpeta.set(str(ajustes.get("carpeta", "")))
        self._mostrar_carpeta()
        self._aplicar_ventana(ajustes.get("ventana", ""))
        if ajustes.get("maximizada"):
            try:
                self.raiz.state("zoomed")
            except tk.TclError:
                pass
        self.var_auto.set(bool(ajustes.get("auto_post", False)))
        try:
            hora = int(ajustes.get("auto_hora", 10))
        except (TypeError, ValueError):
            hora = 10
        self.var_auto_hora.set(str(max(0, min(23, hora))))
        dias = ajustes.get("auto_dias", [])
        if not isinstance(dias, list):
            dias = []
        elegidos = {int(d) for d in dias if isinstance(d, (int, float))}
        for indice, clave in enumerate(DIAS_AUTO):
            self.var_auto_dias[clave].set(indice in elegidos)
        self._auto_hecho = str(ajustes.get("auto_hecho", ""))
        self.var_tray.set(bool(ajustes.get("tray", False)))
        self._auto_fallido = str(ajustes.get("auto_fallido", "") or "")
        self._motivo_auto = str(ajustes.get("motivo_auto", "") or "")
        if self._auto_fallido and not Path(self._auto_fallido).is_file():
            self._auto_fallido = ""
            self._motivo_auto = ""
        self._cargando_ajustes = False
        self._actualizar_destino()
        self._actualizar_etiqueta_auto()
        self._actualizar_barra_fallos()

    def _recordar_ventana(self, evento=None):
        """Anota el tamaño y la posición cuando la ventana no está maximizada."""
        if evento is not None and evento.widget is not self.raiz:
            return
        try:
            if self.raiz.state() != "normal":
                return
            if self.raiz.winfo_width() < 300 or self.raiz.winfo_height() < 300:
                return
            self._ventana_normal = self.raiz.geometry()
        except tk.TclError:
            pass

    def _ventana_actual(self):
        """Tamaño y posición para guardar; nunca un valor de ventana escondida."""
        try:
            if (self.raiz.state() == "normal"
                    and self.raiz.winfo_width() >= 300
                    and self.raiz.winfo_height() >= 300):
                return self.raiz.geometry()
        except tk.TclError:
            pass
        return self._ventana_normal

    def _aplicar_ventana(self, texto):
        """Devuelve la ventana a su tamaño y posición guardados, si se puede."""
        if not isinstance(texto, str):
            return
        partes = re.match(r"^(\d+)x(\d+)\+(-?\d+)\+(-?\d+)$", texto.strip())
        if not partes:
            return

        ancho, alto, x, y = (int(valor) for valor in partes.groups())
        ancho_min, alto_min = self.raiz.minsize()
        if ancho < ancho_min or alto < alto_min:
            # Un tamaño imposible (por ejemplo 1x1): queda el tamaño normal.
            return
        pantalla_ancho = self.raiz.winfo_screenwidth()
        pantalla_alto = self.raiz.winfo_screenheight()

        # Si la ventana quedaría fuera de la pantalla, se centra.
        if (x < 0 or y < 0 or x + 200 > pantalla_ancho
                or y + 100 > pantalla_alto
                or x + ancho > pantalla_ancho + 2
                or y + alto > pantalla_alto + 30):
            x = max(0, (pantalla_ancho - ancho) // 2)
            y = max(0, (pantalla_alto - alto) // 3)

        ancho = min(ancho, pantalla_ancho)
        alto = min(alto, pantalla_alto)
        self.raiz.geometry(f"{ancho}x{alto}+{x}+{y}")
        self._ventana_normal = f"{ancho}x{alto}+{x}+{y}"

    def _olvidar_clave_si_toca(self, *_args):
        """Borra la contraseña guardada si quitas las casillas."""
        if self.var_recordar.get() and self.var_recordar_clave.get():
            return
        try:
            PASSWORD_FILE.unlink(missing_ok=True)
        except OSError:
            pass

    def _guardar_clave(self, clave):
        """Guarda la contraseña cifrada para la cuenta de Windows."""
        datos = cifrar_clave(clave)
        if not datos:
            self._avisar("log", "Windows could not save the password. It is not kept.")
            return
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            PASSWORD_FILE.write_bytes(datos)
            self._avisar("log", "Password saved for this Windows user.")
        except OSError:
            self._avisar("log", "The password file could not be written.")

    def _guardar_ajustes(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        ajustes = {
            "borde_blanco": self.var_borde.get(),
            "firma_activa": self.var_firma.get(),
            "firma": self.entrada_firma.get().strip(),
            "posicion": self.var_posicion.get(),
            "firma_letra": self.var_letra.get(),
            "firma_opacidad": round(self._estilo_firma()["opacidad"], 2),
            "pausa_minutos": self._minutos_pausa(),
            "pausa_unidad": self.var_pausa_unidad.get(),
            "pausa_hora": self._hora_pausa(),
            "destino": self.var_destino.get(),
            "reintentar": self.var_reintentar.get(),
            "vigilar": self.var_vigilar.get(),
            "hashtags": self.var_hashtags.get(),
            "camara": self.var_camara.get(),
            "gps": self.var_gps.get(),
            "texto_ia": self.var_texto_ia.get(),
            "max_posts_dia": self._tope_caja(),
            "hashtags_lista": list(self.hashtags),
            "hashtags_nombre": self.nombre_hashtag,
            "hashtags_por_post": self.hashtags_por_post,
            "hashtags_turno": self.hashtags_turno,
            "subcarpetas": self.var_subcarpetas.get(),
            "carpeta": self.var_carpeta.get(),
            "auto_post": self.var_auto.get(),
            "auto_hora": self._hora_auto(),
            "auto_dias": [
                indice for indice, clave in enumerate(DIAS_AUTO)
                if self.var_auto_dias[clave].get()
            ],
            "auto_hecho": self._auto_hecho,
            "auto_fallido": self._auto_fallido,
            "motivo_auto": self._motivo_auto,
            "tray": self.var_tray.get(),
            "ventana": self._ventana_actual(),
            "maximizada": self.raiz.state() == "zoomed"
            if self.raiz.winfo_exists() else False,
        }
        try:
            AJUSTES_FILE.write_text(
                json.dumps(ajustes, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except OSError:
            pass

    def _guardar_borrador(self):
        """Guarda el texto y las fotos para seguir la próxima vez."""
        borrador = {
            "texto": self._texto_del_post(),
            "fotos": list(self.fotos),
            "textos_fotos": dict(self.textos_fotos),
            "transformaciones": {
                ruta: dict(datos)
                for ruta, datos in self.transformaciones.items()
            },
        }
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            BORRADOR_FILE.write_text(
                json.dumps(borrador, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass

    def _cargar_borrador(self):
        """Devuelve a la ventana el texto y las fotos de la última vez."""
        try:
            borrador = json.loads(BORRADOR_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        fotos = [str(ruta) for ruta in borrador.get("fotos", [])
                 if Path(str(ruta)).is_file()]
        if fotos:
            self._agregar_rutas(fotos, fijar_carpeta=False)
        textos = borrador.get("textos_fotos", {})
        self.textos_fotos = {
            ruta: str(textos[ruta]) for ruta in self.fotos if textos.get(ruta)
        }
        giros = borrador.get("transformaciones", {})
        if isinstance(giros, dict):
            for ruta in self.fotos:
                datos = giros.get(ruta)
                if isinstance(datos, dict):
                    self.transformaciones[ruta] = {
                        "giro": int(datos.get("giro", 0)) % 360,
                        "voltear": bool(datos.get("voltear", False)),
                    }
        texto = str(borrador.get("texto", "")).strip()
        if texto:
            self._poner_texto(texto)
        if self.var_texto_ia.get() and self.fotos:
            self._foto_texto = ""
            self._mostrar_texto_foto(self.fotos[0])
        if fotos or texto:
            self.escribir(
                f"Draft from last time: {len(fotos)} photo(s) and the text."
            )

    def _confirmar_cierre(self):
        """Pregunta antes de cerrar si el lote todavía va o espera."""
        texto = (
            "The app is still working: a post, the connection or a pause of "
            "the batch is in progress.\n\nIf you close it now, the work stops. "
            "The photos that are left are not posted."
        )
        if self.fotos:
            texto += (
                f"\n\n{len(self.fotos)} photo(s) are still in the list. They "
                "stay in the draft for the next time."
            )
        texto += "\n\nClose the app completely and stop the work?"
        return messagebox.askyesno("Close", texto, parent=self.raiz)

    def _preguntar_cierre(self):
        """Al apretar la X: cerrar del todo o dejar la app en la bandeja."""
        if pystray is None:
            return "cerrar"
        ventana = tk.Toplevel(self.raiz)
        ventana.title("Close SnaplyAI")
        ventana.configure(bg=FONDO)
        ventana.transient(self.raiz)
        ventana.resizable(False, False)
        marco = tk.Frame(ventana, bg=TARJETA, padx=20, pady=16)
        marco.pack(padx=14, pady=14)
        tk.Label(marco, text="Close SnaplyAI?", bg=TARJETA, fg=TEXTO,
                 font=(FUENTE, 12, "bold")).pack(anchor="w")
        tk.Label(
            marco,
            text=("Keep it running in the background, in the tray next to the "
                  "clock: the auto post and the folder watch go on.\n\n"
                  "Or close it completely: nothing posts until you open "
                  "it again."),
            bg=TARJETA, fg=TEXTO_SUAVE, font=(FUENTE, 9), justify="left",
            wraplength=440,
        ).pack(anchor="w", pady=(8, 14))
        botones = tk.Frame(marco, bg=TARJETA)
        botones.pack(fill="x")
        resultado = {"valor": "cancelar"}

        def elegir(valor):
            resultado["valor"] = valor
            ventana.destroy()

        for texto_boton, valor, estilo_boton in (
            ("Keep running in the background", "tray", "Acento.TButton"),
            ("Close completely", "cerrar", "TButton"),
            ("Cancel", "cancelar", "TButton"),
        ):
            ttk.Button(
                botones, text=texto_boton, style=estilo_boton,
                command=lambda v=valor: elegir(v),
            ).pack(side="left", padx=(0, 8))
        ventana.protocol("WM_DELETE_WINDOW", lambda: elegir("cancelar"))
        barra_titulo_oscuro(ventana)
        try:
            ventana.grab_set()
        except tk.TclError:
            pass
        self.raiz.wait_window(ventana)
        return resultado["valor"]

    def _cerrar(self):
        if not self._saliendo:
            eleccion = self._preguntar_cierre()
            if eleccion == "cancelar":
                return
            if eleccion == "tray":
                self._a_tray()
                return
        if self.ocupado:
            if not self._confirmar_cierre():
                return
            self.detener.set()
        self._detener_tray()
        self._guardar_ajustes()
        self._guardar_borrador()
        self._auto_ia_cola.put(None)
        for identificador in (getattr(self, "_id_cola", None),
                              getattr(self, "_id_carpeta", None),
                              getattr(self, "_id_auto", None)):
            if identificador:
                try:
                    self.raiz.after_cancel(identificador)
                except tk.TclError:
                    pass
        self.raiz.destroy()

    def _posicion(self):
        return POSICIONES.get(self.var_posicion.get(), "abajo_derecha")

    def _estilo_firma(self):
        try:
            opacidad = float(self.var_opacidad.get())
        except (tk.TclError, ValueError):
            opacidad = 0.85
        return {
            "tamano": TAMANOS_FIRMA.get(self.var_tamano.get(), 1.0),
            "opacidad": min(max(opacidad, 0.2), 1.0),
            "letra": self.var_letra.get(),
        }

    def _cambiar_opacidad(self, _valor=None):
        try:
            opacidad = float(self.var_opacidad.get())
        except (tk.TclError, ValueError):
            opacidad = 0.85
        self.etiqueta_opacidad.configure(text=f"{int(round(opacidad * 100))}%")

    def _actualizar_destino(self):
        if not hasattr(self, "spin_pausa"):
            return
        destino = self.var_destino.get()
        if self._pausa_es_dias_ui():
            self.spin_pausa.configure(state="disabled")
            if not self.fila_pausa_hora.winfo_ismapped():
                self.fila_pausa_hora.pack(
                    fill="x", pady=(4, 0), before=self.casilla_reintentar
                )
        else:
            self.spin_pausa.configure(
                state="disabled" if destino == "historia" else "normal"
            )
            self.fila_pausa_hora.pack_forget()
        if destino == "separadas":
            self.estado(
                "Each photo is posted alone, with the pause you choose.", "#555"
            )
        elif destino == "feed":
            self.estado(
                "10 photos go in one carousel. More photos go in a new carousel.",
                "#555",
            )

    def _minutos_pausa(self):
        try:
            minutos = int(float(str(self.spin_pausa.get()).replace(",", ".")))
        except (ValueError, tk.TclError):
            minutos = 5
        return max(1, min(60, minutos))

    @staticmethod
    def _hora_de_caja(var):
        """Hora de 0 a 23 de una caja de texto; 10 si no se entiende."""
        try:
            hora = int(float(str(var.get()).replace(",", ".")))
        except (ValueError, tk.TclError):
            hora = 10
        return max(0, min(23, hora))

    def _hora_pausa(self):
        return self._hora_de_caja(self.var_pausa_hora)

    def _pausa_es_dias_ui(self):
        return self.var_pausa_unidad.get() == "day(s)"

    def _leer_pausa(self):
        """La pausa elegida en el panel, para el lote."""
        return {
            "unidad": "dias" if self._pausa_es_dias_ui() else "minutos",
            "valor": self._minutos_pausa(),
            "hora": self._hora_pausa(),
        }

    def _cambiar_pausa_unidad(self, _evento=None):
        if self._cargando_ajustes:
            return
        self._actualizar_destino()
        self._guardar_ajustes()

    @staticmethod
    def _pausa_es_dias(pausa):
        return isinstance(pausa, dict) and pausa.get("unidad") == "dias"

    @staticmethod
    def _segundos_hasta_dia(hora, ahora=None):
        """Segundos hasta el dia siguiente a la hora dada."""
        ahora = ahora or datetime.now()
        objetivo = (ahora + timedelta(days=1)).replace(
            hour=max(0, min(23, int(hora))), minute=0, second=0, microsecond=0
        )
        return max(1.0, (objetivo - ahora).total_seconds())

    def _segundos_pausa(self, pausa):
        if self._pausa_es_dias(pausa):
            return self._segundos_hasta_dia(pausa["hora"])
        return float(pausa["valor"]) * 60

    @staticmethod
    def _texto_restante(segundos):
        """Tiempo que falta en palabras: «45 second(s)», «20 minute(s)», «2 h 5 min»."""
        segundos = max(1, int(segundos))
        if segundos < 60:
            return f"{segundos} second(s)"
        minutos = segundos // 60
        if minutos < 120:
            return f"{minutos} minute(s)"
        horas, resto = divmod(minutos, 60)
        return f"{horas} h {resto} min"

    def detener_tanda(self):
        self.detener.set()
        self.escribir("Stopping the batch...")
        self.estado("Stopping the batch...", "#a55")

    def _contar_texto(self, _evento=None):
        cantidad = len(self.texto.get("1.0", "end-1c"))
        self.etiqueta_contador.configure(text=f"{cantidad} / {MAX_TEXTO}")
        if cantidad > MAX_TEXTO:
            self.etiqueta_contador.configure(fg=ERROR)
        else:
            self.etiqueta_contador.configure(fg=TEXTO_SUAVE)
        self._guardar_texto_caja()

    def _texto(self):
        return self.texto.get("1.0", "end-1c").strip()

    def _texto_del_post(self):
        """El texto de las fotos que no tienen uno propio."""
        if (self.var_texto_ia.get() and self.texto_comun
                and self._foto_texto in self.fotos):
            return self.texto_comun
        return self._texto()

    def _guardar_texto_de_foto(self):
        """Guarda en la foto elegida lo que se escribió en la caja."""
        if not self._foto_texto or self._cargando_texto:
            return
        if not self.texto.edit_modified():
            return
        texto = self._texto()
        if texto:
            self.textos_fotos[self._foto_texto] = texto
        else:
            self.textos_fotos.pop(self._foto_texto, None)

    def _guardar_texto_caja(self):
        """Lleva la caja a su dueño: la foto elegida o el texto común."""
        if self._cargando_texto:
            return
        if self._foto_texto not in self.fotos:
            self._foto_texto = ""
        if self.var_texto_ia.get() and self._foto_texto:
            self._guardar_texto_de_foto()
            return
        self.texto_comun = self._texto()

    def _mostrar_texto_foto(self, ruta, forzar=False):
        """Pone en la caja el texto de la foto elegida, si la opción está puesta."""
        if not self.var_texto_ia.get():
            self._foto_texto = ""
            return
        if self._foto_texto == ruta and not forzar:
            return
        if self._foto_texto != ruta:
            self._guardar_texto_caja()
        self._cargando_texto = True
        try:
            self._foto_texto = ruta
            self._poner_texto(self.textos_fotos.get(ruta) or self.texto_comun)
            self.texto.edit_modified(False)
        finally:
            self._cargando_texto = False

    # -------------------------------------------------------------- hashtags
    def _lista_hashtags(self):
        """Devuelve la parte de la lista que toca en este post.

        Cada post usa una parte distinta: la siguiente de la lista.
        """
        lista = self.hashtags
        if not lista:
            return []
        cantidad = self._cantidad_hashtags()
        if cantidad >= len(lista):
            return list(lista)
        inicio = self.hashtags_turno % len(lista)
        return [lista[(inicio + paso) % len(lista)] for paso in range(cantidad)]

    def _cantidad_hashtags(self):
        """Cuántos hashtags van en cada post, sin pasar del tamano de la lista."""
        if not self.hashtags:
            return 0
        cantidad = max(1, min(int(self.hashtags_por_post), MAX_HASHTAGS))
        return min(cantidad, len(self.hashtags))

    def _avanzar_turno(self):
        """Deja el turno en el siguiente hashtag de la lista."""
        if not self.hashtags:
            return
        self.hashtags_turno = (
            self.hashtags_turno + self._cantidad_hashtags()
        ) % len(self.hashtags)

    def editar_hashtags(self):
        """Ventana para agregar, quitar y guardar los hashtags."""
        if self._ventana_hashtags is not None:
            try:
                if self._ventana_hashtags.winfo_exists():
                    self._ventana_hashtags.deiconify()
                    self._ventana_hashtags.lift()
                    self._ventana_hashtags.focus_force()
                    return
            except tk.TclError:
                pass

        ventana = tk.Toplevel(self.raiz)
        self._ventana_hashtags = ventana
        ventana.title("Edit photo hashtags")
        ventana.configure(bg=FONDO)
        ventana.transient(self.raiz)
        ventana.resizable(False, False)

        marco = tk.Frame(ventana, bg=TARJETA, padx=20, pady=16)
        marco.pack(padx=14, pady=14, fill="both", expand=True)
        tk.Label(marco, text="EDIT PHOTO HASHTAGS", bg=TARJETA, fg=CIAN,
                 font=(FUENTE, 8, "bold")).grid(
            row=0, column=0, sticky="w"
        )
        self._linea_degradada(marco).grid(
            row=1, column=0, sticky="ew", pady=(6, 12)
        )

        fila = tk.Frame(marco, bg=TARJETA)
        fila.grid(row=2, column=0, sticky="ew")
        tk.Label(fila, text="Your photographer tag", bg=TARJETA,
                 fg=TEXTO_SUAVE, font=(FUENTE, 9)).pack(side="left")
        var_nombre = tk.StringVar(value=self.nombre_hashtag)
        entrada = ttk.Entry(fila, textvariable=var_nombre, width=20)
        entrada.pack(side="left", padx=(8, 8))
        boton_nombre = ttk.Button(fila, text="Add to the list")
        boton_nombre.pack(side="left")

        fila_cantidad = tk.Frame(marco, bg=TARJETA)
        fila_cantidad.grid(row=3, column=0, sticky="w", pady=(10, 0))
        tk.Label(fila_cantidad, text="Hashtags in each post", bg=TARJETA,
                 fg=TEXTO_SUAVE, font=(FUENTE, 9)).pack(side="left")
        var_por_post = tk.StringVar(value=str(self.hashtags_por_post))
        ttk.Spinbox(
            fila_cantidad, from_=1, to=MAX_HASHTAGS, width=4,
            textvariable=var_por_post, style="Pausa.TSpinbox",
        ).pack(side="left", padx=(10, 10))
        etiqueta_por_post = tk.Label(fila_cantidad, text="", bg=TARJETA,
                                     fg=TEXTO_SUAVE, font=(FUENTE, 8))
        etiqueta_por_post.pack(side="left")

        aviso = tk.Label(marco, text="", bg=TARJETA, fg=TEXTO_SUAVE,
                         font=(FUENTE, 8), anchor="w", wraplength=430,
                         justify="left")
        aviso.grid(row=4, column=0, sticky="w", pady=(6, 8))

        area = ScrolledText(
            marco, height=16, width=44, wrap="word", bg=TARJETA_ALT, fg=TEXTO,
            relief="flat", bd=0, font=(FUENTE, 10), padx=8, pady=6,
        )
        area.grid(row=5, column=0, sticky="nsew")
        area.insert("1.0", "\n".join(self.hashtags) + "\n")
        contador = tk.Label(marco, text="", bg=TARJETA, fg=TEXTO_SUAVE,
                            font=(FUENTE, 8), anchor="w")
        contador.grid(row=6, column=0, sticky="w", pady=(6, 0))

        def contar(_evento=None):
            total = len(limpiar_lista(area.get("1.0", "end")))
            contador.configure(
                text=(
                    f"{total} hashtag(s). You can add, change and delete them. "
                    f"The app uses {MAX_HASHTAGS} at most and does not repeat one."
                )
            )
            etiqueta_por_post.configure(
                text=f"of the {total} in the list. Each post uses the next ones."
            )

        area.bind("<KeyRelease>", contar)
        area.bind("<<Paste>>", lambda _e: ventana.after(60, contar))
        contar()

        def agregar_nombre():
            etiqueta = limpiar_etiqueta(var_nombre.get())
            if len(etiqueta) < 3:
                aviso.configure(text="Type your name, for example: ana garcia")
                return
            actuales = limpiar_lista(area.get("1.0", "end"))
            if etiqueta.lower() in (e.lower() for e in actuales):
                aviso.configure(text=f"{etiqueta} is already in the list.")
                return
            if area.get("1.0", "end").strip():
                if not area.get("1.0", "end").endswith("\n"):
                    area.insert("end", "\n")
            area.insert("end", etiqueta + "\n")
            area.see("end")
            contar()
            aviso.configure(text=f"{etiqueta} added at the end of the list.")

        boton_nombre.configure(command=agregar_nombre)
        entrada.bind("<Return>", lambda _e: agregar_nombre())

        def restaurar():
            area.delete("1.0", "end")
            area.insert("1.0", "\n".join(HASHTAGS_FOTOGRAFIA) + "\n")
            contar()
            aviso.configure(text="The default list is back. Press «Save» to keep it.")

        def guardar():
            lista = limpiar_lista(area.get("1.0", "end"))
            if not lista:
                aviso.configure(
                    text="The list is empty. Write at least one hashtag."
                )
                return
            try:
                cuantos = int(float(var_por_post.get().replace(",", ".")))
            except (ValueError, tk.TclError):
                cuantos = self.hashtags_por_post
            self.hashtags = lista
            self.hashtags_por_post = max(1, min(MAX_HASHTAGS, cuantos))
            self.hashtags_turno = self.hashtags_turno % len(lista)
            self.nombre_hashtag = limpiar_etiqueta(var_nombre.get())
            self._guardar_ajustes()
            if self.var_hashtags.get():
                self._quitar_hashtags()
                self._agregar_hashtags()
            self.escribir(f"Photo hashtags saved: {len(lista)}.")
            self.estado("Hashtag list saved.", "#2a7")
            ventana.destroy()
            self._ventana_hashtags = None

        def cerrar():
            ventana.destroy()
            self._ventana_hashtags = None

        botones = tk.Frame(marco, bg=TARJETA)
        botones.grid(row=7, column=0, sticky="e", pady=(12, 0))
        ttk.Button(botones, text="Save", command=guardar,
                   style="Acento.TButton").pack(side="right")
        ttk.Button(botones, text="Cancel", command=cerrar).pack(
            side="right", padx=(0, 8)
        )
        ttk.Button(botones, text="Restore defaults", command=restaurar).pack(
            side="left"
        )
        ventana.protocol("WM_DELETE_WINDOW", cerrar)
        barra_titulo_oscuro(ventana)

    def _poner_texto(self, texto):
        self.texto.delete("1.0", "end")
        self.texto.insert("1.0", texto)
        self._contar_texto()

    def poner_hashtags(self):
        """Pone o quita la lista de hashtags de fotografía en el texto."""
        if self.var_hashtags.get():
            self._agregar_hashtags()
        else:
            self._quitar_hashtags()

    def _agregar_hashtags(self):
        """Agrega la lista de hashtags al final del texto, sin repetir."""
        base = self._texto()
        if not base:
            self.escribir(
                "The photo hashtags go at the end when you press «Publish»."
            )
            return 0
        ya = {etiqueta.lower() for etiqueta in re.findall(r"#[^\s#]+", base)}
        nuevas = [e for e in self._lista_hashtags() if e.lower() not in ya]
        if len(ya) >= MAX_HASHTAGS or not nuevas:
            return 0
        nuevas = nuevas[:MAX_HASHTAGS - len(ya)]
        while nuevas and len(base + "\n\n" + " ".join(nuevas)) > MAX_TEXTO:
            nuevas.pop()
        if not nuevas:
            self.escribir("The text has no room for the photo hashtags.")
            return 0
        self.hashtags_puestos = nuevas
        self._poner_texto(base + "\n\n" + " ".join(nuevas))
        self._avanzar_turno()
        total = len(self.hashtags)
        self.escribir(
            f"{len(nuevas)} of {total} photo hashtags added. The next post "
            "uses the next ones."
        )
        return len(nuevas)

    def _quitar_hashtags(self):
        """Quita del texto los hashtags que puso la app."""
        if not self.hashtags_puestos:
            return
        texto = self._texto()
        for etiqueta in self.hashtags_puestos:
            texto = re.sub(
                r"(?<!\w)" + re.escape(etiqueta) + r"(?!\w)", "", texto
            )
        texto = re.sub(r"[ \t]+\n", "\n", texto)
        texto = re.sub(r"\n{3,}", "\n\n", texto).strip()
        self.hashtags_puestos = []
        self._poner_texto(texto)
        self.escribir("Photo hashtags removed from the text.")

    def _estado_gps(self):
        """La casilla del GPS solo se puede usar con la de cámara."""
        self.casilla_gps.configure(
            state="normal" if self.var_camara.get() else "disabled"
        )

    def poner_camara(self):
        """Pone o quita los datos de la cámara en el texto."""
        self._estado_gps()
        if self.var_camara.get():
            self._agregar_camara()
        else:
            self._quitar_camara()

    def _agregar_camara(self, ruta=None):
        """Agrega la línea de la cámara de la foto elegida, una sola vez."""
        ruta = ruta or self.foto_caption()
        if not ruta:
            self.escribir("Add a photo first.")
            self.camara_puesta = ""
            return
        datos = datos_camara(ruta, self.var_gps.get())
        if not datos:
            self._quitar_camara(sin_aviso=True)
            self.escribir(f"No camera data in {Path(ruta).name}.")
            return
        if datos == self.camara_puesta:
            return
        self._quitar_camara(sin_aviso=True)
        base = self._texto()
        nuevo = f"{base}\n\n{datos}".strip() if base else datos
        if len(nuevo) > MAX_TEXTO:
            self.escribir("The text has no room for the camera info.")
            return
        self.camara_puesta = datos
        self._poner_texto(nuevo)
        self.escribir(f"Camera info added: {datos}")

    def _quitar_camara(self, sin_aviso=False):
        """Saca del texto la línea que puso la app."""
        if not self.camara_puesta:
            return
        texto = self._texto().replace("\n\n" + self.camara_puesta, "")
        texto = texto.replace(self.camara_puesta, "")
        texto = re.sub(r"\n{3,}", "\n\n", texto).strip()
        self.camara_puesta = ""
        self._poner_texto(texto)
        if not sin_aviso:
            self.escribir("Camera info removed from the text.")

    # --------------------------------------------------------------- SnaplyAI
    def foto_caption(self):
        """La foto elegida en la lista, o la primera, o ""."""
        if not self.fotos:
            return ""
        seleccion = self.lista.curselection()
        return self.fotos[seleccion[0]] if seleccion else self.fotos[0]

    def abrir_caption(self):
        """Ventana de SnaplyAI: los textos y los ajustes del motor."""
        self._leer_ia()
        import caption_window

        caption_window.abrir_ventana(self)

    def _poner_controles_ia(self, ajustes):
        """Pasa los ajustes del motor a los controles de la ventana."""
        for variable, mapa, valor in (
            (self.var_motor_caption, MOTORES_CAPTION, ajustes.engine),
            (self.var_idioma_caption, IDIOMAS_CAPTION, ajustes.language),
            (self.var_tono_caption, TONOS_CAPTION, ajustes.tone),
        ):
            for etiqueta, codigo in mapa.items():
                if codigo == valor:
                    variable.set(etiqueta)
                    break
        self.var_cantidades_ia.set(str(ajustes.caption_count))
        self.var_etiquetas_ia.set(str(ajustes.hashtag_count))

    def _leer_ia(self):
        """Guarda los controles de IA y devuelve el motor con sus ajustes."""
        motor = motor_caption()
        if motor is None:
            return None
        ajustes = motor["cargar"]()
        ajustes.engine = MOTORES_CAPTION.get(self.var_motor_caption.get(), "auto")
        ajustes.language = IDIOMAS_CAPTION.get(self.var_idioma_caption.get(), "en")
        ajustes.tone = TONOS_CAPTION.get(self.var_tono_caption.get(), "artistic")
        try:
            ajustes.caption_count = max(
                1, min(5, int(self.var_cantidades_ia.get()))
            )
        except (TypeError, ValueError):
            pass
        try:
            ajustes.hashtag_count = max(
                5, min(30, int(self.var_etiquetas_ia.get()))
            )
        except (TypeError, ValueError):
            pass
        motor["guardar"](ajustes)
        return motor, ajustes

    def _cambiar_texto_ia(self):
        """Dice qué hace la opción y pone el texto de la foto en la caja."""
        if self.var_texto_ia.get():
            self.escribir(
                "AI text for each photo: on. Each photo gets its own text, "
                "for «One photo per post»."
            )
            self.estado("AI text for each photo is on.", CIAN)
            ruta = self.foto_caption()
            self._foto_texto = ""
            if ruta:
                self._mostrar_texto_foto(ruta)
            self._auto_texto_pendiente()
        else:
            self._guardar_texto_de_foto()
            self._foto_texto = ""
            self._cargando_texto = True
            try:
                self._poner_texto(self.texto_comun)
                self.texto.edit_modified(False)
            finally:
                self._cargando_texto = False
            self.escribir(
                "AI text for each photo: off. The app uses the text of the "
                "main box."
            )

    def escribir_ia_lote(self):
        """Escribe el texto con IA de cada foto, una foto detrás de otra."""
        if self._ia_lote_hilo is not None and self._ia_lote_hilo.is_alive():
            self._ia_lote_parar.set()
            self.boton_ia_lote.configure(text="Stopping…", state="disabled")
            self.etiqueta_ia_lote.configure(text="Stopping after this photo.")
            return
        if not self.fotos:
            messagebox.showinfo("No photos", "Add photos first.")
            return
        motor_ajustes = self._leer_ia()
        if motor_ajustes is None:
            messagebox.showerror(
                "SnaplyAI",
                "The caption engine did not start. The folder «captionai» is "
                "missing or broken.",
            )
            return
        motor, ajustes = motor_ajustes
        servicio = motor["servicio"].CaptionService(
            ajustes, motor["HistoryStore"]()
        )
        fotos = list(self.fotos)
        self._ia_lote_parar.clear()
        self.var_texto_ia.set(True)
        self._guardar_ajustes()
        self.boton_ia_lote.configure(text="Stop AI text")
        self.etiqueta_ia_lote.configure(text="Writing. Keep the app open.")
        self.estado(f"AI text: 0 of {len(fotos)}.", "#555")
        self.escribir(
            f"SnaplyAI: writing the text of {len(fotos)} photo(s), one by one."
        )

        def trabajo():
            hechos = 0
            fallidas = 0
            primera = ""
            for numero, ruta in enumerate(fotos, start=1):
                if self._ia_lote_parar.is_set():
                    break
                self.cola.put((
                    "avance",
                    f"AI text {numero} of {len(fotos)}: {Path(ruta).name}",
                ))
                try:
                    generado = servicio.generate(ruta, save=True)
                    texto = generado.captions[0].strip() if generado.captions else ""
                    etiquetas = generado.hashtag_line.strip()
                    if texto and etiquetas:
                        texto = f"{texto}\n\n{etiquetas}"
                    texto = texto[:MAX_TEXTO]
                except Exception as error:  # noqa: BLE001 - se apunta en el registro
                    texto = ""
                    self.cola.put((
                        "log", f"SnaplyAI: {Path(ruta).name}: {error}",
                    ))
                if texto:
                    self.textos_fotos[ruta] = texto
                    hechos += 1
                    if not primera:
                        primera = texto
                else:
                    fallidas += 1
            self.cola.put(("ia_lote", (hechos, fallidas, len(fotos), primera)))

        self._ia_lote_hilo = threading.Thread(target=trabajo, daemon=True)
        self._ia_lote_hilo.start()

    def _auto_texto_pendiente(self):
        """Pide el texto con IA de las fotos que todavía no tienen uno."""
        if not self.var_texto_ia.get() or not self.fotos:
            return
        if self._ia_lote_hilo is not None and self._ia_lote_hilo.is_alive():
            return
        pendientes = [
            ruta for ruta in self.fotos
            if ruta not in self.textos_fotos
            and ruta not in self._auto_ia_pendientes
        ]
        if not pendientes or motor_caption() is None:
            return
        for ruta in pendientes:
            self._auto_ia_pendientes.add(ruta)
            self._auto_ia_cola.put(ruta)
        self._auto_texto_hilo_inicio()
        self.escribir(
            f"SnaplyAI: writing the text of {len(pendientes)} photo(s) "
            "in the background."
        )
        self.estado(f"AI text for {len(pendientes)} photo(s)...", "#555")

    def _auto_texto_hilo_inicio(self):
        """Arranca el hilo que escribe el texto de las fotos nuevas."""
        if self._auto_ia_hilo is not None and self._auto_ia_hilo.is_alive():
            return
        self._auto_ia_hilo = threading.Thread(
            target=self._auto_texto_trabajo, daemon=True
        )
        self._auto_ia_hilo.start()

    def _auto_texto_trabajo(self):
        """Escribe el texto de cada foto nueva, una detrás de otra."""
        motor = motor_caption()
        if motor is None:
            return
        try:
            servicio = motor["servicio"].CaptionService(
                motor["cargar"](), motor["HistoryStore"]()
            )
        except Exception:  # noqa: BLE001 - sin motor no hay texto automático
            return
        while True:
            ruta = self._auto_ia_cola.get()
            if ruta is None:
                return
            self._auto_ia_pendientes.discard(ruta)
            if ruta not in self.fotos:
                continue
            self.cola.put(("avance", f"AI text: {Path(ruta).name}"))
            try:
                servicio.update_settings(motor["cargar"]())
                generado = servicio.generate(ruta, save=True)
                texto = (
                    generado.captions[0].strip() if generado.captions else ""
                )
                etiquetas = generado.hashtag_line.strip()
                if texto and etiquetas:
                    texto = f"{texto}\n\n{etiquetas}"
                texto = texto[:MAX_TEXTO]
            except Exception as error:  # noqa: BLE001 - se apunta y sigue
                texto = ""
                self.cola.put(("log", f"SnaplyAI: {Path(ruta).name}: {error}"))
            if texto:
                self.textos_fotos[ruta] = texto
                self.cola.put(("auto_texto", ruta))
            else:
                self.cola.put(
                    ("log", f"SnaplyAI: no text for {Path(ruta).name}.")
                )
            if self._auto_ia_cola.empty():
                self.cola.put(("auto_fin", ""))

    # ---------------------------------------------------------------- ideas IA
    def _poner_ocupado(self, ocupado, mensaje=""):
        self.ocupado = ocupado
        if ocupado:
            self.boton_conectar.configure(state="disabled")
            self.boton_publicar.configure(state="disabled")
            self.boton_detener.configure(state="disabled")
            self.progreso.configure(mode="indeterminate")
            self.progreso.start(12)
            if mensaje:
                self.estado(mensaje, "#555")
        else:
            self.progreso.stop()
            self.progreso.configure(mode="determinate", value=0)
            self.boton_detener.configure(state="disabled")
            self.boton_conectar.configure(state="normal")
            conectado = self.cliente is not None
            self.boton_publicar.configure(state="normal" if conectado else "disabled")
        self._mostrar_posts()

    def _en_hilo(self, funcion):
        threading.Thread(target=self._ejecutar, args=(funcion,), daemon=True).start()

    def _ejecutar(self, funcion):
        try:
            funcion()
        except Detenido:
            self.cola.put(("log", "Stopped by you. The text and the photos stay in the window."))
            self.cola.put(("estado", "Stopped by you. You can publish again."))
        except TwoFactorRequired:
            self.cola.put(("log", "Instagram asked for the two-step verification code."))
            self.cola.put(("dos_pasos", None))
        except Exception as error:  # noqa: BLE001 - se informa al usuario
            self.cola.put(("log", "ERROR: " + mensaje_claro(error)))
            # El tipo del error ayuda a saber qué falló.
            self.cola.put((
                "log", f"DETAIL: {type(error).__name__}: {error}"
            ))
            self.cola.put(("error", mensaje_claro(error)))
            self.cola.put(("detalle", traceback.format_exc()))
        finally:
            self.cola.put(("libre", None))

    def _avisar(self, tipo, dato):
        self.cola.put((tipo, dato))

    # ----------------------------------------------------------------- fotos
    def _permitir_soltar(self, widget):
        """Acepta fotos arrastradas desde el Explorador de Windows."""
        if DND_FILES is None:
            return
        try:
            widget.drop_target_register(DND_FILES)
            widget.dnd_bind("<<Drop>>", self._soltar_fotos)
        except (tk.TclError, AttributeError):
            pass

    def _fotos_de_carpeta(self, carpeta, subcarpetas=False):
        """Devuelve las fotos de una carpeta, y de sus subcarpetas si pides."""
        encontradas = []
        try:
            raiz = Path(carpeta)
            rutas = raiz.rglob("*") if subcarpetas else raiz.iterdir()
            for ruta in sorted(rutas):
                if ruta.is_file() and ruta.suffix.lower() in SUFIJOS:
                    encontradas.append(str(ruta))
        except OSError:
            pass
        return encontradas

    def _fijar_carpeta(self, carpeta, vigilar=None):
        """Apunta la carpeta de fotos y actualiza la etiqueta."""
        carpeta = str(carpeta or "")
        if carpeta and self.var_carpeta.get() != carpeta:
            self.var_carpeta.set(carpeta)
            self._desde = time.time()
        if vigilar is not None:
            self.var_vigilar.set(bool(vigilar))
        self._mostrar_carpeta()

    @staticmethod
    def _rutas_de_texto(datos):
        """Separa las rutas que llegan al soltar.

        Explorer manda las rutas con llaves si tienen espacios, y sin
        llaves si no. No se puede usar splitlist: se come las barras \\.
        """
        datos = str(datos or "").strip()
        if not datos:
            return []
        partes = re.findall(r"\{([^}]*)\}|([^\s{]+)", datos)
        return [parte for par in partes for parte in par if parte]

    def _soltar_fotos(self, evento):
        """Agrega las fotos que sueltas sobre la ventana."""
        datos = self._rutas_de_texto(getattr(evento, "data", ""))

        rutas = []
        carpeta_soltada = ""
        for dato in datos:
            ruta = Path(str(dato).strip("{}"))
            if ruta.is_dir():
                encontradas = self._fotos_de_carpeta(
                    ruta, self.var_subcarpetas.get()
                )
                if encontradas and not carpeta_soltada:
                    carpeta_soltada = str(ruta)
                rutas.extend(encontradas)
            elif ruta.is_file() and ruta.suffix.lower() in SUFIJOS:
                rutas.append(str(ruta))

        nuevas = self._agregar_rutas(rutas)
        if carpeta_soltada and nuevas:
            self._fijar_carpeta(carpeta_soltada)
        if nuevas:
            self.escribir(f"{nuevas} photo(s) dropped into the list.")
        elif self.rechazadas:
            self.estado(
                "A HEIC photo could not be converted. Export it as JPG.", "#a55"
            )
        else:
            self.estado("No new photos in what you dropped.", "#a55")
        return "break"

    def agregar_fotos(self):
        rutas = filedialog.askopenfilenames(
            title="Choose your photos",
            filetypes=[("Images", " ".join(EXTENSIONES)), ("All files", "*.*")],
        )
        self._agregar_rutas(rutas)

    def agregar_carpeta(self):
        """Agrega a la lista todas las fotos de una carpeta."""
        carpeta = filedialog.askdirectory(
            title="Choose the folder with your photos"
        )
        if not carpeta:
            return
        rutas = self._fotos_de_carpeta(carpeta, self.var_subcarpetas.get())
        if not rutas:
            self.estado("No photos in that folder.", "#a55")
            return
        nuevas = self._agregar_rutas(rutas)
        self.escribir(
            f"{nuevas} photo(s) from the folder: {carpeta}"
        )

    def _clave_ruta(self, ruta):
        """Devuelve una clave para comparar rutas sin importar mayúsculas."""
        try:
            texto = str(Path(str(ruta)).resolve())
        except OSError:
            texto = str(ruta)
        return texto.lower()

    def _agregar_rutas(self, rutas, respetar_ignoradas=False, fijar_carpeta=True):
        """Añade fotos a la lista.

        Con respetar_ignoradas no vuelven las que quitaste a mano; se usa
        al vigilar la carpeta. Al soltarlas o elegirlas tú, sí vuelven.
        Con fijar_carpeta=False la carpeta vigilada no cambia de sitio.
        """
        nuevas = 0
        primera = ""
        repetidas = 0
        rechazo = ""
        self.rechazadas = 0
        for ruta in rutas:
            texto = str(ruta)
            if Path(texto).suffix.lower() in NO_SOPORTADAS:
                convertida = convertir_heic(texto)
                if not convertida:
                    clave = self._clave_ruta(texto)
                    if clave not in self.avisadas:
                        self.avisadas.add(clave)
                        self.rechazadas += 1
                        rechazo = rechazo or texto
                    continue
                texto = str(convertida)
            if texto in self.fotos or not Path(texto).is_file():
                continue
            clave = self._clave_ruta(texto)
            if respetar_ignoradas and (
                clave in self.ignoradas or clave in self.publicadas
            ):
                continue
            publicado = clave in self.publicadas
            if not publicado:
                huella = self._huella_de(texto)
                publicado = bool(huella) and huella in self.huellas
            if publicado and not respetar_ignoradas:
                repetidas += 1
            self.ignoradas.discard(clave)
            if not primera:
                primera = texto
            self.fallidas.discard(clave)
            self.fotos.append(texto)
            self.lista.insert("end", Path(texto).name)
            nuevas += 1
        if nuevas:
            self.lista.selection_clear(0, "end")
            self.lista.selection_set("end")
            self._mostrar_vista()
            if fijar_carpeta:
                self._fijar_carpeta(str(Path(primera).parent))
            self.estado(f"{len(self.fotos)} photo(s) ready.", "#333")
            self._auto_texto_pendiente()
        if self.rechazadas == 1:
            self.escribir(
                f"Not added {Path(rechazo).name}: the HEIC photo could not be "
                "converted to JPG. Export it as JPG."
            )
        elif self.rechazadas > 1:
            self.escribir(
                f"{self.rechazadas} HEIC photos could not be converted to JPG. "
                "Export them as JPG."
            )
        if repetidas == 1:
            self.escribir(
                "1 photo you added was posted before. It is the same photo, "
                "maybe a copy in another folder."
            )
        elif repetidas > 1:
            self.escribir(
                f"{repetidas} photos you added were posted before. They are "
                "the same photos, maybe copies in another folder."
            )
        return nuevas

    def elegir_carpeta(self):
        carpeta = filedialog.askdirectory(
            title="Choose the folder with your photos"
        )
        if not carpeta:
            return
        subcarpetas = self.var_subcarpetas.get()
        self._fijar_carpeta(carpeta, vigilar=True)
        self._desde = time.time()
        self._agregar_rutas(
            self._fotos_de_carpeta(carpeta, subcarpetas), fijar_carpeta=False
        )
        self._guardar_ajustes()
        extra = " and its subfolders" if subcarpetas else ""
        self.escribir(f"Watching the folder{extra}: {carpeta}")
        self.estado("Folder watched. New photos are added by themselves.", "#555")

    def _mostrar_carpeta(self):
        if not hasattr(self, "etiqueta_carpeta"):
            return
        carpeta = self.var_carpeta.get()
        if not carpeta:
            self.etiqueta_carpeta.configure(text="No folder")
            return
        texto = carpeta if len(carpeta) <= 52 else "..." + carpeta[-49:]
        self.etiqueta_carpeta.configure(text=texto)

    def _revisar_entrada(self):
        """Agrega las fotos que deja otra copia de la app."""
        if ENTRADA_FILE.exists():
            lineas = leer_lineas(ENTRADA_FILE)
            ENTRADA_FILE.unlink(missing_ok=True)
            rutas = [linea.strip() for linea in lineas if linea.strip()]
            nuevas = self._agregar_rutas(rutas) if rutas else 0
            if nuevas:
                self.escribir(
                    f"{nuevas} photo(s) came from another copy of the app."
                )
                self.estado(f"{nuevas} photo(s) added from another copy.", "#2a7")

    def copiar_seguridad(self):
        """Guarda la carpeta datos en un archivo .zip."""
        destino = filedialog.asksaveasfilename(
            title="Save a backup",
            defaultextension=".zip",
            initialfile="instagram-datos.zip",
            filetypes=[("Zip", "*.zip")],
        )
        if not destino:
            return
        try:
            with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as copia:
                destino_ruta = Path(destino).resolve()
                for ruta in sorted(DATA_DIR.rglob("*")):
                    if ruta.is_file() and ruta.resolve() != destino_ruta:
                        copia.write(ruta, ruta.relative_to(DATA_DIR))
        except (OSError, zipfile.BadZipFile) as error:
            self.escribir(f"The backup could not be saved: {error}")
            self.estado("The backup could not be saved.", "#a33")
            return
        self.escribir(f"Backup saved: {destino}")
        self.estado("Backup saved.", "#2a7")

    def restaurar_copia(self):
        """Devuelve la carpeta datos desde un archivo .zip."""
        origen = filedialog.askopenfilename(
            title="Choose a backup", filetypes=[("Zip", "*.zip")]
        )
        if not origen:
            return
        if not messagebox.askyesno(
            "Restore a backup",
            "This replaces the saved user, the session, the hashtag list and "
            "the history of posted photos. Continue?",
        ):
            return
        try:
            with zipfile.ZipFile(origen) as copia:
                nombres = [
                    nombre for nombre in copia.namelist()
                    if nombre and not nombre.startswith("/")
                    and ".." not in Path(nombre).parts
                ]
                if not nombres:
                    raise zipfile.BadZipFile("the file has no data")
                DATA_DIR.mkdir(parents=True, exist_ok=True)
                copia.extractall(DATA_DIR, members=nombres)
        except (OSError, zipfile.BadZipFile) as error:
            self.escribir(f"The backup could not be opened: {error}")
            self.estado("The backup could not be opened.", "#a33")
            return
        self.escribir(
            "Backup restored. Close the app and open it again to use it."
        )
        self.estado("Backup restored. Close and open the app.", "#2a7")

    def _revisar_carpeta(self):
        if self.var_vigilar.get() and self.var_carpeta.get():
            carpeta = Path(self.var_carpeta.get())
            if carpeta.is_dir():
                nuevas = []
                patron = "**/" if self.var_subcarpetas.get() else ""
                for sufijo in SUFIJOS:
                    for ruta in carpeta.glob(patron + "*" + sufijo):
                        try:
                            if ruta.stat().st_mtime < self._desde:
                                continue
                        except OSError:
                            continue
                        nuevas.append(str(ruta))
                agregadas = 0
                if nuevas:
                    agregadas = self._agregar_rutas(
                        sorted(nuevas), respetar_ignoradas=True, fijar_carpeta=False
                    )
                if agregadas:
                    self.escribir(f"{agregadas} new photo(s) from the folder.")
                    self.estado(
                        f"{len(self.fotos)} photo(s) ready.", "#333"
                    )
        self._revisar_entrada()
        self._id_carpeta = self.raiz.after(2000, self._revisar_carpeta)

    def quitar_foto(self):
        """Quita de la lista las fotos marcadas, una o varias."""
        seleccion = sorted(self.lista.curselection(), reverse=True)
        if not seleccion:
            return
        for indice in seleccion:
            ruta = self.fotos[indice]
            self.ignoradas.add(self._clave_ruta(ruta))
            self.lista.delete(indice)
            del self.fotos[indice]
            borrar_convertida(ruta)
        self.escribir(f"{len(seleccion)} photo(s) removed from the list.")
        self._mostrar_vista()

    def limpiar_fotos(self):
        for ruta in self.fotos:
            self.ignoradas.add(self._clave_ruta(ruta))
            borrar_convertida(ruta)
        self.fotos.clear()
        self.lista.delete(0, "end")
        self._mostrar_vista()

    def _mover_foto(self, salto):
        """Mueve la foto elegida una posicion arriba o abajo."""
        seleccion = self.lista.curselection()
        if not seleccion:
            return
        indice = seleccion[0]
        nuevo = indice + salto
        if nuevo < 0 or nuevo >= len(self.fotos):
            return
        self.fotos[indice], self.fotos[nuevo] = self.fotos[nuevo], self.fotos[indice]
        nombre = self.lista.get(indice)
        self.lista.delete(indice)
        self.lista.insert(nuevo, nombre)
        self.lista.selection_clear(0, "end")
        self.lista.selection_set(nuevo)
        self.lista.see(nuevo)
        self._mostrar_vista()
        self._pintar_fallos()

    def subir_foto(self):
        self._mover_foto(-1)

    def bajar_foto(self):
        self._mover_foto(1)

    def _cargar_publicadas(self):
        """Lee las fotos que ya se publicaron y su código."""
        self.publicadas = {}
        for linea in leer_lineas(POSTED_FILE):
            partes = linea.split("\t")
            if len(partes) >= 3 and partes[2].strip():
                self.publicadas[self._clave_ruta(partes[2])] = partes[1].strip()

    def _cargar_huellas(self):
        """Lee las huellas de las fotos que ya se publicaron."""
        self.huellas = {
            linea.strip() for linea in leer_lineas(HUELLAS_FILE) if linea.strip()
        }
        self._cache_huellas = {}

    def _cargar_posts(self):
        """Lee el último post y cuántos van hoy, y lo muestra."""
        hoy = time.strftime("%Y-%m-%d")
        posts = self._posts_guardados()
        con_pk = [post for post in posts if post[2] not in ("", "-")]
        self.ultimo_post = con_pk[-1] if con_pk else None
        self.posts_dia = sum(1 for post in posts if post[0].startswith(hoy))
        self._mostrar_posts()

    def _posts_guardados(self):
        """Devuelve los posts apuntados: fecha, código, pk y fotos."""
        posts = []
        for linea in leer_lineas(POSTS_FILE):
            partes = linea.split("\t")
            if len(partes) >= 3:
                fotos = partes[3].strip() if len(partes) > 3 else ""
                posts.append((partes[0].strip(), partes[1].strip(),
                              partes[2].strip(), fotos))
        return posts

    def _registrar_post(self, codigo, pk, cantidad):
        """Apunta un post publicado y vuelve a contar los del día."""
        fecha = time.strftime("%Y-%m-%d %H:%M:%S")
        codigo = str(codigo or "").strip() or "-"
        pk = str(pk or "").strip() or "-"
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            with POSTS_FILE.open("a", encoding="utf-8") as archivo:
                archivo.write(f"{fecha}\t{codigo}\t{pk}\t{int(cantidad)}\n")
        except OSError as error:
            self.escribir(f"Could not write {POSTS_FILE.name}: {error}")
        self._cargar_posts()

    def _huella_de(self, ruta):
        """Huella de una foto, con caché por ruta, tamaño y fecha."""
        try:
            datos = Path(ruta).stat()
        except OSError:
            return ""
        clave = (str(ruta), datos.st_size, int(datos.st_mtime))
        if clave not in self._cache_huellas:
            self._cache_huellas[clave] = huella_archivo(ruta)
        return self._cache_huellas[clave]

    def _guardar_huella(self, ruta):
        """Apunta la huella de una foto publicada en la memoria."""
        huella = self._huella_de(ruta)
        if huella:
            self.huellas.add(huella)

    def _guardar_huellas(self):
        """Escribe el archivo de huellas."""
        escribir_lineas(HUELLAS_FILE, sorted(self.huellas))

    def _pintar_fallos(self):
        """Pone «(failed)» y color en las filas que fallaron al publicar."""
        for indice, ruta in enumerate(self.fotos):
            fallo = self._clave_ruta(ruta) in self.fallidas
            nombre = self.lista.get(indice)
            limpio = nombre.removeprefix(PREFIJO_FALLO)
            nuevo = PREFIJO_FALLO + limpio if fallo else limpio
            if nuevo != nombre:
                self.lista.delete(indice)
                self.lista.insert(indice, nuevo)
            self.lista.itemconfig(
                indice, foreground=COLOR_FALLO if fallo else TEXTO
            )

    def _marcar_fallidas(self, rutas):
        """Marca en la lista las fotos que fallaron al publicar."""
        self.fallidas.update(self._clave_ruta(ruta) for ruta in rutas)
        self._pintar_fallos()

    def _limpiar_fallidas(self):
        """Quita las marcas de fallo antes de otro intento."""
        self.fallidas.clear()
        self._motivo_lote = ""
        self._pintar_fallos()
        self._actualizar_barra_fallos()

    def _cuenta_fallidas(self):
        """Cuántas fotos de la lista fallaron en el último intento."""
        return sum(
            1 for ruta in self.fotos if self._clave_ruta(ruta) in self.fallidas
        )

    def _texto_fallo(self):
        """Frase del fallo pendiente, para la barra y el aviso de Windows."""
        if self._auto_fallido:
            return (
                f"Auto post failed: {Path(self._auto_fallido).name}. "
                f"{self._motivo_auto}"
            )
        fallidas = self._cuenta_fallidas()
        if fallidas:
            return f"{fallidas} photo(s) failed to post. {self._motivo_lote}"
        return ""

    def _actualizar_barra_fallos(self):
        """Muestra u oculta la barra roja según haya fallos pendientes."""
        if not hasattr(self, "barra_fallos"):
            return
        texto = self._texto_fallo()
        self.etiqueta_fallos.configure(text=texto)
        if texto:
            if not self.barra_fallos.winfo_ismapped():
                self.barra_fallos.pack(
                    fill="x", pady=(0, 10), before=self.cuerpo
                )
        else:
            self.barra_fallos.pack_forget()

    @staticmethod
    def _motivo_fallo(error):
        """Motivo corto de un fallo al publicar."""
        if isinstance(error, (LoginRequired, ChallengeRequired, BadPassword)):
            return (
                "Session expired. Press «Connect» with your user and "
                "password, then retry."
            )
        if isinstance(error, ERRORES_RED + _ERROR_CONEXION_IG):
            return "No internet connection. Check the internet, then retry."
        return str(error)

    def _registrar_fallo(self, dato):
        """Anota un fallo: marca en la ventana y avisa en Windows."""
        rutas = [ruta for ruta in (dato.get("rutas") or []) if ruta]
        motivo = str(dato.get("motivo") or "It did not post.")
        if dato.get("auto"):
            self._auto_fallido = rutas[0] if rutas else ""
            self._motivo_auto = motivo
        else:
            self._marcar_fallidas(rutas)
            self._motivo_lote = motivo
        self._actualizar_barra_fallos()
        texto = self._texto_fallo()
        if not texto:
            return
        self.escribir(f"FAILED: {texto}")
        self.estado("A post failed. Press «Retry failed» above.", "#a33")
        self._avisar_fallo(texto)

    def _avisar_fallo(self, texto):
        """Sonido y notificación de Windows de un fallo al publicar."""
        self._sonar()

        def avisar():
            if self._notificar_windows("SnaplyAI: post failed", texto):
                return
            icono = self._icono_tray
            if icono is not None:
                try:
                    icono.notify(texto, "SnaplyAI: post failed")
                except Exception:  # noqa: BLE001 - el aviso es opcional
                    pass

        threading.Thread(target=avisar, daemon=True).start()

    def reintentar_fallidos(self):
        """Reintenta lo que falló: el auto post o las fotos marcadas."""
        if self.ocupado:
            return
        if self._auto_fallido:
            if self.cliente is None:
                messagebox.showinfo(
                    "No account", "Press «Connect» first.", parent=self.raiz
                )
                return
            if not Path(self._auto_fallido).is_file():
                self.descartar_fallos()
                messagebox.showinfo(
                    "Photo missing",
                    "The photo of the auto post is no longer in the folder.",
                    parent=self.raiz,
                )
                return
            self._auto_publicar(self._auto_fallido)
            return
        self.publicar(solo_fallidas=True)

    def descartar_fallos(self):
        """Quita la marca roja de fallos de la ventana."""
        self._auto_fallido = ""
        self._motivo_auto = ""
        self._limpiar_fallidas()

    def _marcar_publicadas(self, rutas, codigo):
        """Saca las fotos publicadas de la lista y anota su código."""
        fecha = time.strftime("%Y-%m-%d %H:%M:%S")
        codigo = str(codigo or "").strip() or "-"
        lineas = []
        for ruta in rutas:
            self.publicadas[self._clave_ruta(ruta)] = codigo
            self.fallidas.discard(self._clave_ruta(ruta))
            if ruta == self._auto_fallido:
                self._auto_fallido = ""
                self._motivo_auto = ""
            if ruta in self.fotos:
                indice = self.fotos.index(ruta)
                self.lista.delete(indice)
                del self.fotos[indice]
            lineas.append(f"{fecha}\t{codigo}\t{ruta}\n")
            self._guardar_huella(ruta)
            borrar_convertida(ruta)
        self._actualizar_barra_fallos()
        if not lineas:
            return
        self._guardar_huellas()
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            with POSTED_FILE.open("a", encoding="utf-8") as archivo:
                archivo.writelines(lineas)
        except OSError as error:
            self.escribir(f"Could not write {POSTED_FILE.name}: {error}")
            return
        self._mostrar_vista()
        self.estado(f"{len(self.fotos)} photo(s) ready.", "#333")
        if len(lineas) == 1:
            self.escribir(
                f"Posted and logged: {Path(rutas[0]).name} (code {codigo})."
            )
        else:
            self.escribir(
                f"{len(lineas)} posted photos logged (code {codigo})."
            )

    def _recordar_fila(self, evento):
        """Guarda la fila del clic, para ver su foto en el preview."""
        indice = self.lista.nearest(evento.y)
        if 0 <= indice < len(self.fotos):
            self._fila_vista = indice
        self.raiz.after_idle(self._mostrar_vista)

    def _indice_vista(self):
        """La fila de la foto del preview, o None."""
        seleccion = self.lista.curselection()
        indice = self._fila_vista if self._fila_vista in seleccion else None
        if indice is None and seleccion:
            indice = seleccion[0]
        if indice is None and self.fotos:
            indice = 0
        if indice is None or indice >= len(self.fotos):
            return None
        return indice

    def _transformacion(self, ruta):
        """El giro y el espejo que tiene esta foto."""
        datos = self.transformaciones.get(ruta) or {}
        return {
            "giro": int(datos.get("giro", 0)) % 360,
            "voltear": bool(datos.get("voltear", False)),
        }

    def gira_la_foto(self):
        """El botón actúa sobre la foto del preview."""
        indice = self._indice_vista()
        if indice is None:
            messagebox.showinfo("No photo", "Choose a photo in the list first.")
            return None
        return self.fotos[indice]

    def girar_foto(self, grados):
        """Gira la foto del preview a la izquierda o a la derecha."""
        ruta = self.gira_la_foto()
        if ruta is None:
            return
        estado = self._transformacion(ruta)
        estado["giro"] = (estado["giro"] + int(grados)) % 360
        self.transformaciones[ruta] = estado
        self._guardar_borrador()
        self._mostrar_vista()
        self.escribir(f"{Path(ruta).name}: rotated to {estado['giro']}°.")

    def voltear_foto(self):
        """Pone la foto del preview al revés, como un espejo."""
        ruta = self.gira_la_foto()
        if ruta is None:
            return
        estado = self._transformacion(ruta)
        estado["voltear"] = not estado["voltear"]
        self.transformaciones[ruta] = estado
        self._guardar_borrador()
        self._mostrar_vista()
        self.escribir(
            f"{Path(ruta).name}: "
            + ("flipped, like a mirror." if estado["voltear"] else "not flipped.")
        )

    def enderezar_foto(self):
        """Quita el giro y el espejo de la foto del preview."""
        ruta = self.gira_la_foto()
        if ruta is None:
            return
        self.transformaciones[ruta] = {"giro": 0, "voltear": False}
        self._guardar_borrador()
        self._mostrar_vista()
        self.escribir(f"{Path(ruta).name}: back to the original.")

    def _mostrar_vista(self, _evento=None):
        seleccion = self.lista.curselection()
        indice = self._indice_vista()
        if indice is None:
            self.lienzo_vista.configure(image="", text="Choose a photo\nto see it here")
            self.caja_vista.configure(height=VISTA_ALTO)
            self.etiqueta_vista.configure(text="No photo")
            self._foto_vista = None
            return
        ruta = self.fotos[indice]
        self._mostrar_texto_foto(ruta)
        if self.var_camara.get():
            self._agregar_camara(ruta)
        giro_y_espejo = self._transformacion(ruta)
        try:
            with Image.open(ruta) as original:
                imagen = ajustar_imagen(
                    original, self.var_borde.get(), **giro_y_espejo
                )
            ancho, alto = imagen.size
            imagen.thumbnail((VISTA_ANCHO, VISTA_ALTO_MAX), Image.Resampling.LANCZOS)
            if self.var_firma.get():
                imagen = dibujar_firma(
                    imagen, self.entrada_firma.get(), self._posicion(),
                    self._estilo_firma(),
                )
            self._foto_vista = ImageTk.PhotoImage(imagen)
            self.lienzo_vista.configure(image=self._foto_vista, text="")
            self.caja_vista.configure(
                height=max(120, min(VISTA_ALTO_MAX, imagen.height + 2))
            )
            marcadas = len(seleccion)
            notas = []
            if giro_y_espejo["giro"]:
                notas.append(f"rotated {giro_y_espejo['giro']}°")
            if giro_y_espejo["voltear"]:
                notas.append("flipped")
            self.etiqueta_vista.configure(
                text=(
                    f"Photo {indice + 1} of {len(self.fotos)}  ·  "
                    f"{Path(ruta).name}  ·  {ancho} × {alto} px"
                    + ("  ·  " + ", ".join(notas) if notas else "")
                    + (f"  ·  {marcadas} marked" if marcadas > 1 else "")
                )
            )
        except (OSError, UnidentifiedImageError) as error:
            self.lienzo_vista.configure(image="", text="Could not open")
            self.etiqueta_vista.configure(text="Could not open the photo")
            self.escribir(f"Could not show {Path(ruta).name}: {error}")

    def abrir_textos(self):
        """Ventana con los textos guardados."""
        if self._ventana_textos is not None:
            try:
                if self._ventana_textos.winfo_exists():
                    self._ventana_textos.deiconify()
                    self._ventana_textos.lift()
                    self._ventana_textos.focus_force()
                    return
            except tk.TclError:
                pass

        ventana, marco = self._ventana_secundaria("My texts")
        self._ventana_textos = ventana

        lista = tk.Listbox(
            marco, height=9, width=50, activestyle="none", bg=TARJETA_ALT,
            fg=TEXTO, selectbackground=ACENTO, selectforeground="#ffffff",
            highlightthickness=0, bd=0, font=(FUENTE, 9), exportselection=False,
        )
        lista.grid(row=2, column=0, sticky="ew")
        vista = tk.Label(
            marco, text="", bg=TARJETA, fg=TEXTO_SUAVE, font=(FUENTE, 8),
            justify="left", anchor="w", wraplength=380,
        )
        vista.grid(row=3, column=0, sticky="w", pady=(8, 0))

        def refrescar():
            lista.delete(0, "end")
            for item in self.textos_guardados:
                lista.insert("end", item.get("nombre") or "(no name)")

        def mostrar(_evento=None):
            seleccion = lista.curselection()
            if not seleccion:
                vista.configure(text="")
                return
            texto = self.textos_guardados[seleccion[0]].get("texto", "")
            vista.configure(text=texto[:220])

        lista.bind("<<ListboxSelect>>", mostrar)

        def insertar():
            seleccion = lista.curselection()
            if not seleccion:
                vista.configure(text="Choose a text in the list first.")
                return
            texto = self.textos_guardados[seleccion[0]].get("texto", "")
            self._poner_texto(texto)
            self.escribir("Text from «My texts» in the box.")
            cerrar()

        def guardar_actual():
            antes = len(self.textos_guardados)
            self.guardar_texto(ventana)
            if len(self.textos_guardados) > antes:
                refrescar()
                vista.configure(
                    text=f"«{self.textos_guardados[-1]['nombre']}» saved."
                )

        def borrar():
            seleccion = lista.curselection()
            if not seleccion:
                vista.configure(text="Choose a text in the list first.")
                return
            self.textos_guardados.pop(seleccion[0])
            self._guardar_textos()
            refrescar()
            vista.configure(text="Text deleted.")

        def cerrar():
            ventana.destroy()
            self._ventana_textos = None

        botones = tk.Frame(marco, bg=TARJETA)
        botones.grid(row=4, column=0, sticky="ew", pady=(12, 0))
        ttk.Button(botones, text="Insert", command=insertar,
                   style="Acento.TButton").pack(side="right")
        ttk.Button(botones, text="Close", command=cerrar).pack(
            side="right", padx=(0, 8)
        )
        ttk.Button(botones, text="Delete", command=borrar).pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(botones, text="Save this text",
                   command=guardar_actual).pack(side="left")
        ventana.protocol("WM_DELETE_WINDOW", cerrar)
        refrescar()

    def guardar_texto(self, padre=None):
        """Guarda el texto de la caja con un nombre, para usarlo otra vez."""
        texto = self._texto()
        if not texto:
            messagebox.showinfo("Empty text", "Write the post text first.")
            return
        nombre = simpledialog.askstring(
            "Save the text", "Name for this text:", parent=padre or self.raiz
        )
        if not nombre or not nombre.strip():
            return
        self.textos_guardados.append({"nombre": nombre.strip(), "texto": texto})
        self._guardar_textos()
        self.escribir(f"Text «{nombre.strip()}» saved in My texts.")

    def _cargar_textos(self):
        """Lee los textos guardados."""
        self.textos_guardados = []
        if not TEXTOS_FILE.exists():
            return
        try:
            datos = json.loads(TEXTOS_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(datos, list):
            for item in datos:
                if isinstance(item, dict) and item.get("texto"):
                    self.textos_guardados.append(
                        {"nombre": str(item.get("nombre", "")),
                         "texto": str(item["texto"])}
                    )

    def _guardar_textos(self):
        """Guarda los textos en datos/textos.json."""
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            TEXTOS_FILE.write_text(
                json.dumps(self.textos_guardados, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError as error:
            self.escribir(f"Could not save the texts: {error}")

    def abrir_textos_fotos(self):
        """Ventana para escribir un texto distinto a cada foto."""
        if not self.fotos:
            messagebox.showinfo("No photos", "Add photos first.")
            return
        if self._ventana_textos_fotos is not None:
            try:
                if self._ventana_textos_fotos.winfo_exists():
                    self._ventana_textos_fotos.lift()
                    self._ventana_textos_fotos.focus_force()
                    return
            except tk.TclError:
                pass
        ventana = tk.Toplevel(self.raiz)
        self._ventana_textos_fotos = ventana
        ventana.title("Text for each photo")
        ventana.configure(bg=FONDO)
        ventana.transient(self.raiz)

        marco = tk.Frame(ventana, bg=TARJETA, padx=18, pady=14)
        marco.pack(padx=14, pady=14, fill="both", expand=True)
        tk.Label(marco, text="TEXT FOR EACH PHOTO", bg=TARJETA, fg=CIAN,
                 font=(FUENTE, 8, "bold")).pack(anchor="w")
        self._linea_degradada(marco).pack(fill="x", pady=(6, 4))
        tk.Label(
            marco,
            text=("It works with «One photo per post». If a photo has no text, "
                  "the app uses the text of the main box."),
            bg=TARJETA, fg=TEXTO_SUAVE, font=(FUENTE, 8), justify="left",
            anchor="w", wraplength=520,
        ).pack(fill="x", pady=(0, 8))

        alto_total = min(420, 60 * len(self.fotos) + 20)
        lienzo = tk.Canvas(marco, bg=TARJETA, highlightthickness=0, bd=0,
                           height=alto_total)
        barra = ttk.Scrollbar(marco, orient="vertical", command=lienzo.yview)
        lienzo.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        lienzo.pack(side="left", fill="both", expand=True)
        dentro = tk.Frame(lienzo, bg=TARJETA)
        lienzo.create_window((0, 0), window=dentro, anchor="nw")

        cajas = {}
        for ruta in self.fotos:
            tk.Label(
                dentro, text=Path(ruta).name, bg=TARJETA, fg=TEXTO_SUAVE,
                font=(FUENTE, 8), anchor="w",
            ).pack(fill="x", pady=(4, 2))
            caja = tk.Text(
                dentro, height=2, width=56, wrap="word", bg=TARJETA_ALT,
                fg=TEXTO, insertbackground=TEXTO, relief="flat", bd=0,
                font=(FUENTE, 9), padx=6, pady=4,
            )
            caja.pack(fill="x")
            self._menu_de_texto(caja)
            if self.textos_fotos.get(ruta):
                caja.insert("1.0", self.textos_fotos[ruta])
            cajas[ruta] = caja

        def ajustar(_evento=None):
            lienzo.configure(scrollregion=lienzo.bbox("all"))

        dentro.bind("<Configure>", ajustar)

        def guardar():
            nuevos = {}
            for ruta, caja in cajas.items():
                texto = caja.get("1.0", "end-1c").strip()
                if texto:
                    nuevos[ruta] = texto
            self.textos_fotos = nuevos
            self.escribir(f"Own text for {len(nuevos)} photo(s).")
            if self.var_texto_ia.get() and self._foto_texto in self.fotos:
                self._mostrar_texto_foto(self._foto_texto, forzar=True)
            self._ventana_textos_fotos = None
            ventana.destroy()

        botones = tk.Frame(marco, bg=TARJETA)
        botones.pack(fill="x", pady=(10, 0))
        ttk.Button(botones, text="Save", command=guardar,
                   style="Acento.TButton").pack(side="right")
        ttk.Button(botones, text="Cancel", command=ventana.destroy).pack(
            side="right", padx=(0, 8)
        )
        barra_titulo_oscuro(ventana)

    # ----------------------------------------------------------------- cuenta
    def _nuevo_cliente(self):
        cliente = Client()
        cliente.delay_range = [1, 3]
        if SESSION_FILE.exists():
            try:
                cliente.load_settings(SESSION_FILE)
            except Exception as error:  # noqa: BLE001 - sesión dañada
                self._avisar("log", f"Warning: the saved session could not be read ({error}).")
        if self._transporte_simple:
            # El transporte con curl de instagrapi falla en algunos equipos
            # dentro de la app compilada. El simple usa requests.
            cliente.private_transport = "requests"
            cliente.settings["private_transport"] = "requests"
            cliente.settings["public_transport"] = "requests"
            try:
                cliente._configure_private_session_retry("requests")
            except Exception:  # noqa: BLE001 - sigue con el de reserva
                pass
        return cliente

    def conectar(self, codigo=""):
        usuario = self.entrada_usuario.get().strip()
        clave = self.entrada_clave.get()
        if not usuario and not SESSION_FILE.exists():
            messagebox.showinfo(
                "Missing account", "Type your Instagram username and password."
            )
            return
        if not usuario and SESSION_FILE.exists():
            usuario = ""

        self._poner_ocupado(True, "Connecting to Instagram...")
        self._en_hilo(lambda: self._tarea_conectar(usuario, clave, codigo))

    def _tarea_conectar(self, usuario, clave, codigo):
        try:
            self._conectar_con(usuario, clave, codigo)
        except _ERROR_CONEXION_IG as error:
            if self._transporte_simple:
                raise error
            self._transporte_simple = True
            self._avisar("log", "Retrying the connection the simple way...")
            self._conectar_con(usuario, clave, codigo)

    def _conectar_con(self, usuario, clave, codigo):
        cliente = self._nuevo_cliente()
        nombre = usuario
        if usuario and clave:
            self._avisar("log", f"Signing in as @{usuario}...")
            cliente.login(usuario, clave, verification_code=codigo)
        else:
            self._avisar("log", "Checking the saved session...")
            nombre = cliente.account_info().username

        DATA_DIR.mkdir(parents=True, exist_ok=True)
        cliente.dump_settings(SESSION_FILE)
        if usuario and self.var_recordar.get():
            USER_FILE.write_text(usuario, encoding="utf-8")
        elif usuario:
            USER_FILE.unlink(missing_ok=True)

        if usuario:
            if clave and self.var_recordar.get() and self.var_recordar_clave.get():
                self._guardar_clave(clave)
            else:
                PASSWORD_FILE.unlink(missing_ok=True)

        self.cliente = cliente
        self.cuenta = getattr(cliente, "username", "") or nombre
        self._avisar("conectado", self.cuenta)

    # --------------------------------------------------------------- publicar
    def publicar(self, solo_fallidas=False):
        if self.cliente is None:
            messagebox.showinfo("No account", "Press «Connect» first.")
            return
        if not self.fotos:
            messagebox.showinfo("No photos", "Add at least one photo.")
            return
        if self.var_hashtags.get():
            self._agregar_hashtags()
        if self.var_camara.get():
            self._agregar_camara()
        self._guardar_texto_caja()
        texto = self._texto_del_post()
        if len(texto) > MAX_TEXTO:
            messagebox.showinfo(
                "Text too long",
                f"Instagram accepts up to {MAX_TEXTO} characters in the text.",
            )
            return
        destino = self.var_destino.get()
        fotos = list(self.fotos)
        if solo_fallidas:
            fotos = [
                ruta for ruta in fotos
                if self._clave_ruta(ruta) in self.fallidas
            ]
            if not fotos:
                self.descartar_fallos()
                return
        borde = self.var_borde.get()
        firma = self.entrada_firma.get().strip() if self.var_firma.get() else ""
        if self.var_firma.get() and not firma:
            messagebox.showinfo(
                "Missing signature", "Type the signature text or uncheck the box."
            )
            return
        posicion = self._posicion()
        estilo = self._estilo_firma()
        pausa = self._leer_pausa()
        dias = self._pausa_es_dias(pausa)
        if destino == "historia" and len(fotos) > 1:
            if dias:
                self.escribir(
                    f"{len(fotos)} stories: one each day at "
                    f"{pausa['hora']:02d}:00."
                )
            else:
                self.escribir("Only the first photo goes to the story.")
        if destino == "separadas" and len(fotos) < 2:
            self.escribir("With one photo there is no pause: it goes to the profile.")
        if destino == "separadas" and self.textos_fotos:
            self.escribir(
                f"{len(self.textos_fotos)} photo(s) have their own text."
            )
        if destino == "feed" and len(fotos) > MAX_CARRUSEL:
            grupos = (len(fotos) + MAX_CARRUSEL - 1) // MAX_CARRUSEL
            cola = (
                f"one each day at {pausa['hora']:02d}:00"
                if dias else f"{pausa['valor']} minute(s) between them"
            )
            self.escribir(
                f"{len(fotos)} photos: {grupos} carousels of {MAX_CARRUSEL} "
                f"photos or less, {cola}."
            )

        self._mostrar_revision(
            destino, fotos, texto, borde, firma, posicion, estilo, pausa
        )

    def _resumen_destino(self, destino, fotos, pausa):
        """Frase que dice qué va a salir."""
        dias = self._pausa_es_dias(pausa)
        cada_dia = f"one each day at {pausa['hora']:02d}:00"
        minutos = pausa["valor"]
        if destino == "historia":
            if dias and len(fotos) > 1:
                return f"Story: {len(fotos)} stories, {cada_dia}."
            extra = "" if len(fotos) == 1 else " The first photo only."
            return f"Story: 1 photo.{extra}"
        if destino == "separadas" and len(fotos) > 1:
            cola = cada_dia if dias else f"{minutos} minute(s) between them"
            return f"One photo per post: {len(fotos)} posts, {cola}."
        if destino == "feed" and len(fotos) > MAX_CARRUSEL:
            grupos = (len(fotos) + MAX_CARRUSEL - 1) // MAX_CARRUSEL
            cola = cada_dia if dias else f"{minutos} minute(s) between them"
            return (
                f"Carousel: {len(fotos)} photos in {grupos} carousels of "
                f"{MAX_CARRUSEL} or less, {cola}."
            )
        if len(fotos) == 1:
            return "One photo in one post."
        return f"Carousel: {len(fotos)} photos in one post."

    def _mostrar_revision(self, destino, fotos, texto, borde, firma, posicion,
                          estilo, pausa):
        """Ventana con el texto final y la primera foto, antes de enviar."""
        if self._ventana_revision is not None:
            try:
                if self._ventana_revision.winfo_exists():
                    self._ventana_revision.deiconify()
                    self._ventana_revision.lift()
                    self._ventana_revision.focus_force()
                    return
            except tk.TclError:
                pass

        ventana = tk.Toplevel(self.raiz)
        self._ventana_revision = ventana
        ventana.title("Review before posting")
        ventana.configure(bg=FONDO)
        ventana.transient(self.raiz)
        ventana.resizable(False, False)

        marco = tk.Frame(ventana, bg=TARJETA, padx=20, pady=16)
        marco.pack(padx=14, pady=14, fill="both", expand=True)
        tk.Label(marco, text="REVIEW BEFORE POSTING", bg=TARJETA, fg=CIAN,
                 font=(FUENTE, 8, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="w"
        )
        self._linea_degradada(marco).grid(
            row=1, column=0, columnspan=2, sticky="ew", pady=(6, 12)
        )

        caja = tk.Frame(
            marco, bg=TARJETA_ALT, width=300, height=360,
            highlightthickness=1, bd=0,
            highlightbackground=mezclar(CIAN, FONDO, 0.55),
        )
        caja.grid(row=2, column=0, sticky="n")
        caja.pack_propagate(False)
        lienzo = tk.Label(
            caja, bg=TARJETA_ALT, fg=TEXTO_SUAVE, justify="center",
            text="Could not open\nthe first photo", font=(FUENTE, 10),
        )
        lienzo.pack(fill="both", expand=True)
        try:
            with Image.open(fotos[0]) as original:
                imagen = ajustar_imagen(original, borde)
            if firma:
                imagen = dibujar_firma(imagen, firma, posicion, estilo)
            imagen.thumbnail((296, 356), Image.Resampling.LANCZOS)
            ventana.foto_revision = ImageTk.PhotoImage(imagen)
            lienzo.configure(image=ventana.foto_revision, text="")
        except (OSError, UnidentifiedImageError, ValueError):
            pass
        tk.Label(
            marco, text=f"First photo: {Path(fotos[0]).name}", bg=TARJETA,
            fg=TEXTO_SUAVE, font=(FUENTE, 8), anchor="w",
        ).grid(row=3, column=0, sticky="w", pady=(8, 0))

        derecho = tk.Frame(marco, bg=TARJETA)
        derecho.grid(row=2, column=1, rowspan=2, sticky="nsew", padx=(16, 0))
        tk.Label(
            derecho, text=self._resumen_destino(destino, fotos, pausa),
            bg=TARJETA, fg=TEXTO, font=(FUENTE, 9), justify="left",
            anchor="w", wraplength=380,
        ).pack(fill="x")
        tk.Label(
            derecho, text=f"Text: {len(texto)} / {MAX_TEXTO}", bg=TARJETA,
            fg=TEXTO_SUAVE, font=(FUENTE, 8), anchor="w",
        ).pack(fill="x", pady=(6, 4))
        caja_texto = ScrolledText(
            derecho, height=13, width=46, wrap="word", bg=TARJETA_ALT,
            fg=TEXTO, relief="flat", bd=0, font=(FUENTE, 10), padx=8, pady=6,
        )
        caja_texto.pack(fill="both", expand=True)
        caja_texto.insert("1.0", texto or "(no text)")
        caja_texto.configure(state="disabled")

        def cerrar(aviso=True):
            try:
                ventana.grab_release()
            except tk.TclError:
                pass
            self._ventana_revision = None
            ventana.destroy()
            if aviso:
                self.escribir("Review closed. Nothing was posted.")
                self.estado(
                    "Review closed. Change what you want and press «Publish» again.",
                    "#555",
                )

        def enviar():
            cerrar(aviso=False)
            self._enviar(destino, fotos, texto, borde, firma, posicion,
                         estilo, pausa)

        botones = tk.Frame(marco, bg=TARJETA)
        botones.grid(row=4, column=0, columnspan=2, sticky="e", pady=(14, 0))
        ttk.Button(botones, text="Post", command=enviar,
                   style="Acento.TButton").pack(side="right")
        ttk.Button(botones, text="Back", command=cerrar).pack(
            side="right", padx=(0, 8)
        )
        ventana.protocol("WM_DELETE_WINDOW", cerrar)
        barra_titulo_oscuro(ventana)
        try:
            ventana.grab_set()
        except tk.TclError:
            pass

    def _enviar(self, destino, fotos, texto, borde, firma, posicion, estilo,
                pausa, auto=False):
        """Manda el post, después de la revisión."""
        self.detener.clear()
        if not auto:
            self._limpiar_fallidas()
        self._guardar_ajustes()
        self._poner_ocupado(True, "Publishing...")
        self.boton_detener.configure(state="normal")
        dias = self._pausa_es_dias(pausa)
        if len(fotos) > 1 and (
            destino == "separadas"
            or (destino == "historia" and dias)
        ):
            if dias:
                self.escribir(
                    f"Batch: {len(fotos)} posts, one each day at "
                    f"{pausa['hora']:02d}:00. Keep the app open."
                )
            else:
                self.escribir(
                    f"Batch: {len(fotos)} photos, one by one, with "
                    f"{pausa['valor']} minute(s) between them."
                )
        def tarea():
            try:
                self._tarea_publicar(
                    fotos, texto, destino, borde, firma, posicion, pausa,
                    estilo,
                )
            except Detenido:
                raise
            except TwoFactorRequired:
                raise
            except Exception as error:  # noqa: BLE001 - se avisa como fallo
                self._avisar("log", "ERROR: " + mensaje_claro(error))
                self._avisar("detalle", traceback.format_exc())
                self._avisar(
                    "fallo",
                    {
                        "rutas": list(fotos),
                        "motivo": self._motivo_fallo(error),
                        "auto": auto,
                    },
                )

        self._en_hilo(tarea)

    def _comprobar_sesion(self):
        """Pregunta a Instagram si la sesión sigue viva.

        Devuelve «bien», «caducada» o «sin_red».
        """
        if self.cliente is None:
            return "caducada"
        try:
            self.cliente.get_timeline_feed()
        except (LoginRequired, ChallengeRequired, BadPassword):
            return "caducada"
        except Exception:  # noqa: BLE001 - red caída u otro fallo
            return "sin_red"
        return "bien"

    def _tarea_publicar(self, fotos, texto, destino, borde, firma, posicion,
                        pausa, estilo=None):
        carpeta = tempfile.mkdtemp(prefix="ig_fotos_")
        try:
            if firma:
                texto_posicion = POSICION_TEXTO.get(posicion, posicion)
                self._avisar("log", f"Signature on the photos: «{firma}» ({texto_posicion}).")
            else:
                self._avisar("log", "No signature on the photos.")
            if not borde:
                self._avisar("log", "White border off: photos are cropped at the center.")

            dias = self._pausa_es_dias(pausa)
            largo = (
                (destino == "separadas" and len(fotos) > 1)
                or (destino == "feed" and len(fotos) > MAX_CARRUSEL)
                or (destino == "historia" and dias and len(fotos) > 1)
            )
            if largo:
                self._avisar(
                    "estado",
                    "Checking the Instagram session before the batch...",
                )
                estado_sesion = self._comprobar_sesion()
                if estado_sesion != "bien":
                    self._avisar("sesion", (estado_sesion, list(fotos)))
                    return
                self._avisar(
                    "log", "The session is still good: the batch starts."
                )

            if destino == "separadas" and len(fotos) > 1:
                self._publicar_una_por_una(
                    fotos, texto, borde, firma, posicion, pausa, carpeta, estilo
                )
                return

            if destino == "historia" and dias and len(fotos) > 1:
                self._publicar_una_por_una(
                    fotos, texto, borde, firma, posicion, pausa, carpeta, estilo,
                    historias=True,
                )
                return

            if destino == "feed" and len(fotos) > MAX_CARRUSEL:
                self._publicar_carruseles(
                    fotos, texto, borde, firma, posicion, pausa, carpeta, estilo
                )
                return

            if not self._esperar_tope():
                raise Detenido()
            listas = []
            for ruta in fotos:
                self._avisar("log", f"Preparing {Path(ruta).name}...")
                listas.append(
                    preparar_foto(
                        ruta, carpeta, borde, firma, posicion, estilo,
                        **self._transformacion(ruta),
                    )
                )

            if destino == "historia":
                self._avisar("log", "Posting to the story...")
                resultado = self._intentar(
                    lambda: self.cliente.photo_upload_to_story(listas[0], texto),
                    "Story upload",
                )
                enlace = str(getattr(resultado, "pk", "") or "")
                self._avisar("publicadas", (fotos[:1], enlace))
                self._avisar("posthecho", (enlace, enlace, 1))
                self._avisar("log", "Story posted.")
            elif len(listas) == 1:
                self._avisar("log", "Posting the photo to the profile...")
                resultado = self._intentar(
                    lambda: self.cliente.photo_upload(listas[0], texto),
                    "Photo upload",
                )
                codigo = str(getattr(resultado, "code", "") or "")
                pk = str(getattr(resultado, "pk", "") or "")
                enlace = codigo or pk
                self._avisar("publicadas", (fotos, enlace))
                self._avisar("posthecho", (codigo, pk, 1))
                self._avisar("log", f"Photo posted. Code: {enlace}")
            else:
                self._avisar("log", f"Posting {len(listas)} photos to the profile...")
                resultado = self._intentar(
                    lambda: self.cliente.album_upload(listas, texto),
                    "Carousel upload",
                )
                codigo = str(getattr(resultado, "code", "") or "")
                pk = str(getattr(resultado, "pk", "") or "")
                enlace = codigo or pk
                self._avisar("publicadas", (fotos, enlace))
                self._avisar("posthecho", (codigo, pk, len(fotos)))
                self._avisar("log", f"Carousel posted. Code: {enlace}")

            self._avisar("publicado", str(enlace))
        finally:
            shutil.rmtree(carpeta, ignore_errors=True)

    def _publicar_una_por_una(self, fotos, texto, borde, firma, posicion, pausa,
                              carpeta, estilo=None, historias=False):
        """Publica cada foto (o historia) aparte, con la pausa elegida."""
        total = len(fotos)
        hechas = 0
        fallidas = 0
        rutas_fallidas = []
        motivo = ""
        segundos_post = 0.0
        que = "Story" if historias else "Photo"
        for numero, ruta in enumerate(fotos, start=1):
            if self.detener.is_set():
                self._avisar("log", "Batch stopped by you.")
                break
            if not self._esperar_tope():
                self._avisar("log", "Batch stopped by you.")
                break

            nombre = Path(ruta).name
            propia = self.textos_fotos.get(ruta)
            texto_foto = propia if propia is not None else texto
            if self.var_camara.get():
                datos = datos_camara(ruta, self.var_gps.get())
                if datos and datos not in (texto_foto or ""):
                    texto_foto = f"{texto_foto}\n\n{datos}".strip()[:MAX_TEXTO]
            promedio = segundos_post / (numero - 1) if numero > 1 else 0.0
            self._aviso_avance(
                f"Photo {numero} of {total}: {nombre}",
                pausa, total - numero, promedio,
            )
            antes = time.time()
            try:
                archivo = preparar_foto(
                    ruta, carpeta, borde, firma, posicion, estilo,
                    **self._transformacion(ruta),
                )
                self._avisar("log", f"Posting {nombre}...")
                if historias:
                    resultado = self._intentar(
                        lambda: self.cliente.photo_upload_to_story(
                            archivo, texto_foto
                        ),
                        f"Story {numero} of {total}",
                    )
                else:
                    resultado = self._intentar(
                        lambda: self.cliente.photo_upload(archivo, texto_foto),
                        f"Photo {numero} of {total}",
                    )
                codigo = str(getattr(resultado, "code", "") or "")
                pk = str(getattr(resultado, "pk", "") or "")
                hechas += 1
                self._avisar(
                    "log", f"{que} {numero} posted. Code: {codigo or pk}"
                )
                self._avisar("publicada", (ruta, codigo or pk))
                self._avisar("posthecho", (codigo, pk, 1))
                archivo.unlink(missing_ok=True)
            except Detenido:
                self._avisar("log", "Batch stopped by you.")
                break
            except Exception as error:  # noqa: BLE001 - sigue con la siguiente
                fallidas += 1
                rutas_fallidas.append(ruta)
                motivo = self._motivo_fallo(error)
                self._avisar(
                    "log", f"Could not post {nombre}: {mensaje_claro(error)}"
                )
            segundos_post += time.time() - antes

            if numero >= total:
                break
            if self.detener.is_set():
                self._avisar("log", "Batch stopped by you.")
                break

            if not self._pausa_entre(
                que.lower(), numero, total, pausa, total - numero,
                segundos_post / numero,
            ):
                break

        if rutas_fallidas:
            self._avisar(
                "fallo", {"rutas": rutas_fallidas, "motivo": motivo}
            )
        unidad = "stories" if historias else "photos"
        resumen = f"{hechas} of {total} {unidad} posted."
        if fallidas:
            resumen += f" {fallidas} failed."
        if self.detener.is_set():
            resumen += " Batch stopped before the end."
        self._avisar("publicado", "")
        self._avisar("resumen", resumen)

    def _publicar_carruseles(self, fotos, texto, borde, firma, posicion, pausa,
                             carpeta, estilo=None):
        """Publica la lista en carruseles de 10 fotos como mucho.

        Las fotos que sobran van en un carrusel nuevo, en el orden de la lista.
        """
        grupos = [
            fotos[inicio:inicio + MAX_CARRUSEL]
            for inicio in range(0, len(fotos), MAX_CARRUSEL)
        ]
        total = len(grupos)
        hechas = 0
        fallidas = 0
        fotos_hechas = 0
        rutas_fallidas = []
        motivo = ""
        segundos_post = 0.0
        for numero, grupo in enumerate(grupos, start=1):
            if self.detener.is_set():
                self._avisar("log", "Batch stopped by you.")
                break

            if not self._esperar_tope():
                self._avisar("log", "Batch stopped by you.")
                break

            promedio = segundos_post / (numero - 1) if numero > 1 else 0.0
            self._aviso_avance(
                f"Carousel {numero} of {total}: {len(grupo)} photo(s)",
                pausa, total - numero, promedio,
            )
            archivos = []
            antes = time.time()
            try:
                for ruta in grupo:
                    self._avisar("log", f"Preparing {Path(ruta).name}...")
                    archivos.append(
                        preparar_foto(
                            ruta, carpeta, borde, firma, posicion, estilo,
                            **self._transformacion(ruta),
                        )
                    )
                self._avisar(
                    "log",
                    f"Posting carousel {numero} of {total} with "
                    f"{len(archivos)} photos...",
                )
                resultado = self._intentar(
                    lambda: self.cliente.album_upload(archivos, texto),
                    f"Carousel {numero} of {total}",
                )
                codigo = str(getattr(resultado, "code", "") or "")
                pk = str(getattr(resultado, "pk", "") or "")
                hechas += 1
                fotos_hechas += len(grupo)
                self._avisar(
                    "log", f"Carousel {numero} posted. Code: {codigo or pk}"
                )
                self._avisar("publicadas", (grupo, codigo or pk))
                self._avisar("posthecho", (codigo, pk, len(grupo)))
                for archivo in archivos:
                    archivo.unlink(missing_ok=True)
            except Detenido:
                self._avisar("log", "Batch stopped by you.")
                break
            except Exception as error:  # noqa: BLE001 - sigue con el siguiente
                fallidas += 1
                rutas_fallidas.extend(grupo)
                motivo = self._motivo_fallo(error)
                self._avisar(
                    "log",
                    f"Could not post carousel {numero}: {mensaje_claro(error)}",
                )
            segundos_post += time.time() - antes

            if numero >= total:
                break
            if self.detener.is_set():
                self._avisar("log", "Batch stopped by you.")
                break

            if not self._pausa_entre(
                "carousel", numero, total, pausa, total - numero,
                segundos_post / numero,
            ):
                break

        if rutas_fallidas:
            self._avisar(
                "fallo", {"rutas": rutas_fallidas, "motivo": motivo}
            )
        resumen = f"{fotos_hechas} photos in {hechas} carousel(s) posted."
        if fallidas:
            resumen += f" {fallidas} carousel(s) failed."
        if self.detener.is_set():
            resumen += " Batch stopped before the end."
        self._avisar("publicado", "")
        self._avisar("resumen", resumen)

    @staticmethod
    def _texto_tiempo(segundos):
        """Duración en palabras cortas: «about 35 min»."""
        minutos = int(round(segundos / 60.0))
        if minutos < 1:
            return "less than 1 min"
        if minutos < 60:
            return f"about {minutos} min"
        horas, resto = divmod(minutos, 60)
        if not resto:
            return f"about {horas} h"
        return f"about {horas} h {resto} min"

    def _pausa_entre(self, que, numero, total, pausa, pausas, promedio):
        """Espera lo que toca entre un post y el siguiente. False si Stop."""
        segundos = self._segundos_pausa(pausa)
        if self._pausa_es_dias(pausa):
            self._avisar(
                "log",
                f"Next {que} tomorrow at {pausa['hora']:02d}:00 "
                f"(in {self._texto_restante(segundos)})."
            )
        else:
            self._avisar(
                "log",
                f"Pause of {pausa['valor']} minute(s) before "
                f"{que} {numero + 1}..."
            )
        extra = self._aviso_pausa(
            que, numero, total, pausa, pausas, promedio, segundos
        )
        if self._pausa(segundos, extra):
            return True
        self._avisar("log", "Batch stopped by you.")
        return False

    def _restante(self, pausa, pausas, promedio):
        """Segundos que faltan en el lote: pausas y fotos que quedan."""
        return pausas * (self._segundos_pausa(pausa) + promedio)

    def _texto_lote(self, corriendo, pausa, pausas, promedio):
        """Texto del tiempo del lote, con la pausa que corre ahora."""
        falta = corriendo + self._restante(pausa, pausas, promedio)
        return f" · batch: {self._texto_tiempo(falta)} left"

    def _aviso_avance(self, etiqueta, pausa, pausas, promedio):
        """Dice qué va ahora y cuánto falta del lote."""
        falta = self._restante(pausa, pausas, promedio)
        self._avisar("avance", f"{etiqueta}  ·  {self._texto_tiempo(falta)} left")

    def _aviso_pausa(self, que, numero, total, pausa, pausas, promedio,
                     segundos):
        """Dice la pausa y devuelve el tiempo que falta mientras corre."""
        def extra(corriendo):
            return self._texto_lote(corriendo, pausa, pausas - 1, promedio)

        self._avisar(
            "estado",
            f"Pause before {que} {numero + 1} of {total}"
            f"{extra(float(segundos))}",
        )
        return extra

    def _pausa(self, segundos, extra=""):
        """Espera. Devuelve False si pulsas «Detener»."""
        if self.detener.is_set():
            return False
        restante = float(segundos)
        aviso = int(restante // 60) + (1 if restante % 60 else 0)
        while restante > 0:
            if self.detener.wait(timeout=min(5, restante)):
                return False
            restante = max(0.0, restante - 5)
            minutos = int(restante // 60) + (1 if restante % 60 else 0)
            if restante > 0 and minutos < aviso:
                aviso = minutos
                resto = extra(restante) if callable(extra) else extra
                self._avisar(
                    "estado",
                    f"Paused. {self._texto_restante(restante)} left{resto}",
                )
        return True

    def _esperar(self, minutos, extra=""):
        """Espera la pausa entre fotos."""
        return self._pausa(float(minutos) * 60, extra)

    def _esperar_tope(self):
        """Espera al día siguiente si ya van los posts del día.

        Vuelve True cuando se puede publicar. Devuelve False si pulsas «Stop».
        """
        tope = max(1, self.tope_dia)
        if self.posts_dia < tope:
            return True
        while self.posts_dia >= tope:
            segundos = segundos_hasta_manana()
            espera = self._texto_restante(segundos)
            self._avisar(
                "log",
                f"Daily limit reached ({tope} posts). The app waits {espera} "
                "and goes on by itself.",
            )
            self._avisar(
                "estado",
                f"Daily limit reached. Next post in {espera}. "
                "Press «Stop» to cancel.",
            )
            if not self._pausa(segundos):
                self._avisar("log", "Batch stopped by you.")
                return False
            self._cargar_posts()
        self._avisar("log", "A new day started: the batch goes on.")
        return True

    def borrar_ultimo(self):
        """Borra de Instagram el último post que subió la app."""
        if self.cliente is None:
            messagebox.showinfo("No account", "Press «Connect» first.")
            return
        if not self.ultimo_post:
            messagebox.showinfo(
                "No post",
                "The app did not post anything yet, so there is nothing to "
                "delete.",
            )
            return
        fecha, codigo, pk = self.ultimo_post[:3]
        if not messagebox.askyesno(
            "Delete last post",
            "Delete the last post from Instagram?\n\n"
            f"Code: {codigo}\nDate: {fecha}\n\n"
            "The photos go back to the list, so you can post them again.",
        ):
            return
        self._poner_ocupado(True, "Deleting the last post...")
        self._en_hilo(lambda: self._tarea_borrar(pk, codigo))

    def _tarea_borrar(self, pk, codigo):
        """Borra el post en Instagram. Corre fuera de la ventana."""
        self._avisar("log", "Deleting the last post from Instagram...")
        try:
            self.cliente.media_delete(str(pk), media_pk=int(str(pk)))
        except (TypeError, ValueError):
            self._avisar("borrado_error", "The app has no number for that post.")
            return
        except Exception as error:  # noqa: BLE001 - se informa al usuario
            self._avisar("borrado_error", mensaje_claro(error))
            return
        self._avisar("borrado", (pk, codigo))

    def _despues_de_borrar(self, pk, codigo):
        """Quita el post de los archivos y devuelve las fotos a la lista."""
        codigo = str(codigo or "").strip()
        fotos = []
        quedan = []
        for linea in leer_lineas(POSTED_FILE):
            partes = linea.split("\t")
            if len(partes) >= 3 and partes[1].strip() == codigo:
                fotos.append(partes[2].strip())
            else:
                quedan.append(linea)
        escribir_lineas(POSTED_FILE, quedan)

        restantes = []
        for linea in leer_lineas(POSTS_FILE):
            partes = linea.split("\t")
            if len(partes) >= 3 and partes[2].strip() == str(pk).strip():
                continue
            restantes.append(linea)
        escribir_lineas(POSTS_FILE, restantes)

        for ruta in fotos:
            huella = self._huella_de(ruta)
            if huella:
                self.huellas.discard(huella)
        self._guardar_huellas()
        self._cargar_publicadas()
        self._cargar_posts()
        if fotos:
            self._agregar_rutas(fotos)
            self.escribir(
                f"Post deleted. {len(fotos)} photo(s) are back in the list."
            )
        else:
            self.escribir("Post deleted.")
        self.estado("Last post deleted from Instagram.", "#2a7")

    def _intentar(self, accion, descripcion):
        """Ejecuta la acción y reintenta si falla la red o Instagram pide esperar."""
        reintentos_red = 0
        reintentos_bloqueo = 0
        while True:
            try:
                return accion()
            except ERRORES_BLOQUEO as error:
                self._avisar("log", f"{descripcion}: {mensaje_claro(error)}")
                if not self.var_reintentar.get() or reintentos_bloqueo >= len(ESPERAS_BLOQUEO):
                    raise
                segundos = ESPERAS_BLOQUEO[reintentos_bloqueo]
                reintentos_bloqueo += 1
            except ERRORES_RED as error:
                self._avisar(
                    "log", f"{descripcion}: connection failed ({error.__class__.__name__})."
                )
                if not self.var_reintentar.get() or reintentos_red >= len(ESPERAS_RED):
                    raise
                segundos = ESPERAS_RED[reintentos_red]
                reintentos_red += 1

            espera = self._texto_restante(segundos)
            self._avisar("log", f"{descripcion}: retry in {espera}.")
            self._avisar("estado", f"{descripcion}: retry in {espera}. Press «Stop» to cancel.")
            if not self._pausa(segundos):
                raise Detenido()

    # ------------------------------------------------------------------ cola
    def _revisar_cola(self):
        try:
            while True:
                tipo, dato = self.cola.get_nowait()
                self._atender(tipo, dato)
        except queue.Empty:
            pass
        self._id_cola = self.raiz.after(150, self._revisar_cola)

    @staticmethod
    def _version_numero(texto):
        """Convierte "1.2.3" en (1, 2, 3), para comparar versiones."""
        numeros = []
        for trozo in re.split(r"[.\-+]", str(texto or "").strip().lstrip("vV"))[:3]:
            cifra = re.match(r"\d+", trozo)
            numeros.append(int(cifra.group()) if cifra else 0)
        while len(numeros) < 3:
            numeros.append(0)
        return tuple(numeros)

    def _avisar_version(self, dato):
        """Muestra la versión nueva y el botón para instalarla."""
        self._version_nueva = str(dato.get("version") or "")
        self._url_version = str(dato.get("url") or URL_RELEASES)
        self._url_instalador = str(dato.get("instalador") or "")
        self._tamano_instalador = int(dato.get("tamano") or 0)
        if not self._version_nueva:
            return
        self.escribir(
            f"SnaplyAI {self._version_nueva} is available: {self._url_version}"
        )
        try:
            self.etiqueta_version.configure(
                text=f"v{VERSION}  \u2192  {self._version_nueva}", fg=ACENTO
            )
            self.boton_actualizar.configure(
                text=f"Update to {self._version_nueva}"
            )
            if not self.boton_actualizar.winfo_manager():
                self.boton_actualizar.pack(side="left", padx=(8, 0))
        except (tk.TclError, AttributeError):
            pass

    def instalar_actualizacion(self):
        """Baja e instala la versión nueva de SnaplyAI de GitHub."""
        version = self._version_nueva
        if not version or self._actualizando:
            return
        if self.ocupado:
            messagebox.showinfo(
                "Update",
                "A post is running. Wait for it to finish, then update.",
                parent=self.raiz,
            )
            return
        if not self._url_instalador:
            self.escribir(
                "The release has no installer. Download it here: "
                f"{self._url_version}"
            )
            messagebox.showinfo(
                "Update",
                "The release has no installer file.\n\n"
                f"Open {self._url_version} and download it.",
                parent=self.raiz,
            )
            try:
                os.startfile(self._url_version)
            except OSError:
                pass
            return
        megabytes = self._tamano_instalador // (1024 * 1024)
        tamano = f" ({megabytes} MB)" if megabytes else ""
        if not messagebox.askyesno(
            "Update",
            f"Download SnaplyAI {version}{tamano} and install it?\n\n"
            "SnaplyAI closes when the download ends, installs the new "
            "version and opens again.",
            parent=self.raiz,
        ):
            return
        self._actualizando = True
        self.boton_actualizar.configure(
            state="disabled", text="Downloading..."
        )
        self.estado(f"Downloading SnaplyAI {version}...", "#555")
        destino = Path(tempfile.gettempdir()) / f"SnaplyAI-Setup-{version}.exe"
        threading.Thread(
            target=self._bajar_actualizacion,
            args=(self._url_instalador, destino, self._tamano_instalador),
            daemon=True,
        ).start()

    def _bajar_actualizacion(self, url, destino, tamano):
        """Baja el instalador a la carpeta temporal y avisa por la cola."""
        try:
            with requests.get(
                url, stream=True, timeout=30,
                headers={"User-Agent": f"SnaplyAI/{VERSION}"},
            ) as respuesta:
                respuesta.raise_for_status()
                total = int(respuesta.headers.get("Content-Length") or tamano or 0)
                bajado = 0
                ultimo = -1
                with open(destino, "wb") as archivo:
                    for parte in respuesta.iter_content(chunk_size=262144):
                        if not parte:
                            continue
                        archivo.write(parte)
                        bajado += len(parte)
                        if total:
                            pct = bajado * 100 // total
                            if pct != ultimo:
                                ultimo = pct
                                self.cola.put(
                                    ("actualizacion", ("progreso", pct))
                                )
            if tamano and destino.stat().st_size != tamano:
                raise OSError("The downloaded file is not complete.")
        except (OSError, requests.exceptions.RequestException) as error:
            try:
                destino.unlink(missing_ok=True)
            except OSError:
                pass
            self.cola.put(("actualizacion", ("error", str(error))))
            return
        self.cola.put(("actualizacion", ("listo", str(destino))))

    def _atender_actualizacion(self, dato):
        """Progreso y resultado de bajar el instalador de la versión nueva."""
        clase, valor = dato
        if clase == "progreso":
            self.estado(
                f"Downloading SnaplyAI {self._version_nueva}... {valor}%", "#555"
            )
            return
        self._actualizando = False
        self.boton_actualizar.configure(
            state="normal", text=f"Update to {self._version_nueva}"
        )
        if clase == "error":
            self.estado("The update could not be downloaded.", "#a33")
            self.escribir(f"The update could not be downloaded: {valor}")
            messagebox.showerror(
                "Update",
                "The update could not be downloaded.\n\n"
                f"{valor}\n\nCheck the internet and try again.",
                parent=self.raiz,
            )
            return
        ruta = Path(valor)
        if not ruta.is_file():
            self.estado("The update could not be installed.", "#a33")
            return
        self._instalar_descargado(ruta)

    def _instalar_descargado(self, ruta):
        """Abre el instalador de la versión nueva y cierra la app."""
        carpeta = (
            Path(sys.executable).resolve().parent
            if getattr(sys, "frozen", False)
            else Path(__file__).resolve().parent
        )
        try:
            subprocess.Popen(
                [str(ruta), "--update", "--dest", str(carpeta)],
                cwd=str(ruta.parent),
            )
        except OSError as error:
            self.estado("The update could not be installed.", "#a33")
            self.escribir(f"The installer could not be opened: {error}")
            messagebox.showerror(
                "Update",
                f"The installer could not be opened.\n\n{error}",
                parent=self.raiz,
            )
            return
        self.escribir(
            f"SnaplyAI {self._version_nueva} downloaded. Installing it now."
        )
        self.estado(f"Installing SnaplyAI {self._version_nueva}...", "#555")
        self._saliendo = True
        self.raiz.after(150, self._cerrar)

    def _revisar_version(self):
        """Mira en GitHub si hay una versión nueva. Sin red, no hace nada."""
        def consultar():
            try:
                respuesta = requests.get(URL_ULTIMA_VERSION, timeout=8)
                if respuesta.status_code != 200:
                    return
                datos = respuesta.json()
            except (requests.exceptions.RequestException, ValueError):
                return
            nombre = str(datos.get("tag_name") or "").strip()
            if not nombre:
                return
            if self._version_numero(nombre) <= self._version_numero(VERSION):
                return
            instalador, tamano = "", 0
            for asset in datos.get("assets") or []:
                nombre_asset = str(asset.get("name") or "")
                if (nombre_asset.lower().endswith(".exe")
                        and "setup" in nombre_asset.lower()):
                    instalador = str(asset.get("browser_download_url") or "")
                    try:
                        tamano = int(asset.get("size") or 0)
                    except (TypeError, ValueError):
                        tamano = 0
                    break
            self.cola.put(("version", {
                "version": nombre.lstrip("vV"),
                "url": datos.get("html_url") or URL_RELEASES,
                "instalador": instalador,
                "tamano": tamano,
            }))

        threading.Thread(target=consultar, daemon=True).start()

    def _atender(self, tipo, dato):
        if tipo == "log":
            self.escribir(dato)
        elif tipo == "detalle":
            self.escribir(dato.strip().splitlines()[-1])
        elif tipo == "conectado":
            self.etiqueta_cuenta.configure(text=f"@{dato}", fg=EXITO, bg="#0f2a22")
            self.escribir(f"Session ready: @{dato}")
            self.estado("Connected. Choose your photos and publish.", "#2a7")
        elif tipo == "avance":
            self.estado(dato, "#555")
        elif tipo == "estado":
            self.estado(dato, "#555")
        elif tipo == "ia_lote":
            hechos, fallidas, total, primera = dato
            self.boton_ia_lote.configure(
                text="Write all with AI", state="normal"
            )
            self.etiqueta_ia_lote.configure(
                text="Ready for «One photo per post». Press once for all."
            )
            aviso = f"{hechos} of {total} photo(s) have a text."
            if fallidas:
                aviso += f" {fallidas} failed."
            self.escribir(f"SnaplyAI: {aviso}")
            self.estado(aviso, "#2a7" if hechos else "#a33")
            if hechos and self.var_texto_ia.get():
                ruta = self.foto_caption()
                if ruta:
                    self._mostrar_texto_foto(ruta, forzar=True)
                    self.escribir(
                        f"The post text shows the text of {Path(ruta).name}."
                    )
            elif (hechos and self.var_destino.get() != "separadas"
                  and not self._texto()):
                self._poner_texto(primera)
                self.escribir(
                    "The first caption is in the main box, for the carousel."
                )
        elif tipo == "auto_texto":
            if self.var_texto_ia.get() and self._foto_texto == dato:
                if not self.texto.edit_modified():
                    self._mostrar_texto_foto(dato, forzar=True)
        elif tipo == "auto_fin":
            self.escribir(
                "SnaplyAI: the AI text of the new photos is ready."
            )
        elif tipo == "version":
            self._avisar_version(dato)
        elif tipo == "actualizacion":
            self._atender_actualizacion(dato)
        elif tipo == "publicada":
            ruta, codigo = dato
            self._marcar_publicadas([ruta], codigo)
        elif tipo == "publicadas":
            rutas, codigo = dato
            self._marcar_publicadas(list(rutas), codigo)
        elif tipo == "publicado":
            self.estado("Post finished.", "#2a7")
            if dato:
                self._aviso_fin(f"The post is published.\n{dato}")
        elif tipo == "resumen":
            self.escribir("Summary: " + dato)
            self.estado("Post finished. " + dato, "#2a7")
            aviso = f"The work is finished.\n{dato}"
            fallidas = self._cuenta_fallidas()
            if fallidas:
                self.escribir(
                    f"{fallidas} photo(s) failed. They stay in the list, with "
                    "«(failed)» in front. Press «Publish» to try them again."
                )
                self.estado(
                    f"{fallidas} photo(s) failed. Press «Publish» to try again.",
                    "#a33",
                )
                aviso += (
                    f"\n{fallidas} photo(s) failed. Press «Publish» to try again."
                )
            self._aviso_fin(aviso)
        elif tipo == "fallo":
            self._registrar_fallo(dato)
        elif tipo == "fallas":
            self._marcar_fallidas(dato)
        elif tipo == "sesion":
            valor, fotos = dato if isinstance(dato, tuple) else (dato, [])
            if valor == "caducada":
                texto = (
                    "Instagram closed the session. Nothing was posted. Press "
                    "«Connect» with your user and password, and then press "
                    "«Publish» again."
                )
                motivo = (
                    "Session expired. Press «Connect» with your user and "
                    "password, then retry."
                )
            else:
                texto = (
                    "The app could not check the session with Instagram. "
                    "Nothing was posted. Check the internet and press "
                    "«Publish» again."
                )
                motivo = "No internet connection. Check the internet, then retry."
            self.escribir(texto)
            self._registrar_fallo({"rutas": list(fotos), "motivo": motivo})
            messagebox.showwarning("Session", texto)
        elif tipo == "error":
            self.estado("The action could not be completed.", "#a33")
            messagebox.showerror("Error", dato)
        elif tipo == "posthecho":
            codigo, pk, cantidad = dato
            self._registrar_post(codigo, pk, cantidad)
        elif tipo == "borrado":
            self._despues_de_borrar(*dato)
        elif tipo == "borrado_error":
            self.escribir("Could not delete the last post: " + dato)
            self.estado("The post was not deleted.", "#a33")
        elif tipo == "dos_pasos":
            self.raiz.after(120, self._pedir_codigo)
        elif tipo == "tray":
            if dato == "abrir":
                self._mostrar_ventana()
            else:
                self._salir_desde_tray()
        elif tipo == "mostrar":
            self._mostrar_ventana()
        elif tipo == "libre":
            self._poner_ocupado(False)

    def _registrar_identidad(self):
        """Pone el nombre y el icono de la app en sus notificaciones.

        Windows toma los dos de la clave del AppUserModelID, en el usuario.
        """
        try:
            import winreg
            clave = winreg.CreateKey(
                winreg.HKEY_CURRENT_USER,
                f"Software\\Classes\\AppUserModelId\\{AUMID}",
            )
            try:
                winreg.SetValueEx(
                    clave, "DisplayName", 0, winreg.REG_EXPAND_SZ,
                    "SnaplyAI",
                )
                icono = icono_fijo()
                if icono.exists():
                    winreg.SetValueEx(
                        clave, "IconUri", 0, winreg.REG_EXPAND_SZ, str(icono)
                    )
                winreg.SetValueEx(
                    clave, "IconBackgroundColor", 0, winreg.REG_SZ, "FF0A0F24"
                )
            finally:
                winreg.CloseKey(clave)
        except OSError:
            pass

    def _sonar(self):
        """Hace sonar el aviso de Windows."""
        try:
            import winsound
            winsound.PlaySound(
                "SystemAsterisk", winsound.SND_ALIAS | winsound.SND_ASYNC
            )
        except Exception:  # noqa: BLE001 - sin sonido, la app sigue igual
            pass

    def _notificar_windows(self, titulo, texto):
        """Muestra una notificación de Windows. Devuelve False si no sale."""
        def limpiar(valor):
            return (
                str(valor).replace("&", "&amp;").replace("<", "&lt;")
                .replace(">", "&gt;").replace("\n", " ")
            )

        aviso = (
            '<toast><visual><binding template="ToastGeneric">'
            f"<text>{limpiar(titulo)}</text><text>{limpiar(texto)}</text>"
            '</binding></visual><audio silent="true"/></toast>'
        ).replace("'", "''")
        guion = (
            "[Windows.UI.Notifications.ToastNotificationManager, "
            "Windows.UI.Notifications, ContentType = WindowsRuntime] > $null\n"
            "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, "
            "ContentType = WindowsRuntime] > $null\n"
            f"$texto = '{aviso}'\n"
            "$xml = New-Object Windows.Data.Xml.Dom.XmlDocument\n"
            "$xml.LoadXml($texto)\n"
            "$aviso = [Windows.UI.Notifications.ToastNotification]::new($xml)\n"
            "[Windows.UI.Notifications.ToastNotificationManager]"
            f"::CreateToastNotifier('{AUMID}').Show($aviso)\n"
        )
        try:
            proceso = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive",
                 "-WindowStyle", "Hidden", "-Command", guion],
                capture_output=True, timeout=20, creationflags=0x08000000,
            )
        except (OSError, subprocess.SubprocessError):
            return False
        return proceso.returncode == 0

    def _aviso_fin(self, texto):
        """Avisa de que el trabajo terminó: sonido, notificación y mensaje."""
        self._sonar()
        if not self._notificar_windows("Finished", texto):
            self.escribir(
                "Windows did not show the notification. The app shows the "
                "message in its window."
            )
        try:
            self.raiz.deiconify()
            self.raiz.lift()
            self.raiz.attributes("-topmost", True)
            self.raiz.update_idletasks()
            self.raiz.attributes("-topmost", False)
        except tk.TclError:
            pass
        messagebox.showinfo("Finished", texto, parent=self.raiz)

    def _pedir_codigo(self):
        codigo = simpledialog.askstring(
            "Verification",
            "Instagram sent a code. Type it here:",
            parent=self.raiz,
        )
        if codigo:
            self.conectar(codigo.strip())


def barra_titulo_oscuro(raiz):
    """Pone la barra de título en oscuro (Windows 10 y 11)."""
    try:
        raiz.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(raiz.winfo_id())
        valor = ctypes.c_int(1)
        for atributo in (20, 19):
            resultado = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, atributo, ctypes.byref(valor), ctypes.sizeof(valor)
            )
            if resultado == 0:
                break
    except Exception:  # noqa: BLE001 - solo es un adorno
        pass


CANDADO = None
EVENTO = None
EVENTO_MOSTRAR = "Local\\SnaplyAI_mostrar"


def tomar_turno():
    """Crea un candado de Windows para una sola copia.

    Devuelve el candado si esta es la primera copia, False si ya hay otra
    abierta, y True si Windows no deja usar el candado (la app sigue).
    """
    global CANDADO
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        kernel32.CreateMutexW.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p
        ]
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        candado = kernel32.CreateMutexW(None, 1, "Local\\SnaplyAI")
        error = ctypes.get_last_error()
    except (OSError, AttributeError):
        return True
    if not candado:
        return True
    if error == 183:  # ERROR_ALREADY_EXISTS: otra copia tiene el candado
        kernel32.CloseHandle(candado)
        return False
    CANDADO = candado
    return candado


def crear_evento_mostrar():
    """Evento que despierta a la copia abierta cuando se abre otra."""
    global EVENTO
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateEventW.restype = ctypes.c_void_p
        kernel32.CreateEventW.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p
        ]
        EVENTO = kernel32.CreateEventW(None, 0, 0, EVENTO_MOSTRAR)
    except (OSError, AttributeError):
        EVENTO = None


def avisar_mostrar():
    """Pide a la copia abierta que muestre su ventana."""
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenEventW.restype = ctypes.c_void_p
        kernel32.OpenEventW.argtypes = [
            ctypes.c_uint, ctypes.c_int, ctypes.c_wchar_p
        ]
        kernel32.SetEvent.argtypes = [ctypes.c_void_p]
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        evento = kernel32.OpenEventW(0x0002, 0, EVENTO_MOSTRAR)
    except (OSError, AttributeError):
        return False
    if not evento:
        return False
    try:
        kernel32.SetEvent(evento)
    finally:
        kernel32.CloseHandle(evento)
    return True


def traer_al_frente():
    """Sube al frente la ventana de la copia abierta, si no responde."""
    try:
        user32 = ctypes.windll.user32
        user32.FindWindowW.restype = ctypes.c_void_p
        user32.FindWindowW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
        user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
        user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
        user32.BringWindowToTop.argtypes = [ctypes.c_void_p]
        ventana = user32.FindWindowW(None, "SnaplyAI")
        if not ventana:
            return False
        user32.ShowWindow(ventana, 9)  # SW_RESTORE: la muestra y la sube
        user32.BringWindowToTop(ventana)
        user32.SetForegroundWindow(ventana)
    except (OSError, AttributeError):
        return False
    return True


def entregar_a_la_abierta(rutas):
    """Deja las fotos para la copia de la app que ya está abierta."""
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with ENTRADA_FILE.open("a", encoding="utf-8") as archivo:
            for ruta in rutas:
                archivo.write(str(ruta) + "\n")
    except OSError:
        return False
    return True


def main():
    if tomar_turno() is False:
        iniciales = [
            argumento for argumento in sys.argv[1:]
            if Path(argumento).suffix.lower() in SUFIJOS
        ]
        if iniciales:
            entregar_a_la_abierta(iniciales)
        if not avisar_mostrar():
            traer_al_frente()
        return
    crear_evento_mostrar()
    raiz = None
    if TkinterDnD is not None:
        try:
            raiz = TkinterDnD.Tk()
        except Exception:  # noqa: BLE001 - sin arrastrar y soltar, pero con ventana
            raiz = None
    if raiz is None:
        raiz = tk.Tk()
    raiz.configure(bg=FONDO)
    iniciales = [
        argumento for argumento in sys.argv[1:]
        if Path(argumento).suffix.lower() in SUFIJOS
    ]
    App(raiz, iniciales)
    barra_titulo_oscuro(raiz)
    raiz.mainloop()


if __name__ == "__main__":
    main()
