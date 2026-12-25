"""Instalador y desinstalador de SnaplyAI, para el usuario de Windows.

Un solo programa hace las dos cosas: si se llama «Uninstall SnaplyAI.exe» o
recibe «--uninstall», quita la app; si no, la instala. No necesita
administrador: todo va a la carpeta del usuario.
"""

import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import time
import tkinter as tk
import winreg
from pathlib import Path

APP = "SnaplyAI"
VERSION = "2.5"
EXE_APP = "SnaplyAI.exe"
EXE_QUITAR = "Uninstall SnaplyAI.exe"
ARCHIVOS = (
    "SnaplyAI.exe", "icono.ico", "logo.png", "README.txt"
)
CLAVE_DESINSTALACION = (
    r"Software\Microsoft\Windows\CurrentVersion\Uninstall\SnaplyAI"
)
FONDO = "#07070f"
TARJETA = "#0d1330"
TEXTO = "#eef1ff"
TEXTO_SUAVE = "#8b93c4"
ACENTO = "#ff2e88"


def carpeta_origen():
    """Carpeta con los archivos de la app (también dentro del instalador)."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def carpeta_app():
    """Donde se instala: la carpeta del usuario, sin administrador."""
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "Programs" / APP


def carpeta_inicio():
    """Menú Inicio: Programs."""
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs"


def carpeta_escritorio():
    """Escritorio real, también si Windows lo tiene en OneDrive."""
    bufer = ctypes.create_unicode_buffer(260)
    try:
        ctypes.windll.shell32.SHGetFolderPathW(None, 0x0010, None, 0, bufer)
    except (AttributeError, OSError):
        pass
    return Path(bufer.value) if bufer.value else Path.home() / "Desktop"


def crear_acceso(destino, exe):
    """Crea un acceso directo (.lnk) al programa, con su icono."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    guion = (
        "$w = New-Object -ComObject WScript.Shell\n"
        f"$s = $w.CreateShortcut('{destino}')\n"
        f"$s.TargetPath = '{exe}'\n"
        f"$s.WorkingDirectory = '{exe.parent}'\n"
        f"$s.IconLocation = '{exe},0'\n"
        f"$s.Description = '{APP}'\n"
        "$s.Save()\n"
    )
    try:
        proceso = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", guion],
            capture_output=True, timeout=60, creationflags=0x08000000,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return proceso.returncode == 0 and destino.exists()


def registrar(destino, exe):
    """Pone SnaplyAI en la lista de programas de Windows, con su quitar."""
    quitar = destino / EXE_QUITAR
    tamano = sum(
        archivo.stat().st_size for archivo in destino.glob("*")
        if archivo.is_file()
    ) // 1024
    datos = {
        "DisplayName": (APP, winreg.REG_SZ),
        "DisplayVersion": (VERSION, winreg.REG_SZ),
        "Publisher": (APP, winreg.REG_SZ),
        "DisplayIcon": (f"{exe},0", winreg.REG_SZ),
        "InstallLocation": (str(destino), winreg.REG_SZ),
        "UninstallString": (f'"{quitar}" --uninstall', winreg.REG_SZ),
        "QuietUninstallString": (f'"{quitar}" --uninstall --quiet', winreg.REG_SZ),
        "NoModify": (1, winreg.REG_DWORD),
        "NoRepair": (1, winreg.REG_DWORD),
        "EstimatedSize": (tamano, winreg.REG_DWORD),
    }
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CLAVE_DESINSTALACION) as clave:
        for nombre, (valor, tipo) in datos.items():
            winreg.SetValueEx(clave, nombre, 0, tipo, valor)


def quitar_registro():
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, CLAVE_DESINSTALACION)
    except FileNotFoundError:
        pass


def quitar_accesos():
    for ruta in (carpeta_inicio() / f"{APP}.lnk",
                 carpeta_escritorio() / f"{APP}.lnk"):
        try:
            ruta.unlink()
        except OSError:
            pass


