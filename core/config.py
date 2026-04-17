"""
Configuración global de TinkerCraft Launcher — Tema rosa/neón
"""
import os, sys, platform

LAUNCHER_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME_DIR     = os.path.expanduser("~")

def get_minecraft_dir():
    s = platform.system()
    if s == "Windows":
        return os.path.join(os.environ.get("APPDATA", HOME_DIR), ".minecraft")
    elif s == "Darwin":
        return os.path.join(HOME_DIR, "Library", "Application Support", "minecraft")
    return os.path.join(HOME_DIR, ".minecraft")

MINECRAFT_DIR = get_minecraft_dir()
LAUNCHER_DATA = os.path.join(HOME_DIR, ".tinkercraft_launcher")
JAVA_DIR      = os.path.join(LAUNCHER_DATA, "java")
LOGS_DIR      = os.path.join(LAUNCHER_DATA, "logs")
CACHE_DIR     = os.path.join(LAUNCHER_DATA, "cache")
MODS_DIR      = os.path.join(LAUNCHER_DATA, "mod_profiles")

for _d in [LAUNCHER_DATA, JAVA_DIR, LOGS_DIR, CACHE_DIR, MODS_DIR, MINECRAFT_DIR]:
    os.makedirs(_d, exist_ok=True)

LAUNCHER_VERSION = "2.1.4"
LAUNCHER_NAME    = "Tinker Launcher"

MOJANG_VERSION_MANIFEST = "https://launchermeta.mojang.com/mc/game/version_manifest_v2.json"
MS_CLIENT_ID = "00000000402b5328"

C = {
    "bg_deep":    "#09091a",
    "bg_panel":   "#0d0d1f",
    "bg_card":    "#12122a",
    "bg_hover":   "#1a1a35",
    "bg_input":   "#0a0a1e",
    "bg_table":   "#0f0f25",
    "bg_row_alt": "#111128",
    "bg_header":  "#07071a",
    "accent":     "#e91e8c",
    "accent2":    "#ff4db8",
    "accent_dim": "#a01560",
    "purple":     "#7b2fff",
    "cyan":       "#00d4ff",
    "gold":       "#f5c542",
    "green":      "#00e676",
    "red":        "#ff1744",
    "yellow":     "#ffea00",
    "blue":       "#2979ff",
    "text1":      "#ffffff",
    "text2":      "#c0c0d0",
    "text3":      "#6060a0",
    "text_pink":  "#e91e8c",
    "text_cyan":  "#00d4ff",
    "border":     "#1e1e40",
    "border2":    "#2a2a55",
    "border_pink":"#e91e8c",
    "sidebar_w":  180,
    "topbar_h":   50,
    "table_head": "#e91e8c",
    "table_sel":  "#2a0a3a",
}

FONT_TITLE = ("Segoe UI", 13, "bold")
FONT_BODY  = ("Segoe UI", 10)
FONT_SMALL = ("Segoe UI", 8)
FONT_MONO  = ("Courier New", 9)
FONT_LABEL = ("Segoe UI", 9, "bold")
FONT_NAV   = ("Segoe UI", 10, "bold")
FONT_BIG   = ("Segoe UI", 22, "bold")

JAVA_DOWNLOADS = {
    "java8": {
        "windows_x64":"https://github.com/adoptium/temurin8-binaries/releases/download/jdk8u392-b08/OpenJDK8U-jdk_x64_windows_hotspot_8u392b08.zip",
        "linux_x64":  "https://github.com/adoptium/temurin8-binaries/releases/download/jdk8u392-b08/OpenJDK8U-jdk_x64_linux_hotspot_8u392b08.tar.gz",
        "mac_x64":    "https://github.com/adoptium/temurin8-binaries/releases/download/jdk8u392-b08/OpenJDK8U-jdk_x64_mac_hotspot_8u392b08.tar.gz",
        "mac_aarch64":"https://github.com/adoptium/temurin8-binaries/releases/download/jdk8u392-b08/OpenJDK8U-jdk_aarch64_mac_hotspot_8u392b08.tar.gz",
        "version_str":"8",
    },
    "java17": {
        "windows_x64":"https://github.com/adoptium/temurin17-binaries/releases/download/jdk-17.0.9%2B9/OpenJDK17U-jdk_x64_windows_hotspot_17.0.9_9.zip",
        "linux_x64":  "https://github.com/adoptium/temurin17-binaries/releases/download/jdk-17.0.9%2B9/OpenJDK17U-jdk_x64_linux_hotspot_17.0.9_9.tar.gz",
        "mac_x64":    "https://github.com/adoptium/temurin17-binaries/releases/download/jdk-17.0.9%2B9/OpenJDK17U-jdk_x64_mac_hotspot_17.0.9_9.tar.gz",
        "mac_aarch64":"https://github.com/adoptium/temurin17-binaries/releases/download/jdk-17.0.9%2B9/OpenJDK17U-jdk_aarch64_mac_hotspot_17.0.9_9.tar.gz",
        "version_str":"17",
    },
    "java21": {
        "windows_x64":"https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.1%2B12/OpenJDK21U-jdk_x64_windows_hotspot_21.0.1_12.zip",
        "linux_x64":  "https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.1%2B12/OpenJDK21U-jdk_x64_linux_hotspot_21.0.1_12.tar.gz",
        "mac_x64":    "https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.1%2B12/OpenJDK21U-jdk_x64_mac_hotspot_21.0.1_12.tar.gz",
        "mac_aarch64":"https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.1%2B12/OpenJDK21U-jdk_aarch64_mac_hotspot_21.0.1_12.tar.gz",
        "version_str":"21",
    },
}

# ── Pack de mods del servidor (URL pública del JSON de packs) ───────────────
# Cambia esta URL a tu servidor/GitHub donde hospedarás los packs
MODPACKS_URL = "https://raw.githubusercontent.com/DanteAlighieri10/Tinker-modpacks/main/packs.json"

# Servidor anclado en multijugador
PINNED_SERVER = {
    "name": "TinkerCraft Network",
    "ip":   "TINKERCRAFT.NET",
    "port": 25565,
}
