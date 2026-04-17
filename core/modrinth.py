"""
Cliente para buscar mods en Modrinth (API gratuita, sin key).
Documentación: https://docs.modrinth.com/
"""
import os
import json
import time
import logging
import threading
import requests
from typing import List, Dict, Optional, Callable

log = logging.getLogger("tinker.modrinth")

BASE_URL = "https://api.modrinth.com/v2"
HEADERS  = {
    "User-Agent": "TinkerCraftLauncher/2.1.4 (contact@tinkercraft.net)",
}
CACHE_TTL = 300  # 5 minutos


class ModResult:
    def __init__(self, data: dict):
        self.project_id  = data.get("project_id", "")
        self.slug        = data.get("slug", "")
        self.title       = data.get("title", "Sin nombre")
        self.description = data.get("description", "")
        self.author      = data.get("author", "Desconocido")
        self.downloads   = data.get("downloads", 0)
        self.categories  = data.get("categories", [])
        self.versions    = data.get("versions", [])
        self.icon_url    = data.get("icon_url", "")
        self.source_url  = data.get("source_url", "")
        self.project_url = f"https://modrinth.com/mod/{self.slug}"
        self.latest_ver  = data.get("latest_version", "")
        self.game_versions = data.get("game_versions", [])
        self.loaders     = data.get("loaders", [])

    @property
    def downloads_str(self) -> str:
        d = self.downloads
        if d >= 1_000_000:
            return f"{d/1_000_000:.1f}M"
        elif d >= 1_000:
            return f"{d/1_000:.0f}K"
        return str(d)

    @property
    def categories_str(self) -> str:
        return ", ".join(self.categories[:3]) if self.categories else ""


class ModVersion:
    def __init__(self, data: dict):
        self.id           = data.get("id", "")
        self.name         = data.get("name", "")
        self.version_number = data.get("version_number", "")
        self.game_versions = data.get("game_versions", [])
        self.loaders      = data.get("loaders", [])
        self.files        = data.get("files", [])
        self.date_published = data.get("date_published", "")[:10]

    @property
    def primary_file(self) -> Optional[dict]:
        """Retorna el archivo primario (.jar) para descargar."""
        for f in self.files:
            if f.get("primary", False):
                return f
        return self.files[0] if self.files else None

    @property
    def filename(self) -> str:
        pf = self.primary_file
        return pf.get("filename", "mod.jar") if pf else "mod.jar"

    @property
    def download_url(self) -> str:
        pf = self.primary_file
        return pf.get("url", "") if pf else ""

    @property
    def size_mb(self) -> str:
        pf = self.primary_file
        if pf:
            size = pf.get("size", 0)
            return f"{size / 1024 / 1024:.1f} MB"
        return "?"


# ── Búsqueda ──────────────────────────────────────────────────────────────────

def search_mods(
    query: str,
    mc_version: str = "",
    loader: str = "",
    limit: int = 20,
    offset: int = 0,
    category: str = "",
) -> Dict:
    """
    Busca mods en Modrinth.
    Retorna {"hits": [ModResult], "total": int, "error": str|None}
    """
    try:
        params = {
            "query":  query,
            "limit":  limit,
            "offset": offset,
            "index":  "relevance",
        }

        facets = [["project_type:mod"]]
        if mc_version:
            facets.append([f"versions:{mc_version}"])
        if loader:
            facets.append([f"categories:{loader}"])
        if category:
            facets.append([f"categories:{category}"])

        params["facets"] = json.dumps(facets)

        r = requests.get(f"{BASE_URL}/search", headers=HEADERS,
                         params=params, timeout=15)
        r.raise_for_status()
        data  = r.json()
        hits  = [ModResult(h) for h in data.get("hits", [])]
        total = data.get("total_hits", len(hits))
        return {"hits": hits, "total": total, "error": None}

    except requests.exceptions.ConnectionError:
        return {"hits": [], "total": 0,
                "error": "Sin conexión a internet. Verifica tu red."}
    except Exception as e:
        log.error(f"Error buscando mods: {e}")
        return {"hits": [], "total": 0, "error": str(e)}


def search_mods_async(
    query: str,
    mc_version: str = "",
    loader: str = "",
    limit: int = 20,
    category: str = "",
    done_cb: Optional[Callable[[Dict], None]] = None,
):
    """Versión asíncrona de search_mods."""
    def _run():
        result = search_mods(query, mc_version, loader, limit, category=category)
        if done_cb:
            done_cb(result)
    threading.Thread(target=_run, daemon=True).start()


# ── Versiones de un mod ───────────────────────────────────────────────────────

def get_mod_versions(
    project_id: str,
    mc_version: str = "",
    loader: str = "",
) -> List[ModVersion]:
    """Obtiene las versiones disponibles de un mod."""
    try:
        params = {}
        if mc_version:
            params["game_versions"] = json.dumps([mc_version])
        if loader:
            params["loaders"] = json.dumps([loader])

        r = requests.get(f"{BASE_URL}/project/{project_id}/version",
                         headers=HEADERS, params=params, timeout=15)
        r.raise_for_status()
        return [ModVersion(v) for v in r.json()]
    except Exception as e:
        log.error(f"Error obteniendo versiones de {project_id}: {e}")
        return []


# ── Descarga ──────────────────────────────────────────────────────────────────

def download_mod(
    version: ModVersion,
    dest_folder: str,
    progress_cb: Optional[Callable[[int, str], None]] = None,
    done_cb: Optional[Callable[[bool, str], None]] = None,
):
    """
    Descarga un mod a dest_folder.
    done_cb(ok, ruta_o_error)
    """
    def _run():
        try:
            os.makedirs(dest_folder, exist_ok=True)
            url      = version.download_url
            filename = version.filename
            dest     = os.path.join(dest_folder, filename)

            if not url:
                if done_cb:
                    done_cb(False, "URL de descarga no disponible")
                return

            if progress_cb:
                progress_cb(0, f"Descargando {filename}...")

            r = requests.get(url, stream=True, timeout=60, headers=HEADERS)
            r.raise_for_status()

            total     = int(r.headers.get("content-length", 0))
            downloaded = 0

            with open(dest, "wb") as f:
                for chunk in r.iter_content(65536):
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total and progress_cb:
                            pct = int(downloaded / total * 100)
                            mb  = downloaded / 1024 / 1024
                            progress_cb(pct, f"Descargando {filename}... {mb:.1f}MB")

            if progress_cb:
                progress_cb(100, f"✓ {filename} descargado")
            if done_cb:
                done_cb(True, dest)

        except Exception as e:
            log.error(f"Error descargando mod: {e}")
            if done_cb:
                done_cb(False, str(e))

    threading.Thread(target=_run, daemon=True).start()


# ── Mods populares por categoría (sin búsqueda) ───────────────────────────────

POPULAR_CATEGORIES = [
    ("optimization", "Optimización"),
    ("utility",      "Utilidades"),
    ("adventure",    "Aventura"),
    ("decoration",   "Decoración"),
    ("magic",        "Magia"),
    ("technology",   "Tecnología"),
    ("food",         "Comida"),
    ("storage",      "Almacenamiento"),
]

LOADERS = ["fabric", "forge", "quilt", "neoforge"]
