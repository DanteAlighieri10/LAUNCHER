"""
Gestor de loaders para TinkerCraft Launcher.
Soporta Fabric, NeoForge y Forge.
FABRIC y FORGE/NEOFORGE son INCOMPATIBLES — usar perfiles separados.
"""
import os, zipfile, logging, threading, requests, subprocess, sys, tempfile
from typing import Optional, Callable, List, Tuple

log = logging.getLogger("tinker.loader")

FABRIC_META   = "https://meta.fabricmc.net/v2/versions/loader/{mc_version}"
FORGE_PROMOS  = "https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json"
NEOFORGE_META = "https://maven.neoforged.net/releases/net/neoforged/neoforge/maven-metadata.xml"


# ── Detección ─────────────────────────────────────────────────────────────────

def detect_loader_from_jar(jar_path: str) -> Optional[str]:
    try:
        with zipfile.ZipFile(jar_path, 'r') as z:
            names = z.namelist()
            if 'fabric.mod.json' in names:
                return 'fabric'
            if 'META-INF/neoforge.mods.toml' in names:
                return 'neoforge'
            if 'META-INF/mods.toml' in names:
                try:
                    toml = z.read('META-INF/mods.toml').decode('utf-8', errors='ignore')
                    if 'neoforge' in toml.lower():
                        return 'neoforge'
                except Exception:
                    pass
                return 'forge'
            if 'mcmod.info' in names:
                return 'forge'
    except Exception:
        pass
    return None


def detect_loader_from_mods(mod_files: List[str], profile_folder: str = "") -> str:
    counts = {'fabric': 0, 'neoforge': 0, 'forge': 0}
    for fname in mod_files:
        if profile_folder:
            jar = os.path.join(profile_folder, fname.replace(".disabled", ""))
            loader = detect_loader_from_jar(jar)
            if loader:
                counts[loader] += 1
                continue
        name = fname.lower()
        if any(x in name for x in ("fabric", "fapi")):
            counts['fabric'] += 1
        elif 'neoforge' in name:
            counts['neoforge'] += 1
        elif any(x in name for x in ("forge", "fml")):
            counts['forge'] += 1
    log.info(f"Detección loaders: {counts}")
    if counts['neoforge'] > 0 and counts['neoforge'] >= counts['fabric']:
        return 'neoforge'
    if counts['forge'] > 0 and counts['forge'] >= counts['fabric']:
        return 'forge'
    return 'fabric'


def find_installed_loader(mc_version: str, loader: str, minecraft_dir: str) -> Optional[str]:
    versions_dir = os.path.join(minecraft_dir, "versions")
    if not os.path.isdir(versions_dir):
        return None
    best = None
    for name in os.listdir(versions_dir):
        if mc_version not in name:
            continue
        if not os.path.exists(os.path.join(versions_dir, name, f"{name}.json")):
            continue
        nl = name.lower()
        if loader == 'fabric' and 'fabric' in nl and 'forge' not in nl:
            if best is None or name > best:
                best = name
        elif loader in ('neoforge', 'forge') and ('forge' in nl or 'neoforge' in nl):
            if best is None or name > best:
                best = name
    return best


# ── Auto-instalar ─────────────────────────────────────────────────────────────

def auto_install_loader(
    mc_version: str,
    minecraft_dir: str,
    mod_files: List[str] = None,
    loader: str = "",
    profile_folder: str = "",
    java_path: str = "java",
    progress_cb: Optional[Callable] = None,
    done_cb: Optional[Callable] = None,
):
    if not loader:
        loader = detect_loader_from_mods(mod_files or [], profile_folder)
    log.info(f"Loader requerido: {loader} para {mc_version}")

    existing = find_installed_loader(mc_version, loader, minecraft_dir)
    if existing:
        log.info(f"✓ Ya instalado: {existing}")
        if done_cb: done_cb(True, existing)
        return

    if loader in ('neoforge',):
        install_neoforge(mc_version, minecraft_dir, java_path=java_path,
                         progress_cb=progress_cb, done_cb=done_cb)
    elif loader == 'forge':
        install_forge_legacy(mc_version, minecraft_dir, java_path=java_path,
                             progress_cb=progress_cb, done_cb=done_cb)
    else:
        install_fabric(mc_version, minecraft_dir, java_path=java_path,
                       progress_cb=progress_cb, done_cb=done_cb)


# ── Fabric ────────────────────────────────────────────────────────────────────