def instalar(destino, acceso_escritorio):
    """Copia la app, hace los accesos y apunta el quitar. Devuelve un texto."""
    origen = carpeta_origen()
    destino.mkdir(parents=True, exist_ok=True)
    copiados = 0
    for nombre in ARCHIVOS:
        archivo = origen / nombre
        if archivo.exists():
            shutil.copy2(archivo, destino / nombre)
            copiados += 1
    exe = destino / EXE_APP
    if not exe.exists():
        raise OSError(f"The app is not in the setup: {EXE_APP}")
    if getattr(sys, "frozen", False):
        shutil.copy2(Path(sys.executable), destino / EXE_QUITAR)
    crear_acceso(carpeta_inicio() / f"{APP}.lnk", exe)
    if acceso_escritorio:
        crear_acceso(carpeta_escritorio() / f"{APP}.lnk", exe)
    registrar(destino, exe)
    return f"{copiados} file(s) copied to {destino}"


def quitar_archivos(destino, borrar_datos, propio=None):
    """Borra lo instalado. Deja este programa si se está ejecutando."""
    for hijo in list(destino.iterdir()):
        if propio is not None and hijo.resolve() == propio.resolve():
            continue
        if hijo.name == "datos" and not borrar_datos:
            continue
        try:
            if hijo.is_dir():
                shutil.rmtree(hijo)
            else:
                hijo.unlink()
        except OSError:
            pass


def _borrar_conservando_datos(destino):
    """Borra todo lo de la carpeta menos la carpeta datos."""
    try:
        hijos = list(destino.iterdir())
    except OSError:
        return
    for hijo in hijos:
        if hijo.name == "datos":
            continue
        try:
            if hijo.is_dir():
                shutil.rmtree(hijo)
            else:
                hijo.unlink()
        except OSError:
            pass


def _limpiar_una_vez(destino, conservar_datos):
    """Borra la carpeta, o todo menos datos. True si ya no queda nada que borrar."""
    if not destino.exists():
        return True
    if not conservar_datos:
        try:
            shutil.rmtree(destino)
        except OSError:
            return False
        return True
    _borrar_conservando_datos(destino)
    try:
        quedan = [hijo for hijo in destino.iterdir() if hijo.name != "datos"]
    except OSError:
        return False
    if not quedan:
        try:
            destino.rmdir()
        except OSError:
            pass
    return not quedan


def limpiar_carpeta(destino, conservar_datos=False):
    """Termina de borrar la carpeta desde una copia en la carpeta temporal."""
    if not getattr(sys, "frozen", False):
        _limpiar_una_vez(destino, conservar_datos)
        return
    copia = Path(tempfile.gettempdir()) / "snaply_limpiar.exe"
    try:
        shutil.copy2(Path(sys.executable), copia)
        argumentos = [str(copia), "--limpiar", str(destino)]
        if conservar_datos:
            argumentos.append("--conservar-datos")
        subprocess.Popen(argumentos)
    except OSError:
        pass


def borrar_cuando_cierre(destino, conservar_datos=False):
    """Espera a que el desinstalador cierre y borra su carpeta.

    Windows no deja borrar un programa que está abierto, así que se prueba
    una vez por segundo, hasta un minuto. Con conservar_datos deja la
    carpeta datos, con lo guardado del usuario.
    """
    for _ in range(60):
        time.sleep(1)
        if _limpiar_una_vez(destino, conservar_datos):
            return


