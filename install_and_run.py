#!/usr/bin/env python3
"""
Script de instalación y verificación de TinkerCraft Launcher.
Instala dependencias, verifica Python y lanza la aplicación.
"""
import sys
import os
import subprocess
import platform

# CRÍTICO: establecer el directorio del launcher en el path antes de cualquier import
LAUNCHER_DIR = os.path.dirname(os.path.abspath(__file__))
if LAUNCHER_DIR not in sys.path:
    sys.path.insert(0, LAUNCHER_DIR)
os.chdir(LAUNCHER_DIR)

MIN_PYTHON = (3, 8)
REQUIRED_PACKAGES = [
    "requests",
    "Pillow",
    "minecraft-launcher-lib",
]

def check_python():
    if sys.version_info < MIN_PYTHON:
        print(f"[ERROR] Se requiere Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]}+")
        print(f"        Versión actual: {sys.version}")
        sys.exit(1)
    print(f"[OK] Python {sys.version.split()[0]}")

def install_packages():
    print("[*] Verificando dependencias...")
    missing = []
    for pkg in REQUIRED_PACKAGES:
        module = pkg.split("-")[0].replace("-", "_")
        # Casos especiales
        if pkg == "Pillow":
            module = "PIL"
        elif pkg == "minecraft-launcher-lib":
            module = "minecraft_launcher_lib"
        try:
            __import__(module)
        except ImportError:
            missing.append(pkg)

    if missing:
        print(f"[*] Instalando: {', '.join(missing)}")
        try:
            subprocess.check_call([
                sys.executable, "-m", "pip", "install",
                "--quiet", "--upgrade", *missing
            ])
            print("[OK] Dependencias instaladas.")
        except subprocess.CalledProcessError as e:
            print(f"[ERROR] No se pudieron instalar dependencias: {e}")
            print("        Ejecuta manualmente:")
            print(f"        pip install {' '.join(missing)}")
            sys.exit(1)
    else:
        print("[OK] Todas las dependencias están instaladas.")

def check_tkinter():
    try:
        import tkinter
        print("[OK] tkinter disponible")
    except ImportError:
        system = platform.system()
        print("[ERROR] tkinter no está instalado.")
        if system == "Linux":
            print("        Instálalo con:")
            print("        Ubuntu/Debian: sudo apt install python3-tk")
            print("        Fedora:        sudo dnf install python3-tkinter")
            print("        Arch:          sudo pacman -S tk")
        elif system == "Darwin":
            print("        Instala Python desde python.org (incluye tkinter)")
        sys.exit(1)

def main():
    print("=" * 50)
    print("  TINKERCRAFT LAUNCHER — Instalador/Iniciador")
    print("=" * 50)
    check_python()
    check_tkinter()
    install_packages()
    print("\n[*] Iniciando TinkerCraft Launcher...\n")

    # Agregar directorio del script al path
    launcher_dir = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, launcher_dir)

    from gui.app import TinkerCraftApp
    app = TinkerCraftApp()
    app.mainloop()

if __name__ == "__main__":
    main()