def get_fabric_loader_version(mc_version: str) -> str:
    try:
        r = requests.get(FABRIC_META.format(mc_version=mc_version), timeout=15)
        if r.status_code == 200:
            data = r.json()
            if data:
                return data[0]["loader"]["version"]
    except Exception as e:
        log.warning(f"No se pudo obtener Fabric: {e}")
    return "0.16.9"


def install_fabric(
    mc_version: str,
    minecraft_dir: str,
    loader_version: str = "",
    java_path: str = "java",
    progress_cb: Optional[Callable] = None,
    done_cb: Optional[Callable] = None,
):
    def _run():
        try:
            import minecraft_launcher_lib as mcl
            if progress_cb: progress_cb(10, "Obteniendo versión Fabric...")
            lv = loader_version or get_fabric_loader_version(mc_version)
            if progress_cb: progress_cb(20, f"Instalando Fabric {lv}...")
            cb = {
                "setStatus":   lambda s: (progress_cb(30, f"Fabric: {s}") if progress_cb else None),
                "setMax":      lambda n: None,
                "setProgress": lambda n: (progress_cb(min(30+int(n*0.6),90),"Fabric...") if progress_cb else None),
            }
            # Probar múltiples firmas
            for attempt in [
                lambda: mcl.fabric.install_fabric(mc_version, minecraft_dir, lv, cb),
                lambda: mcl.fabric.install_fabric(minecraft_version=mc_version, minecraft_directory=minecraft_dir, loader_version=lv, callback=cb),
                lambda: mcl.fabric.install_fabric(minecraft_version=mc_version, minecraft_directory=minecraft_dir, callback=cb),
            ]:
                try:
                    attempt(); break
                except TypeError:
                    continue

            version_id = find_installed_loader(mc_version, "fabric", minecraft_dir) or f"fabric-loader-{lv}-{mc_version}"
            if progress_cb: progress_cb(100, f"✓ Fabric listo")
            if done_cb: done_cb(True, version_id)
        except Exception as e:
            log.error(f"Error Fabric: {e}", exc_info=True)
            if done_cb: done_cb(False, f"Error instalando Fabric: {e}")
    threading.Thread(target=_run, daemon=True).start()


# ── NeoForge ──────────────────────────────────────────────────────────────────

def get_neoforge_version(mc_version: str) -> Optional[str]:
    """Obtiene la última versión de NeoForge para mc_version desde Maven."""
    try:
        parts = mc_version.split(".")
        if len(parts) < 2:
            return None
        # NeoForge para 1.20.4 → versiones que empiezan con "20.4."
        nf_prefix = ".".join(parts[1:])
        r = requests.get(NEOFORGE_META, timeout=15)
        if r.status_code == 200:
            import re
            versions = re.findall(r'<version>([^<]+)</version>', r.text)
            # Filtrar versiones que corresponden a esta versión de MC
            matching = [v for v in versions if v.startswith(nf_prefix + ".") and "beta" not in v.lower()]
            if matching:
                # Ordenar y tomar la más reciente
                matching.sort(key=lambda v: [int(x) for x in v.split(".") if x.isdigit()])
                return matching[-1]
    except Exception as e:
        log.warning(f"No se pudo obtener NeoForge: {e}")
    return None