class Ventana:
    """La ventana del instalador y del desinstalador."""

    def __init__(self, quitar):
        self.quitar = quitar
        self.destino = carpeta_app()
        self.raiz = tk.Tk()
        self.raiz.title(f"{APP} setup" if not quitar else f"Remove {APP}")
        self.raiz.configure(bg=FONDO)
        self.raiz.resizable(False, False)
        try:
            self.raiz.iconbitmap(default=str(carpeta_origen() / "icono.ico"))
        except tk.TclError:
            pass
        self._crear()
        self.raiz.mainloop()

    def _crear(self):
        marco = tk.Frame(self.raiz, bg=TARJETA, padx=24, pady=20)
        marco.pack(padx=16, pady=16)
        logo = carpeta_origen() / "logo.png"
        self._imagen = None
        if logo.exists():
            from PIL import Image, ImageTk
            with Image.open(logo) as original:
                imagen = original.convert("RGBA")
            alto = 64
            ancho = max(1, round(imagen.width * alto / imagen.height))
            self._imagen = ImageTk.PhotoImage(
                imagen.resize((ancho, alto), Image.Resampling.LANCZOS)
            )
            tk.Label(marco, image=self._imagen, bg=TARJETA).pack(anchor="w")
        tk.Label(
            marco,
            text=f"Remove {APP} from this PC" if self.quitar
            else f"Install {APP} for this user",
            bg=TARJETA, fg=TEXTO, font=("Segoe UI", 15, "bold"), anchor="w",
        ).pack(anchor="w", pady=(10, 4))
        tk.Label(
            marco,
            text=(
                "The app is removed. No administrator is needed."
                if self.quitar
                else "The app goes in your own folder. No administrator is needed."
            ),
            bg=TARJETA, fg=TEXTO_SUAVE, font=("Segoe UI", 9), anchor="w",
        ).pack(anchor="w")
        tk.Label(
            marco, text=str(self.destino), bg=TARJETA, fg=TEXTO_SUAVE,
            font=("Consolas", 8), anchor="w", justify="left", wraplength=460,
        ).pack(anchor="w", pady=(6, 10))
        self.var_extra = tk.BooleanVar(value=False if self.quitar else True)
        tk.Checkbutton(
            marco,
            text="Also delete the saved data (photos, texts, activity)"
            if self.quitar else "Create a shortcut on the Desktop",
            variable=self.var_extra, bg=TARJETA, fg=TEXTO, selectcolor=FONDO,
            activebackground=TARJETA, activeforeground=TEXTO, anchor="w",
            font=("Segoe UI", 9), highlightthickness=0, bd=0,
        ).pack(anchor="w")
        self.estado = tk.Label(
            marco, text="", bg=TARJETA, fg=TEXTO_SUAVE, font=("Segoe UI", 9),
            anchor="w", wraplength=460, justify="left",
        )
        self.estado.pack(anchor="w", pady=(10, 0))
        botones = tk.Frame(marco, bg=TARJETA)
        botones.pack(fill="x", pady=(14, 0))
        self.boton = tk.Button(
            botones, text="Remove" if self.quitar else "Install",
            command=self._hacer, bg=ACENTO, fg="#ffffff", bd=0,
            activebackground="#ff5ea3", activeforeground="#ffffff",
            font=("Segoe UI", 10, "bold"), padx=18, pady=6, cursor="hand2",
        )
        self.boton.pack(side="right")
        self.boton_abrir = tk.Button(
            botones, text=f"Open {APP}", command=self._abrir, bg="#1b2350",
            fg=TEXTO, bd=0, activebackground="#2a3166", activeforeground=TEXTO,
            font=("Segoe UI", 10), padx=14, pady=6, cursor="hand2",
            state="disabled",
        )
        self.boton_abrir.pack(side="right", padx=(0, 8))

    def _hacer(self):
        self.boton.configure(state="disabled")
        self.raiz.update_idletasks()
        try:
            if self.quitar:
                self._quitar()
            else:
                texto = instalar(self.destino, self.var_extra.get())
                self.estado.configure(text=f"{APP} is installed. {texto}")
                self.boton_abrir.configure(state="normal")
        except OSError as error:
            self.estado.configure(text=f"Could not do it: {error}")
            self.boton.configure(state="normal")
            return
        self.boton.configure(text="Close", state="normal", command=self._cerrar)

    def _quitar(self):
        propio = Path(sys.executable) if getattr(sys, "frozen", False) else None
        quitar_accesos()
        quitar_registro()
        borrar_datos = bool(self.var_extra.get())
        quitar_archivos(self.destino, borrar_datos, propio)
        self.estado.configure(text=f"{APP} is removed.")
        if propio is not None:
            limpiar_carpeta(self.destino, not borrar_datos)

    def _cerrar(self):
        self.raiz.destroy()

    def _abrir(self):
        exe = self.destino / EXE_APP
        try:
            subprocess.Popen([str(exe)], cwd=str(self.destino))
        except OSError as error:
            self.estado.configure(text=f"Could not open {APP}: {error}")


