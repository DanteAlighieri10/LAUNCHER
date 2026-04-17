"""
Gestor de Java — detecta la versión necesaria e instala automáticamente.
"""
import os
import sys
import platform
import subprocess
import shutil
import tarfile
import zipfile
import threading
import logging
from typing import Optional, Tuple, Callable

from core.config import JAVA_DIR, JAVA_DOWNLOADS

log = logging.getLogger("tinker.java")


# ── Helpers de versión ───────────────────────────────────────────────────────

def _parse_mc_version(ver: str) -> Tuple[int, ...]:
    """'1.20.4' → (1, 20, 4)"""
    parts = ver.split(".")
    nums = []
    for p in parts:
        try:
            nums.append(int(p))
        except ValueError:
            nums.append(0)
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums)


def required_java_key(mc_version: str) -> str:
    """Devuelve 'java8', 'java17' o 'java21' según la versión de Minecraft."""
    v = _parse_mc_version(mc_version)
    v117 = (1, 17, 0)
    v1205 = (1, 20, 5)
    if v >= v1205:
        return "java21"
    elif v >= v117:
        return "java17"
    else:
        return "java8"


# ── Detección del sistema ───────────────────────────────────────────────────

def _platform_key() -> str:
    system = platform.system()
    machine = platform.machine().lower()
    if system == "Windows":
        return "windows_x64"
    elif system == "Darwin":
        return "mac_aarch64" if "arm" in machine or "aarch64" in machine else "mac_x64"
    else:
        return "linux_x64"


def _java_exe(java_home: str) -> str:
    if platform.system() == "Windows":
        return os.path.join(java_home, "bin", "java.exe")
    return os.path.join(java_home, "bin", "java")


# ── Búsqueda de Java instalado ──────────────────────────────────────────────

def _get_java_version(java_path: str) -> Optional[Tuple[int, ...]]:
    """Ejecuta java -version y extrae el número de versión."""
    try:
        result = subprocess.run(
            [java_path, "-version"],
            capture_output=True, text=True, timeout=10
        )
        output = result.stderr + result.stdout
        # Busca patrones: "1.8.0_392", "17.0.9", "21.0.1"
        import re
        m = re.search(r'(\d+)\.(\d+)\.(\d+)', output)
        if m:
            major = int(m.group(1))
            if major == 1:          # Java 8 reporta "1.8.x"
                major = int(m.group(2))
            return (major, int(m.group(3)))
        m2 = re.search(r'version "(\d+)', output)
        if m2:
            return (int(m2.group(1)), 0)
    except Exception:
        pass
    return None


def find_java_in_system(min_major: int) -> Optional[str]:
    """Busca Java en el sistema con versión >= min_major."""
    candidates = []

    # 1. java en PATH
    java_in_path = shutil.which("java")
    if java_in_path:
        candidates.append(java_in_path)

    # 2. JAVA_HOME
    java_home = os.environ.get("JAVA_HOME")
    if java_home:
        exe = _java_exe(java_home)
        if os.path.isfile(exe):
            candidates.append(exe)

    # 3. Ubicaciones estándar
    system = platform.system()
    if system == "Windows":
        for base in [r"C:\Program Files\Java", r"C:\Program Files\Eclipse Adoptium",
                     r"C:\Program Files\Microsoft", r"C:\Program Files\Eclipse Foundation"]:
            if os.path.isdir(base):
                for d in os.listdir(base):
                    exe = os.path.join(base, d, "bin", "java.exe")
                    if os.path.isfile(exe):
                        candidates.append(exe)
    elif system == "Darwin":
        for glob_base in ["/Library/Java/JavaVirtualMachines",
                          "/usr/local/opt"]:
            if os.path.isdir(glob_base):
                for d in os.listdir(glob_base):
                    for suffix in ["Contents/Home", ""]:
                        exe = os.path.join(glob_base, d, suffix, "bin", "java")
                        if os.path.isfile(exe):
                            candidates.append(exe)
    else:
        for base in ["/usr/lib/jvm", "/usr/local/lib/jvm", "/opt/java", "/opt/jdk"]:
            if os.path.isdir(base):
                for d in os.listdir(base):
                    exe = os.path.join(base, d, "bin", "java")
                    if os.path.isfile(exe):
                        candidates.append(exe)

    for exe in candidates:
        ver = _get_java_version(exe)
        if ver and ver[0] >= min_major:
            log.info(f"Java encontrado: {exe} (v{ver})")
            return exe

    return None


