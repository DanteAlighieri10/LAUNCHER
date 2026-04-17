"""
Gestor de perfiles de mods.

Estructura en disco:
  ~/.tinkercraft_launcher/mod_profiles/
    profiles.json              ← metadatos de perfiles
    <profile_id>/              ← carpeta de cada perfil
        mod1.jar
        mod2.jar
        ...

Al lanzar el juego, los mods del perfil activo se copian/enlazan a
~/.minecraft/mods/ (respaldando los existentes).
"""
import os
import sys
import json
import shutil
import logging
import threading
import uuid
from typing import List, Dict, Optional, Callable

from core.config import MODS_DIR, MINECRAFT_DIR

log = logging.getLogger("tinker.mods")

PROFILES_FILE = os.path.join(MODS_DIR, "profiles.json")
MC_MODS_DIR   = os.path.join(MINECRAFT_DIR, "mods")


# ── Estructura de datos ──────────────────────────────────────────────────────

class ModProfile:
    def __init__(self, data: dict):
        self.id          = data.get("id", str(uuid.uuid4())[:8])
        self.name        = data.get("name", "Nuevo Perfil")
        self.description = data.get("description", "")
        self.mc_version  = data.get("mc_version", "")
        self.active      = data.get("active", False)
        self.color       = data.get("color", "#e91e8c")
        self.loader      = data.get("loader", "auto")   # auto|fabric|forge
        self.created     = data.get("created", "")

    @property
    def folder(self) -> str:
        return os.path.join(MODS_DIR, self.id)

    @property
    def mods(self) -> List[str]:
        """Lista de nombres de archivos .jar en el perfil."""
        if not os.path.isdir(self.folder):
            return []
        return sorted([
            f for f in os.listdir(self.folder)
            if f.lower().endswith((".jar", ".zip", ".disabled"))
        ])

    def is_mod_enabled(self, filename: str) -> bool:
        return not filename.endswith(".disabled")

    def to_dict(self) -> dict:
        return {
            "id":          self.id,
            "name":        self.name,
            "description": self.description,
            "mc_version":  self.mc_version,
            "active":      self.active,
            "color":       self.color,
            "loader":      self.loader,
            "created":     self.created,
        }


# ── Carga / Guardado ─────────────────────────────────────────────────────────

def load_profiles() -> List[ModProfile]:
    try:
        if os.path.exists(PROFILES_FILE):
            with open(PROFILES_FILE, encoding="utf-8") as f:
                data = json.load(f)
            return [ModProfile(p) for p in data]
    except Exception as e:
        log.warning(f"No se pudieron cargar perfiles: {e}")
    return []


def save_profiles(profiles: List[ModProfile]):
    try:
        with open(PROFILES_FILE, "w", encoding="utf-8") as f:
            json.dump([p.to_dict() for p in profiles], f, indent=2, ensure_ascii=False)
    except Exception as e:
        log.error(f"Error guardando perfiles: {e}")


def get_active_profile(profiles: List[ModProfile]) -> Optional[ModProfile]:
    for p in profiles:
        if p.active:
            return p
    return None


# ── CRUD de perfiles ─────────────────────────────────────────────────────────

def create_profile(profiles_or_name, name: str = "", description: str = "",
                   mc_version: str = "", color: str = "#e91e8c") -> ModProfile:
    """Crea un perfil y lo agrega a la lista si se pasa como primer argumento."""
    import datetime
    # Compatibilidad: puede llamarse con (profiles, name=...) o (name, ...)
    if isinstance(profiles_or_name, list):
        profiles = profiles_or_name
    else:
        # Se llamó con el nombre como primer argumento
        profiles = None
        if not name:
            name = profiles_or_name
    p = ModProfile({
        "id":          str(uuid.uuid4())[:8],
        "name":        name,
        "description": description,
        "mc_version":  mc_version,
        "active":      False,
        "color":       color,
        "created":     datetime.datetime.now().strftime("%Y-%m-%d"),
    })
    os.makedirs(p.folder, exist_ok=True)
    if profiles is not None:
        profiles.append(p)
    return p


def delete_profile(profile: ModProfile):
    """Elimina el perfil y su carpeta de mods."""
    try:
        if os.path.isdir(profile.folder):
            shutil.rmtree(profile.folder)
    except Exception as e:
        log.error(f"Error eliminando perfil {profile.name}: {e}")


def rename_profile(profile: ModProfile, new_name: str):
    profile.name = new_name.strip() or profile.name


def set_active_profile(profiles: List[ModProfile], target: ModProfile):
    """Marca un perfil como activo y desactiva los demás."""
    for p in profiles:
        p.active = (p.id == target.id)


# ── Gestión de mods en un perfil ────────────────────────────────────────────

