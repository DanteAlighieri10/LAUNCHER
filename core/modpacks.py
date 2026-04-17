"""
Gestor de packs de mods del servidor.

Los packs se definen en un JSON público (GitHub, servidor web, etc.)
El admin del servidor sube el JSON con la lista de packs y URLs de descarga.

Formato del JSON (packs.json):
[
  {
    "id": "survival-v1",
    "name": "Survival Pack v1",
    "description": "Mods oficiales del servidor Survival",
    "mc_version": "1.20.4",
    "loader": "fabric",
    "version": "1.0.0",
    "author": "TinkerCraft Admin",
    "color": "#e91e8c",
    "banner_url": "",
    "mods": [
      {
        "name": "Sodium",
        "filename": "sodium-fabric-0.5.8+mc1.20.4.jar",
        "url": "https://cdn.modrinth.com/data/.../sodium.jar",
        "size_mb": 1.2,
        "required": true
      }
    ]
  }
]
"""
import os
import json
import time
import shutil
import logging
import threading
import requests
from typing import List, Dict, Optional, Callable

from core.config import MODPACKS_URL, LAUNCHER_DATA, MINECRAFT_DIR

log = logging.getLogger("tinker.modpacks")

CACHE_FILE     = os.path.join(LAUNCHER_DATA, "modpacks_cache.json")
CACHE_TTL      = 300   # 5 minutos
HEADERS        = {"User-Agent": "TinkerLauncher/2.1.4"}
MC_MODS_DIR    = os.path.join(MINECRAFT_DIR, "mods")
INSTALLED_FILE = os.path.join(LAUNCHER_DATA, "installed_packs.json")


class ModPack:
    def __init__(self, data: dict):
        self.id          = data.get("id", "")
        self.name        = data.get("name", "Sin nombre")
        self.description = data.get("description", "")
        self.mc_version  = data.get("mc_version", "")
        self.loader      = data.get("loader", "fabric")
        self.version     = data.get("version", "1.0.0")
        self.author      = data.get("author", "Admin")
        self.color       = data.get("color", "#e91e8c")
        self.banner_url  = data.get("banner_url", "")
        self.mods        = data.get("mods", [])
        self.total_size  = sum(m.get("size_mb", 0) for m in self.mods)

    @property
    def mod_count(self) -> int:
        return len(self.mods)

    @property
    def size_str(self) -> str:
        return f"{self.total_size:.1f} MB"


# ── Descarga del JSON de packs ────────────────────────────────────────────────