def find_tinker_java(java_key: str) -> Optional[str]:
    """Busca Java previamente instalado por TinkerCraft Launcher."""
    target = os.path.join(JAVA_DIR, java_key)
    if not os.path.isdir(target):
        return None
    for root, dirs, files in os.walk(target):
        for f in files:
            if f in ("java", "java.exe"):
                full = os.path.join(root, f)
                if _get_java_version(full):
                    return full
    return None


def get_java_for_mc(mc_version: str) -> Tuple[Optional[str], str]:
    """
    Devuelve (ruta_java, java_key) para la versión de MC dada.
    Acepta cualquier Java >= version minima requerida (Java 23 es valido para todo).
    """
    java_key = required_java_key(mc_version)
    min_major = {"java8": 8, "java17": 17, "java21": 21}[java_key]

    # 1. Java de TinkerCraft Launcher (version especifica instalada por el launcher)
    tinker_java = find_tinker_java(java_key)
    if tinker_java:
        return tinker_java, java_key

    # 2. Java del sistema >= version minima requerida
    system_java = find_java_in_system(min_major)
    if system_java:
        return system_java, java_key

    # 3. Si pide Java 8 o 17, intentar con Java mas nuevo disponible (23+)
    #    Minecraft acepta Java mas nuevo que el minimo en versiones modernas
    if min_major < 21:
        system_java = find_java_in_system(21)
        if system_java:
            log.info(f"Usando Java moderno (>={min_major} requerido) para MC {mc_version}")
            return system_java, java_key

    return None, java_key


# ── Descarga e instalación ──────────────────────────────────────────────────

def install_java(
    java_key: str,
    progress_cb: Optional[Callable[[int, str], None]] = None,
    done_cb: Optional[Callable[[bool, str], None]] = None,
):
    """
    Descarga e instala la versión de Java en JAVA_DIR/java_key.
    Llama a progress_cb(percent, mensaje) y done_cb(ok, java_exe_path).
    """
    def _run():
        try:
            import requests
            plat_key = _platform_key()
            info = JAVA_DOWNLOADS.get(java_key)
            if not info:
                raise ValueError(f"Java key desconocido: {java_key}")

            url = info.get(plat_key)
            if not url:
                raise ValueError(f"No hay descarga para plataforma: {plat_key}")

            target_dir = os.path.join(JAVA_DIR, java_key)
            os.makedirs(target_dir, exist_ok=True)

            # Nombre del archivo
            filename = url.split("/")[-1].split("?")[0]
            archive_path = os.path.join(target_dir, filename)

            # ── Descargar ────────────────────────────────────────────────
            log.info(f"Descargando Java ({java_key}) desde {url}")
            if progress_cb:
                progress_cb(0, f"Descargando Java {info['version_str']}...")

            r = requests.get(url, stream=True, timeout=60)
            r.raise_for_status()
            total = int(r.headers.get("content-length", 0))
            downloaded = 0
            chunk_size = 65536

            with open(archive_path, "wb") as f:
                for chunk in r.iter_content(chunk_size=chunk_size):
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total and progress_cb:
                            pct = int(downloaded / total * 70)
                            progress_cb(pct, f"Descargando Java {info['version_str']}... {downloaded//1024//1024}MB")

            # ── Extraer ──────────────────────────────────────────────────
            if progress_cb:
                progress_cb(72, "Extrayendo Java...")

            if filename.endswith(".zip"):
                with zipfile.ZipFile(archive_path, "r") as z:
                    z.extractall(target_dir)
            else:
                with tarfile.open(archive_path, "r:gz") as t:
                    t.extractall(target_dir)

            os.remove(archive_path)

            if progress_cb:
                progress_cb(95, "Verificando instalación...")

            # Buscar el ejecutable extraído
            java_exe = find_tinker_java(java_key)
            if not java_exe:
                raise FileNotFoundError("No se encontró java en el directorio extraído")

            log.info(f"Java instalado: {java_exe}")
            if progress_cb:
                progress_cb(100, "Java instalado correctamente")
            if done_cb:
                done_cb(True, java_exe)

        except Exception as e:
            log.error(f"Error instalando Java: {e}")
            if done_cb:
                done_cb(False, str(e))

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    return t
