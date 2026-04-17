"""
Gestor de versiones de Minecraft.
Obtiene la lista completa desde Mojang y gestiona la instalación.
"""
import os
import json
import time
import logging
import threading
from typing import List, Dict, Optional, Callable, Tuple

import requests

from core.config import MINECRAFT_DIR, CACHE_DIR

log = logging.getLogger("tinker.versions")

VERSION_MANIFEST = "https://launchermeta.mojang.com/mc/game/version_manifest_v2.json"
CACHE_FILE       = os.path.join(CACHE_DIR, "version_manifest.json")
CACHE_TTL        = 3600  # 1 hora


class MCVersion:
    def __init__(self, data: dict):
        self.id           = data.get("id", "")
        self.type         = data.get("type", "release")      # release | snapshot | old_beta | old_alpha
        self.url          = data.get("url", "")
        self.release_time = data.get("releaseTime", "")
        self.sha1         = data.get("sha1", "")

    @property
    def type_label(self) -> str:
        labels = {
            "release":   "Release",
            "snapshot":  "Snapshot",
            "old_beta":  "Beta",
            "old_alpha": "Alpha",
        }
        return labels.get(self.type, self.type)

    @property
    def display_name(self) -> str:
        return self.id

    def is_installed(self) -> bool:
        ver_dir = os.path.join(MINECRAFT_DIR, "versions", self.id)
        jar     = os.path.join(ver_dir, f"{self.id}.jar")
        json_f  = os.path.join(ver_dir, f"{self.id}.json")
        return os.path.isfile(jar) and os.path.isfile(json_f)

    def __repr__(self):
        return f"<MCVersion {self.id} ({self.type})>"


# ── Caché y obtención de versiones ──────────────────────────────────────────

def _load_cache() -> Optional[dict]:
    try:
        if not os.path.exists(CACHE_FILE):
            return None
        mtime = os.path.getmtime(CACHE_FILE)
        if time.time() - mtime > CACHE_TTL:
            return None
        with open(CACHE_FILE) as f:
            return json.load(f)
    except Exception:
        return None


def _save_cache(data: dict):
    try:
        with open(CACHE_FILE, "w") as f:
            json.dump(data, f)
    except Exception as e:
        log.warning(f"No se pudo guardar caché: {e}")


def fetch_version_list(force_refresh: bool = False) -> Tuple[List[MCVersion], str]:
    """
    Retorna (lista_de_versiones, latest_release).
    Usa caché si está disponible y no ha expirado.
    """
    manifest = None

    if not force_refresh:
        manifest = _load_cache()

    if manifest is None:
        try:
            log.info("Descargando version manifest...")
            r = requests.get(VERSION_MANIFEST, timeout=15)
            r.raise_for_status()
            manifest = r.json()
            _save_cache(manifest)
        except Exception as e:
            log.error(f"Error al obtener versiones: {e}")
            # Intentar usar caché aunque esté expirado
            manifest = _load_cache()
            if manifest is None:
                # Devolver versiones hardcoded mínimas
                return _fallback_versions(), "1.21.4"

    versions  = [MCVersion(v) for v in manifest.get("versions", [])]
    latest    = manifest.get("latest", {}).get("release", "")
    return versions, latest


def _fallback_versions() -> List[MCVersion]:
    """Versiones de respaldo si no hay internet."""
    releases = [
        "1.21.4","1.21.3","1.21.1","1.21","1.20.6","1.20.4","1.20.2","1.20.1","1.20",
        "1.19.4","1.19.3","1.19.2","1.19.1","1.19","1.18.2","1.18.1","1.18",
        "1.17.1","1.17","1.16.5","1.16.4","1.16.3","1.16.2","1.16.1","1.16",
        "1.15.2","1.15.1","1.15","1.14.4","1.14.3","1.14.2","1.14.1","1.14",
        "1.13.2","1.13.1","1.13","1.12.2","1.12.1","1.12",
        "1.11.2","1.11","1.10.2","1.10","1.9.4","1.9.2","1.9",
        "1.8.9","1.8.8","1.8","1.7.10","1.7.2",
    ]
    return [MCVersion({"id": v, "type": "release", "url": "", "releaseTime": ""}) for v in releases]


# ── Instalación de versiones ─────────────────────────────────────────────────