def app_abierta():
    """True si SnaplyAI está corriendo en este usuario."""
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenMutexW.restype = ctypes.c_void_p
        kernel32.OpenMutexW.argtypes = [
            ctypes.c_uint, ctypes.c_int, ctypes.c_wchar_p
        ]
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel32.OpenMutexW(0x00100000, 0, "Local\\SnaplyAI")
    except (OSError, AttributeError):
        return False
    if not handle:
        return False
    kernel32.CloseHandle(handle)
    return True


def esperar_cierre_app(segundos=20):
    """Espera a que la app se cierre para poder copiar los archivos."""
    fin = time.time() + segundos
    while time.time() < fin:
        if not app_abierta():
            return True
        time.sleep(0.3)
    return not app_abierta()


def aviso(titulo, texto, error=False):
    """Cartel de Windows, sin ventana propia."""
    try:
        ctypes.windll.user32.MessageBoxW(
            None, texto, titulo, 0x10 if error else 0x40
        )
    except (OSError, AttributeError):
        pass


def actualizar_silencioso(destino=None):
    """Instala la versión nueva sin ventana y abre la app otra vez."""
    esperar_cierre_app()
    destino = destino or carpeta_app()
    try:
        instalar(destino, acceso_escritorio=False)
    except OSError as error:
        aviso("SnaplyAI update", f"Could not install the update: {error}", True)
        return 1
    exe = destino / EXE_APP
    try:
        subprocess.Popen([str(exe)], cwd=str(destino))
    except OSError as error:
        aviso("SnaplyAI update", f"Could not open {APP}: {error}", True)
        return 1
    return 0


def es_desinstalacion():
    if "--uninstall" in sys.argv:
        return True
    return Path(sys.argv[0]).name.lower().startswith("uninstall")


def destino_argumentos():
    """Carpeta de --dest CARPETA, si es una ruta absoluta."""
    if "--dest" in sys.argv:
        indice = sys.argv.index("--dest") + 1
        if indice < len(sys.argv):
            candidato = Path(sys.argv[indice])
            if candidato.is_absolute():
                return candidato
    return None


def instalar_silencioso(destino=None, acceso_escritorio=True):
    """Instala sin ventana (--quiet o --install). Devuelve 0 si va bien."""
    destino = destino or carpeta_app()
    try:
        instalar(destino, acceso_escritorio)
    except OSError as error:
        aviso("SnaplyAI setup", f"Could not install SnaplyAI: {error}", True)
        return 1
    return 0


def desinstalar_silencioso(destino=None, borrar_datos=False):
    """Quita la app sin ventana (--uninstall --quiet). Devuelve 0 si va bien."""
    destino = destino or carpeta_app()
    propio = Path(sys.executable) if getattr(sys, "frozen", False) else None
    quitar_accesos()
    quitar_registro()
    try:
        if destino.exists():
            quitar_archivos(destino, borrar_datos, propio)
        limpiar_carpeta(destino, not borrar_datos)
    except OSError as error:
        aviso("Remove SnaplyAI", f"Could not remove SnaplyAI: {error}", True)
        return 1
    return 0


def main():
    argumentos = [str(arg).lower() for arg in sys.argv[1:]]
    if "--limpiar" in sys.argv:
        indice = sys.argv.index("--limpiar") + 1
        destino = Path(sys.argv[indice]) if indice < len(sys.argv) else None
        if destino is not None:
            borrar_cuando_cierre(destino, "--conservar-datos" in sys.argv)
        return
    if "--update" in sys.argv:
        sys.exit(actualizar_silencioso(destino_argumentos()))
    if "--quiet" in argumentos and es_desinstalacion():
        sys.exit(desinstalar_silencioso(
            destino_argumentos(), "--remove-data" in argumentos
        ))
    if "--quiet" in argumentos or "--install" in argumentos:
        sys.exit(instalar_silencioso(
            destino_argumentos(), "--no-desktop" not in argumentos
        ))
    Ventana(es_desinstalacion())


if __name__ == "__main__":
    main()