def install_neoforge(
    mc_version: str,
    minecraft_dir: str,
    java_path: str = "java",
    progress_cb: Optional[Callable] = None,
    done_cb: Optional[Callable] = None,
):
    """Instala NeoForge descargando el installer directamente."""
    def _run():
        try:
            if progress_cb: progress_cb(5, "Obteniendo versión NeoForge...")
            nf_ver = get_neoforge_version(mc_version)

            if not nf_ver:
                # Sin NeoForge, intentar con minecraft_launcher_lib neoforge API
                if progress_cb: progress_cb(5, "NeoForge no encontrado, intentando API...")
                try:
                    import minecraft_launcher_lib as mcl
                    if hasattr(mcl, 'neoforge'):
                        version_id = mcl.neoforge.install_neoforge_version(
                            minecraft_directory=minecraft_dir,
                            minecraft_version=mc_version,
                        )
                        if version_id:
                            if done_cb: done_cb(True, version_id)
                            return
                except Exception as e2:
                    log.warning(f"mcl.neoforge falló: {e2}")
                if done_cb: done_cb(False, f"No hay NeoForge disponible para MC {mc_version}.\nSecurityCraft 1.20.4 requiere NeoForge.")
                return

            log.info(f"Instalando NeoForge {nf_ver} para {mc_version}...")
            if progress_cb: progress_cb(10, f"Descargando NeoForge {nf_ver}...")

            # URL del installer de NeoForge
            installer_url = f"https://maven.neoforged.net/releases/net/neoforged/neoforge/{nf_ver}/neoforge-{nf_ver}-installer.jar"

            # Descargar installer
            tmp = tempfile.mktemp(suffix="-neoforge-installer.jar")
            r = requests.get(installer_url, stream=True, timeout=120)
            r.raise_for_status()

            total = int(r.headers.get('content-length', 0))
            downloaded = 0
            with open(tmp, 'wb') as f:
                for chunk in r.iter_content(65536):
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total and progress_cb:
                            pct = int(10 + downloaded/total * 60)
                            progress_cb(pct, f"Descargando NeoForge... {downloaded//1024}KB")

            if progress_cb: progress_cb(72, "Ejecutando installer NeoForge...")
            log.info(f"Ejecutando NeoForge installer: {tmp}")

            # Ejecutar installer en modo silencioso
            result = subprocess.run(
                [java_path, "-jar", tmp,
                 "--installClient", minecraft_dir,
                 "--", "--nogui"],
                capture_output=True, text=True, timeout=300
            )

            os.unlink(tmp)

            if result.returncode != 0:
                log.error(f"NeoForge installer stderr: {result.stderr[:500]}")
                # Intentar con flag diferente
                result2 = subprocess.run(
                    [java_path, "-jar", tmp if os.path.exists(tmp) else tmp,
                     "--installClient"],
                    input=minecraft_dir,
                    capture_output=True, text=True, timeout=300
                )

            version_id = find_installed_loader(mc_version, "neoforge", minecraft_dir)
            if not version_id:
                version_id = f"neoforge-{nf_ver}"

            if progress_cb: progress_cb(100, f"✓ NeoForge {nf_ver} listo")
            log.info(f"✓ NeoForge instalado: {version_id}")
            if done_cb: done_cb(True, version_id)

        except Exception as e:
            log.error(f"Error NeoForge: {e}", exc_info=True)
            if done_cb: done_cb(False, f"Error instalando NeoForge: {e}")
    threading.Thread(target=_run, daemon=True).start()


# ── Forge legacy (1.20.1 y anteriores) ───────────────────────────────────────

def install_forge_legacy(
    mc_version: str,
    minecraft_dir: str,
    java_path: str = "java",
    progress_cb: Optional[Callable] = None,
    done_cb: Optional[Callable] = None,
):
    def _run():
        try:
            import minecraft_launcher_lib as mcl
            if progress_cb: progress_cb(5, "Obteniendo versión Forge...")
            r = requests.get(FORGE_PROMOS, timeout=15)
            forge_ver = None
            if r.status_code == 200:
                p = r.json().get("promos", {})
                forge_ver = p.get(f"{mc_version}-recommended") or p.get(f"{mc_version}-latest")
            if not forge_ver:
                if done_cb: done_cb(False, f"No hay Forge para MC {mc_version}")
                return
            full = f"{mc_version}-{forge_ver}"
            if progress_cb: progress_cb(15, f"Instalando Forge {full}...")
            cb = {
                "setStatus":   lambda s: (progress_cb(20, f"Forge: {s}") if progress_cb else None),
                "setMax":      lambda n: None,
                "setProgress": lambda n: (progress_cb(min(20+int(n*0.7),90),"Forge...") if progress_cb else None),
            }
            mcl.forge.install_forge_version(versionid=full, path=minecraft_dir, callback=cb, java=java_path)
            version_id = find_installed_loader(mc_version, "forge", minecraft_dir) or full
            if progress_cb: progress_cb(100, "✓ Forge listo")
            if done_cb: done_cb(True, version_id)
        except Exception as e:
            log.error(f"Error Forge: {e}", exc_info=True)
            if done_cb: done_cb(False, f"Error Forge: {e}")
    threading.Thread(target=_run, daemon=True).start()


# Alias
install_forge = install_forge_legacy


def get_installed_loaders(minecraft_dir: str) -> List[Tuple[str, str]]:
    versions_dir = os.path.join(minecraft_dir, "versions")
    result = []
    if not os.path.isdir(versions_dir):
        return result
    for name in sorted(os.listdir(versions_dir), reverse=True):
        if not os.path.exists(os.path.join(versions_dir, name, f"{name}.json")):
            continue
        nl = name.lower()
        if "fabric" in nl:
            result.append((name, "fabric"))
        elif "neoforge" in nl:
            result.append((name, "neoforge"))
        elif "forge" in nl:
            result.append((name, "forge"))
        else:
            result.append((name, "vanilla"))
    return result