def _load_cache() -> Optional[list]:
    try:
        if not os.path.exists(CACHE_FILE):
            return None
        if time.time() - os.path.getmtime(CACHE_FILE) > CACHE_TTL:
            return None
        with open(CACHE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _save_cache(data: list):
    try:
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        log.warning(f"No se pudo guardar caché de packs: {e}")


def fetch_packs(force: bool = False) -> tuple[List[ModPack], Optional[str]]:
    """
    Descarga la lista de packs del servidor.
    Retorna (packs, error_msg).
    """
    if not force:
        cached = _load_cache()
        if cached:
            return [ModPack(p) for p in cached], None

    try:
        r = requests.get(MODPACKS_URL, headers=HEADERS, timeout=10)
        r.raise_for_status()
        data = r.json()
        _save_cache(data)
        return [ModPack(p) for p in data], None
    except requests.exceptions.ConnectionError:
        # Intentar usar caché aunque esté expirado
        cached = _load_cache()
        if cached:
            return [ModPack(p) for p in cached], "Sin conexión — mostrando caché"
        return [], "Sin conexión a internet"
    except requests.exceptions.HTTPError as e:
        if e.response.status_code == 404:
            return [], (
                "No se encontró el archivo de packs.\n\n"
                "Para activar esta función, crea un repositorio GitHub con packs.json\n"
                "y actualiza MODPACKS_URL en core/config.py"
            )
        return [], f"Error del servidor: {e}"
    except Exception as e:
        log.error(f"Error descargando packs: {e}")
        return [], str(e)


def fetch_packs_async(
    done_cb: Callable[[List[ModPack], Optional[str]], None],
    force: bool = False,
):
    def _run():
        packs, err = fetch_packs(force)
        done_cb(packs, err)
    threading.Thread(target=_run, daemon=True).start()


# ── Instalación de packs ──────────────────────────────────────────────────────

def _load_installed() -> dict:
    try:
        if os.path.exists(INSTALLED_FILE):
            with open(INSTALLED_FILE, encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return {}


def _save_installed(data: dict):
    try:
        with open(INSTALLED_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception as e:
        log.error(f"Error guardando instalados: {e}")


def is_pack_installed(pack: ModPack) -> bool:
    installed = _load_installed()
    return installed.get(pack.id, {}).get("version") == pack.version


def install_pack(
    pack: ModPack,
    progress_cb: Optional[Callable[[int, str], None]] = None,
    done_cb: Optional[Callable[[bool, str], None]] = None,
):
    """
    Descarga todos los mods del pack a ~/.minecraft/mods/
    Hace backup de los mods actuales primero.
    """
    def _run():
        try:
            os.makedirs(MC_MODS_DIR, exist_ok=True)

            # Crear carpeta temporal del pack
            pack_dir = os.path.join(LAUNCHER_DATA, "pack_download", pack.id)
            os.makedirs(pack_dir, exist_ok=True)

            total = len(pack.mods)
            if total == 0:
                if done_cb: done_cb(False, "El pack no tiene mods")
                return

            # Descargar cada mod
            failed_mods = []
            for i, mod_info in enumerate(pack.mods):
                mod_name = mod_info.get("name", "?")
                mod_url  = mod_info.get("url", "")
                mod_file = mod_info.get("filename", f"mod_{i}.jar")
                dest     = os.path.join(pack_dir, mod_file)

                if progress_cb:
                    pct = int(i / total * 85)
                    progress_cb(pct, f"Descargando {mod_name} ({i+1}/{total})...")

                if not mod_url or mod_url == "URL_DIRECTA_DE_DESCARGA_AQUI":
                    log.warning(f"Mod sin URL válida: {mod_name}")
                    failed_mods.append(f"{mod_name} (sin URL)")
                    continue

                # Descargar con retry
                try:
                    r = requests.get(mod_url, stream=True, timeout=60, headers=HEADERS)
                    r.raise_for_status()
                    with open(dest, "wb") as f:
                        for chunk in r.iter_content(65536):
                            if chunk:
                                f.write(chunk)
                    log.info(f"✓ Descargado: {mod_name}")
                except Exception as e:
                    log.error(f"Error descargando {mod_name}: {e}")
                    failed_mods.append(f"{mod_name} (error: {e})")
                    continue

            if failed_mods and not any(
                os.path.exists(os.path.join(pack_dir, mod_info.get("filename","")))
                for mod_info in pack.mods
            ):
                if done_cb:
                    done_cb(False, f"No se pudo descargar ningún mod:\n" + "\n".join(f"• {m}" for m in failed_mods))
                return

            # Respaldar mods actuales
            if progress_cb:
                progress_cb(87, "Respaldando mods anteriores...")

            backup_dir = os.path.join(MINECRAFT_DIR, f"mods_backup_{int(time.time())}")
            if os.path.isdir(MC_MODS_DIR):
                existing = [f for f in os.listdir(MC_MODS_DIR)
                            if f.endswith((".jar", ".zip"))]
                if existing:
                    os.makedirs(backup_dir, exist_ok=True)
                    for f in existing:
                        try:
                            shutil.move(os.path.join(MC_MODS_DIR, f),
                                        os.path.join(backup_dir, f))
                        except Exception:
                            pass

            # Copiar mods del pack a mods/
            if progress_cb:
                progress_cb(92, "Instalando mods en Minecraft...")

            copied = 0
            for mod_file in os.listdir(pack_dir):
                src = os.path.join(pack_dir, mod_file)
                dst = os.path.join(MC_MODS_DIR, mod_file)
                try:
                    shutil.copy2(src, dst)
                    copied += 1
                except Exception as e:
                    log.warning(f"No se pudo copiar {mod_file}: {e}")

            # Registrar instalado
            installed = _load_installed()
            installed[pack.id] = {
                "version":    pack.version,
                "mc_version": pack.mc_version,
                "name":       pack.name,
                "installed_at": time.strftime("%Y-%m-%d %H:%M"),
                "mods_count": copied,
            }
            _save_installed(installed)

            if progress_cb:
                progress_cb(100, f"✓ {pack.name} instalado ({copied} mods en mods/)")
            if done_cb:
                done_cb(True, f"{copied} mods instalados en ~/.minecraft/mods/")

            # Limpiar temporal
            try:
                shutil.rmtree(pack_dir)
            except Exception:
                pass

        except Exception as e:
            log.error(f"Error instalando pack {pack.name}: {e}", exc_info=True)
            if done_cb:
                done_cb(False, str(e))

    threading.Thread(target=_run, daemon=True).start()


def uninstall_pack(pack: ModPack) -> bool:
    """Elimina los mods del pack de ~/.minecraft/mods/"""
    try:
        installed = _load_installed()
        pack_info = installed.get(pack.id)
        if not pack_info:
            return False

        # Eliminar mods que coincidan con los del pack
        for mod_info in pack.mods:
            mod_file = mod_info.get("filename", "")
            if mod_file:
                path = os.path.join(MC_MODS_DIR, mod_file)
                if os.path.exists(path):
                    os.remove(path)

        del installed[pack.id]
        _save_installed(installed)
        return True
    except Exception as e:
        log.error(f"Error desinstalando pack: {e}")
        return False


# ── Crear pack (para el admin) ────────────────────────────────────────────────

def create_pack_json_from_folder(
    folder: str,
    name: str,
    description: str,
    mc_version: str,
    loader: str,
    version: str = "1.0.0",
    author: str = "Admin",
) -> dict:
    """
    Genera el JSON de un pack leyendo los .jar de una carpeta.
    El admin debe subir los archivos a una CDN y poner las URLs.
    """
    mods = []
    if os.path.isdir(folder):
        for f in os.listdir(folder):
            if f.endswith((".jar", ".zip")):
                size_mb = os.path.getsize(os.path.join(folder, f)) / 1024 / 1024
                mods.append({
                    "name":     os.path.splitext(f)[0],
                    "filename": f,
                    "url":      f"https://TU_CDN/{f}",   # <-- llenar con URL real
                    "size_mb":  round(size_mb, 2),
                    "required": True,
                })

    return {
        "id":          name.lower().replace(" ", "-"),
        "name":        name,
        "description": description,
        "mc_version":  mc_version,
        "loader":      loader,
        "version":     version,
        "author":      author,
        "color":       "#e91e8c",
        "mods":        mods,
    }