def install_version(
    version_id: str,
    java_path: str,
    progress_cb: Optional[Callable[[int, str], None]] = None,
    done_cb: Optional[Callable[[bool, str], None]] = None,
):
    """
    Instala una versión de Minecraft usando minecraft_launcher_lib.
    """
    def _run():
        try:
            import minecraft_launcher_lib as mcl

            total_files = [0]
            done_files  = [0]

            callbacks = {}
            if progress_cb:
                def set_status(s):
                    pct = int(done_files[0] / max(total_files[0], 1) * 100)
                    progress_cb(min(pct, 99), s)

                def set_max(n):
                    total_files[0] = max(n, 1)

                def set_progress(n):
                    done_files[0] = n
                    pct = int(n / max(total_files[0], 1) * 100)
                    progress_cb(min(pct, 99), f"Descargando {version_id}... ({n}/{total_files[0]} archivos)")

                callbacks = {
                    "setStatus":   set_status,
                    "setMax":      set_max,
                    "setProgress": set_progress,
                }

            log.info(f"Instalando versión {version_id}...")
            # Parámetro correcto es 'version', no 'versionid'
            mcl.install.install_minecraft_version(
                version=version_id,
                minecraft_directory=MINECRAFT_DIR,
                callback=callbacks,
            )

            if progress_cb:
                progress_cb(100, f"¡{version_id} instalado correctamente!")
            if done_cb:
                done_cb(True, version_id)

        except Exception as e:
            log.error(f"Error instalando {version_id}: {e}", exc_info=True)
            if done_cb:
                done_cb(False, str(e))

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    return t


def _patch_version_json(version_id: str, minecraft_dir: str):
    """
    Parcha el JSON de una versión de Fabric/Forge para evitar KeyError 'value'
    en minecraft_launcher_lib. Algunos argumentos JVM no tienen campo 'value'.
    """
    import json
    ver_json = os.path.join(minecraft_dir, "versions", version_id, f"{version_id}.json")
    if not os.path.exists(ver_json):
        return
    try:
        with open(ver_json, encoding="utf-8") as f:
            data = json.load(f)
        modified = False
        for section in ("jvm", "game"):
            args = data.get("arguments", {}).get(section, [])
            for i, arg in enumerate(args):
                if isinstance(arg, dict) and "value" not in arg:
                    args[i]["value"] = []
                    modified = True
        if modified:
            with open(ver_json, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            log.info(f"JSON parchado: {version_id}")
    except Exception as e:
        log.warning(f"No se pudo parchar JSON {version_id}: {e}")


def get_launch_command(
    version_id: str,
    java_path: str,
    username: str,
    uuid: str,
    access_token: str,
    ram_mb: int = 4096,
    custom_resolution: bool = False,
    width: int = 854,
    height: int = 480,
    server: str = "",
    port: int = 25565,
) -> List[str]:
    """
    Genera el comando completo para lanzar Minecraft.
    """
    import minecraft_launcher_lib as mcl

    # Construir options con los campos correctos de MinecraftOptions
    options: dict = {
        "username":        username,
        "uuid":            uuid,
        "token":           access_token,
        "executablePath":  java_path,
        "launcherName":    "TinkerCraftLauncher",
        "launcherVersion": "2.1.4",
        "jvmArguments": [
            f"-Xmx{ram_mb}M",
            "-Xms512M",
            "-XX:+UnlockExperimentalVMOptions",
            "-XX:+UseG1GC",
            "-XX:G1NewSizePercent=20",
            "-XX:G1ReservePercent=20",
            "-XX:MaxGCPauseMillis=50",
            "-XX:G1HeapRegionSize=32M",
            "-Dfml.ignoreInvalidMinecraftCertificates=true",
        ],
    }

    if custom_resolution:
        options["customResolution"] = True
        options["resolutionWidth"]  = str(width)
        options["resolutionHeight"] = str(height)

    # Conectar directamente a un servidor si se especifica
    if server:
        options["server"] = server
        options["port"]   = str(port)

    # Parchar JSON para evitar KeyError 'value' en versiones Fabric/Forge
    _patch_version_json(version_id, MINECRAFT_DIR)

    command = mcl.command.get_minecraft_command(
        version=version_id,
        minecraft_directory=MINECRAFT_DIR,
        options=options,
    )

    # Asegurar que el primer elemento sea el java_path correcto
    if command:
        exe = command[0]
        if exe in ("java", "java.exe") or not os.path.isabs(exe):
            command[0] = java_path

    # Agregar idioma español si no está ya en el comando
    if "--lang" not in command:
        command += ["--lang", "es_es"]

    return command