def add_mods_to_profile(profile: ModProfile,
                         file_paths: List[str],
                         progress_cb: Optional[Callable[[int, str], None]] = None,
                         done_cb: Optional[Callable[[int], None]] = None):
    """Copia archivos .jar al perfil. Asíncrono."""
    def _run():
        os.makedirs(profile.folder, exist_ok=True)
        added = 0
        for i, src in enumerate(file_paths):
            try:
                name = os.path.basename(src)
                dst  = os.path.join(profile.folder, name)
                if os.path.exists(dst):
                    base, ext = os.path.splitext(name)
                    dst = os.path.join(profile.folder, f"{base}_copy{ext}")
                shutil.copy2(src, dst)
                added += 1
                if progress_cb:
                    progress_cb(int((i+1)/len(file_paths)*100), f"Copiando {name}...")
            except Exception as e:
                log.error(f"Error copiando mod {src}: {e}")
        if done_cb:
            done_cb(added)
    threading.Thread(target=_run, daemon=True).start()


def remove_mod_from_profile(profile: ModProfile, filename: str) -> bool:
    """Elimina un mod del perfil."""
    path = os.path.join(profile.folder, filename)
    try:
        if os.path.exists(path):
            os.remove(path)
            return True
    except Exception as e:
        log.error(f"Error eliminando mod {filename}: {e}")
    return False


def toggle_mod_in_profile(profile: ModProfile, filename: str) -> str:
    """
    Activa/desactiva un mod renombrando .jar ↔ .jar.disabled
    Devuelve el nuevo nombre del archivo.
    """
    old_path = os.path.join(profile.folder, filename)
    if filename.endswith(".disabled"):
        new_name = filename[:-9]   # quitar .disabled
    else:
        new_name = filename + ".disabled"
    new_path = os.path.join(profile.folder, new_name)
    try:
        os.rename(old_path, new_path)
        return new_name
    except Exception as e:
        log.error(f"Error toggling mod {filename}: {e}")
        return filename


def get_mod_info(filename: str) -> dict:
    """Extrae info básica del nombre del archivo."""
    name = filename
    if name.endswith(".disabled"):
        name = name[:-9]
    base = os.path.splitext(name)[0]
    enabled = not filename.endswith(".disabled")
    return {
        "filename": filename,
        "display_name": base,
        "enabled": enabled,
        "ext": os.path.splitext(name)[1],
    }


# ── Aplicar perfil al lanzar ─────────────────────────────────────────────────

def _mod_base_name(filename: str) -> str:
    """
    Extrae el nombre base de un mod sin versión para detectar duplicados.
    Ej: 'fabric-api-0.97.0+1.20.4.jar' → 'fabric-api'
        'xaerominimap_1.20.4_Fabric_25.3.10.jar' → 'xaerominimap'
    """
    name = filename.replace(".disabled", "")
    name = os.path.splitext(name)[0]
    # Quitar versión: todo lo que viene después del primer número o guión+número
    import re
    # Patron: nombre-versión o nombre_versión
    m = re.match(r'^([a-zA-Z][a-zA-Z0-9\-_\.]*?)[\-_](?:\d|v\d)', name)
    if m:
        return m.group(1).lower().rstrip('-_')
    return name.lower()


def apply_profile_to_minecraft(profile: Optional[ModProfile]) -> bool:
    """
    Copia los mods del perfil activo a ~/.minecraft/mods/.
    Limpia completamente la carpeta mods/ antes de copiar para evitar
    conflictos de versiones (ej: dos versiones de Fabric API).
    """
    os.makedirs(MC_MODS_DIR, exist_ok=True)

    if profile is None:
        log.info("Sin perfil activo — mods/ sin cambios")
        return True

    try:
        # Limpiar mods/ completamente (mover a backup con timestamp)
        existing = [f for f in os.listdir(MC_MODS_DIR)
                    if f.lower().endswith((".jar", ".zip"))]

        if existing:
            import time
            backup_dir = os.path.join(MINECRAFT_DIR, f"mods_backup_{int(time.time())}")
            os.makedirs(backup_dir, exist_ok=True)
            for f in existing:
                try:
                    shutil.move(os.path.join(MC_MODS_DIR, f),
                                os.path.join(backup_dir, f))
                except Exception:
                    pass
            log.info(f"Backup de {len(existing)} mods anteriores → {backup_dir}")

        # Copiar mods del perfil (solo habilitados)
        copied = 0
        for mod_file in profile.mods:
            if mod_file.endswith(".disabled"):
                continue
            src = os.path.join(profile.folder, mod_file)
            dst = os.path.join(MC_MODS_DIR, mod_file)
            try:
                shutil.copy2(src, dst)
                copied += 1
            except Exception as e:
                log.warning(f"No se pudo copiar {mod_file}: {e}")

        log.info(f"Perfil '{profile.name}': {copied} mods copiados a mods/")
        return True

    except Exception as e:
        log.error(f"Error aplicando perfil: {e}")
        return False


def restore_minecraft_mods():
    """Restaura los mods respaldados (si existen)."""
    backup_dir = os.path.join(MINECRAFT_DIR, "mods_backup_tinker")
    if not os.path.isdir(backup_dir):
        return
    os.makedirs(MC_MODS_DIR, exist_ok=True)
    for f in os.listdir(backup_dir):
        src = os.path.join(backup_dir, f)
        dst = os.path.join(MC_MODS_DIR, f)
        try:
            shutil.move(src, dst)
        except Exception:
            pass
    try:
        os.rmdir(backup_dir)
    except Exception:
        pass
